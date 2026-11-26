"""Validation and localization for optional building educational content."""

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fastapi import HTTPException
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session, load_only

from backend.config import config
from backend.models.building import Building
from backend.models.lesson import Lesson
from backend.simulation.simulation import CONTENT_UNAVAILABLE_DETAIL
from backend.services.lesson_media import valid_youtube_video_url
from backend.services.lesson_progression import LESSON_PATH_LENGTH, lesson_category
from backend.utils import redis_utils
from backend.utils.catalog import load_catalog

LOCALES_DIR = Path(__file__).resolve().parents[2] / "data" / "locales"
LESSON_PAGE_SIZE = 6


@dataclass(frozen=True, slots=True)
class ContentPageRequest:
    """Validated route parameters used to load a lesson-content page."""

    language: str
    difficulty: str
    page: int
    page_size: int
    lesson_path: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class _ContentPageData:
    """Localized response sections assembled from catalog and database data."""

    locale: dict[str, Any]
    building_categories: list[dict[str, str]]
    buildings: dict[str, dict[str, Any]]
    lessons: list[dict[str, Any]]
    total: int
    offset: int


def get_content_index(db: Session, language: str) -> dict[str, Any]:
    """Return cached, lightweight lesson progression metadata.

    Args:
        db: Database session used to query published lessons.
        language: Requested locale code.

    Returns:
        Public lesson index metadata for the locale.
    """
    _validate_language(language)
    cache_key = f"{redis_utils.CONTENT_CACHE_PREFIX}{language}:index"
    cached = redis_utils.get_json(cache_key)
    if isinstance(cached, dict):
        return cached

    catalog = load_catalog()
    category_ids = {
        building["category"] for building in catalog["buildings"]
    }
    result = _published_lesson_index(db, language, category_ids)
    if not result["total"]:
        raise HTTPException(503, CONTENT_UNAVAILABLE_DETAIL)
    redis_utils.set_json(cache_key, result, config.query_cache_ttl)
    return result


def get_content_page(
    db: Session,
    request: ContentPageRequest,
) -> dict[str, Any]:
    """Return localized building and lesson content for one page.

    Args:
        db: Database session used to load catalog-backed content.
        request: Validated locale, pagination, and lesson-path parameters.

    Returns:
        Localized building and lesson content with pagination metadata.
    """
    locale_path = _validate_language(request.language)
    if request.lesson_path and (
        len(request.lesson_path) != LESSON_PATH_LENGTH
        or len(set(request.lesson_path)) != len(request.lesson_path)
    ):
        raise HTTPException(
            422,
            f"Lesson path must contain {LESSON_PATH_LENGTH} unique lesson IDs",
        )

    offset = (request.page - 1) * request.page_size
    cache_key = _content_cache_key(request)
    cached = redis_utils.get_json(cache_key)
    if isinstance(cached, dict):
        return cached

    content_data = _load_content_page_data(
        db,
        request,
        locale_path,
        offset,
    )
    response = {
        **content_data.locale,
        "buildingCategories": content_data.building_categories,
        "buildings": content_data.buildings,
        "lessons": content_data.lessons,
        "difficulty": request.difficulty,
        "page": request.page,
        "page_size": request.page_size,
        "offset": content_data.offset,
        "total": content_data.total,
    }
    redis_utils.set_json(cache_key, response, config.query_cache_ttl)
    return response


def _load_content_page_data(
    db: Session,
    request: ContentPageRequest,
    locale_path: Path,
    offset: int,
) -> _ContentPageData:
    """Load and serialize the database-backed sections of a content page."""
    locale = json.loads(locale_path.read_text(encoding="utf-8"))
    catalog = load_catalog()
    building_categories, category_ids = _building_categories(
        catalog,
        request.language,
    )
    buildings, localized_details = _load_localized_buildings(
        db,
        catalog,
        request.language,
    )
    lesson_index = get_content_index(db, request.language)
    if not buildings or not lesson_index["total"]:
        raise HTTPException(503, CONTENT_UNAVAILABLE_DETAIL)

    lessons, total = _load_lesson_page(db, request, offset)
    if not total:
        raise HTTPException(503, CONTENT_UNAVAILABLE_DETAIL)
    lesson_indexes, lesson_indexes_by_sort_order = _lesson_indexes(
        lesson_index
    )
    return _ContentPageData(
        locale=locale,
        building_categories=building_categories,
        buildings=_serialize_buildings(
            buildings,
            localized_details,
            request.language,
            lesson_indexes_by_sort_order,
        ),
        lessons=_serialize_lessons(
            lessons,
            lesson_indexes,
            category_ids,
        ),
        total=total,
        offset=offset,
    )


def _validate_language(language: str) -> Path:
    """Validate a language identifier and return its locale file path."""
    if not re.fullmatch(r"[a-z]{2}(?:-[A-Z]{2})?", language):
        raise HTTPException(400, "Invalid language code")
    locale_path = LOCALES_DIR / f"{language}.json"
    if not locale_path.is_file():
        raise HTTPException(404, "Language not found")
    return locale_path


def _content_cache_key(
    request: ContentPageRequest,
) -> str:
    """Build the cache key for one localized lesson page."""
    lesson_path_key = ",".join(request.lesson_path)
    return (
        f"{redis_utils.CONTENT_CACHE_PREFIX}{request.language}:"
        f"library-v2:{request.difficulty}:{request.page}:{request.page_size}:"
        f"{lesson_path_key}"
    )


def _published_lesson_index(
    db: Session,
    language: str,
    category_ids: set[str],
) -> dict[str, Any]:
    """Build lightweight ordered metadata for the published lessons."""
    lesson_query = select(Lesson).options(
        load_only(
            Lesson.key,
            Lesson.sort_order,
            Lesson.difficulty,
            Lesson.metadata_json,
            Lesson.primary_media_url,
            Lesson.primary_video_url,
        )
    ).where(
        Lesson.language_code == language,
        Lesson.status == "published",
    )
    if language != "en":
        english_keys = select(Lesson.key).where(
            Lesson.language_code == "en",
            Lesson.status == "published",
        )
        lesson_query = lesson_query.where(Lesson.key.in_(english_keys))

    counts: dict[str, int] = {}
    items = []
    for lesson_index, lesson in enumerate(
        db.scalars(lesson_query.order_by(Lesson.sort_order, Lesson.id))
    ):
        difficulty_index = counts.get(lesson.difficulty, 0)
        items.append({
            "id": lesson.key,
            "lessonIndex": lesson_index,
            "sortOrder": lesson.sort_order,
            "difficulty": lesson.difficulty,
            "primaryMediaUrl": lesson.primary_media_url,
            "primaryVideoUrl": valid_youtube_video_url(lesson.primary_video_url),
            "unlockCategoryId": lesson_category(lesson, category_ids),
            "difficultyPage": difficulty_index // LESSON_PAGE_SIZE + 1,
        })
        counts[lesson.difficulty] = difficulty_index + 1
    return {"items": items, "total": len(items)}


def _building_categories(
    catalog: dict[str, Any],
    language: str,
) -> tuple[list[dict[str, str]], set[str]]:
    """Create localized category labels and validate catalog coverage."""
    category_labels = {
        category["id"]: category[language]
        for category in catalog["categories"]
        if language in category
    }
    category_ids = list(dict.fromkeys(
        building["category"]
        for building in catalog["buildings"]
        if building["category"] in category_labels
    ))
    catalog_category_ids = {
        building["category"] for building in catalog["buildings"]
    }
    if set(category_ids) != catalog_category_ids:
        raise HTTPException(
            500,
            "Building categories do not match the catalog categories",
        )
    return [
        {"id": category_id, "label": category_labels[category_id]}
        for category_id in category_ids
    ], catalog_category_ids


def _load_localized_buildings(
    db: Session,
    catalog: dict[str, Any],
    language: str,
) -> tuple[list[Building], dict[str, dict[str, Any]]]:
    """Load translated buildings in catalog order with localized extras."""
    buildings = list(db.scalars(select(Building).order_by(Building.key)))
    buildings = [
        building for building in buildings
        if isinstance(building.language_json, dict)
        and isinstance(building.language_json.get(language), dict)
        and isinstance(building.language_json[language].get("name"), str)
        and building.language_json[language]["name"].strip()
    ]
    catalog_order = {
        item["id"]: index
        for index, item in enumerate(catalog["buildings"])
    }
    buildings.sort(
        key=lambda building: (
            catalog_order.get(building.key, len(catalog_order)),
            building.key,
        )
    )
    localized_details = {}
    for building in buildings:
        try:
            activities, history = localize_building_content(
                building.activity_log,
                building.history,
                language,
            )
        except ValueError as error:
            raise HTTPException(
                503,
                f"Building educational content is invalid: {building.key}",
            ) from error
        localized_details[building.key] = {
            "activities": activities,
            "history": history,
        }
    return buildings, localized_details


def _load_lesson_page(
    db: Session,
    request: ContentPageRequest,
    offset: int,
) -> tuple[list[Lesson], int]:
    """Query one ordered page of published lessons and its total count."""
    lesson_conditions = [
        Lesson.language_code == request.language,
        Lesson.status == "published",
        Lesson.difficulty == request.difficulty,
    ]
    if request.language != "en":
        english_keys = select(Lesson.key).where(
            Lesson.language_code == "en",
            Lesson.status == "published",
        )
        lesson_conditions.append(Lesson.key.in_(english_keys))
    total = db.scalar(
        select(func.count()).select_from(Lesson).where(*lesson_conditions)
    ) or 0
    if request.lesson_path:
        order_by = [
            case(
                {
                    key: index
                    for index, key in enumerate(request.lesson_path)
                },
                value=Lesson.key,
                else_=len(request.lesson_path),
            ),
            Lesson.sort_order,
            Lesson.id,
        ]
    else:
        order_by = [Lesson.sort_order, Lesson.id]
    lessons = list(db.scalars(
        select(Lesson)
        .where(*lesson_conditions)
        .order_by(*order_by)
        .offset(offset)
        .limit(request.page_size)
    ).all())
    return lessons, total


def _lesson_indexes(
    lesson_index: dict[str, Any],
) -> tuple[dict[str, int], dict[int, int]]:
    """Index lesson metadata by ID and sort order."""
    by_id = {
        item["id"]: item["lessonIndex"]
        for item in lesson_index["items"]
    }
    by_order = {
        item["sortOrder"]: item["lessonIndex"]
        for item in lesson_index["items"]
    }
    return by_id, by_order


def _serialize_buildings(
    buildings: list[Building],
    localized_details: dict[str, dict[str, Any]],
    language: str,
    lesson_indexes_by_sort_order: dict[int, int],
) -> dict[str, dict[str, Any]]:
    """Serialize localized building definitions with their unlock indices."""
    return {
        building.key: {
            **building.language_json[language],
            **building.metadata_json,
            "name": building.language_json[language]["name"],
            **localized_details[building.key],
            "impactScores": building.impact_scores,
            "unlockLesson": (
                lesson_indexes_by_sort_order.get(
                    building.metadata_json["unlockLesson"],
                    -2,
                )
                if building.metadata_json["unlockLesson"] >= 0
                else -1
            ),
        }
        for building in buildings
    }


def _serialize_lessons(
    lessons: list[Lesson],
    lesson_indexes: dict[str, int],
    category_ids: set[str],
)-> list[dict[str, Any]]:
    """Serialize lesson content with public progression metadata."""
    return [
        {
            **lesson.content_json,
            "id": lesson.key,
            "title": lesson.title,
            "difficulty": lesson.difficulty,
            "primaryMediaUrl": lesson.primary_media_url,
            "primaryVideoUrl": valid_youtube_video_url(lesson.primary_video_url),
            "unlockCategoryId": lesson_category(lesson, category_ids),
            "lessonIndex": lesson_indexes[lesson.key],
        }
        for lesson in lessons
    ]

def validate_activities(value: dict[str, Any]) -> dict[str, Any]:
    """Validate a locale-to-activity-list mapping.

    Args:
        value: Mapping from locale codes to activity strings.

    Returns:
        The validated mapping.
    """
    if not isinstance(value, dict):
        raise ValueError("Activities must be an object")
    for locale, activities in value.items():
        if not re.fullmatch(r"[a-z]{2}(?:-[A-Z]{2})?", locale):
            raise ValueError("Invalid activity locale")
        if not isinstance(activities, list) or any(
            not isinstance(activity, str)
            or not activity.strip()
            or len(activity) > 500
            for activity in activities
        ):
            raise ValueError(
                "Activities must be non-empty strings of at most "
                "500 characters"
            )
    return value


def validate_history(value: dict[str, Any]) -> dict[str, Any]:
    """Validate an author-ordered, sourced historical timeline.

    Args:
        value: Timeline object containing sourced localized events.

    Returns:
        The validated history object.
    """
    if not isinstance(value, dict):
        raise ValueError("History must be an object")
    if not value:
        return value
    if set(value) != {"events"} or not isinstance(value["events"], list):
        raise ValueError("History must contain an events array")
    for event in value["events"]:
        if (
            not isinstance(event, dict)
            or set(event) != {"date", "description", "source"}
        ):
            raise ValueError(
                "Each historical event needs a date, description and source"
            )
        for field in ("date", "source"):
            text = event[field]
            if (
                not isinstance(text, str)
                or not text.strip()
                or len(text) > 1000
            ):
                raise ValueError(
                    f"History {field} must be a non-empty string of at most "
                    "1000 characters"
                )
        descriptions = event["description"]
        if not isinstance(descriptions, dict) or not descriptions:
            raise ValueError("History descriptions must be localized")
        for locale, text in descriptions.items():
            if not isinstance(locale, str) or not re.fullmatch(
                r"[a-z]{2}(?:-[A-Z]{2})?",
                locale,
            ):
                raise ValueError("Invalid history locale")
            if (
                not isinstance(text, str)
                or not text.strip()
                or len(text) > 2000
            ):
                raise ValueError(
                    "History descriptions must be non-empty strings of at "
                    "most 2000 characters"
                )
    return value


def localize_building_content(
    activities: dict[str, Any], history: dict[str, Any], language: str
) -> tuple[list[str], list[dict[str, str]]]:
    """Return activities and timeline events available in the language.

    Args:
        activities: Locale-to-activity mapping.
        history: Author-ordered localized event history.
        language: Requested locale code.

    Returns:
        Activities and sourced history events in the requested language.
    """
    validate_activities(activities)
    validate_history(history)
    return activities.get(language, []), [
        {
            "date": event["date"],
            "description": event["description"][language],
            "source": event["source"],
        }
        for event in history.get("events", [])
        if language in event["description"]
    ]
