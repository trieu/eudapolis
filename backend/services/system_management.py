"""Business operations used by the system-management API."""

import json
import re
from collections.abc import Iterable
from datetime import datetime, timezone
from functools import lru_cache
from math import ceil
from typing import Any, Literal
from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.models.building import Building
from backend.models.lesson import Lesson
from backend.models.user_profile import (
    PROFILE_ROLE_ADMIN,
    UserProfile,
)
from backend.utils.catalog import load_catalog
from backend.utils.logging_utils import get_logger
from backend.api_routers.api_common import utc_timestamp
from backend.services.insights_report import building_language_counts
from backend.services.lesson_progression import lesson_category
from backend.services.lesson_media import media_asset_origin as _media_asset_origin

logger = get_logger("backend.api_routers.system_api")


def page_data(page: int, page_size: int, total: int) -> dict[str, int]:
    """Build pagination metadata for a management-list response."""
    return {
        "page": page,
        "page_size": page_size,
        "total": total,
        "pages": max(1, ceil(total / page_size)),
    }


@lru_cache(maxsize=1)
def category_purpose_codes() -> tuple[str, ...]:
    """Return canonical building category IDs for the catalog filter."""
    catalog = load_catalog()
    return tuple(category["id"] for category in catalog["categories"])


def commit_or_conflict(db: Session, detail: str) -> None:
    """Commit a mutation and translate uniqueness failures to a conflict."""
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(409, detail) from error


def log_manager_mutation(
    actor: UserProfile,
    action: Literal["created", "updated", "deleted"],
    resource: Literal["city_map", "lesson", "building", "profile"],
    resource_id: int | str,
    fields: Iterable[str] = (),
) -> None:
    """Write a value-free audit event after a manager mutation succeeds."""
    logger.info(
        "manager_api_mutation %s",
        json.dumps(
            {
                "actor_profile_id": actor.id,
                "actor_role": (
                    "administrator"
                    if actor.profile_role == PROFILE_ROLE_ADMIN
                    else "moderator"
                ),
                "action": action,
                "resource": resource,
                "resource_id": resource_id,
                "fields": sorted(fields),
                "occurred_at": datetime.now(timezone.utc).isoformat(),
            },
            sort_keys=True,
        ),
    )


def lesson_data(lesson: Lesson) -> dict[str, Any]:
    """Serialize a lesson for the management API."""
    return {
        "id": lesson.id,
        "key": lesson.key,
        "language_code": lesson.language_code,
        "title": lesson.title,
        "difficulty": lesson.difficulty,
        "creator_type": lesson.creator_type,
        "creator_id": lesson.creator_id,
        "primary_media_url": lesson.primary_media_url,
        "primary_video_url": lesson.primary_video_url,
        "media_asset_origin": _media_asset_origin(),
        "impact_scores": lesson.impact_scores,
        "content_json": lesson.content_json,
        "answer_key_json": lesson.answer_key_json,
        "metadata_json": lesson.metadata_json,
        "unlock_category_id": lesson_category(
            lesson, {item["id"] for item in load_catalog()["categories"]}
        ),
        "status": lesson.status,
        "sort_order": lesson.sort_order,
    }


def building_data(building: Building) -> dict[str, Any]:
    """Serialize a building for the management API."""
    return {
        "key": building.key,
        "name": building.name,
        "purpose": building.purpose,
        "creator_type": building.creator_type,
        "creator_id": building.creator_id,
        "impact_scores": building.impact_scores,
        "metadata_json": building.metadata_json,
        "language_json": building.language_json,
        "activity_log": building.activity_log,
        "history": building.history,
        "created_at": utc_timestamp(building.created_at),
        "updated_at": utc_timestamp(building.updated_at),
    }


def profile_data(
    profile: UserProfile,
    *,
    include_game_state: bool = False,
) -> dict[str, Any]:
    """Serialize a profile without exposing its password hash."""
    data = {
        "id": profile.id,
        "display_name": profile.display_name,
        "email": profile.email,
        "login_email": profile.login_email,
        "google_sub": profile.google_sub,
        "profile_role": profile.profile_role,
        "profile_status": profile.profile_status,
        "has_local_password": profile.password_hash is not None,
        "game_state_revision": profile.game_state_revision,
        "created_at": utc_timestamp(profile.created_at),
        "updated_at": utc_timestamp(profile.updated_at),
        "last_login_at": (
            utc_timestamp(profile.last_login_at)
            if profile.last_login_at
            else None
        ),
    }
    if include_game_state:
        data["game_state"] = profile.game_state
    return data


def build_summary(db: Session) -> dict[str, Any]:
    """Return counts used by the administration overview."""
    lessons = db.execute(
        select(Lesson.status, func.count()).group_by(Lesson.status)
    ).all()
    buildings = building_language_counts(db)
    building_total = db.scalar(select(func.count()).select_from(Building)) or 0
    creators = db.execute(
        select(Building.creator_type, func.count()).group_by(
            Building.creator_type
        )
    ).all()
    profiles = db.execute(
        select(UserProfile.profile_role, func.count()).group_by(
            UserProfile.profile_role
        )
    ).all()
    return {
        "lessons": {
            "total": sum(count for _, count in lessons),
            "draft": next(
                (count for status, count in lessons if status == "draft"), 0
            ),
            "published": next(
                (
                    count
                    for status, count in lessons
                    if status == "published"
                ),
                0,
            ),
            "archived": next(
                (count for status, count in lessons if status == "archived"), 0
            ),
        },
        "buildings": {
            "total": building_total,
            "languages": len(buildings),
            "creator_types": len(creators),
        },
        "profiles": {
            "total": sum(count for _, count in profiles),
            "normal": next(
                (count for role, count in profiles if role == 1), 0
            ),
            "moderator": next(
                (count for role, count in profiles if role == 2), 0
            ),
            "admin": next((count for role, count in profiles if role == 3), 0),
        },
    }


def list_lessons(
    db: Session,
    *,
    status: str | None,
    difficulty: str | None,
    language_code: str | None,
    search: str | None,
    page: int,
    page_size: int,
) -> dict[str, Any]:
    """Return a filtered, stable page of lessons."""
    filters = []
    if status:
        filters.append(Lesson.status == status)
    if difficulty:
        filters.append(Lesson.difficulty == difficulty)
    if language_code:
        filters.append(Lesson.language_code == language_code)
    if search:
        term = f"%{search.strip()}%"
        filters.append(or_(Lesson.key.ilike(term), Lesson.title.ilike(term)))
    total = db.scalar(
        select(func.count()).select_from(Lesson).where(*filters)
    ) or 0
    items = db.scalars(
        select(Lesson)
        .where(*filters)
        .order_by(
            Lesson.sort_order.asc(),
            Lesson.language_code.asc(),
            Lesson.id.asc(),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "items": [lesson_data(item) for item in items],
        **page_data(page, page_size, total),
    }


def list_buildings(
    db: Session,
    *,
    language_code: str | None,
    category_purpose_code: str | None,
    creator_type: str | None,
    search: str | None,
    page: int,
    page_size: int,
) -> dict[str, Any]:
    """Return a filtered, stable page of buildings."""
    filters = []
    if language_code:
        if not re.fullmatch(r"[a-z]{2}(?:-[A-Z]{2})?", language_code):
            raise HTTPException(422, "Invalid language code")
        filters.append(
            Building.language_json[language_code]["name"]
            .as_string()
            .is_not(None)
        )
    if category_purpose_code:
        category = func.coalesce(
            Building.metadata_json["category"].as_string(),
            Building.purpose,
        )
        filters.append(category == category_purpose_code)
    if creator_type:
        filters.append(Building.creator_type == creator_type)
    if search:
        search_term = f"%{search.strip()}%"
        name_filters = [
            Building.key.ilike(search_term),
            Building.name.ilike(search_term),
            Building.language_json["en"]["name"]
            .as_string()
            .ilike(search_term),
            Building.language_json["vi"]["name"]
            .as_string()
            .ilike(search_term),
        ]
        if language_code and language_code not in ("en", "vi"):
            name_filters.append(
                Building.language_json[language_code]["name"]
                .as_string()
                .ilike(search_term)
            )
        filters.append(or_(*name_filters))
    total = db.scalar(
        select(func.count()).select_from(Building).where(*filters)
    ) or 0
    items = db.scalars(
        select(Building)
        .where(*filters)
        .order_by(Building.key.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "items": [building_data(item) for item in items],
        **page_data(page, page_size, total),
        "category_purpose_codes": list(category_purpose_codes()),
    }


def list_profiles(
    db: Session,
    *,
    search: str | None,
    profile_role: int | None,
    page: int,
    page_size: int,
) -> dict[str, Any]:
    """Return a filtered, stable page of profiles."""
    filters = []
    if profile_role is not None:
        filters.append(UserProfile.profile_role == profile_role)
    if search:
        term = f"%{search.strip()}%"
        filters.append(
            or_(
                UserProfile.display_name.ilike(term),
                UserProfile.email.ilike(term),
                UserProfile.login_email.ilike(term),
            )
        )
    total = (
        db.scalar(
            select(func.count()).select_from(UserProfile).where(*filters)
        )
        or 0
    )
    items = db.scalars(
        select(UserProfile)
        .where(*filters)
        .order_by(UserProfile.created_at.desc(), UserProfile.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "items": [profile_data(item) for item in items],
        **page_data(page, page_size, total),
    }