import asyncio
import importlib
import json
import os
import subprocess
import sys
import threading
from pathlib import Path

import pytest
from dotenv import load_dotenv
from litellm.types.llms.openai import ResponsesAPIResponse
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from backend import main as app_module
from backend.models.base import Base
from backend.models.lesson import Lesson
from backend.scripts import seed_lessons as lesson_seeder
from backend.scripts.seed_lessons import (
    GeneratedLesson,
    GenerationResult,
    LessonBatch,
    LessonGenerationCache,
    LessonMapper,
    LessonRepository,
    LessonSeeder,
    build_argument_parser,
    update_lesson_cache_file,
    _category_context,
)
from backend.utils.catalog import load_catalog


@pytest.mark.parametrize(
    ("environment_database", "expected_database"),
    [
        ("sqlite:///environment.sqlite", "sqlite:///environment.sqlite"),
        (None, "sqlite:///dotenv.sqlite"),
    ],
)
def test_settings_respect_database_url_environment(
    monkeypatch, tmp_path, environment_database, expected_database
):
    dotenv_path = tmp_path / ".env"
    dotenv_path.write_text(
        "DATABASE_URL=sqlite:///dotenv.sqlite\nOPENAI_API_KEY=dotenv-test-key\n",
        encoding="utf-8",
    )
    if environment_database is None:
        monkeypatch.delenv("DATABASE_URL", raising=False)
    else:
        monkeypatch.setenv("DATABASE_URL", environment_database)
    monkeypatch.delenv("OPEN_AI_KEY", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "environment-test-key")
    monkeypatch.setenv("OPENAI_REASONING_EFFORT", "medium")
    monkeypatch.setenv("OPENAI_TIMEOUT", "1")
    monkeypatch.setenv("OPENAI_RETRIES", "0")
    monkeypatch.setattr(
        lesson_seeder, "load_dotenv", lambda **kwargs: load_dotenv(dotenv_path, **kwargs)
    )

    settings = lesson_seeder.Settings.from_env()

    assert settings.database_url == expected_database
    assert settings.openai_api_key == "environment-test-key"


def test_default_openai_timeout_allows_long_lesson_batches(monkeypatch):
    monkeypatch.setattr(lesson_seeder, "load_dotenv", lambda **kwargs: None)
    monkeypatch.setenv("OPENAI_API_KEY", "test-api-key")
    monkeypatch.delenv("OPEN_AI_KEY", raising=False)
    monkeypatch.delenv("OPENAI_TIMEOUT", raising=False)

    settings = lesson_seeder.Settings.from_env(require_database=False)

    assert settings.openai_timeout == 300


def test_lesson_prompt_renders_world_setting_and_schema_contract():
    renderer = lesson_seeder.LessonPromptRenderer(lesson_seeder.PROMPT_DIR)
    system_prompt, user_prompt = renderer.render({"scenario_numbers": [1, 2]})

    assert "Eudapolis is the name of the world, not a city" in system_prompt
    assert "Do not call Eudapolis a city" in system_prompt
    assert "Never invent fictional city names" in system_prompt
    assert "exactly two different multiple-choice questions" in system_prompt
    assert "exactly four distinct" in system_prompt
    assert "Generate exactly 2 lessons" in user_prompt


def test_changing_system_prompt_changes_cache_fingerprint(tmp_path):
    for name in ("system.j2", "user.j2"):
        (tmp_path / name).write_bytes((lesson_seeder.PROMPT_DIR / name).read_bytes())
    original = lesson_seeder.LessonPromptRenderer(tmp_path)
    system_template = tmp_path / "system.j2"
    system_template.write_text(
        system_template.read_text(encoding="utf-8") + "\nAdditional instruction.\n",
        encoding="utf-8",
    )

    updated = lesson_seeder.LessonPromptRenderer(tmp_path)

    assert original.prompt_hash != updated.prompt_hash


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


@pytest.mark.parametrize("field", ["learning_objectives", "facts", "constraints"])
def test_generated_lessons_reject_blank_list_items(field):
    lesson_data = make_lesson().model_dump()
    if field == "constraints":
        lesson_data["scenario"][field][0] = "   "
    else:
        lesson_data[field][0] = "   "
    lesson = GeneratedLesson.model_validate(lesson_data)

    with pytest.raises(ValueError, match="must not be empty"):
        lesson_seeder.LessonValidator.validate(lesson, 1)


def test_generated_lessons_reject_duplicate_constraints():
    lesson_data = make_lesson().model_dump()
    lesson_data["scenario"]["constraints"][1] = "LAND IS LIMITED!"
    lesson = GeneratedLesson.model_validate(lesson_data)

    with pytest.raises(ValueError, match="Duplicate constraints"):
        lesson_seeder.LessonValidator.validate(lesson, 1)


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
        prompt_hash="test-prompt-hash",
        publish=False,
    )


def test_category_context_matches_catalog_without_exposing_gameplay_values():
    catalog = load_catalog()
    for category in catalog["categories"]:
        context = _category_context(category, catalog)
        expected = [building for building in catalog["buildings"] if building["category"] == category["id"]]
        assert context["buildings"] == [
            {"id": building["id"], "en": building["en"], "vi": building["vi"]}
            for building in expected
        ]
        assert "buildings" not in category


def test_generator_renders_localized_catalog_context_without_game_mechanics(monkeypatch):
    requests = []

    def responses(**kwargs):
        requests.append(kwargs)
        return ResponsesAPIResponse(
            id="test-response",
            created_at=1,
            status="completed",
            output=[{
                "type": "message",
                "content": [{
                    "type": "output_text",
                    "text": lesson_seeder.GeneratedLessonBatch(lessons=[make_lesson()]).model_dump_json(),
                }],
            }],
        )

    monkeypatch.setattr(lesson_seeder.litellm, "responses", responses)
    settings = lesson_seeder.Settings(
        openai_api_key="test-key",
        openai_model="test-model",
        reasoning_effort="low",
        openai_timeout=1,
        openai_retries=0,
        database_url=None,
        prompt_dir=lesson_seeder.PROMPT_DIR,
        openai_max_output_tokens=32000,
    )
    generator = lesson_seeder.LiteLLMLessonGenerator(settings)
    catalog = lesson_seeder.CatalogLoader(lesson_seeder.CATALOG_PATH).load()

    for category in catalog["categories"]:
        context = _category_context(category, catalog)
        for language in ("en", "vi"):
            result = generator.generate_batch(context, language, "easy", [1])
            request = requests[-1]
            user_prompt = request["input"][1]["content"]
            payload = json.loads(user_prompt.split("```json\n", 1)[1].split("\n```", 1)[0])

            assert payload["category"] == {
                "id": category["id"],
                "name": category[language],
                "tradeoff": category["tradeoffs"][language],
                "available_buildings": [
                    {"id": building["id"], "name": building[language]}
                    for building in catalog["buildings"]
                    if building["category"] == category["id"]
                ],
            }
            assert payload["questions_per_lesson"] == 2
            assert payload["options_per_question"] == 4
            assert payload["scenario_blueprints"][0]["scenario_number"] == 1
            assert request["text_format"] is lesson_seeder.GeneratedLessonBatch
            assert request["api_key"] == "test-key"
            assert request["timeout"] == 1
            assert request["max_retries"] == 0
            assert request["reasoning"] == {"effort": "low"}
            assert request["max_output_tokens"] == 32000
            assert result.lessons[0].scenario_number == 1


def test_non_openai_provider_uses_its_own_credentials(monkeypatch):
    monkeypatch.setattr(lesson_seeder, "load_dotenv", lambda **kwargs: None)
    monkeypatch.setenv("OPENAI_API_KEY", "unrelated-openai-key")
    monkeypatch.delenv("OPEN_AI_KEY", raising=False)
    settings = lesson_seeder.Settings.from_env(
        model_override="anthropic/claude-test", require_database=False
    )
    requests = []

    def responses(**kwargs):
        requests.append(kwargs)
        return ResponsesAPIResponse(
            id="test-response", created_at=1, status="completed",
            output=[{"type": "message", "content": [{
                "type": "output_text",
                "text": lesson_seeder.GeneratedLessonBatch(lessons=[make_lesson()]).model_dump_json(),
            }]}],
        )

    monkeypatch.setattr(lesson_seeder.litellm, "responses", responses)
    catalog = lesson_seeder.CatalogLoader(lesson_seeder.CATALOG_PATH).load()
    result = lesson_seeder.LiteLLMLessonGenerator(settings).generate_batch(
        _category_context(catalog["categories"][0], catalog), "en", "easy", [1]
    )

    assert requests[0]["api_key"] is None
    assert result.model_name == "anthropic/claude-test"
    record = LessonMapper().to_entity(
        draft=make_lesson(), category={"id": "community", "en": "Community services", "impacts": [0, 0, 1]},
        language_code="en", difficulty="easy", sort_order=0,
        model_name=result.model_name, response_id=result.response_id,
        prompt_hash=result.prompt_hash, publish=False,
    )
    assert record.metadata_json["generator"]["provider"] == "anthropic"


def test_non_openai_model_does_not_require_openai_credentials(monkeypatch):
    monkeypatch.setattr(lesson_seeder, "load_dotenv", lambda **kwargs: None)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPEN_AI_KEY", raising=False)
    settings = lesson_seeder.Settings.from_env(
        model_override="anthropic/claude-test", require_database=False
    )
    assert settings.openai_api_key == ""


def test_generator_uses_litellm_schema_transformation(monkeypatch):
    responses_module = importlib.import_module("litellm.responses.main")
    calls = []

    def handle_response(**kwargs):
        calls.append(kwargs)
        return ResponsesAPIResponse(
            id="test-response", created_at=1, status="completed",
            output=[{"type": "message", "content": [{
                "type": "output_text",
                "text": lesson_seeder.GeneratedLessonBatch(lessons=[make_lesson()]).model_dump_json(),
            }]}],
        )

    monkeypatch.setattr(responses_module.base_llm_http_handler, "response_api_handler", handle_response)
    settings = lesson_seeder.Settings(
        openai_api_key="test-key", openai_model=lesson_seeder.DEFAULT_MODEL, reasoning_effort="low",
        openai_timeout=1, openai_retries=0, database_url=None,
        prompt_dir=lesson_seeder.PROMPT_DIR, openai_max_output_tokens=32000,
    )
    catalog = lesson_seeder.CatalogLoader(lesson_seeder.CATALOG_PATH).load()
    result = lesson_seeder.LiteLLMLessonGenerator(settings).generate_batch(
        _category_context(catalog["categories"][0], catalog), "en", "easy", [1]
    )

    assert result.lessons[0].scenario_number == 1
    assert calls[0]["custom_llm_provider"] == "openai"
    output_format = calls[0]["response_api_optional_request_params"]["text"]["format"]
    assert output_format["name"] == "GeneratedLessonBatch"
    assert output_format["strict"] is True
    assert "lessons" in output_format["schema"]["properties"]


@pytest.mark.parametrize(
    ("status", "text", "message"),
    [
        ("incomplete", "{}", "did not complete"),
        ("completed", "", "no structured output"),
        ("completed", "not json", "invalid structured output"),
        ("completed", '{"lessons":[]}', "invalid structured output"),
    ],
)
def test_generator_rejects_invalid_responses(monkeypatch, status, text, message):
    settings = lesson_seeder.Settings(
        openai_api_key="test-key", openai_model="test-model", reasoning_effort="low",
        openai_timeout=1, openai_retries=0, database_url=None,
        prompt_dir=lesson_seeder.PROMPT_DIR, openai_max_output_tokens=32000,
    )
    monkeypatch.setattr(lesson_seeder.litellm, "responses", lambda **kwargs: ResponsesAPIResponse(
        id="bad-response", created_at=1, status=status,
        output=[{"type": "message", "content": [{"type": "output_text", "text": text}]}],
    ))
    catalog = lesson_seeder.CatalogLoader(lesson_seeder.CATALOG_PATH).load()

    with pytest.raises(lesson_seeder.LessonGenerationError, match=message):
        lesson_seeder.LiteLLMLessonGenerator(settings).generate_batch(
            _category_context(catalog["categories"][0], catalog), "en", "easy", [1]
        )


@pytest.mark.parametrize(
    ("status_code", "attempts"),
    [(None, 3), (408, 3), (409, 3), (429, 3), (503, 3), (400, 1)],
)
def test_generator_retries_only_transient_provider_errors(monkeypatch, status_code, attempts):
    settings = lesson_seeder.Settings(
        openai_api_key="test-key", openai_model="test-model", reasoning_effort="low",
        openai_timeout=1, openai_retries=2, database_url=None,
        prompt_dir=lesson_seeder.PROMPT_DIR, openai_max_output_tokens=32000,
    )
    calls = []

    def responses(**kwargs):
        calls.append(kwargs)
        if status_code is None:
            raise lesson_seeder.litellm.Timeout(
                message="test timeout", llm_provider="openai", model="test-model"
            )
        raise lesson_seeder.litellm.APIError(
            status_code=status_code, message="test failure", llm_provider="openai", model="test-model"
        )

    monkeypatch.setattr(lesson_seeder.litellm, "responses", responses)
    monkeypatch.setattr(lesson_seeder.time, "sleep", lambda delay: None)
    catalog = lesson_seeder.CatalogLoader(lesson_seeder.CATALOG_PATH).load()
    error_type = lesson_seeder.LessonGenerationError if attempts > 1 else lesson_seeder.litellm.APIError
    with pytest.raises(error_type):
        lesson_seeder.LiteLLMLessonGenerator(settings).generate_batch(
            _category_context(catalog["categories"][0], catalog), "en", "easy", [1]
        )
    assert len(calls) == attempts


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


@pytest.mark.parametrize("status", ["draft", "published", "archived"])
def test_repository_updates_ai_lessons_when_forced(status):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    repository = LessonRepository(factory)
    try:
        initial = make_record()
        initial.status = status
        assert repository.persist_batch([initial]).created == 1
        original_id = initial.id

        updated_record = make_record("Updated community planning")
        updated_record.status = "published"
        assert repository.persist_batch([updated_record]).skipped == 1
        updated = repository.persist_batch([updated_record], force=True)
        assert updated.updated == 1 and updated.created == 0

        with factory() as session:
            lesson = session.scalar(select(Lesson))
            assert lesson is not None
            assert lesson.id == original_id
            assert lesson.title == "Updated community planning"
            assert lesson.status == "published"
    finally:
        engine.dispose()


@pytest.mark.parametrize("creator_type", ["human", "system"])
def test_repository_never_overwrites_non_ai_lessons(creator_type):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    repository = LessonRepository(factory)
    try:
        original = make_record("Authored title")
        original.creator_type = creator_type
        assert repository.persist_batch([original]).created == 1
        skipped = repository.persist_batch([make_record("Do not replace")], force=True)
        assert skipped.skipped == 1
        with factory() as session:
            lesson = session.scalar(select(Lesson))
            assert lesson is not None
            assert lesson.title == "Authored title"
            assert lesson.creator_type == creator_type
    finally:
        engine.dispose()


class FakeLessonGenerator:
    def __init__(self, fail_on_call=None):
        self.calls = 0
        self.fail_on_call = fail_on_call
        self.categories = []
        self.prompt_hash = "test-prompt-hash"

    def generate_batch(self, category, language_code, difficulty, scenario_numbers):
        self.calls += 1
        self.categories.append(category)
        if self.calls == self.fail_on_call:
            raise RuntimeError("simulated interruption")
        lessons = []
        for scenario_number in scenario_numbers:
            draft = make_lesson(f"Community planning {scenario_number}")
            lessons.append(GeneratedLesson.model_validate({
                **draft.model_dump(),
                "scenario_number": scenario_number,
            }))
        return GenerationResult(
            lessons=lessons,
            response_id=f"response-{self.calls}",
            model_name="test-model",
            reasoning_effort="low",
            prompt_hash="test-prompt-hash",
        )


def test_generation_receives_the_matching_catalog_buildings(tmp_path):
    catalog = load_catalog()
    generator = FakeLessonGenerator()
    seeder = LessonSeeder(
        generator=generator, repository=LessonRepository(None), mapper=LessonMapper(),
        cache=LessonGenerationCache(tmp_path / "lessons"), model_name="test-model",
        reasoning_effort="low",
    )
    seeder.run(catalog, ["en"], scenarios_per_category=1, batch_size=1,
               max_batches=1, dry_run=True, workers=1)
    category = catalog["categories"][0]
    assert generator.categories == [_category_context(category, catalog)]


def test_force_publish_updates_existing_published_lesson_from_cache(tmp_path):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    cache = LessonGenerationCache(tmp_path / "lessons")
    generator = FakeLessonGenerator()
    seeder = LessonSeeder(
        generator=generator,
        repository=LessonRepository(factory),
        mapper=LessonMapper(),
        cache=cache,
        model_name="test-model",
        reasoning_effort="low",
    )
    catalog = {"categories": [{
        "id": "community",
        "en": "Community services",
        "impacts": [0, 0, 1],
    }]}
    try:
        first = seeder.run(catalog, ["en"], scenarios_per_category=1, batch_size=1,
                           max_batches=1, publish=True, workers=1)
        assert first.created == 1
        with factory() as session:
            original = session.scalar(select(Lesson))
            assert original is not None
            original_id = original.id

        path = cache.batch_path("en", "easy", "community", [1])
        payload = json.loads(path.read_text(encoding="utf-8"))
        payload["lessons"][0]["title"] = "Updated cached lesson"
        payload["lessons"][0]["summary"] = "Updated cached lesson summary."
        path.write_text(json.dumps(payload), encoding="utf-8")

        second = seeder.run(catalog, ["en"], scenarios_per_category=1, batch_size=1,
                            max_batches=1, publish=True, force=True, workers=1)
        assert second.updated == 1 and second.created == 0 and second.skipped == 0
        assert generator.calls == 1
        with factory() as session:
            lessons = session.scalars(select(Lesson)).all()
            assert len(lessons) == 1
            assert lessons[0].id == original_id
            assert lessons[0].status == "published"
            assert lessons[0].title == "Updated cached lesson"
            assert lessons[0].content_json["summary"] == "Updated cached lesson summary."
    finally:
        engine.dispose()


def test_skip_catalog_check_reuses_cache_with_stale_catalog_and_prompt_hashes(tmp_path):
    cache = LessonGenerationCache(tmp_path / "lessons")
    generator = FakeLessonGenerator()
    seeder = LessonSeeder(
        generator=generator, repository=LessonRepository(None), mapper=LessonMapper(),
        cache=cache, model_name="test-model", reasoning_effort="low",
    )
    catalog = {"categories": [{
        "id": "community", "en": "Community services", "vi": "Dịch vụ cộng đồng",
        "impacts": [0, 0, 1],
    }]}
    cache.save(
        GenerationResult(
            lessons=[make_lesson()], response_id="stale-response",
            model_name="test-model", reasoning_effort="low",
            prompt_hash="old-prompt-hash",
        ),
        language_code="en", difficulty="easy", category_id="community",
        scenario_numbers=[1], catalog_hash="old-catalog-hash",
    )

    with pytest.raises(RuntimeError, match="Use --refresh-cache"):
        seeder.run(catalog, ["en"], scenarios_per_category=1, batch_size=1,
                   max_batches=1, dry_run=True, workers=1)
    summary = seeder.run(catalog, ["en"], scenarios_per_category=1, batch_size=1,
                         max_batches=1, dry_run=True, workers=1,
                         skip_catalog_check=True)
    assert summary.generated == 1
    assert generator.calls == 0


def test_skip_catalog_check_still_validates_cached_lesson_structure(tmp_path):
    cache = LessonGenerationCache(tmp_path / "lessons")
    cache_path = cache.batch_path("en", "easy", "community", [1])
    cache.save(
        GenerationResult(
            lessons=[make_lesson()],
            response_id="old-prompt-response",
            model_name="test-model",
            reasoning_effort="low",
            prompt_hash="old-prompt-hash",
        ),
        language_code="en",
        difficulty="easy",
        category_id="community",
        scenario_numbers=[1],
        catalog_hash="old-catalog-hash",
    )
    payload = json.loads(cache_path.read_text(encoding="utf-8"))
    payload["lessons"][0]["title"] = "bad"
    cache_path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(RuntimeError, match="Invalid lesson cache"):
        cache.load(
            language_code="en",
            difficulty="easy",
            category_id="community",
            scenario_numbers=[1],
            catalog_hash="new-catalog-hash",
            prompt_hash="new-prompt-hash",
            skip_catalog_check=True,
        )


def test_skip_catalog_check_is_available_but_not_allowed_for_update():
    args = build_argument_parser().parse_args(["--skip-catalog-check", "--force"])
    assert args.skip_catalog_check is True
    assert args.force is True


def test_seeder_reuses_cache_with_different_generation_settings(tmp_path):
    generator = FakeLessonGenerator()
    cache = LessonGenerationCache(tmp_path / "lessons")
    category = {
        "id": "community",
        "en": "Community services",
        "impacts": [0, 0, 1],
    }
    batch = LessonBatch(
        category=category,
        category_index=0,
        language_code="en",
        difficulty="easy",
        difficulty_index=0,
        scenario_numbers=[1],
    )
    cache.save(
        GenerationResult(
            lessons=[make_lesson()],
            response_id="cached-response",
            model_name="previous-model",
            reasoning_effort="low",
            prompt_hash="test-prompt-hash",
        ),
        language_code="en",
        difficulty="easy",
        category_id="community",
        scenario_numbers=[1],
        catalog_hash="catalog-hash",
    )
    seeder = LessonSeeder(
        generator=generator,
        repository=LessonRepository(None),
        mapper=LessonMapper(),
        cache=cache,
        model_name="current-model",
        reasoning_effort="high",
    )

    records = seeder._prepare_batch(
        batch,
        catalog_hash="catalog-hash",
        scenarios_per_category=1,
        category_count=1,
        publish=True,
        refresh_cache=False,
    )

    assert generator.calls == 0
    assert records[0].metadata_json["generator"]["model"] == "previous-model"
    assert records[0].metadata_json["generator"]["response_id"] == "cached-response"


def test_religion_batch_appends_to_legacy_lesson_orders(tmp_path):
    category = {"id": "religion", "en": "Faith and places of worship", "impacts": [1, 0, 3]}
    batch = LessonBatch(
        category=category, category_index=20, language_code="en", difficulty="easy",
        difficulty_index=0, scenario_numbers=[1],
    )
    seeder = LessonSeeder(
        generator=FakeLessonGenerator(), repository=LessonRepository(None),
        mapper=LessonMapper(), cache=LessonGenerationCache(tmp_path / "lessons"),
        model_name="test-model", reasoning_effort="low",
    )
    records = seeder._prepare_batch(
        batch, catalog_hash="catalog-hash", scenarios_per_category=30,
        category_count=21, publish=True, refresh_cache=False, religion_index=20,
    )
    assert records[0].key == "religion-easy-001"
    assert records[0].sort_order == 1800
    partial_records = seeder._prepare_batch(
        batch, catalog_hash="catalog-hash", scenarios_per_category=1,
        category_count=21, publish=True, refresh_cache=False, religion_index=20,
    )
    assert partial_records[0].sort_order == 1800


@pytest.mark.parametrize("batch_size", [2, 10])
def test_update_option_regenerates_only_the_requested_cache_file(tmp_path, batch_size):
    cache = LessonGenerationCache(tmp_path / "lessons")
    category = {
        "id": "community",
        "en": "Community services",
        "impacts": [0, 0, 1],
    }
    catalog = {"categories": [category]}
    scenario_numbers = list(range(1, batch_size + 1))
    target = cache.batch_path("en", "easy", "community", scenario_numbers)
    cache.save(
        GenerationResult(
            lessons=[
                GeneratedLesson.model_validate({**make_lesson().model_dump(), "scenario_number": number})
                for number in scenario_numbers
            ],
            response_id="old-response",
            model_name="previous-model",
            reasoning_effort="low",
            prompt_hash="test-prompt-hash",
        ),
        language_code="en",
        difficulty="easy",
        category_id="community",
        scenario_numbers=scenario_numbers,
        catalog_hash="old-catalog-hash",
    )

    class UpdatingGenerator:
        def __init__(self):
            self.calls = []

        def generate_batch(self, category, language_code, difficulty, scenario_numbers):
            self.calls.append((category, language_code, difficulty, scenario_numbers))
            lessons = [
                GeneratedLesson.model_validate({
                    **make_lesson(
                        "Updated community planning"
                        if number == 1
                        else f"Updated community planning {number}"
                    ).model_dump(),
                    "scenario_number": number,
                })
                for number in scenario_numbers
            ]
            return GenerationResult(
                lessons=lessons,
                response_id="new-response",
                model_name="gpt-6-luna",
                reasoning_effort="low",
                prompt_hash="test-prompt-hash",
            )

    generator = UpdatingGenerator()
    parsed_args = build_argument_parser().parse_args([
        "--model",
        "gpt-6-luna",
        "--update",
        str(target),
    ])
    assert parsed_args.model == "gpt-6-luna"
    assert parsed_args.update == target

    updated_path = update_lesson_cache_file(target, catalog, generator, cache)

    assert updated_path == target.resolve()
    assert len(generator.calls) == 1
    assert generator.calls[0][1:] == ("en", "easy", scenario_numbers)
    updated = cache.load(
        language_code="en",
        difficulty="easy",
        category_id="community",
        scenario_numbers=scenario_numbers,
        catalog_hash=json.loads(target.read_text(encoding="utf-8"))["catalog_hash"],
        prompt_hash="test-prompt-hash",
    )
    assert updated is not None
    assert updated.model_name == "gpt-6-luna"
    assert updated.response_id == "new-response"
    assert updated.lessons[0].title == "Updated community planning"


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
            return GenerationResult(
                [lesson], f"response-{number}", "test-model", "low", "test-prompt-hash"
            )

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
            return GenerationResult(
                [lesson], "response-2", "test-model", "low", "test-prompt-hash"
            )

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
