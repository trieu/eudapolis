"""Role-protected APIs for the game administration workspace."""

import json
import re
from collections import Counter
from datetime import datetime, timezone
from functools import lru_cache
from math import ceil
from collections.abc import Iterable
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import Integer, case, cast, delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.admin.profile_dao import ProfileDAO
from backend.api_routers.auth import consume_csrf
from backend.api_routers.common import utc_timestamp
from backend.api_routers.dependencies import current_session
from backend.models.building import Building
from backend.models.lesson import Lesson
from backend.models.simulation_run import SimulationRun
from backend.models.user_profile import (
    PROFILE_ROLE_ADMIN,
    PROFILE_ROLE_MODERATOR,
    PROFILE_STATUS_ACTIVE,
    PROFILE_STATUS_BANNED,
    PROFILE_STATUS_INACTIVE,
    UserProfile,
)
from backend.utils.catalog import load_catalog
from backend.utils import redis_utils
from backend.models.user_session import UserSession
from backend.services.city_maps import (
    CityMapAnnualRates,
    CityMapBaseDemographics,
    CityMapGeography,
    CityMapGrid,
    city_map_data,
    create_city_map,
    validate_city_map_names,
)
from backend.services.housing import HousingThresholds
from backend.services.building_content import validate_activities, validate_history
from backend.services.lesson_progression import lesson_category
from backend.utils.accounts import check_password, hasher, normalize_email
from backend.utils.database import get_db
from backend.utils.logging_utils import get_logger


router = APIRouter(prefix="/api/system")
logger = get_logger(__name__)
MANAGER_ROLES = (PROFILE_ROLE_MODERATOR, PROFILE_ROLE_ADMIN)


def _profile_or_401(request: Request, db: Session) -> UserProfile:
    session = current_session(request, db)
    if session is None:
        raise HTTPException(401, "A valid administrator session is required")
    profile = db.get(UserProfile, session.profile_id)
    if profile is None:
        raise HTTPException(401, "Administrator profile is missing")
    if profile.profile_status in (PROFILE_STATUS_INACTIVE, PROFILE_STATUS_BANNED):
        raise HTTPException(403, "This account is not available")
    return profile


def require_manager(request: Request, db: Session = Depends(get_db)) -> UserProfile:
    """Require a local account with moderator or administrator privileges."""
    profile = _profile_or_401(request, db)
    if profile.profile_role not in MANAGER_ROLES or not profile.login_email:
        raise HTTPException(403, "Moderator or administrator access is required")
    return profile


def require_admin(request: Request, db: Session = Depends(get_db)) -> UserProfile:
    """Require a local administrator account."""
    profile = _profile_or_401(request, db)
    if profile.profile_role != PROFILE_ROLE_ADMIN or not profile.login_email:
        raise HTTPException(403, "Administrator access is required")
    return profile


def _consume_admin_csrf(request: Request, db: Session, token: str) -> None:
    consume_csrf(request, db, token)


def _page_data(page: int, page_size: int, total: int) -> dict[str, int]:
    return {
        "page": page,
        "page_size": page_size,
        "total": total,
        "pages": max(1, ceil(total / page_size)),
    }


@lru_cache(maxsize=1)
def _category_purpose_codes() -> tuple[str, ...]:
    """Return canonical building category IDs for the catalog filter."""
    catalog = load_catalog()
    return tuple(category["id"] for category in catalog["categories"])


def _commit_or_conflict(db: Session, detail: str) -> None:
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(409, detail) from error


def _log_manager_mutation(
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


def _lesson_data(lesson: Lesson) -> dict[str, Any]:
    return {
        "id": lesson.id,
        "key": lesson.key,
        "language_code": lesson.language_code,
        "title": lesson.title,
        "difficulty": lesson.difficulty,
        "creator_type": lesson.creator_type,
        "creator_id": lesson.creator_id,
        "impact_scores": lesson.impact_scores,
        "content_json": lesson.content_json,
        "answer_key_json": lesson.answer_key_json,
        "metadata_json": lesson.metadata_json,
        "unlock_category_id": lesson_category(lesson, {item["id"] for item in load_catalog()["categories"]}),
        "status": lesson.status,
        "sort_order": lesson.sort_order,
    }


def _building_data(building: Building) -> dict[str, Any]:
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


def _building_language_counts(db: Session) -> Counter[str]:
    """Count each locale once per building."""
    counts: Counter[str] = Counter()
    for translations in db.scalars(select(Building.language_json)):
        if not isinstance(translations, dict):
            raise HTTPException(503, "Building translations are invalid")
        counts.update(translations.keys())
    return counts


def _profile_data(profile: UserProfile, *, include_game_state: bool = False) -> dict[str, Any]:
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
        "last_login_at": utc_timestamp(profile.last_login_at) if profile.last_login_at else None,
    }
    if include_game_state:
        data["game_state"] = profile.game_state
    return data


class SystemModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CityMapPayload(SystemModel):
    name: str = Field(min_length=1, max_length=200)
    grid: CityMapGrid
    names: dict[str, str] = Field(default_factory=dict)
    base_demographics: CityMapBaseDemographics = Field(default_factory=CityMapBaseDemographics)
    annual_rates: CityMapAnnualRates = Field(default_factory=CityMapAnnualRates)
    housing_thresholds: HousingThresholds = Field(default_factory=HousingThresholds)
    geography: CityMapGeography = Field(default_factory=CityMapGeography)
    popular_weather_conditions: dict[str, str] = Field(default_factory=dict)
    csrfToken: str = Field(min_length=1, max_length=256)

    @model_validator(mode="after")
    def validate_name(self):
        """Reject blank map names and remove surrounding whitespace."""
        self.name = self.name.strip()
        if not self.name:
            raise ValueError("Map name must not be blank")
        return self

    @model_validator(mode="after")
    def validate_names(self):
        """Validate translated map names before persistence."""
        try:
            self.names = validate_city_map_names(self.names)
        except (TypeError, ValueError) as error:
            raise ValueError(str(error)) from error
        return self


class LessonPayload(SystemModel):
    key: str = Field(min_length=1, max_length=80)
    language_code: str = Field(min_length=2, max_length=16, pattern=r"^[a-z]{2}(?:-[A-Z]{2})?$")
    title: str = Field(min_length=1, max_length=200)
    difficulty: Literal["easy", "medium", "hard"]
    creator_type: str = Field(default="human", min_length=1, max_length=10)
    creator_id: str | None = Field(default=None, max_length=200)
    impact_scores: dict[str, Any]
    content_json: dict[str, Any] = Field(default_factory=dict)
    answer_key_json: dict[str, Any] = Field(default_factory=dict)
    metadata_json: dict[str, Any] = Field(default_factory=dict)
    unlock_category_id: str | None = Field(default=None, max_length=80)
    status: Literal["draft", "published", "archived"] = "draft"
    sort_order: int = Field(default=0, ge=0)
    csrfToken: str = Field(min_length=1, max_length=256)

    @model_validator(mode="after")
    def validate_unlock_category(self):
        """Validate any explicitly selected category against the catalog."""
        if self.unlock_category_id is not None and self.unlock_category_id not in {
            category["id"] for category in load_catalog()["categories"]
        }:
            raise ValueError("Unknown building category")
        return self


def _validate_building_translations(translations: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    if not translations:
        raise ValueError("At least one building translation is required")
    for language, translation in translations.items():
        name = translation.get("name")
        if not re.fullmatch(r"[a-z]{2}(?:-[A-Z]{2})?", language):
            raise ValueError("Invalid building locale")
        if not isinstance(name, str) or not name.strip() or len(name) > 200:
            raise ValueError("Each building translation needs a name")
    return translations


class BuildingPayload(SystemModel):
    key: str = Field(min_length=1, max_length=80, pattern=r"^[a-zA-Z0-9_-]+$")
    name: str = Field(min_length=1, max_length=200)
    purpose: str = Field(min_length=1, max_length=300)
    creator_type: str = Field(default="human", min_length=1, max_length=10)
    creator_id: str | None = Field(default=None, max_length=200)
    impact_scores: dict[str, Any]
    metadata_json: dict[str, Any]
    language_json: dict[str, dict[str, Any]]
    activity_log: dict[str, Any] = Field(default_factory=dict)
    history: dict[str, Any] = Field(default_factory=dict)
    csrfToken: str = Field(min_length=1, max_length=256)

    @field_validator("language_json")
    @classmethod
    def validate_translations(cls, translations: dict[str, dict[str, Any]]):
        """Require well-formed locales with a display name."""
        return _validate_building_translations(translations)

    @field_validator("activity_log")
    @classmethod
    def validate_activity_log(cls, value: dict[str, Any]):
        """Validate localized human activities."""
        return validate_activities(value)

    @field_validator("history")
    @classmethod
    def validate_building_history(cls, value: dict[str, Any]):
        """Validate the sourced real-world timeline."""
        return validate_history(value)


class ProfileUpdate(SystemModel):
    display_name: str | None = Field(default=None, max_length=200)
    email: str | None = Field(default=None, max_length=320)
    login_email: str | None = Field(default=None, max_length=320)
    profile_role: int | None = Field(default=None, ge=1, le=3)
    profile_status: int | None = Field(default=None, ge=0, le=3)
    csrfToken: str = Field(min_length=1, max_length=256)


class ProfilePasswordReset(SystemModel):
    password: str = Field(min_length=12, max_length=256)
    confirmPassword: str = Field(min_length=12, max_length=256)
    csrfToken: str = Field(min_length=1, max_length=256)

    @model_validator(mode="after")
    def passwords_match(self):
        if self.password != self.confirmPassword:
            raise ValueError("Passwords do not match")
        return self


class ProfileCreate(SystemModel):
    display_name: str = Field(min_length=1, max_length=200)
    email: str = Field(min_length=3, max_length=320)
    login_email: str = Field(min_length=3, max_length=320)
    profile_role: int = Field(default=1, ge=1, le=3)
    password: str = Field(min_length=12, max_length=256)
    csrfToken: str = Field(min_length=1, max_length=256)


class LessonCopyPayload(SystemModel):
    key: str = Field(min_length=1, max_length=80)
    language_code: str = Field(min_length=2, max_length=16, pattern=r"^[a-z]{2}(?:-[A-Z]{2})?$")
    title: str | None = Field(default=None, max_length=200)
    unlock_category_id: str | None = Field(default=None, max_length=80)
    csrfToken: str = Field(min_length=1, max_length=256)

    @model_validator(mode="after")
    def validate_unlock_category(self):
        if self.unlock_category_id is not None and self.unlock_category_id not in {
            category["id"] for category in load_catalog()["categories"]
        }:
            raise ValueError("Unknown building category")
        return self


class BuildingCopyPayload(SystemModel):
    key: str = Field(min_length=1, max_length=80, pattern=r"^[a-zA-Z0-9_-]+$")
    name: str | None = Field(default=None, max_length=200)
    purpose: str | None = Field(default=None, max_length=300)
    language_json: dict[str, dict[str, Any]] | None = None
    activity_log: dict[str, Any] | None = None
    history: dict[str, Any] | None = None
    csrfToken: str = Field(min_length=1, max_length=256)

    @field_validator("language_json")
    @classmethod
    def validate_translations(cls, translations: dict[str, dict[str, Any]] | None):
        """Validate translations when copying with edited localized content."""
        return _validate_building_translations(translations) if translations is not None else None

    @field_validator("activity_log")
    @classmethod
    def validate_activity_log(cls, value: dict[str, Any] | None):
        """Validate copied activity edits."""
        return validate_activities(value) if value is not None else None

    @field_validator("history")
    @classmethod
    def validate_building_history(cls, value: dict[str, Any] | None):
        """Validate copied timeline edits."""
        return validate_history(value) if value is not None else None


class DeleteRequest(SystemModel):
    csrfToken: str = Field(min_length=1, max_length=256)


@router.post("/city-maps", status_code=201)
def create_map(
    body: CityMapPayload,
    request: Request,
    current: UserProfile = Depends(require_manager),
    db: Session = Depends(get_db),
):
    """Create a map after validating the manager's CSRF token."""
    _consume_admin_csrf(request, db, body.csrfToken)
    city_map = create_city_map(
        db,
        body.name,
        body.grid,
        body.names,
        body.base_demographics,
        body.annual_rates,
        body.housing_thresholds,
        body.geography,
        body.popular_weather_conditions,
    )
    _log_manager_mutation(
        current,
        "created",
        "city_map",
        city_map.id,
        (
            "name", "grid", "geography", "base_demographics",
            "annual_rates", "housing_thresholds", "popular_weather_conditions",
        ),
    )
    return city_map_data(city_map)


@router.get("/summary")
def summary(_: UserProfile = Depends(require_manager), db: Session = Depends(get_db)):
    """Return counts used by the administration overview."""
    lessons = db.execute(select(Lesson.status, func.count()).group_by(Lesson.status)).all()
    buildings = _building_language_counts(db)
    building_total = db.scalar(select(func.count()).select_from(Building)) or 0
    creators = db.execute(select(Building.creator_type, func.count()).group_by(Building.creator_type)).all()
    profiles = db.execute(select(UserProfile.profile_role, func.count()).group_by(UserProfile.profile_role)).all()
    return {
        "lessons": {
            "total": sum(count for _, count in lessons),
            "draft": next((count for status, count in lessons if status == "draft"), 0),
            "published": next((count for status, count in lessons if status == "published"), 0),
            "archived": next((count for status, count in lessons if status == "archived"), 0),
        },
        "buildings": {
            "total": building_total,
            "languages": len(buildings),
            "creator_types": len(creators),
        },
        "profiles": {
            "total": sum(count for _, count in profiles),
            "normal": next((count for role, count in profiles if role == 1), 0),
            "moderator": next((count for role, count in profiles if role == 2), 0),
            "admin": next((count for role, count in profiles if role == 3), 0),
        },
    }


@router.get("/insights")
def insights(_: UserProfile = Depends(require_manager), db: Session = Depends(get_db)):
    """Return SQL-backed lesson, building, and player performance reports."""
    lesson_status_rows = db.execute(
        select(Lesson.status, func.count())
        .group_by(Lesson.status)
        .order_by(Lesson.status)
    ).all()
    lesson_languages = db.execute(
        select(
            Lesson.language_code,
            func.count().label("total"),
            func.sum(case((Lesson.status == "published", 1), else_=0)).label("published"),
        )
        .group_by(Lesson.language_code)
        .order_by(func.count().desc(), Lesson.language_code)
    ).all()
    lesson_difficulties = db.execute(
        select(Lesson.difficulty, func.count())
        .group_by(Lesson.difficulty)
        .order_by(Lesson.difficulty)
    ).all()
    building_languages = sorted(_building_language_counts(db).items(), key=lambda item: (-item[1], item[0]))
    category = func.coalesce(
        Building.metadata_json["category"].as_string(),
        "Uncategorized",
    )
    building_categories = db.execute(
        select(category.label("category"), func.count())
        .group_by(category)
        .order_by(func.count().desc(), category)
    ).all()

    score = cast(SimulationRun.result["summary"]["score"].as_integer(), Integer)
    scored_runs = (
        select(SimulationRun.id, SimulationRun.profile_id, score.label("score"),
               SimulationRun.created_at)
        .where(score.between(0, 100))
        .subquery()
    )
    leaderboard_summary = db.execute(
        select(
            func.count(func.distinct(UserProfile.id)).label("scored_players"),
            func.count(scored_runs.c.id).label("scored_simulations"),
            func.avg(scored_runs.c.score).label("average_score"),
        )
        .select_from(UserProfile)
        .join(scored_runs, scored_runs.c.profile_id == UserProfile.id)
        .where(or_(
            UserProfile.google_sub.is_not(None),
            UserProfile.login_email.is_not(None),
        ))
    ).one()
    leaderboard = db.execute(
        select(
            UserProfile.id,
            UserProfile.display_name,
            func.max(scored_runs.c.score).label("best_score"),
            func.count(scored_runs.c.id).label("scored_simulations"),
            func.max(scored_runs.c.created_at).label("last_simulation_at"),
        )
        .join(scored_runs, scored_runs.c.profile_id == UserProfile.id)
        .where(or_(
            UserProfile.google_sub.is_not(None),
            UserProfile.login_email.is_not(None),
        ))
        .group_by(UserProfile.id, UserProfile.display_name)
        .order_by(func.max(scored_runs.c.score).desc(), UserProfile.id)
        .limit(10)
    ).all()

    published_languages = {language for language, _, published in lesson_languages if published}
    statuses = {status: count for status, count in lesson_status_rows}
    total_lessons = sum(statuses.values())
    published_lessons = next(
        (count for status, count in lesson_status_rows if status == "published"), 0
    )
    building_total = db.scalar(select(func.count()).select_from(Building)) or 0
    return {
        "generated_at": datetime.now(timezone.utc),
        "lessons": {
            "total": total_lessons,
            "published_languages": len(published_languages),
            "published": published_lessons,
            "unpublished": total_lessons - published_lessons,
            "published_rate": round(published_lessons / total_lessons * 100, 1) if total_lessons else 0,
            "language_count": len(lesson_languages),
            "status": [
                {"label": status, "count": statuses.get(status, 0),
                 "percentage": round(statuses.get(status, 0) / total_lessons * 100, 1) if total_lessons else 0}
                for status in ("published", "draft", "archived")
            ],
            "languages": [
                {"label": language, "count": total, "published": published,
                 "published_rate": round(published / total * 100, 1) if total else 0}
                for language, total, published in lesson_languages
            ],
            "difficulties": [
                {"label": difficulty, "count": count,
                 "percentage": round(count / total_lessons * 100, 1) if total_lessons else 0}
                for difficulty, count in lesson_difficulties
            ],
        },
        "buildings": {
            "total": building_total,
            "category_count": len(building_categories),
            "uncategorized": next(
                (count for category_name, count in building_categories if category_name == "Uncategorized"),
                0,
            ),
            "languages": [
                {"label": language, "count": count,
                 "percentage": round(count / building_total * 100, 1) if building_total else 0}
                for language, count in building_languages
            ],
            "categories": [
                {"label": category_name, "count": count,
                 "percentage": round(count / building_total * 100, 1) if building_total else 0}
                for category_name, count in building_categories[:6]
            ],
            "remaining_categories": max(0, len(building_categories) - 6),
        },
        "leaderboard_summary": {
            "scored_players": leaderboard_summary.scored_players or 0,
            "scored_simulations": leaderboard_summary.scored_simulations or 0,
            "average_score": round(float(leaderboard_summary.average_score), 1)
            if leaderboard_summary.average_score is not None else None,
        },
        "leaderboard": [
            {
                "rank": index,
                "name": name or "Player",
                "best_score": best_score,
                "scored_simulations": scored_simulations,
                "last_simulation_at": last_simulation_at,
            }
            for index, (profile_id, name, best_score, scored_simulations, last_simulation_at)
            in enumerate(leaderboard, start=1)
        ],
    }


@router.get("/building-categories")
def building_categories(_: UserProfile = Depends(require_manager)):
    """Return catalog building categories for the lesson editor."""
    return [{"id": item["id"], "name": item["en"]} for item in load_catalog()["categories"]]


@router.get("/lessons")
def list_lessons(
    status: Literal["draft", "published", "archived"] | None = None,
    difficulty: Literal["easy", "medium", "hard"] | None = None,
    language_code: str | None = Query(default=None, max_length=16),
    search: str | None = Query(default=None, max_length=120),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=100),
    _: UserProfile = Depends(require_manager),
    db: Session = Depends(get_db),
):
    """List lessons ordered by sort order, language, and stable ID."""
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
    total = db.scalar(select(func.count()).select_from(Lesson).where(*filters)) or 0
    items = db.scalars(
        select(Lesson).where(*filters).order_by(
            Lesson.sort_order.asc(),
            Lesson.language_code.asc(),
            Lesson.id.asc(),
        )
        .offset((page - 1) * page_size).limit(page_size)
    ).all()
    return {"items": [_lesson_data(item) for item in items], **_page_data(page, page_size, total)}


@router.post("/lessons")
def create_lesson(
    body: LessonPayload,
    request: Request,
    current: UserProfile = Depends(require_manager),
    db: Session = Depends(get_db),
):
    """Create a lesson after validating the manager's CSRF token."""
    _consume_admin_csrf(request, db, body.csrfToken)
    values = body.model_dump(exclude={"csrfToken", "unlock_category_id"})
    if "unlock_category_id" in body.model_fields_set:
        values["metadata_json"]["unlock_category_id"] = body.unlock_category_id
    lesson = Lesson(**values)
    lesson.creator_id = lesson.creator_id or current.id
    db.add(lesson)
    _commit_or_conflict(db, "A lesson with this key and language already exists")
    fields = set(values)
    if "unlock_category_id" in body.model_fields_set:
        fields.add("unlock_category_id")
    _log_manager_mutation(current, "created", "lesson", lesson.id, fields)
    redis_utils.invalidate_content_cache(["en", "vi"])
    return _lesson_data(lesson)


@router.put("/lessons/{lesson_id}")
def update_lesson(
    lesson_id: int,
    body: LessonPayload,
    request: Request,
    current: UserProfile = Depends(require_manager),
    db: Session = Depends(get_db),
):
    """Update an existing lesson."""
    _consume_admin_csrf(request, db, body.csrfToken)
    lesson = db.get(Lesson, lesson_id)
    if lesson is None:
        raise HTTPException(404, "Lesson not found")
    values = body.model_dump(exclude={"csrfToken", "unlock_category_id"})
    if "unlock_category_id" in body.model_fields_set:
        values["metadata_json"]["unlock_category_id"] = body.unlock_category_id
    for field, value in values.items():
        setattr(lesson, field, value)
    _commit_or_conflict(db, "A lesson with this key and language already exists")
    fields = set(values)
    if "unlock_category_id" in body.model_fields_set:
        fields.add("unlock_category_id")
    _log_manager_mutation(current, "updated", "lesson", lesson.id, fields)
    redis_utils.invalidate_content_cache(["en", "vi"])
    return _lesson_data(lesson)


@router.delete("/lessons/{lesson_id}")
def delete_lesson(
    lesson_id: int,
    body: DeleteRequest,
    request: Request,
    current: UserProfile = Depends(require_manager),
    db: Session = Depends(get_db),
):
    """Delete a lesson."""
    _consume_admin_csrf(request, db, body.csrfToken)
    lesson = db.get(Lesson, lesson_id)
    if lesson is None:
        raise HTTPException(404, "Lesson not found")
    db.delete(lesson)
    db.commit()
    _log_manager_mutation(current, "deleted", "lesson", lesson_id)
    redis_utils.invalidate_content_cache(["en", "vi"])
    return Response(status_code=204)


@router.post("/lessons/{lesson_id}/copy")
def copy_lesson(
    lesson_id: int,
    body: LessonCopyPayload,
    request: Request,
    current: UserProfile = Depends(require_manager),
    db: Session = Depends(get_db),
):
    """Create a draft lesson by copying an existing lesson."""
    _consume_admin_csrf(request, db, body.csrfToken)
    source = db.get(Lesson, lesson_id)
    if source is None:
        raise HTTPException(404, "Lesson not found")
    lesson = Lesson(
        key=body.key,
        language_code=body.language_code,
        title=body.title or f"{source.title} (Copy)",
        difficulty=source.difficulty,
        creator_type="human",
        creator_id=current.id,
        impact_scores=source.impact_scores,
        content_json=source.content_json,
        answer_key_json=source.answer_key_json,
        metadata_json={**source.metadata_json, **(
            {"unlock_category_id": body.unlock_category_id}
            if "unlock_category_id" in body.model_fields_set else {}
        )},
        status="draft",
        sort_order=source.sort_order,
    )
    db.add(lesson)
    _commit_or_conflict(db, "A lesson with this key and language already exists")
    _log_manager_mutation(
        current,
        "created",
        "lesson",
        lesson.id,
        (
            "key", "language_code", "title", "difficulty", "creator_type",
            "creator_id", "impact_scores", "content_json", "answer_key_json",
            "metadata_json", "status", "sort_order",
        ),
    )
    redis_utils.invalidate_content_cache(["en", "vi"])
    return _lesson_data(lesson)


@router.get("/buildings")
def list_buildings(
    language_code: str | None = Query(default=None, max_length=16),
    category_purpose_code: str | None = Query(default=None, max_length=80),
    creator_type: str | None = Query(default=None, max_length=10),
    search: str | None = Query(default=None, max_length=120),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=100),
    _: UserProfile = Depends(require_manager),
    db: Session = Depends(get_db),
):
    """List the building catalog for moderators and administrators."""
    filters = []
    if language_code:
        if not re.fullmatch(r"[a-z]{2}(?:-[A-Z]{2})?", language_code):
            raise HTTPException(422, "Invalid language code")
        filters.append(Building.language_json[language_code]["name"].as_string().is_not(None))
    if category_purpose_code:
        category = func.coalesce(
            Building.metadata_json["category"].as_string(),
            Building.purpose,
        )
        filters.append(category == category_purpose_code)
    if creator_type:
        filters.append(Building.creator_type == creator_type)
    if search:
        term = f"%{search.strip()}%"
        name_filters = [
            Building.key.ilike(term), Building.name.ilike(term),
            Building.language_json["en"]["name"].as_string().ilike(term),
            Building.language_json["vi"]["name"].as_string().ilike(term),
        ]
        if language_code and language_code not in ("en", "vi"):
            name_filters.append(Building.language_json[language_code]["name"].as_string().ilike(term))
        filters.append(or_(*name_filters))
    total = db.scalar(select(func.count()).select_from(Building).where(*filters)) or 0
    items = db.scalars(
        select(Building).where(*filters).order_by(Building.key.asc())
        .offset((page - 1) * page_size).limit(page_size)
    ).all()
    return {
        "items": [_building_data(item) for item in items],
        **_page_data(page, page_size, total),
        "category_purpose_codes": list(_category_purpose_codes()),
    }


@router.post("/buildings")
def create_building(
    body: BuildingPayload,
    request: Request,
    current: UserProfile = Depends(require_manager),
    db: Session = Depends(get_db),
):
    """Create a building catalog entry."""
    _consume_admin_csrf(request, db, body.csrfToken)
    building = Building(**body.model_dump(exclude={"csrfToken"}))
    building.creator_id = building.creator_id or current.id
    db.add(building)
    _commit_or_conflict(db, "A building with this key already exists")
    _log_manager_mutation(
        current,
        "created",
        "building",
        building.key,
        body.model_dump(exclude={"csrfToken"}).keys(),
    )
    redis_utils.invalidate_content_cache(["en", "vi"])
    return _building_data(building)


@router.put("/buildings/{building_key}")
def update_building(
    building_key: str,
    body: BuildingPayload,
    request: Request,
    current: UserProfile = Depends(require_manager),
    db: Session = Depends(get_db),
):
    """Update a building catalog entry."""
    _consume_admin_csrf(request, db, body.csrfToken)
    building = db.get(Building, building_key)
    if building is None:
        raise HTTPException(404, "Building not found")
    values = body.model_dump(exclude={"csrfToken"})
    for field in ("activity_log", "history"):
        if field not in body.model_fields_set:
            values.pop(field)
    for field, value in values.items():
        setattr(building, field, value)
    _commit_or_conflict(db, "A building with this key already exists")
    _log_manager_mutation(current, "updated", "building", building.key, values.keys())
    redis_utils.invalidate_content_cache(["en", "vi"])
    return _building_data(building)


@router.delete("/buildings/{building_key}")
def delete_building(
    building_key: str,
    body: DeleteRequest,
    request: Request,
    current: UserProfile = Depends(require_manager),
    db: Session = Depends(get_db),
):
    """Delete a building catalog entry."""
    _consume_admin_csrf(request, db, body.csrfToken)
    building = db.get(Building, building_key)
    if building is None:
        raise HTTPException(404, "Building not found")
    db.delete(building)
    db.commit()
    _log_manager_mutation(current, "deleted", "building", building_key)
    redis_utils.invalidate_content_cache(["en", "vi"])
    return Response(status_code=204)


@router.post("/buildings/{building_key}/copy")
def copy_building(
    building_key: str,
    body: BuildingCopyPayload,
    request: Request,
    current: UserProfile = Depends(require_manager),
    db: Session = Depends(get_db),
):
    """Create a building by copying an existing catalog entry."""
    _consume_admin_csrf(request, db, body.csrfToken)
    source = db.get(Building, building_key)
    if source is None:
        raise HTTPException(404, "Building not found")
    building = Building(
        key=body.key,
        name=body.name or f"{source.name} (Copy)",
        purpose=body.purpose or source.purpose,
        creator_type="human",
        creator_id=current.id,
        impact_scores=source.impact_scores,
        metadata_json=source.metadata_json,
        language_json=body.language_json if body.language_json is not None else source.language_json,
        activity_log=body.activity_log if body.activity_log is not None else source.activity_log,
        history=body.history if body.history is not None else source.history,
    )
    db.add(building)
    _commit_or_conflict(db, "A building with this key already exists")
    _log_manager_mutation(
        current,
        "created",
        "building",
        building.key,
        (
            "key", "name", "purpose", "creator_type",
            "creator_id", "impact_scores", "metadata_json", "language_json", "activity_log", "history",
        ),
    )
    redis_utils.invalidate_content_cache(["en", "vi"])
    return _building_data(building)


@router.get("/profiles")
def list_profiles(
    search: str | None = Query(default=None, max_length=120),
    profile_role: int | None = Query(default=None, ge=1, le=3),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100),
    _: UserProfile = Depends(require_manager),
    db: Session = Depends(get_db),
):
    """List profiles without password hashes or private game state."""
    filters = []
    if profile_role is not None:
        filters.append(UserProfile.profile_role == profile_role)
    if search:
        term = f"%{search.strip()}%"
        filters.append(or_(
            UserProfile.display_name.ilike(term),
            UserProfile.email.ilike(term),
            UserProfile.login_email.ilike(term),
        ))
    total = db.scalar(select(func.count()).select_from(UserProfile).where(*filters)) or 0
    items = db.scalars(
        select(UserProfile).where(*filters).order_by(
            UserProfile.created_at.desc(),
            UserProfile.id.asc(),
        )
        .offset((page - 1) * page_size).limit(page_size)
    ).all()
    return {"items": [_profile_data(item) for item in items], **_page_data(page, page_size, total)}


@router.post("/profiles")
def create_profile(
    body: ProfileCreate,
    request: Request,
    current: UserProfile = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Create a local profile from the administrator workspace."""
    _consume_admin_csrf(request, db, body.csrfToken)
    email = normalize_email(body.email)
    login_email = normalize_email(body.login_email)
    check_password(body.password)
    if db.scalar(select(UserProfile.id).where(UserProfile.login_email == login_email)):
        raise HTTPException(409, "A profile with this login email already exists")
    profile = UserProfile(
        display_name=body.display_name.strip(),
        email=email,
        login_email=login_email,
        profile_role=body.profile_role,
        profile_status=PROFILE_STATUS_ACTIVE,
        password_hash=hasher.hash(body.password),
    )
    if not profile.display_name:
        raise HTTPException(422, "Display name must not be empty")
    db.add(profile)
    _commit_or_conflict(db, "A profile with this login email already exists")
    _log_manager_mutation(
        current,
        "created",
        "profile",
        profile.id,
        (
            "display_name", "email", "login_email", "profile_role",
            "profile_status", "has_local_password",
        ),
    )
    return _profile_data(profile)


@router.get("/profiles/{profile_id}")
def get_profile(
    profile_id: str,
    _: UserProfile = Depends(require_manager),
    db: Session = Depends(get_db),
):
    """Return one profile, including saved game state but never its password hash."""
    profile = ProfileDAO(db).get_by_id(profile_id)
    if profile is None:
        raise HTTPException(404, "Profile not found")
    return _profile_data(profile, include_game_state=True)


@router.patch("/profiles/{profile_id}")
def update_profile(
    profile_id: str,
    body: ProfileUpdate,
    request: Request,
    current: UserProfile = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Update administrator-managed profile fields."""
    _consume_admin_csrf(request, db, body.csrfToken)
    profile = ProfileDAO(db).get_by_id(profile_id)
    if profile is None:
        raise HTTPException(404, "Profile not found")
    values = body.model_dump(exclude={"csrfToken"}, exclude_unset=True)
    if "email" in values and values["email"] is not None:
        values["email"] = normalize_email(values["email"])
    if "login_email" in values and values["login_email"] is not None:
        values["login_email"] = normalize_email(values["login_email"])
    for field, value in values.items():
        setattr(profile, field, value)
    _commit_or_conflict(db, "A profile with this login email already exists")
    _log_manager_mutation(current, "updated", "profile", profile.id, values.keys())
    return _profile_data(profile)


@router.post("/profiles/{profile_id}/reset-password", status_code=204)
def reset_profile_password(
    profile_id: str,
    body: ProfilePasswordReset,
    request: Request,
    current: UserProfile = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Set a profile's local password, revoke sessions, and log the reset event."""
    _consume_admin_csrf(request, db, body.csrfToken)
    profile = ProfileDAO(db).get_by_id(profile_id)
    if profile is None:
        raise HTTPException(404, "Profile not found")
    if profile.id == current.id:
        raise HTTPException(409, "Administrators cannot reset their own password here")
    if not profile.login_email or not profile.password_hash:
        raise HTTPException(409, "This profile does not have a local password")
    check_password(body.password)
    profile.password_hash = hasher.hash(body.password)
    db.execute(delete(UserSession).where(UserSession.profile_id == profile.id))
    db.commit()
    logger.info(
        "admin_password_reset %s",
        json.dumps({
            "actor_profile_id": current.id,
            "target_profile_id": profile.id,
            "occurred_at": datetime.now(timezone.utc).isoformat(),
        }, sort_keys=True),
    )
    return Response(status_code=204)


@router.delete("/profiles/{profile_id}")
def delete_profile(
    profile_id: str,
    body: DeleteRequest,
    request: Request,
    current: UserProfile = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Delete a profile unless it is the administrator making the request."""
    _consume_admin_csrf(request, db, body.csrfToken)
    profile = ProfileDAO(db).get_by_id(profile_id)
    if profile is None:
        raise HTTPException(404, "Profile not found")
    if profile.id == current.id:
        raise HTTPException(409, "Administrators cannot delete their own profile")
    deleted = ProfileDAO(db).delete_by_id(profile_id)
    if deleted:
        _log_manager_mutation(current, "deleted", "profile", profile.id)
    return Response(status_code=204)
