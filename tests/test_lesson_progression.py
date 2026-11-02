import random

import pytest
from fastapi import HTTPException

from backend.models.lesson import Lesson
from backend.services import lesson_progression as progression


class LessonRows:
    def __init__(self, lessons):
        self.lessons = lessons

    def scalars(self, _query):
        return self

    def all(self):
        return self.lessons


def test_balanced_path_handles_restricted_difficulty_coverage(monkeypatch):
    categories = [f"category-{number:02d}" for number in range(21)]
    monkeypatch.setattr(progression, "load_catalog", lambda: {
        "categories": [{"id": category} for category in categories]
    })
    monkeypatch.setattr(progression.random, "SystemRandom", lambda: random.Random(12))
    lessons = []
    for index, category in enumerate(categories):
        level = progression.DIFFICULTIES[index // 7]
        for language in ("en", "vi"):
            lessons.append(Lesson(key=f"{category}-{level}-001", language_code=language,
                                  difficulty=level, metadata_json={"unlock_category_id": category}))
    path = progression.create_lesson_path(LessonRows(lessons))
    english = {lesson.key: lesson for lesson in lessons if lesson.language_code == "en"}
    assert len(path) == 21
    assert [english[key].difficulty for key in path] == ["easy"] * 7 + ["medium"] * 7 + ["hard"] * 7
    assert set(progression.validate_lesson_path(path, english)) == set(categories)
    assert len(progression.category_scores(path, dict.fromkeys(path, 3), english)) == 21
    with pytest.raises(HTTPException):
        progression.category_scores(path, {path[1]: 3}, english)


def test_missing_translation_and_category_mismatch_exclude_lesson(monkeypatch):
    categories = [f"category-{number:02d}" for number in range(21)]
    monkeypatch.setattr(progression, "load_catalog", lambda: {
        "categories": [{"id": category} for category in categories]
    })
    lessons = []
    for index, category in enumerate(categories):
        level = progression.DIFFICULTIES[index // 7]
        for language in ("en", "vi"):
            target = categories[1] if index == 0 and language == "vi" else category
            lessons.append(Lesson(key=f"{category}-{level}-001", language_code=language,
                                  difficulty=level, metadata_json={"unlock_category_id": target}))
    with pytest.raises(HTTPException) as error:
        progression.create_lesson_path(LessonRows(lessons))
    assert error.value.status_code == 503
    assert "cannot cover" in error.value.detail
