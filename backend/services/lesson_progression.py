"""Assign and validate category-unlocking lesson paths."""

import random
import re
from collections import defaultdict
from collections.abc import Mapping, Sequence

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, load_only

from backend.models.lesson import Lesson
from backend.utils.catalog import load_catalog

PASS_SCORE = 3
LESSON_PATH_LENGTH = 21
EASY_FIRST_LESSON_SUFFIX = "-easy-001"


def lesson_category(lesson: Lesson, category_ids: set[str]) -> str | None:
    """Resolve the lesson's explicit unlock category."""
    metadata = lesson.metadata_json or {}
    category = metadata.get("unlock_category_id")
    return category if isinstance(category, str) and category in category_ids else None


def create_lesson_path(db: Session) -> list[str]:
    """Randomly order the first bilingual easy lesson for every category."""
    category_ids = {category["id"] for category in load_catalog()["categories"]}
    if len(category_ids) != LESSON_PATH_LENGTH:
        raise HTTPException(503, "Lesson progression requires exactly 21 categories")
    starter_keys = {f"{category}{EASY_FIRST_LESSON_SUFFIX}" for category in category_ids}
    lessons = db.scalars(select(Lesson).options(load_only(
        Lesson.key, Lesson.language_code, Lesson.difficulty, Lesson.metadata_json
    )).where(
        Lesson.status == "published",
        Lesson.language_code.in_(("en", "vi")),
        Lesson.key.in_(starter_keys),
    )).all()
    versions = defaultdict(dict)
    for lesson in lessons:
        versions[lesson.key][lesson.language_code] = lesson
    candidates = set()
    for key, translations in versions.items():
        if set(translations) != {"en", "vi"}:
            continue
        english, vietnamese = translations["en"], translations["vi"]
        category = lesson_category(english, category_ids)
        if (
            category is not None
            and key == f"{category}{EASY_FIRST_LESSON_SUFFIX}"
            and category == lesson_category(vietnamese, category_ids)
            and english.difficulty == vietnamese.difficulty == "easy"
        ):
            candidates.add(category)
    if candidates != category_ids:
        raise HTTPException(
            503,
            "Published bilingual easy first lessons cannot cover all categories",
        )
    rng = random.SystemRandom()
    categories = sorted(category_ids)
    rng.shuffle(categories)
    return [f"{category}{EASY_FIRST_LESSON_SUFFIX}" for category in categories]


def validate_lesson_path(path: Sequence[str], lessons: Mapping[str, Lesson]) -> dict[str, str]:
    """Validate path coverage and return its category-to-lesson mapping."""
    category_ids = {category["id"] for category in load_catalog()["categories"]}
    if (len(category_ids) != LESSON_PATH_LENGTH
            or len(path) != len(category_ids) or len(set(path)) != len(path)):
        raise HTTPException(422, "Invalid lesson path length or duplicate lesson")
    result = {}
    for key in path:
        lesson = lessons.get(key)
        if lesson is None or lesson.difficulty != "easy":
            raise HTTPException(422, "Lesson path must contain each category's first easy lesson")
        category = lesson_category(lesson, category_ids)
        if category is None or key != f"{category}{EASY_FIRST_LESSON_SUFFIX}" or category in result:
            raise HTTPException(422, "Lesson path must cover each category exactly once")
        result[category] = key
    if set(result) != category_ids:
        raise HTTPException(422, "Lesson path does not cover every category")
    return result


def easy_category_scores(
    mastery: Mapping[str, int],
    lessons: Mapping[str, Lesson],
) -> dict[str, int]:
    """Return passed first-easy-lesson scores for each building category."""
    category_ids = {category["id"] for category in load_catalog()["categories"]}
    unlocked = {}
    for key, score in mastery.items():
        lesson = lessons.get(key)
        if (
            score < PASS_SCORE
            or lesson is None
            or lesson.difficulty != "easy"
        ):
            continue
        category = lesson_category(lesson, category_ids)
        if category is not None and key == f"{category}{EASY_FIRST_LESSON_SUFFIX}":
            unlocked[category] = score
    return unlocked


def category_scores(path: Sequence[str], mastery: Mapping[str, int],
                    lessons: Mapping[str, Lesson]) -> dict[str, int]:
    """Return scores for categories unlocked in path order."""
    category_lessons = validate_lesson_path(path, lessons)
    unlocked = {}
    incomplete = False
    for category, key in category_lessons.items():
        score = mastery.get(key, 0)
        if score < PASS_SCORE:
            incomplete = True
            continue
        if incomplete:
            raise HTTPException(422, "Lesson path must be completed in order")
        unlocked[category] = score
    return unlocked


def unlocked_category_scores(
    path: Sequence[str],
    mastery: Mapping[str, int],
    lessons: Mapping[str, Lesson],
) -> dict[str, int]:
    """Resolve unlocked categories using the submitted path, when present."""
    if path:
        return category_scores(path, mastery, lessons)
    return easy_category_scores(mastery, lessons)


def answer_lesson_question(
    db: Session,
    *,
    lesson_key: str,
    language_code: str,
    question_id: str,
    option_id: str,
) -> dict[str, bool | int | str]:
    """Grade a published lesson answer and return localized feedback.

    Args:
        db: Database session used to load the published lesson.
        lesson_key: Stable key of the lesson being answered.
        language_code: Locale for the requested lesson translation.
        question_id: Identifier of the question being answered.
        option_id: Identifier of the selected option.

    Returns:
        Grading result with correctness, points, correct option, and feedback.

    Raises:
        HTTPException: If the locale, lesson, question, option, or stored data
            is invalid.
    """
    if not re.fullmatch(r"[a-z]{2}(?:-[A-Z]{2})?", language_code):
        raise HTTPException(400, "Invalid language code")

    lesson = db.scalar(
        select(Lesson).where(
            Lesson.key == lesson_key,
            Lesson.language_code == language_code,
            Lesson.status == "published",
        )
    )
    if lesson is None:
        raise HTTPException(404, "Lesson not found")

    content_questions = lesson.content_json.get("questions")
    answer_questions = lesson.answer_key_json.get("questions")
    if (
        not isinstance(content_questions, list)
        or not isinstance(answer_questions, list)
    ):
        raise HTTPException(500, "Lesson question data is invalid")

    question = next(
        (
            item
            for item in content_questions
            if isinstance(item, dict) and item.get("id") == question_id
        ),
        None,
    )
    answer = next(
        (
            item
            for item in answer_questions
            if isinstance(item, dict) and item.get("id") == question_id
        ),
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
    if correct_option_id not in option_ids or option_id not in option_ids:
        raise HTTPException(422, "Option does not belong to this question")

    option_feedback = feedback.get(option_id)
    if not isinstance(option_feedback, str):
        raise HTTPException(500, "Lesson feedback data is invalid")

    is_correct = option_id == correct_option_id
    return {
        "is_correct": is_correct,
        "points": points if is_correct else 0,
        "correct_option_id": correct_option_id,
        "feedback": option_feedback,
    }
