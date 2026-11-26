"""Role-protected APIs for the game administration workspace."""

import json
import re
from datetime import datetime, timezone
from typing import Any, Literal

import anyio
from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
)
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from backend.admin.profile_dao import ProfileDAO
from backend.api_routers.auth_api import consume_csrf
from backend.api_routers.dependencies_api import current_session
from backend.models.building import Building
from backend.models.lesson import Lesson
from backend.models.user_session import UserSession
from backend.models.user_profile import (
    PROFILE_ROLE_ADMIN,
    PROFILE_ROLE_MODERATOR,
    PROFILE_STATUS_ACTIVE,
    PROFILE_STATUS_BANNED,
    PROFILE_STATUS_INACTIVE,
    UserProfile,
)
from backend.services.building_content import validate_activities, validate_history
from backend.services.city_maps import (
    CityMapAnnualRates,
    CityMapBaseDemographics,
    CityMapCreateRequest,
    CityMapGeography,
    CityMapGrid,
    city_map_data,
    create_city_map,
    validate_city_map_names,
)
from backend.services.housing import HousingThresholds
from backend.services.insights_report import generate_insights_report
from backend.services.lesson_media import (
    LessonMediaService,
    normalize_youtube_video_url,
    valid_youtube_video_url,
)
from backend.services import system_management
from backend.utils.accounts import check_password, hasher, normalize_email
from backend.utils.catalog import load_catalog
from backend.utils.database import get_db
from backend.utils.logging_utils import get_logger
from backend.utils.media_generation import (
    ImageGenerationError,
    LessonImageGenerator,
    build_lesson_image_context,
)
from backend.utils import redis_utils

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


class SystemModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CityMapPayload(SystemModel):
    name: str = Field(min_length=1, max_length=200)
    grid: CityMapGrid
    names: dict[str, str] = Field(default_factory=dict)
    base_demographics: CityMapBaseDemographics = Field(
        default_factory=CityMapBaseDemographics
    )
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
    language_code: str = Field(
        min_length=2, max_length=16, pattern=r"^[a-z]{2}(?:-[A-Z]{2})?$"
    )
    title: str = Field(min_length=1, max_length=200)
    difficulty: Literal["easy", "medium", "hard"]
    creator_type: str = Field(default="human", min_length=1, max_length=10)
    creator_id: str | None = Field(default=None, max_length=200)
    primary_video_url: str | None = Field(default=None, max_length=500)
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

    @field_validator("primary_video_url")
    @classmethod
    def validate_primary_video_url(cls, value: str | None):
        """Normalize and validate the lesson's optional YouTube URL."""
        try:
            return normalize_youtube_video_url(value)
        except ValueError as error:
            raise ValueError(str(error)) from error


def _validate_building_translations(
    translations: dict[str, dict[str, Any]],
) -> dict[str, dict[str, Any]]:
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
    language_code: str = Field(
        min_length=2, max_length=16, pattern=r"^[a-z]{2}(?:-[A-Z]{2})?$"
    )
    title: str | None = Field(default=None, max_length=200)
    primary_video_url: str | None = Field(default=None, max_length=500)
    unlock_category_id: str | None = Field(default=None, max_length=80)
    csrfToken: str = Field(min_length=1, max_length=256)

    @model_validator(mode="after")
    def validate_unlock_category(self):
        if self.unlock_category_id is not None and self.unlock_category_id not in {
            category["id"] for category in load_catalog()["categories"]
        }:
            raise ValueError("Unknown building category")
        return self

    @field_validator("primary_video_url")
    @classmethod
    def validate_primary_video_url(cls, value: str | None):
        """Normalize and validate a copied lesson's YouTube URL."""
        try:
            return normalize_youtube_video_url(value)
        except ValueError as error:
            raise ValueError(str(error)) from error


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
        return (
            _validate_building_translations(translations)
            if translations is not None
            else None
        )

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


class LessonMediaGenerationRequest(SystemModel):
    csrfToken: str = Field(min_length=1, max_length=256)


@router.post("/city-maps", status_code=201)
def create_map(
    body: CityMapPayload,
    request: Request,
    current: UserProfile = Depends(require_manager),
    db: Session = Depends(get_db),
):
    """Create a map after validating the manager's CSRF token."""
    consume_csrf(request, db, body.csrfToken)
    city_map = create_city_map(
        db,
        CityMapCreateRequest(
            name=body.name,
            grid=body.grid,
            names=body.names,
            base_demographics=body.base_demographics,
            annual_rates=body.annual_rates,
            housing_thresholds=body.housing_thresholds,
            geography=body.geography,
            popular_weather_conditions=body.popular_weather_conditions,
        ),
    )
    system_management.log_manager_mutation(
        current,
        "created",
        "city_map",
        city_map.id,
        (
            "name",
            "grid",
            "geography",
            "base_demographics",
            "annual_rates",
            "housing_thresholds",
            "popular_weather_conditions",
        ),
    )
    return city_map_data(city_map)


@router.get("/summary")
def summary(_: UserProfile = Depends(require_manager), db: Session = Depends(get_db)):
    """Return counts used by the administration overview."""
    return system_management.build_summary(db)


@router.get("/insights")
def insights(
    _: UserProfile = Depends(require_manager),
    db: Session = Depends(get_db),
):
    """Return SQL-backed lesson, building, and player performance reports."""
    return generate_insights_report(db)


@router.get("/building-categories")
def building_categories(_: UserProfile = Depends(require_manager)):
    """Return catalog building categories for the lesson editor."""
    return [
        {"id": item["id"], "name": item["en"]} for item in load_catalog()["categories"]
    ]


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
    return system_management.list_lessons(
        db,
        status=status,
        difficulty=difficulty,
        language_code=language_code,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.post("/lessons")
def create_lesson(
    body: LessonPayload,
    request: Request,
    current: UserProfile = Depends(require_manager),
    db: Session = Depends(get_db),
):
    """Create a lesson after validating the manager's CSRF token."""
    consume_csrf(request, db, body.csrfToken)
    if (
        current.profile_role != PROFILE_ROLE_ADMIN
        and body.primary_video_url is not None
    ):
        raise HTTPException(403, "Administrator access is required to set lesson video")
    values = body.model_dump(exclude={"csrfToken", "unlock_category_id"})
    if "primary_video_url" not in body.model_fields_set:
        values.pop("primary_video_url", None)
    if "unlock_category_id" in body.model_fields_set:
        values["metadata_json"]["unlock_category_id"] = body.unlock_category_id
    lesson = Lesson(**values)
    lesson.creator_id = lesson.creator_id or current.id
    db.add(lesson)
    system_management.commit_or_conflict(
        db, "A lesson with this key and language already exists"
    )
    fields = set(values)
    if "unlock_category_id" in body.model_fields_set:
        fields.add("unlock_category_id")
    system_management.log_manager_mutation(
        current, "created", "lesson", lesson.id, fields
    )
    redis_utils.invalidate_content_cache(["en", "vi"])
    return system_management.lesson_data(lesson)


@router.put("/lessons/{lesson_id}")
def update_lesson(
    lesson_id: int,
    body: LessonPayload,
    request: Request,
    current: UserProfile = Depends(require_manager),
    db: Session = Depends(get_db),
):
    """Update an existing lesson."""
    consume_csrf(request, db, body.csrfToken)
    lesson = db.get(Lesson, lesson_id)
    if lesson is None:
        raise HTTPException(404, "Lesson not found")
    if (
        current.profile_role != PROFILE_ROLE_ADMIN
        and "primary_video_url" in body.model_fields_set
        and body.primary_video_url != valid_youtube_video_url(lesson.primary_video_url)
    ):
        raise HTTPException(403, "Administrator access is required to update lesson video")
    values = body.model_dump(exclude={"csrfToken", "unlock_category_id"})
    if "primary_video_url" not in body.model_fields_set:
        values.pop("primary_video_url", None)
    if "unlock_category_id" in body.model_fields_set:
        values["metadata_json"]["unlock_category_id"] = body.unlock_category_id
    for field, value in values.items():
        setattr(lesson, field, value)
    system_management.commit_or_conflict(
        db, "A lesson with this key and language already exists"
    )
    fields = set(values)
    if "unlock_category_id" in body.model_fields_set:
        fields.add("unlock_category_id")
    system_management.log_manager_mutation(
        current, "updated", "lesson", lesson.id, fields
    )
    redis_utils.invalidate_content_cache(["en", "vi"])
    return system_management.lesson_data(lesson)


@router.put("/lessons/{lesson_id}/media")
async def update_lesson_media(
    lesson_id: int,
    request: Request,
    csrfToken: str = Form(...),
    media_url: str | None = Form(default=None),
    media_file: UploadFile | None = File(default=None),
    clear_media: bool = Form(default=False),
    current: UserProfile = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Set, replace, or clear a lesson's primary media as an administrator."""
    consume_csrf(request, db, csrfToken)
    lesson = db.get(Lesson, lesson_id)
    if lesson is None:
        raise HTTPException(404, "Lesson not found")
    if (
        media_file is None
        and (media_url is None or not media_url.strip())
        and not clear_media
    ):
        raise HTTPException(422, "Provide a media URL, upload, or clear_media=true")
    if media_file is not None and media_url is not None and media_url.strip():
        raise HTTPException(422, "Choose either a media URL or an uploaded file")

    service = LessonMediaService()
    new_url = (
        await service.save_upload(media_file, lesson.key, lesson.language_code)
        if media_file is not None
        else service.validate_url(media_url)
    )
    service.replace_lesson_media(db, lesson, new_url)
    system_management.log_manager_mutation(
        current,
        "updated",
        "lesson",
        lesson.id,
        ("primary_media_url",),
    )
    redis_utils.invalidate_content_cache(["en", "vi"])
    return system_management.lesson_data(lesson)


@router.post("/lessons/{lesson_id}/media/generate")
async def generate_lesson_media(
    lesson_id: int,
    body: LessonMediaGenerationRequest,
    request: Request,
    current: UserProfile = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Generate and save a lesson illustration as an administrator."""
    consume_csrf(request, db, body.csrfToken)
    lesson = db.get(Lesson, lesson_id)
    if lesson is None:
        raise HTTPException(404, "Lesson not found")

    lesson_content = build_lesson_image_context(
        lesson.title,
        lesson.content_json,
    )
    try:
        generated = await anyio.to_thread.run_sync(
            LessonImageGenerator().generate,
            lesson_content,
        )
    except ImageGenerationError as error:
        logger.exception(
            "Lesson media generation failed for lesson=%s: %s",
            lesson_id,
            error,
        )
        raise HTTPException(502, "Unable to generate lesson media") from error
    except Exception as error:
        logger.exception(
            "Unexpected lesson media generation failure for lesson=%s "
            "(error=%s: %s)",
            lesson_id,
            type(error).__name__,
            error,
        )
        raise HTTPException(502, "Unable to generate lesson media") from error

    try:
        service = LessonMediaService()
        new_url = await anyio.to_thread.run_sync(
            service.save_generated_bytes,
            generated.content,
            lesson.key,
            lesson.language_code,
            generated.media_type,
        )
        service.replace_lesson_media(db, lesson, new_url)
    except Exception as error:
        logger.exception(
            "Unable to persist generated lesson media for lesson=%s "
            "(error=%s: %s)",
            lesson_id,
            type(error).__name__,
            error,
        )
        raise HTTPException(502, "Unable to save generated lesson media") from error
    system_management.log_manager_mutation(
        current,
        "updated",
        "lesson",
        lesson.id,
        ("primary_media_url",),
    )
    redis_utils.invalidate_content_cache(["en", "vi"])
    return system_management.lesson_data(lesson)


@router.delete("/lessons/{lesson_id}")
def delete_lesson(
    lesson_id: int,
    body: DeleteRequest,
    request: Request,
    current: UserProfile = Depends(require_manager),
    db: Session = Depends(get_db),
):
    """Delete a lesson."""
    consume_csrf(request, db, body.csrfToken)
    lesson = db.get(Lesson, lesson_id)
    if lesson is None:
        raise HTTPException(404, "Lesson not found")
    db.delete(lesson)
    db.commit()
    system_management.log_manager_mutation(current, "deleted", "lesson", lesson_id)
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
    consume_csrf(request, db, body.csrfToken)
    source = db.get(Lesson, lesson_id)
    if source is None:
        raise HTTPException(404, "Lesson not found")
    if (
        current.profile_role != PROFILE_ROLE_ADMIN
        and "primary_video_url" in body.model_fields_set
    ):
        raise HTTPException(403, "Administrator access is required to set lesson video")
    lesson = Lesson(
        key=body.key,
        language_code=body.language_code,
        title=body.title or f"{source.title} (Copy)",
        difficulty=source.difficulty,
        creator_type="human",
        creator_id=current.id,
        primary_video_url=(
            body.primary_video_url
            if "primary_video_url" in body.model_fields_set
            else source.primary_video_url
        ),
        impact_scores=source.impact_scores,
        content_json=source.content_json,
        answer_key_json=source.answer_key_json,
        metadata_json={
            **source.metadata_json,
            **(
                {"unlock_category_id": body.unlock_category_id}
                if "unlock_category_id" in body.model_fields_set
                else {}
            ),
        },
        status="draft",
        sort_order=source.sort_order,
    )
    db.add(lesson)
    system_management.commit_or_conflict(
        db, "A lesson with this key and language already exists"
    )
    system_management.log_manager_mutation(
        current,
        "created",
        "lesson",
        lesson.id,
        (
            "key",
            "language_code",
            "title",
            "difficulty",
            "creator_type",
            "creator_id",
            "primary_video_url",
            "impact_scores",
            "content_json",
            "answer_key_json",
            "metadata_json",
            "status",
            "sort_order",
        ),
    )
    redis_utils.invalidate_content_cache(["en", "vi"])
    return system_management.lesson_data(lesson)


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
    return system_management.list_buildings(
        db,
        language_code=language_code,
        category_purpose_code=category_purpose_code,
        creator_type=creator_type,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.post("/buildings")
def create_building(
    body: BuildingPayload,
    request: Request,
    current: UserProfile = Depends(require_manager),
    db: Session = Depends(get_db),
):
    """Create a building catalog entry."""
    consume_csrf(request, db, body.csrfToken)
    building = Building(**body.model_dump(exclude={"csrfToken"}))
    building.creator_id = building.creator_id or current.id
    db.add(building)
    system_management.commit_or_conflict(db, "A building with this key already exists")
    system_management.log_manager_mutation(
        current,
        "created",
        "building",
        building.key,
        body.model_dump(exclude={"csrfToken"}).keys(),
    )
    redis_utils.invalidate_content_cache(["en", "vi"])
    return system_management.building_data(building)


@router.put("/buildings/{building_key}")
def update_building(
    building_key: str,
    body: BuildingPayload,
    request: Request,
    current: UserProfile = Depends(require_manager),
    db: Session = Depends(get_db),
):
    """Update a building catalog entry."""
    consume_csrf(request, db, body.csrfToken)
    building = db.get(Building, building_key)
    if building is None:
        raise HTTPException(404, "Building not found")
    values = body.model_dump(exclude={"csrfToken"})
    for field in ("activity_log", "history"):
        if field not in body.model_fields_set:
            values.pop(field)
    for field, value in values.items():
        setattr(building, field, value)
    system_management.commit_or_conflict(db, "A building with this key already exists")
    system_management.log_manager_mutation(
        current, "updated", "building", building.key, values.keys()
    )
    redis_utils.invalidate_content_cache(["en", "vi"])
    return system_management.building_data(building)


@router.delete("/buildings/{building_key}")
def delete_building(
    building_key: str,
    body: DeleteRequest,
    request: Request,
    current: UserProfile = Depends(require_manager),
    db: Session = Depends(get_db),
):
    """Delete a building catalog entry."""
    consume_csrf(request, db, body.csrfToken)
    building = db.get(Building, building_key)
    if building is None:
        raise HTTPException(404, "Building not found")
    db.delete(building)
    db.commit()
    system_management.log_manager_mutation(current, "deleted", "building", building_key)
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
    consume_csrf(request, db, body.csrfToken)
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
        language_json=(
            body.language_json
            if body.language_json is not None
            else source.language_json
        ),
        activity_log=(
            body.activity_log if body.activity_log is not None else source.activity_log
        ),
        history=body.history if body.history is not None else source.history,
    )
    db.add(building)
    system_management.commit_or_conflict(db, "A building with this key already exists")
    system_management.log_manager_mutation(
        current,
        "created",
        "building",
        building.key,
        (
            "key",
            "name",
            "purpose",
            "creator_type",
            "creator_id",
            "impact_scores",
            "metadata_json",
            "language_json",
            "activity_log",
            "history",
        ),
    )
    redis_utils.invalidate_content_cache(["en", "vi"])
    return system_management.building_data(building)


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
    return system_management.list_profiles(
        db,
        search=search,
        profile_role=profile_role,
        page=page,
        page_size=page_size,
    )


@router.post("/profiles")
def create_profile(
    body: ProfileCreate,
    request: Request,
    current: UserProfile = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Create a local profile from the administrator workspace."""
    consume_csrf(request, db, body.csrfToken)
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
    system_management.commit_or_conflict(
        db, "A profile with this login email already exists"
    )
    system_management.log_manager_mutation(
        current,
        "created",
        "profile",
        profile.id,
        (
            "display_name",
            "email",
            "login_email",
            "profile_role",
            "profile_status",
            "has_local_password",
        ),
    )
    return system_management.profile_data(profile)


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
    return system_management.profile_data(profile, include_game_state=True)


@router.patch("/profiles/{profile_id}")
def update_profile(
    profile_id: str,
    body: ProfileUpdate,
    request: Request,
    current: UserProfile = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Update administrator-managed profile fields."""
    consume_csrf(request, db, body.csrfToken)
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
    system_management.commit_or_conflict(
        db, "A profile with this login email already exists"
    )
    system_management.log_manager_mutation(
        current, "updated", "profile", profile.id, values.keys()
    )
    return system_management.profile_data(profile)


@router.post("/profiles/{profile_id}/reset-password", status_code=204)
def reset_profile_password(
    profile_id: str,
    body: ProfilePasswordReset,
    request: Request,
    current: UserProfile = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Set a profile's local password, revoke sessions, and log the reset event."""
    consume_csrf(request, db, body.csrfToken)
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
        json.dumps(
            {
                "actor_profile_id": current.id,
                "target_profile_id": profile.id,
                "occurred_at": datetime.now(timezone.utc).isoformat(),
            },
            sort_keys=True,
        ),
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
    consume_csrf(request, db, body.csrfToken)
    profile = ProfileDAO(db).get_by_id(profile_id)
    if profile is None:
        raise HTTPException(404, "Profile not found")
    if profile.id == current.id:
        raise HTTPException(409, "Administrators cannot delete their own profile")
    deleted = ProfileDAO(db).delete_by_id(profile_id)
    if deleted:
        system_management.log_manager_mutation(
            current, "deleted", "profile", profile.id
        )
    return Response(status_code=204)
