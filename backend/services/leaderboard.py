"""Leaderboard aggregation and privacy-preserving result sharing."""

from fastapi import HTTPException
from sqlalchemy import Integer, cast, func, or_, select
from sqlalchemy.orm import Session

from backend.models.city_map import CityMap
from backend.models.simulation_run import SimulationRun
from backend.models.user_profile import PROFILE_STATUS_ACTIVE, UserProfile


def sharing_enabled(db: Session, profile_id: str) -> bool:
    """Return whether the player explicitly opted in."""
    profile = db.get(UserProfile, profile_id)
    return profile is not None and profile.leaderboard_sharing


def set_sharing(db: Session, profile_id: str, enabled: bool) -> None:
    """Persist the player's revocable sharing preference."""
    profile = db.execute(
        select(UserProfile).where(UserProfile.id == profile_id).with_for_update()
    ).scalar_one()
    profile.leaderboard_sharing = enabled
    db.commit()


def _best_map_scores(profile_id: str | None = None):
    score = cast(SimulationRun.result["summary"]["score"].as_integer(), Integer)
    query = (
        select(
            SimulationRun.profile_id.label("profile_id"),
            SimulationRun.city_map_id.label("city_map_id"),
            func.max(score).label("score"),
        )
        .where(score.between(0, 100))
    )
    if profile_id is not None:
        query = query.where(SimulationRun.profile_id == profile_id)
    return query.group_by(SimulationRun.profile_id, SimulationRun.city_map_id).subquery()


def leaderboard_page(db: Session, profile_id: str, page: int, page_size: int = 10) -> dict:
    """Rank registered players by the sum of their best score on each map."""
    if page < 1 or page_size < 1:
        raise ValueError("Invalid leaderboard pagination")
    registered = or_(UserProfile.google_sub.is_not(None), UserProfile.login_email.is_not(None))
    best = _best_map_scores()
    totals = (
        select(best.c.profile_id, func.sum(best.c.score).label("score"))
        .group_by(best.c.profile_id)
        .subquery()
    )
    latest_id = (
        select(SimulationRun.id)
        .where(SimulationRun.profile_id == UserProfile.id)
        .order_by(SimulationRun.created_at.desc(), SimulationRun.id.desc())
        .limit(1).correlate(UserProfile).scalar_subquery()
    )
    rows = db.execute(
        select(UserProfile.id, UserProfile.display_name, totals.c.score,
               UserProfile.leaderboard_sharing, UserProfile.profile_status, latest_id)
        .join(totals, totals.c.profile_id == UserProfile.id)
        .where(registered)
        .order_by(totals.c.score.desc(), UserProfile.id)
        .offset((page - 1) * page_size).limit(page_size)
    ).all()
    total = db.scalar(select(func.count()).select_from(UserProfile).where(registered))
    ranked = db.scalar(
        select(func.count()).select_from(UserProfile)
        .join(totals, totals.c.profile_id == UserProfile.id).where(registered)
    )
    return {
        "total_profiles": total,
        "total_ranked": ranked,
        "page": page,
        "page_size": page_size,
        "sharing_enabled": sharing_enabled(db, profile_id),
        "players": [
            {"name": name or "Player", "score": score, "is_you": owner == profile_id,
             "result_id": run_id if shared and status == PROFILE_STATUS_ACTIVE else None}
            for owner, name, score, shared, status, run_id in rows
        ],
    }


def shared_player_results(db: Session, run_id: str) -> dict:
    """Return a consenting player's best score per map and matching total."""
    row = db.execute(
        select(SimulationRun.profile_id, UserProfile.display_name)
        .join(UserProfile, UserProfile.id == SimulationRun.profile_id)
        .where(
            SimulationRun.id == run_id,
            UserProfile.leaderboard_sharing.is_(True),
            UserProfile.profile_status == PROFILE_STATUS_ACTIVE,
            or_(UserProfile.google_sub.is_not(None), UserProfile.login_email.is_not(None)),
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(404, "Shared result not found")
    owner, name = row
    latest = db.scalar(
        select(SimulationRun.id).where(SimulationRun.profile_id == owner)
        .order_by(SimulationRun.created_at.desc(), SimulationRun.id.desc()).limit(1)
    )
    if latest != run_id:
        raise HTTPException(404, "Shared result not found")
    best = _best_map_scores(owner)
    maps = db.execute(
        select(best.c.city_map_id, CityMap.name, best.c.score)
        .outerjoin(CityMap, CityMap.id == best.c.city_map_id)
        .where(best.c.profile_id == owner)
        .order_by(best.c.score.desc(), CityMap.name, best.c.city_map_id)
    ).all()
    if not maps:
        raise HTTPException(503, "Shared result has no valid scores")
    return {
        "name": name or "Player",
        "score": sum(score for _, _, score in maps),
        "maps": [
            {"map_id": map_id, "name": map_name, "score": score}
            for map_id, map_name, score in maps
        ],
    }
