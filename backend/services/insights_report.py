"""SQL-backed reports for the administration insights dashboard."""

from collections import Counter
from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException
from sqlalchemy import Integer, case, cast, func, or_, select
from sqlalchemy.orm import Session

from backend.models.building import Building
from backend.models.lesson import Lesson
from backend.models.simulation_run import SimulationRun
from backend.models.user_profile import UserProfile

PERCENTAGE_SCALE = 100
PERCENTAGE_DECIMAL_PLACES = 1
VALID_SCORE_MINIMUM = 0
VALID_SCORE_MAXIMUM = 100
INSIGHTS_LEADERBOARD_LIMIT = 10
INSIGHTS_BUILDING_CATEGORY_LIMIT = 6
PLAYER_NAME_FALLBACK = "Player"
LESSON_STATUS_ORDER = ("published", "draft", "archived")


def generate_insights_report(db: Session) -> dict[str, Any]:
    """Build the complete SQL-backed lesson, building, and player report.

    Args:
        db: Database session used to query report data.

    Returns:
        Data sections consumed by the administration insights dashboard.
    """
    leaderboard_summary, leaderboard = _leaderboard_report(db)
    return {
        "generated_at": datetime.now(timezone.utc),
        "lessons": _lesson_report(db),
        "buildings": _building_report(db),
        "leaderboard_summary": leaderboard_summary,
        "leaderboard": leaderboard,
    }


def building_language_counts(db: Session) -> Counter[str]:
    """Count each available translation locale once per building."""
    counts: Counter[str] = Counter()
    for translations in db.scalars(select(Building.language_json)):
        if not isinstance(translations, dict):
            raise HTTPException(503, "Building translations are invalid")
        counts.update(translations.keys())
    return counts


def _lesson_report(db: Session) -> dict[str, Any]:
    """Aggregate lesson status, language, and difficulty coverage."""
    status_rows = db.execute(
        select(Lesson.status, func.count())
        .group_by(Lesson.status)
        .order_by(Lesson.status)
    ).all()
    language_rows = db.execute(
        select(
            Lesson.language_code,
            func.count().label("total"),
            func.sum(
                case((Lesson.status == "published", 1), else_=0)
            ).label("published"),
        )
        .group_by(Lesson.language_code)
        .order_by(func.count().desc(), Lesson.language_code)
    ).all()
    difficulty_rows = db.execute(
        select(Lesson.difficulty, func.count())
        .group_by(Lesson.difficulty)
        .order_by(Lesson.difficulty)
    ).all()

    statuses = {status: count for status, count in status_rows}
    total = sum(statuses.values())
    published = statuses.get("published", 0)
    published_languages, languages = _lesson_language_report(language_rows)
    return {
        "total": total,
        "published_languages": published_languages,
        "published": published,
        "unpublished": total - published,
        "published_rate": _percentage(published, total),
        "language_count": len(language_rows),
        "status": _lesson_status_report(statuses, total),
        "languages": languages,
        "difficulties": _lesson_difficulty_report(difficulty_rows, total),
    }


def _lesson_status_report(
    statuses: dict[str, int],
    total: int,
) -> list[dict[str, str | int | float]]:
    """Serialize lesson status counts and their share of all lessons."""
    return [
        {
            "label": status,
            "count": statuses.get(status, 0),
            "percentage": _percentage(statuses.get(status, 0), total),
        }
        for status in LESSON_STATUS_ORDER
    ]


def _lesson_language_report(
    rows: list[Any],
) -> tuple[int, list[dict[str, str | int | float]]]:
    """Serialize per-language lesson totals and published rates."""
    published_languages = sum(
        1 for _language, _total, published_count in rows if published_count
    )
    languages = [
        {
            "label": language,
            "count": total,
            "published": published,
            "published_rate": _percentage(published, total),
        }
        for language, total, published in rows
    ]
    return published_languages, languages


def _lesson_difficulty_report(
    rows: list[Any],
    total: int,
) -> list[dict[str, str | int | float]]:
    """Serialize lesson counts and shares by difficulty."""
    return [
        {
            "label": difficulty,
            "count": count,
            "percentage": _percentage(count, total),
        }
        for difficulty, count in rows
    ]


def _building_report(db: Session) -> dict[str, Any]:
    """Aggregate building translations and category coverage."""
    language_counts = building_language_counts(db)
    building_languages = sorted(
        language_counts.items(),
        key=lambda item: (-item[1], item[0]),
    )
    category = func.coalesce(
        Building.metadata_json["category"].as_string(),
        "Uncategorized",
    )
    category_rows = db.execute(
        select(category.label("category"), func.count())
        .group_by(category)
        .order_by(func.count().desc(), category)
    ).all()
    total = db.scalar(select(func.count()).select_from(Building)) or 0
    return {
        "total": total,
        "category_count": len(category_rows),
        "uncategorized": next(
            (
                count for category_name, count in category_rows
                if category_name == "Uncategorized"
            ),
            0,
        ),
        "languages": [
            {
                "label": language,
                "count": count,
                "percentage": _percentage(count, total),
            }
            for language, count in building_languages
        ],
        "categories": [
            {
                "label": category_name,
                "count": count,
                "percentage": _percentage(count, total),
            }
            for category_name, count in category_rows[
                :INSIGHTS_BUILDING_CATEGORY_LIMIT
            ]
        ],
        "remaining_categories": max(
            0,
            len(category_rows) - INSIGHTS_BUILDING_CATEGORY_LIMIT,
        ),
    }


def _leaderboard_report(
    db: Session,
) -> tuple[dict[str, int | float | None], list[dict[str, Any]]]:
    """Aggregate valid registered-player scores and the top ten players."""
    score = cast(
        SimulationRun.result["summary"]["score"].as_integer(),
        Integer,
    )
    scored_runs = (
        select(
            SimulationRun.id,
            SimulationRun.profile_id,
            score.label("score"),
            SimulationRun.created_at,
        )
        .where(score.between(VALID_SCORE_MINIMUM, VALID_SCORE_MAXIMUM))
        .subquery()
    )
    registered_profile = or_(
        UserProfile.google_sub.is_not(None),
        UserProfile.login_email.is_not(None),
    )
    summary = db.execute(
        select(
            func.count(func.distinct(UserProfile.id)).label("scored_players"),
            func.count(scored_runs.c.id).label("scored_simulations"),
            func.avg(scored_runs.c.score).label("average_score"),
        )
        .select_from(UserProfile)
        .join(scored_runs, scored_runs.c.profile_id == UserProfile.id)
        .where(registered_profile)
    ).one()
    rows = db.execute(
        select(
            UserProfile.id,
            UserProfile.display_name,
            func.max(scored_runs.c.score).label("best_score"),
            func.count(scored_runs.c.id).label("scored_simulations"),
            func.max(scored_runs.c.created_at).label("last_simulation_at"),
        )
        .join(scored_runs, scored_runs.c.profile_id == UserProfile.id)
        .where(registered_profile)
        .group_by(UserProfile.id, UserProfile.display_name)
        .order_by(func.max(scored_runs.c.score).desc(), UserProfile.id)
        .limit(INSIGHTS_LEADERBOARD_LIMIT)
    ).all()
    return (
        _serialize_leaderboard_summary(summary),
        _serialize_leaderboard(rows),
    )


def _serialize_leaderboard_summary(
    summary: Any,
) -> dict[str, int | float | None]:
    """Serialize aggregate scored-player and simulation totals."""
    average_score = summary.average_score
    return {
        "scored_players": summary.scored_players or 0,
        "scored_simulations": summary.scored_simulations or 0,
        "average_score": (
            round(float(average_score), PERCENTAGE_DECIMAL_PLACES)
            if average_score is not None
            else None
        ),
    }


def _serialize_leaderboard(rows: list[Any]) -> list[dict[str, Any]]:
    """Return the public top-player rows without profile identifiers."""
    leaderboard = []
    for rank, row in enumerate(rows, start=1):
        _, name, best_score, scored_simulations, last_simulation_at = row
        leaderboard.append({
            "rank": rank,
            "name": name or PLAYER_NAME_FALLBACK,
            "best_score": best_score,
            "scored_simulations": scored_simulations,
            "last_simulation_at": last_simulation_at,
        })
    return leaderboard


def _percentage(numerator: int | float, denominator: int | float) -> float:
    """Calculate a percentage rounded to the report's display precision."""
    if not denominator:
        return 0
    return round(
        numerator / denominator * PERCENTAGE_SCALE,
        PERCENTAGE_DECIMAL_PLACES,
    )
