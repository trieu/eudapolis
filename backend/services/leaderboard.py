"""Privacy-preserving latest-result sharing for leaderboard participants."""

from collections import Counter
import math

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models.leaderboard_sharing import LeaderboardSharing
from backend.models.simulation_run import SimulationRun
from backend.models.user_profile import PROFILE_STATUS_ACTIVE, UserProfile
from backend.api_routers.common import utc_timestamp


def sharing_enabled(db: Session, profile_id: str) -> bool:
    """Return whether the player explicitly opted in."""
    setting = db.get(LeaderboardSharing, profile_id)
    return setting is not None and setting.enabled


def set_sharing(db: Session, profile_id: str, enabled: bool) -> None:
    """Persist the player's revocable sharing preference."""
    db.execute(select(UserProfile.id).where(UserProfile.id == profile_id).with_for_update()).one()
    setting = db.get(LeaderboardSharing, profile_id)
    if setting is None:
        db.add(LeaderboardSharing(profile_id=profile_id, enabled=enabled))
    else:
        setting.enabled = enabled
    db.commit()


def latest_shared_result(db: Session, run_id: str, map_id: str | None) -> dict:
    """Return an allowlisted snapshot only if it is still the owner's latest shared run."""
    row = db.execute(
        select(SimulationRun, UserProfile.display_name)
        .join(UserProfile, UserProfile.id == SimulationRun.profile_id)
        .join(LeaderboardSharing, LeaderboardSharing.profile_id == UserProfile.id)
        .where(
            SimulationRun.id == run_id,
            SimulationRun.city_map_id == map_id,
            LeaderboardSharing.enabled.is_(True),
            UserProfile.profile_status == PROFILE_STATUS_ACTIVE,
            (UserProfile.google_sub.is_not(None) | UserProfile.login_email.is_not(None)),
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(404, "Shared result not found")
    run, name = row
    latest = db.scalar(
        select(SimulationRun.id)
        .where(SimulationRun.profile_id == run.profile_id, SimulationRun.city_map_id == map_id)
        .order_by(SimulationRun.created_at.desc(), SimulationRun.id.desc()).limit(1)
    )
    if latest != run_id:
        raise HTTPException(404, "Shared result not found")
    result = run.result
    if not isinstance(result, dict):
        raise HTTPException(503, "Shared result is invalid")
    summary, timeline, city = result.get("summary"), result.get("timeline"), run.city_input
    if not isinstance(summary, dict) or not isinstance(timeline, list) or not timeline or not isinstance(city, dict):
        raise HTTPException(503, "Shared result is invalid")
    final = timeline[-1]
    placements = city.get("placements")
    if (not isinstance(final, dict) or not isinstance(placements, list)
            or any(not isinstance(item, dict) or not isinstance(item.get("type"), str) for item in placements)):
        raise HTTPException(503, "Shared result is invalid")
    metrics: dict[str, int | float] = {}
    for key in ("yr", "pop", "wb", "we", "ha", "R"):
        value = final.get(key)
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
            raise HTTPException(503, "Shared result metrics are invalid")
        metrics[key] = value
    if any(not 0 <= metrics[key] <= 100 for key in ("wb", "we", "ha", "R")) or metrics["yr"] < 0 or metrics["pop"] < 0:
        raise HTTPException(503, "Shared result metrics are invalid")
    score, outcome = summary.get("score"), summary.get("outcome")
    if (not isinstance(score, (int, float)) or isinstance(score, bool) or not 0 <= score <= 100
            or outcome not in ("flourishing", "fragile", "collapsed")):
        raise HTTPException(503, "Shared result summary is invalid")
    counts = Counter(item["type"] for item in placements)
    return {
        "name": name or "Player",
        "created_at": utc_timestamp(run.created_at),
        "score": score,
        "outcome": outcome,
        "final": metrics,
        "buildings": [{"type": key, "count": count} for key, count in sorted(counts.items())],
    }
