import json
import re
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.api_routers.common import LOCALES, ROOT
from backend.config import config
from backend.game_agents.simulation import (
    CONTENT_UNAVAILABLE_DETAIL,
    GRID_CELL_SIZE,
    GRID_HEIGHT,
    GRID_WIDTH,
    RIVER,
)
from backend.utils.database import get_db
from backend.utils.catalog import load_catalog
from backend.utils import redis_utils
from backend.models.building import Building
from backend.models.city_map import CityMap
from backend.models.lesson import Lesson
from backend.services.city_maps import city_map_data, list_city_maps
from backend.services.lesson_progression import create_lesson_path, lesson_category


router = APIRouter()
GAME_RULES = ROOT / "data" / "game_rules"


@router.get("/api/city-maps")
def city_maps(
    response: Response,
    page: int = Query(default=1, ge=1, le=1000000),
    page_size: int = Query(default=6, ge=1, le=100),
    offset: int | None = Query(default=None, ge=0),
    language: str = Query(default="en", pattern=r"^[a-z]{2}(?:-[A-Z]{2})?$"),
    db: Session = Depends(get_db),
):
    """List map metadata available to players."""
    map_offset = (page - 1) * page_size if offset is None else offset
    maps = list_city_maps(db, offset=map_offset, limit=page_size)
    total = db.scalar(select(func.count()).select_from(CityMap)) or 0
    response.headers["Cache-Control"] = "no-store"
    return {
        "items": [city_map_data(item, language=language) for item in maps],
        "page": page,
        "page_size": page_size,
        "offset": map_offset,
        "total": total,
    }


@router.get("/api/city-maps/{map_id}")
def city_map_detail(
    map_id: UUID,
    response: Response,
    language: str = Query(default="en", pattern=r"^[a-z]{2}(?:-[A-Z]{2})?$"),
    db: Session = Depends(get_db),
):
    """Return one city map's rendering metadata."""
    city_map = db.get(CityMap, str(map_id))
    if city_map is None:
        raise HTTPException(404, "City map not found")
    response.headers["Cache-Control"] = "no-store"
    return city_map_data(city_map, language=language)


@router.get("/api/config")
def application_config(response: Response):
    """Return public grid settings and the default locale."""
    response.headers["Cache-Control"] = "no-store"
    return {
        "grid": {"width": GRID_WIDTH, "height": GRID_HEIGHT, "cell_size": GRID_CELL_SIZE, "river": RIVER},
        "default_language": config.default_language,
    }


@router.get("/api/languages")
def languages():
    """List locale metadata available to the frontend."""
    result = []
    for path in sorted(LOCALES.glob("*.json")):
        if re.fullmatch(r"[a-z]{2}(?:-[A-Z]{2})?", path.stem):
            locale = json.loads(path.read_text(encoding="utf-8"))
            if locale["language"]["code"] != path.stem:
                raise HTTPException(500, "Language metadata does not match its filename")
            result.append(locale["language"])
    return result


@router.get("/api/content")
def content(language: str, db: Session = Depends(get_db)):
    """Load localized buildings, lessons, and UI content."""
    if not re.fullmatch(r"[a-z]{2}(?:-[A-Z]{2})?", language):
        raise HTTPException(400, "Invalid language code")
    path = LOCALES / f"{language}.json"
    if not path.is_file():
        raise HTTPException(404, "Language not found")
    cache_key = f"{redis_utils.CONTENT_CACHE_PREFIX}{language}"
    cached = redis_utils.get_json(cache_key)
    if isinstance(cached, dict):
        return cached

    locale = json.loads(path.read_text(encoding="utf-8"))
    catalog = load_catalog()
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
        building["category"]
        for building in catalog["buildings"]
    }
    if set(category_ids) != catalog_category_ids:
        raise HTTPException(500, "Building categories do not match the catalog categories")
    building_categories = [
        {"id": category_id, "label": category_labels[category_id]}
        for category_id in category_ids
    ]
    buildings = list(db.scalars(select(Building).where(Building.language_code == language).order_by(Building.id)))
    lesson_query = select(Lesson).where(
        Lesson.language_code == language,
        Lesson.status == "published",
    )
    if language != "en":
        english_keys = select(Lesson.key).where(
            Lesson.language_code == "en",
            Lesson.status == "published",
        )
        lesson_query = lesson_query.where(Lesson.key.in_(english_keys))
    lessons = list(db.scalars(lesson_query.order_by(Lesson.sort_order)))
    if not buildings or not lessons:
        raise HTTPException(503, CONTENT_UNAVAILABLE_DETAIL)
    lesson_indexes = {lesson.sort_order: index for index, lesson in enumerate(lessons)}
    response = {**locale, "buildingCategories": building_categories, "buildings": {
                b.key: {**b.metadata_json, "name": b.name,
                        "impactScores": b.impact_scores,
                        "unlockLesson": (lesson_indexes.get(b.metadata_json["unlockLesson"], -2)
                                         if b.metadata_json["unlockLesson"] >= 0 else -1)}
                for b in buildings},
            "lessons": [{**lesson.content_json, "id": lesson.key, "title": lesson.title,
                         "difficulty": lesson.difficulty,
                         "unlockCategoryId": lesson_category(lesson, catalog_category_ids)} for lesson in lessons]}
    redis_utils.set_json(cache_key, response, config.query_cache_ttl)
    return response


@router.get("/api/lesson-path")
def lesson_path(response: Response, db: Session = Depends(get_db)):
    """Generate a randomized bilingual category-unlock path."""
    response.headers["Cache-Control"] = "no-store"
    return {"lessons": create_lesson_path(db)}


@router.get("/api/game-rules", response_class=FileResponse)
def game_rules(language: str):
    """Serve the Markdown game guide for the requested language."""
    if not re.fullmatch(r"[a-z]{2}(?:-[A-Z]{2})?", language):
        raise HTTPException(400, "Invalid language code")
    path = GAME_RULES / f"{language}.md"
    if not path.is_file():
        raise HTTPException(404, "Game rules not found")
    return FileResponse(
        path,
        media_type="text/markdown",
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )


class LessonAnswer(BaseModel):
    language_code: str = Field(min_length=2, max_length=16)
    question_id: str = Field(min_length=1, max_length=120)
    option_id: str = Field(min_length=1, max_length=10)


@router.post("/api/lessons/{lesson_key}/answer")
def answer_lesson_question(
    lesson_key: str,
    body: LessonAnswer,
    db: Session = Depends(get_db),
):
    """Validate a lesson answer and return localized feedback."""
    if not re.fullmatch(r"[a-z]{2}(?:-[A-Z]{2})?", body.language_code):
        raise HTTPException(400, "Invalid language code")
    lesson = db.scalar(select(Lesson).where(
        Lesson.key == lesson_key,
        Lesson.language_code == body.language_code,
        Lesson.status == "published",
    ))
    if lesson is None:
        raise HTTPException(404, "Lesson not found")

    content_questions = lesson.content_json.get("questions")
    answer_questions = lesson.answer_key_json.get("questions")
    if not isinstance(content_questions, list) or not isinstance(answer_questions, list):
        raise HTTPException(500, "Lesson question data is invalid")

    question = next(
        (item for item in content_questions
         if isinstance(item, dict) and item.get("id") == body.question_id),
        None,
    )
    answer = next(
        (item for item in answer_questions
         if isinstance(item, dict) and item.get("id") == body.question_id),
        None,
    )
    if question is None or answer is None:
        raise HTTPException(422, "Question does not belong to this lesson")

    options = question.get("options")
    correct_option_id = answer.get("correct_option_id")
    feedback = answer.get("option_feedback")
    points = answer.get("correct_answer_score")
    if (
        not isinstance(options, list)
        or not isinstance(correct_option_id, str)
        or not isinstance(feedback, dict)
        or not isinstance(points, int)
        or isinstance(points, bool)
        or points < 0
    ):
        raise HTTPException(500, "Lesson answer data is invalid")
    option_ids = {
        option.get("id")
        for option in options
        if isinstance(option, dict) and isinstance(option.get("id"), str)
    }
    if correct_option_id not in option_ids or body.option_id not in option_ids:
        raise HTTPException(422, "Option does not belong to this question")
    option_feedback = feedback.get(body.option_id)
    if not isinstance(option_feedback, str):
        raise HTTPException(500, "Lesson feedback data is invalid")

    is_correct = body.option_id == correct_option_id
    return {
        "is_correct": is_correct,
        "points": points if is_correct else 0,
        "correct_option_id": correct_option_id,
        "feedback": option_feedback,
    }
