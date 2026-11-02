"""Assign and validate category-unlocking lesson paths."""

import random
from collections import defaultdict
from collections.abc import Mapping, Sequence

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, load_only

from backend.models.lesson import Lesson
from backend.utils.catalog import DIFFICULTIES, load_catalog

PASS_SCORE = 3
LESSONS_PER_LEVEL = 7


def lesson_category(lesson: Lesson, category_ids: set[str]) -> str | None:
    """Resolve the explicit unlock category, or a legacy generated lesson key."""
    metadata = lesson.metadata_json or {}
    if "unlock_category_id" in metadata:
        category = metadata["unlock_category_id"]
    else:
        category = metadata.get("category_id")
        if category is None:
            category = next((item for item in category_ids
                             if lesson.key.startswith(f"{item}-{lesson.difficulty}-")), None)
    return category if isinstance(category, str) and category in category_ids else None


def create_lesson_path(db: Session) -> list[str]:
    """Randomly select one bilingual lesson per category in 7/7/7 difficulty bands."""
    category_ids = {category["id"] for category in load_catalog()["categories"]}
    if len(category_ids) != LESSONS_PER_LEVEL * len(DIFFICULTIES):
        raise HTTPException(503, "Lesson progression requires exactly 21 categories")
    lessons = db.scalars(select(Lesson).options(load_only(
        Lesson.key, Lesson.language_code, Lesson.difficulty, Lesson.metadata_json
    )).where(
        Lesson.status == "published", Lesson.language_code.in_(("en", "vi"))
    )).all()
    versions = defaultdict(dict)
    for lesson in lessons:
        versions[lesson.key][lesson.language_code] = lesson
    candidates = defaultdict(list)
    for key, translations in versions.items():
        if set(translations) != {"en", "vi"}:
            continue
        english, vietnamese = translations["en"], translations["vi"]
        category = lesson_category(english, category_ids)
        if (category is not None and category == lesson_category(vietnamese, category_ids)
                and english.difficulty == vietnamese.difficulty and english.difficulty in DIFFICULTIES):
            candidates[(category, english.difficulty)].append(key)
    rng = random.SystemRandom()
    categories = sorted(category_ids)
    rng.shuffle(categories)
    categories.sort(key=lambda category: sum(bool(candidates[(category, level)]) for level in DIFFICULTIES))
    remaining = {level: LESSONS_PER_LEVEL for level in DIFFICULTIES}
    assigned: dict[str, list[str]] = {level: [] for level in DIFFICULTIES}

    def assign(index: int) -> bool:
        if index == len(categories):
            return True
        if any(sum(bool(candidates[(category, level)]) for category in categories[index:]) < remaining[level]
               for level in DIFFICULTIES):
            return False
        category = categories[index]
        levels = [level for level in DIFFICULTIES if remaining[level] and candidates[(category, level)]]
        rng.shuffle(levels)
        for level in levels:
            remaining[level] -= 1
            assigned[level].append(category)
            if assign(index + 1):
                return True
            assigned[level].pop()
            remaining[level] += 1
        return False

    if not assign(0):
        raise HTTPException(503, "Published bilingual lessons cannot cover all categories in seven lessons per difficulty")
    path = []
    for level in DIFFICULTIES:
        rng.shuffle(assigned[level])
        path.extend(rng.choice(candidates[(category, level)]) for category in assigned[level])
    return path


def validate_lesson_path(path: Sequence[str], lessons: Mapping[str, Lesson]) -> dict[str, str]:
    """Validate path coverage and return its category-to-lesson mapping."""
    category_ids = {category["id"] for category in load_catalog()["categories"]}
    if (len(category_ids) != LESSONS_PER_LEVEL * len(DIFFICULTIES)
            or len(path) != len(category_ids) or len(set(path)) != len(path)):
        raise HTTPException(422, "Invalid lesson path length or duplicate lesson")
    result = {}
    for index, key in enumerate(path):
        lesson = lessons.get(key)
        level = DIFFICULTIES[index // LESSONS_PER_LEVEL]
        if lesson is None or lesson.difficulty != level:
            raise HTTPException(422, "Lesson path contains an unavailable lesson or incorrect difficulty")
        category = lesson_category(lesson, category_ids)
        if category is None or category in result:
            raise HTTPException(422, "Lesson path must cover each category exactly once")
        result[category] = key
    if set(result) != category_ids:
        raise HTTPException(422, "Lesson path does not cover every category")
    return result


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
