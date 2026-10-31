import asyncio
import os
import subprocess
import sys
import threading
from pathlib import Path

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from backend import main as app_module
from backend.models.base import Base
from backend.models.lesson import Lesson
from backend.scripts.seed_lessons import (
    GeneratedLesson,
    GenerationResult,
    LessonGenerationCache,
    LessonMapper,
    LessonRepository,
    LessonSeeder,
)


def make_lesson(title="Community planning"):
    return GeneratedLesson.model_validate({
        "scenario_number": 1,
        "title": title,
        "summary": "A neighborhood needs to plan services for growing families.",
        "learning_objectives": ["Compare service capacity", "Plan for future demand"],
        "facts": ["Capacity is a planning estimate.", "Demand can change over time.", "Trade-offs affect access."],
        "scenario": {
            "context": "A growing neighborhood needs more services for its residents.",
            "planning_challenge": "The city has to improve access with limited land.",
            "player_task": "Choose how to organize new services across the neighborhood.",
            "constraints": ["Land is limited.", "Demand is expected to grow."],
            "reflection_question": "How would the plan change if demand grew faster?",
        },
        "questions": [
            {
                "prompt": "Which measure best describes the service gap?",
                "explanation": "Compare the service capacity with the people who need it.",
                "options": [
                    {"text": "Capacity minus demand", "is_correct": False, "feedback": "This reverses the comparison."},
                    {"text": "Demand minus capacity", "is_correct": True, "feedback": "This shows unmet demand."},
                    {"text": "The total land area", "is_correct": False, "feedback": "Land area alone does not measure a service gap."},
                    {"text": "The number of streets", "is_correct": False, "feedback": "Street count does not measure service capacity."},
                ],
            },
            {
                "prompt": "What should planners check before adding capacity?",
                "explanation": "Planning should account for current and future needs.",
                "options": [
                    {"text": "Current and future demand", "is_correct": True, "feedback": "Both help estimate the need."},
                    {"text": "Only the city name", "is_correct": False, "feedback": "A city name does not measure demand."},
                    {"text": "The color of buildings", "is_correct": False, "feedback": "Color is not relevant to capacity."},
                    {"text": "The number of maps", "is_correct": False, "feedback": "Map count does not measure demand."},
                ],
            },
        ],
    })


def make_record(title="Community planning"):
    return LessonMapper().to_entity(
        draft=make_lesson(title),
        category={
            "id": "community",
            "en": "Community services",
            "impacts": [0, 0, 1],
        },
        language_code="en",
        difficulty="easy",
        sort_order=0,
        model_name="test-model",
        response_id="response-test",
        publish=False,
    )


def test_mapper_keeps_answer_key_out_of_public_content():
    record = make_record()
    public = record.content_json
    answer_key = record.answer_key_json

    assert record.key == "community-easy-001"
    assert record.status == "draft"
    assert len(public["questions"]) == 2
    assert all(len(question["options"]) == 4 for question in public["questions"])
    assert "correct_option_id" not in str(public)
    assert all("feedback" not in option for question in public["questions"] for option in question["options"])
    assert all(
        len(question["option_feedback"]) == 4
        for question in answer_key["questions"]
    )
    assert record.impact_scores == {
        "wellbeing": 0.0,
        "wealth": 0.0,
        "happiness": 1.0,
    }


def test_repository_updates_only_ai_drafts_when_forced():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    repository = LessonRepository(factory)
    try:
        assert repository.persist_batch([make_record()]).created == 1
        updated = repository.persist_batch([make_record("Updated community planning")], force=True)
        assert updated.updated == 1

        with factory() as session:
            lesson = session.scalar(select(Lesson))
            assert lesson is not None
            assert lesson.title == "Updated community planning"

            lesson.creator_type = "human"
            lesson.title = "Human-authored title"
            session.commit()

        skipped = repository.persist_batch([make_record("Do not replace")], force=True)
        assert skipped.skipped == 1
        with factory() as session:
            lesson = session.scalar(select(Lesson))
            assert lesson is not None
            assert lesson.title == "Human-authored title"
    finally:
        engine.dispose()


class FakeLessonGenerator:
    def __init__(self, fail_on_call=None):
        self.calls = 0
        self.fail_on_call = fail_on_call

    def generate_batch(self, category, language_code, difficulty, scenario_numbers):
        self.calls += 1
        if self.calls == self.fail_on_call:
            raise RuntimeError("simulated interruption")
        lessons = []
        for scenario_number in scenario_numbers:
            draft = make_lesson()
            lessons.append(GeneratedLesson.model_validate({
                **draft.model_dump(),
                "scenario_number": scenario_number,
            }))
        return GenerationResult(
            lessons=lessons,
            response_id=f"response-{self.calls}",
            model_name="test-model",
            reasoning_effort="low",
        )


def test_generation_commits_each_cached_batch_and_resumes(tmp_path):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    repository = LessonRepository(factory)
    cache = LessonGenerationCache(tmp_path / "lessons")
    category_catalog = {
        "categories": [{
            "id": "community",
            "en": "Community services",
            "impacts": [0, 0, 1],
        }]
    }
    interrupted_generator = FakeLessonGenerator(fail_on_call=2)
    interrupted_seeder = LessonSeeder(
        generator=interrupted_generator,
        repository=repository,
        mapper=LessonMapper(),
        cache=cache,
        model_name="test-model",
        reasoning_effort="low",
    )

    try:
        try:
            interrupted_seeder.run(
                catalog=category_catalog,
                languages=["en"],
                scenarios_per_category=3,
                batch_size=2,
                workers=1,
            )
        except RuntimeError as error:
            assert str(error) == "simulated interruption"
        else:
            raise AssertionError("Expected simulated generation interruption")

        with factory() as session:
            assert len(session.scalars(select(Lesson)).all()) == 2

        cache_files = list((tmp_path / "lessons").rglob("*.json"))
        assert len(cache_files) == 1

        generator = FakeLessonGenerator()
        seeder = LessonSeeder(
            generator=generator,
            repository=repository,
            mapper=LessonMapper(),
            cache=cache,
            model_name="test-model",
            reasoning_effort="low",
        )
        summary = seeder.run(
            catalog=category_catalog,
            languages=["en"],
            scenarios_per_category=3,
            batch_size=2,
            workers=1,
        )
        assert summary.batches == summary.total_batches == 6
        assert summary.generated == 9
        assert summary.created == 7
        assert summary.skipped == 2
        assert generator.calls == 5

        with factory() as session:
            assert len(session.scalars(select(Lesson)).all()) == 9

        cached_summary = seeder.run(
            catalog=category_catalog,
            languages=["en"],
            scenarios_per_category=3,
            batch_size=2,
            workers=1,
        )
        assert cached_summary.skipped == 9
        assert generator.calls == 5
    finally:
        engine.dispose()


def test_dry_run_caches_batches_without_database_writes(tmp_path):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    repository = LessonRepository(factory)
    cache = LessonGenerationCache(tmp_path / "lessons")
    category_catalog = {
        "categories": [{
            "id": "community",
            "en": "Community services",
            "impacts": [0, 0, 1],
        }]
    }
    seeder = LessonSeeder(
        generator=FakeLessonGenerator(),
        repository=repository,
        mapper=LessonMapper(),
        cache=cache,
        model_name="test-model",
        reasoning_effort="low",
    )

    try:
        summary = seeder.run(
            catalog=category_catalog,
            languages=["en"],
            scenarios_per_category=1,
            batch_size=1,
            dry_run=True,
            workers=1,
        )

        assert summary.batches == 3
        assert len(list((tmp_path / "lessons").rglob("*.json"))) == 3
        with factory() as session:
            assert session.scalar(select(Lesson)) is None
    finally:
        engine.dispose()


def test_concurrent_batches_commit_before_other_requests_finish(tmp_path):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    second_started = threading.Event()
    first_committed = threading.Event()

    class ConcurrentGenerator:
        def generate_batch(self, category, language_code, difficulty, scenario_numbers):
            number = scenario_numbers[0]
            if number == 1:
                assert second_started.wait(5), "Second request did not start concurrently"
            else:
                second_started.set()
                assert first_committed.wait(5), "First batch was not committed while this request was running"
            lesson = GeneratedLesson.model_validate({**make_lesson().model_dump(), "scenario_number": number})
            return GenerationResult([lesson], f"response-{number}", "test-model", "low")

    class SignalingRepository(LessonRepository):
        def persist_batch(self, records, force=False):
            result = super().persist_batch(records, force=force)
            if records[0].key.endswith("-001"):
                first_committed.set()
            return result

    generator = ConcurrentGenerator()
    seeder = LessonSeeder(
        generator=generator,
        repository=SignalingRepository(factory),
        mapper=LessonMapper(),
        cache=LessonGenerationCache(tmp_path / "lessons"),
        model_name="test-model",
        reasoning_effort="low",
    )
    catalog = {"categories": [{"id": "community", "en": "Community services", "impacts": [0, 0, 1]}]}
    try:
        summary = seeder.run(catalog, ["en"], scenarios_per_category=2, batch_size=1, max_batches=2, workers=2)
        assert summary.batches == 2
        assert summary.created == 2
        assert len(list((tmp_path / "lessons").rglob("*.json"))) == 2
        with factory() as session:
            assert len(session.scalars(select(Lesson)).all()) == 2
    finally:
        engine.dispose()


def test_concurrent_failure_commits_other_inflight_batches_and_stops_scheduling(tmp_path, monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    both_started = threading.Barrier(2, timeout=5)
    failure_observed = threading.Event()
    monkeypatch.setattr("backend.scripts.seed_lessons.logger.exception", lambda *args: failure_observed.set())

    class FailingGenerator:
        def __init__(self):
            self.calls = []
            self.lock = threading.Lock()

        def generate_batch(self, category, language_code, difficulty, scenario_numbers):
            with self.lock:
                self.calls.append(scenario_numbers[0])
            both_started.wait()
            if scenario_numbers[0] == 1:
                raise RuntimeError("simulated failure")
            assert failure_observed.wait(5), "Failed batch was not observed"
            lesson = GeneratedLesson.model_validate({**make_lesson().model_dump(), "scenario_number": 2})
            return GenerationResult([lesson], "response-2", "test-model", "low")

    generator = FailingGenerator()
    seeder = LessonSeeder(
        generator=generator,
        repository=LessonRepository(factory),
        mapper=LessonMapper(),
        cache=LessonGenerationCache(tmp_path / "lessons"),
        model_name="test-model",
        reasoning_effort="low",
    )
    catalog = {"categories": [{"id": "community", "en": "Community services", "impacts": [0, 0, 1]}]}
    try:
        with pytest.raises(RuntimeError, match="simulated failure"):
            seeder.run(catalog, ["en"], scenarios_per_category=3, batch_size=1, workers=2)
        assert sorted(generator.calls) == [1, 2]
        assert len(list((tmp_path / "lessons").rglob("*.json"))) == 1
        with factory() as session:
            lessons = session.scalars(select(Lesson)).all()
            assert [lesson.key for lesson in lessons] == ["community-easy-002"]
    finally:
        engine.dispose()


def test_invalid_worker_count_rejected_before_generation(tmp_path):
    generator = FakeLessonGenerator()
    seeder = LessonSeeder(
        generator=generator,
        repository=LessonRepository(None),
        mapper=LessonMapper(),
        cache=LessonGenerationCache(tmp_path / "lessons"),
        model_name="test-model",
        reasoning_effort="low",
    )
    catalog = {"categories": [{"id": "community", "en": "Community services", "impacts": [0, 0, 1]}]}
    for workers in (0, 17):
        with pytest.raises(ValueError, match="Workers must be between 1 and 16"):
            seeder.run(catalog, ["en"], workers=workers)
    assert generator.calls == 0


def test_database_failure_keeps_cache_for_retry(tmp_path):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    class FailingRepository(LessonRepository):
        def persist_batch(self, records, force=False):
            raise RuntimeError("database unavailable")

    generator = FakeLessonGenerator()
    cache = LessonGenerationCache(tmp_path / "lessons")
    catalog = {"categories": [{"id": "community", "en": "Community services", "impacts": [0, 0, 1]}]}
    seeder = LessonSeeder(generator, FailingRepository(factory), LessonMapper(), cache, "test-model", "low")
    try:
        with pytest.raises(RuntimeError, match="database unavailable"):
            seeder.run(catalog, ["en"], scenarios_per_category=1, max_batches=1, workers=1)
        assert generator.calls == 1
        assert len(list((tmp_path / "lessons").rglob("*.json"))) == 1

        seeder.repository = LessonRepository(factory)
        summary = seeder.run(catalog, ["en"], scenarios_per_category=1, max_batches=1, workers=1)
        assert summary.created == 1
        assert generator.calls == 1
        with factory() as session:
            assert session.scalar(select(Lesson)) is not None
    finally:
        engine.dispose()


def test_application_startup_creates_schema_without_seeding(monkeypatch):
    calls = []
    monkeypatch.setattr(
        app_module.Base.metadata,
        "create_all",
        lambda engine: calls.append(engine),
    )

    async def run_lifespan():
        async with app_module.lifespan(app_module.app):
            pass

    asyncio.run(run_lifespan())
    assert calls == [app_module.engine]


def test_lesson_seeder_cli_requires_manual_wrapper():
    root = Path(__file__).resolve().parents[1]
    environment = os.environ.copy()
    environment.pop("EUDAPOLIS_SEED_WRAPPER", None)
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "backend.scripts.seed_lessons",
            "--scenarios",
            "1",
        ],
        cwd=root,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
    assert "Run lesson seeding with ./seed_data.sh." in result.stderr
