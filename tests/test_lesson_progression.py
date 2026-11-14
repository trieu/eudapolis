import json
import random
from pathlib import Path

import pytest
from fastapi import HTTPException

from backend.models.lesson import Lesson
from backend.services import lesson_progression as progression
from backend.utils.catalog import load_catalog


class LessonRows:
    def __init__(self, lessons):
        self.lessons = lessons

    def scalars(self, _query):
        return self

    def all(self):
        return self.lessons


def test_seeded_first_easy_lessons_cover_every_category_in_both_languages():
    seed_root = Path(__file__).resolve().parents[1] / "data" / "seed"
    categories = load_catalog()["categories"]
    assert len(categories) == 21
    for category in categories:
        for language in ("en", "vi"):
            batch_path = seed_root / "lessons" / language / "easy" / f"{category['id']}-001-006.json"
            batch = json.loads(batch_path.read_text(encoding="utf-8"))
            assert batch["category_id"] == category["id"]
            assert batch["language_code"] == language
            assert batch["difficulty"] == "easy"
            assert sum(lesson["scenario_number"] == 1 for lesson in batch["lessons"]) == 1


def test_path_uses_each_categorys_first_easy_lesson(monkeypatch):
    categories = [f"category-{number:02d}" for number in range(21)]
    monkeypatch.setattr(progression, "load_catalog", lambda: {
        "categories": [{"id": category} for category in categories]
    })
    monkeypatch.setattr(progression.random, "SystemRandom", lambda: random.Random(12))
    lessons = []
    for category in categories:
        for scenario in (1, 2):
            for language in ("en", "vi"):
                key = f"{category}-easy-{scenario:03d}"
                lessons.append(Lesson(key=key, language_code=language,
                                      difficulty="easy", metadata_json={"unlock_category_id": category}))
        for language in ("en", "vi"):
            lessons.append(Lesson(key=f"{category}-medium-001", language_code=language,
                                  difficulty="medium", metadata_json={"unlock_category_id": category}))
    path = progression.create_lesson_path(LessonRows(lessons))
    english = {lesson.key: lesson for lesson in lessons if lesson.language_code == "en"}
    assert len(path) == 21
    assert all(english[key].difficulty == "easy" and key.endswith("-easy-001") for key in path)
    assert set(progression.validate_lesson_path(path, english)) == set(categories)
    assert len(progression.category_scores(path, dict.fromkeys(path, 3), english)) == 21
    starter_mastery = {
        f"{categories[0]}-easy-001": 3,
        f"{categories[0]}-easy-002": 6,
        f"{categories[1]}-medium-001": 6,
    }
    assert progression.easy_category_scores(starter_mastery, english) == {
        categories[0]: 3
    }
    with pytest.raises(HTTPException):
        progression.category_scores(path, {path[1]: 3}, english)


@pytest.mark.parametrize("issue", ["missing", "mismatched"])
def test_path_requires_all_bilingual_first_easy_lessons(monkeypatch, issue):
    categories = [f"category-{number:02d}" for number in range(21)]
    monkeypatch.setattr(progression, "load_catalog", lambda: {
        "categories": [{"id": category} for category in categories]
    })
    lessons = []
    for index, category in enumerate(categories):
        for language in ("en", "vi"):
            if issue == "missing" and index == 0 and language == "vi":
                continue
            target = categories[2] if issue == "mismatched" and index == 1 and language == "vi" else category
            lessons.append(Lesson(key=f"{category}-easy-001", language_code=language,
                                  difficulty="easy", metadata_json={"unlock_category_id": target}))
    with pytest.raises(HTTPException) as error:
        progression.create_lesson_path(LessonRows(lessons))
    assert error.value.status_code == 503
    assert "cannot cover" in error.value.detail


def test_mixed_difficulty_paths_are_rejected(monkeypatch):
    categories = [f"category-{number:02d}" for number in range(21)]
    monkeypatch.setattr(progression, "load_catalog", lambda: {
        "categories": [{"id": category} for category in categories]
    })
    lessons = {}
    path = []
    for index, category in enumerate(categories):
        difficulty = "medium" if index == 0 else "easy"
        key = f"{category}-{difficulty}-001"
        path.append(key)
        lessons[key] = Lesson(key=key, language_code="en", difficulty=difficulty,
                              metadata_json={"unlock_category_id": category})
    with pytest.raises(HTTPException) as error:
        progression.validate_lesson_path(path, lessons)
    assert error.value.status_code == 422
