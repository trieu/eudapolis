from contextlib import asynccontextmanager
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess

import pytest
from fastapi.testclient import TestClient
from fastapi import HTTPException
from starlette.requests import Request
from sqlalchemy import create_engine, event, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.utils.database import get_db
from backend.config import config
from backend.api_routers import auth_api as auth_router
from backend.utils import redis_utils
from backend.utils.catalog import (
    DIFFICULTIES,
    SCENARIOS_PER_CATEGORY,
    generate_lessons,
    load_catalog,
    validate_catalog,
)
from backend.utils.accounts import seed_dev_account, verify_password
from backend.main import app
from backend import main as app_module
from backend.models.base import Base
from backend.models.building import Building
from backend.models.demographics_data import DemographicsData
from backend.models.economics_data import EconomicsData
from backend.models.lesson import Lesson
from backend.models.simulation_rule import SimulationRule
from backend.models.simulation_run import SimulationRun
from backend.models.user_profile import UserProfile
from backend.models.weather_data import WeatherData
from backend.scripts.reset_dev_database import reset_database
from backend.scripts.seed import seed_database
from backend.simulation.simulation import (
    GRID_CELL_SIZE, GRID_HEIGHT, GRID_WIDTH, RIVER, CityInput, CitySimulation,
)
from backend.services.simulation_inputs import SimulationInputs
from backend.utils.media_generation import ImageGenerationError


@pytest.fixture
def baseline_simulation_inputs(monkeypatch):
    def select_baseline(db):
        return SimulationInputs(
            demographics=db.scalars(select(DemographicsData).where(DemographicsData.name == "baseline_historical")).one(),
            economics=db.scalars(select(EconomicsData).where(EconomicsData.name == "baseline")).one(),
            weather=db.scalars(select(WeatherData).where(WeatherData.name == "baseline")).one(),
        )
    monkeypatch.setattr("backend.api_routers.simulation_api.select_random_inputs", select_baseline)


def seed_test_lessons(db):
    catalog = load_catalog()
    records = []
    for language in ("en", "vi"):
        for item in generate_lessons(catalog, language):
            questions = []
            answer_questions = []
            for source_question in item["questions"]:
                option_ids = ("a", "b", "c")
                options = [
                    {"id": option_id, "text": source_option["text"]}
                    for option_id, source_option in zip(
                        option_ids,
                        source_question["options"],
                    )
                ]
                correct_index = next(
                    index for index, option in enumerate(source_question["options"])
                    if option["score"] == 3
                )
                question_id = source_question["id"]
                questions.append({
                    "id": question_id,
                    "prompt": source_question["prompt"],
                    "options": options,
                })
                answer_questions.append({
                    "id": question_id,
                    "correct_option_id": option_ids[correct_index],
                    "option_feedback": {
                        option_id: source_option["feedback"]
                        for option_id, source_option in zip(
                            option_ids,
                            source_question["options"],
                        )
                    },
                    "correct_answer_score": 3,
                })
            content = {
                "id": item["id"],
                "subject": item["subject"],
                "facts": item["facts"],
                "questions": questions,
            }
            records.append(Lesson(
                key=item["id"],
                language_code=language,
                title=item["title"],
                difficulty=item["difficulty"],
                creator_type="human",
                impact_scores=item["impact_scores"],
                content_json=content,
                answer_key_json={"questions": answer_questions},
                metadata_json={"unlock_category_id": item["id"].rsplit("-", 2)[0]},
                status="published",
                sort_order=item["sort_order"],
            ))
    db.add_all(records)
    db.commit()


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setattr(
        "backend.simulation.simulation._choose_demographic_event",
        lambda profiles: next(profile for profile in profiles if profile.name == "baseline_historical"),
    )
    monkeypatch.setattr(
        "backend.simulation.simulation._choose_economic_event",
        lambda profiles: next(profile for profile in profiles if profile.name == "baseline"),
    )
    monkeypatch.setattr(
        "backend.simulation.simulation._choose_weather_profile",
        lambda profiles, _previous: next(profile for profile in profiles if profile.name == "baseline"),
    )
    app_module._auth_attempts.clear()
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as db:
        seed_database(db)
        seed_database(db)
        seed_test_lessons(db)

    def override_db():
        with factory() as db:
            yield db

    @asynccontextmanager
    async def no_startup(_app):
        yield

    old_lifespan = app.router.lifespan_context
    app.router.lifespan_context = no_startup
    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as client:
        yield client, factory
    app.dependency_overrides.clear()
    app.router.lifespan_context = old_lifespan
    engine.dispose()


@pytest.fixture
def api_without_infrastructure_penalties(api):
    """Isolate legacy building, weather, and demographic scoring formulas."""
    client, factory = api
    with factory() as db:
        for rule in db.scalars(select(SimulationRule)):
            rule.hyperparameters = {
                **rule.hyperparameters, "infrastructure_penalties": {},
            }
        db.commit()
    return client, factory


def get_all_content(client, language, page_size=500):
    """Fetch every page from the public content endpoint for tests."""
    content = None
    lessons = []
    total = 0
    for difficulty in DIFFICULTIES:
        first = client.get("/api/content", params={
            "language": language, "difficulty": difficulty,
            "page": 1, "page_size": page_size,
        })
        assert first.status_code == 200, first.text
        data = first.json()
        if content is None:
            content = data
        difficulty_total = data["total"]
        total += difficulty_total
        lessons.extend(data["lessons"])
        assert data["page"] == 1
        assert data["page_size"] == page_size
        assert data["offset"] == 0
        for page in range(2, (difficulty_total + page_size - 1) // page_size + 1):
            response = client.get("/api/content", params={
                "language": language, "difficulty": difficulty,
                "page": page, "page_size": page_size,
            })
            assert response.status_code == 200, response.text
            page_data = response.json()
            assert page_data["page"] == page
            assert page_data["page_size"] == page_size
            assert page_data["difficulty"] == difficulty
            assert page_data["total"] == difficulty_total
            assert page_data["offset"] == (page - 1) * page_size
            lessons.extend(page_data["lessons"])
    assert content is not None
    assert len(lessons) == total
    lessons.sort(key=lambda lesson: lesson["lessonIndex"])
    return {**content, "total": total, "lessons": lessons}


def city():
    return {"placements": [{"x": 1, "y": 0, "type": "home"},
                           {"x": 2, "y": 0, "type": "market"},
                           {"x": 3, "y": 0, "type": "park"},
                           {"x": 4, "y": 0, "type": "clinic"},
                           {"x": 5, "y": 0, "type": "bridge"},
                           {"x": 6, "y": 0, "type": "factory"},
                           {"x": 7, "y": 0, "type": "school"},
                           {"x": 8, "y": 0, "type": "hall"}],
            "mastery": {f"{key}-easy-001": 3 for key in
                        ("local_business", "industry_logistics", "transport_networks", "green_space", "healthcare",
                         "community_services", "education")}}


def save_city_for_simulation(client, payload, headers=None):
    """Persist the layout that simulation tests want the server to use."""
    client.get("/api/profile", headers=headers)
    current = client.get("/api/game-state", headers=headers).json()
    state = {
        "catalogVersion": "scenarios-v1",
        "placements": payload["placements"],
        "mastery": payload.get("mastery", {}),
        "lessonPath": payload.get("lesson_path", []),
        "energy": 0,
        "selectedBuilding": "home",
    }
    if payload.get("city_map_id"):
        state["cityMapId"] = payload["city_map_id"]
    response = client.put(
        "/api/game-state", headers=headers,
        json={"revision": current["revision"], "state": state},
    )
    assert response.status_code == 200, response.text
    return response.json()["revision"]


def test_simulation_run_can_generate_owned_result_media(
    api,
    baseline_simulation_inputs,
    monkeypatch,
):
    client, factory = api
    payload = city()
    save_city_for_simulation(client, payload)
    simulation_response = client.post("/api/simulation/run", json=payload)
    assert simulation_response.status_code == 200, simulation_response.text
    run_id = simulation_response.json()["run_id"]
    generation_calls = []

    class FakeSimulationMediaCreator:
        def __init__(self, *, language_code="en"):
            self.language_code = language_code

        def existing_media(self, run):
            return run.result.get("simulation_media")

        def generate(self, run):
            generation_calls.append(run.id)
            return type(
                "Artifact",
                (),
                {
                    "prompt": "result prompt",
                    "prompt_hash": "a" * 64,
                    "cache_key": "a" * 64,
                    "url": (
                        "/media-assets/simulated-assets/"
                        "simulation_test.png"
                    ),
                    "media_type": "image/png",
                    "model": "test-model",
                    "cache_hit": False,
                },
            )()

        def persist(self, db, run, artifact):
            media = {
                "url": artifact.url,
                "prompt": artifact.prompt,
                "prompt_hash": artifact.prompt_hash,
                "cache_key": artifact.cache_key,
                "cache_hit": artifact.cache_hit,
                "media_type": artifact.media_type,
            }
            run.result = {**run.result, "simulation_media": media}
            db.commit()
            return media

    monkeypatch.setattr(
        "backend.api_routers.simulation_api.SimulationMediaCreator",
        FakeSimulationMediaCreator,
    )

    response = client.post(
        f"/api/simulation/runs/{run_id}/media/generate",
        json={},
    )
    assert response.status_code == 200, response.text
    assert response.json()["prompt"] == "result prompt"
    assert generation_calls == [run_id]

    repeated = client.post(
        f"/api/simulation/runs/{run_id}/media/generate",
        json={},
    )
    assert repeated.status_code == 200
    assert repeated.json() == response.json()
    assert generation_calls == [run_id]


def test_simulation_run_media_generation_error_is_stable_bad_gateway(
    api,
    baseline_simulation_inputs,
    monkeypatch,
):
    client, factory = api
    save_city_for_simulation(client, city())
    simulation_response = client.post("/api/simulation/run", json=city())
    assert simulation_response.status_code == 200, simulation_response.text
    run_id = simulation_response.json()["run_id"]

    class FailingSimulationMediaCreator:
        def __init__(self, *, language_code="en"):
            self.language_code = language_code

        def existing_media(self, run):
            return None

        def generate(self, run):
            raise ImageGenerationError("provider secret details")

    monkeypatch.setattr(
        "backend.api_routers.simulation_api.SimulationMediaCreator",
        FailingSimulationMediaCreator,
    )

    response = client.post(
        f"/api/simulation/runs/{run_id}/media/generate",
        json={},
    )

    assert response.status_code == 502
    assert response.json() == {"detail": "Unable to generate simulation media"}


def test_seed_content_and_languages(api):
    client, factory = api
    catalog = load_catalog()
    building_count = len(catalog["buildings"])
    per_difficulty = len(catalog["categories"]) * SCENARIOS_PER_CATEGORY
    lesson_count = per_difficulty * len(DIFFICULTIES)
    assert {item["code"] for item in client.get("/api/languages").json()} == {"en", "vi"}
    for language in ("en", "vi"):
        content = get_all_content(client, language, page_size=500)
        assert content["total"] == lesson_count
        assert len(content["buildings"]) == building_count
        assert len(content["lessons"]) == lesson_count
        definitions = content["buildings"]
        assert list(definitions) == [item["id"] for item in catalog["buildings"]]
        for key in ("home", "data_center"):
            catalog_building = next(item for item in catalog["buildings"] if item["id"] == key)
            assert definitions[key]["impactScores"] == dict(zip(
                ("wellbeing", "wealth", "happiness"), catalog_building["impacts"]
            ))
        categories = {item["id"]: item for item in catalog["categories"]}
        for item in catalog["buildings"]:
            definition = definitions[item["id"]]
            category = categories[item["category"]]
            assert definition["name"] == item[language]
            assert definition["category"] == item["category"]
            assert definition["categoryLabel"] == category[language]
            assert definition["tradeoffs"] == category["tradeoffs"][language]
        assert Counter(lesson["difficulty"] for lesson in content["lessons"]) == {
            "easy": per_difficulty, "medium": per_difficulty, "hard": per_difficulty
        }
    assert client.get("/api/content", params={"language": "../en"}).status_code == 400
    with factory() as db:
        assert len(db.scalars(select(Building)).all()) == building_count
        assert len(db.scalars(select(Lesson)).all()) == 2 * lesson_count


def test_public_lesson_includes_primary_media_url(api):
    client, factory = api
    with factory() as db:
        lesson = db.scalar(
            select(Lesson).where(
                Lesson.language_code == "en",
                Lesson.status == "published",
                Lesson.difficulty == "easy",
            )
        )
        assert lesson is not None
        lesson.primary_media_url = "https://example.com/lesson.png"
        lesson.primary_video_url = "https://youtu.be/dQw4w9WgXcQ"
        lesson_key = lesson.key
        db.commit()

    response = client.get(
        "/api/content",
        params={"language": "en", "difficulty": "easy", "page_size": 500},
    )
    assert response.status_code == 200
    lesson_data = next(
        item for item in response.json()["lessons"] if item["id"] == lesson_key
    )
    assert lesson_data["primaryMediaUrl"] == "https://example.com/lesson.png"
    assert (
        lesson_data["primaryVideoUrl"]
        == "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
    )


def test_building_educational_content_is_localized_and_does_not_change_simulation(
    api, baseline_simulation_inputs, monkeypatch
):
    client, factory = api
    body = {"placements": [{"x": 1, "y": 0, "type": "home"}]}
    monkeypatch.setattr(
        "backend.simulation.simulation._sample_weather_disaster_years",
        lambda *_args, **_kwargs: [],
    )
    before = client.post("/api/simulation/metrics", json=body)
    assert before.status_code == 200
    save_city_for_simulation(client, body)
    original_run = client.post("/api/simulation/run", json=body)
    assert original_run.status_code == 200
    with factory() as db:
        building = db.get(Building, "home")
        building.activity_log = {"en": ["Rest"], "vi": ["Nghỉ ngơi"]}
        building.history = {"events": [
            {"date": "1900", "description": {"en": "Opened", "vi": "Khai trương"}, "source": "Archive"},
            {"date": "1901", "description": {"en": "Extended"}, "source": "Register"},
        ]}
        db.commit()
        seed_database(db)
    english = client.get("/api/content", params={"language": "en"}).json()["buildings"]["home"]
    vietnamese = client.get("/api/content", params={"language": "vi"}).json()["buildings"]["home"]
    assert english["activities"] == ["Rest"]
    assert vietnamese["activities"] == ["Nghỉ ngơi"]
    assert [event["description"] for event in english["history"]] == ["Opened", "Extended"]
    assert vietnamese["history"] == [{"date": "1900", "description": "Khai trương", "source": "Archive"}]
    assert client.post("/api/simulation/metrics", json=body).json() == before.json()
    save_city_for_simulation(client, body)
    run = client.post("/api/simulation/run", json=body)
    assert run.status_code == 200
    assert run.json()["initial_metrics"] == before.json()
    assert run.json()["timeline"] == original_run.json()["timeline"]
    assert run.json()["summary"] == original_run.json()["summary"]


def test_mapped_simulation_persists_world_model_snapshots_and_run_link(
    api, baseline_simulation_inputs, monkeypatch
):
    from backend.models.city_map import CityMap
    from backend.models.environment_data import EnvironmentData
    from backend.models.governance_data import GovernanceData
    from backend.models.infrastructure_data import InfrastructureData
    from backend.models.world_state import WorldState
    from backend.services.world_baseline import seed_world_baseline

    monkeypatch.setattr(
        "backend.simulation.simulation._sample_weather_disaster_years",
        lambda *_args, **_kwargs: [],
    )
    timeline = CitySimulation.timeline

    def timeline_with_changed_market(engine):
        result = timeline(engine)
        engine.metrics_calculator.set_market_conditions(2, 10)
        return result

    monkeypatch.setattr(CitySimulation, "timeline", timeline_with_changed_market)
    client, factory = api
    with factory() as db:
        city_map = CityMap(
            name="World Model simulation",
            metadata_json={"grid": {
                "width": 15,
                "height": 12,
                "cell_size": 1.18,
                "river": [14] * 12,
            }},
        )
        db.add(city_map)
        db.flush()
        seed_world_baseline(db, city_map)
        db.commit()
        map_id = city_map.id

    headers = {"X-City-Map": map_id}
    payload = {
        "city_map_id": map_id,
        "placements": [{"x": 1, "y": 0, "type": "home"}],
    }
    save_city_for_simulation(client, payload, headers=headers)
    before = client.post("/api/simulation/metrics", headers=headers, json=payload)
    assert before.status_code == 200, before.text
    with factory() as db:
        infrastructure = db.scalar(select(InfrastructureData).where(
            InfrastructureData.map_id == map_id,
            InfrastructureData.state_version == 1,
        ))
        infrastructure.infrastructure_state = {"base_housing_units": 40}
        db.commit()
    after = client.post("/api/simulation/metrics", headers=headers, json=payload)
    assert after.status_code == 200, after.text
    assert (
        after.json()["housing"]["housing_units"]
        - before.json()["housing"]["housing_units"]
    ) == 40
    response = client.post("/api/simulation/run", headers=headers, json=payload)
    assert response.status_code == 200, response.text
    assert (
        response.json()["city_context"]["world_model"][
            "active_relationship_count"
        ]
        == 50
    )

    world_model = response.json()["world_model"]
    assert response.json()["initial_metrics"]["housing"]["housing_units"] >= 40
    with factory() as db:
        input_state = db.get(WorldState, world_model["input_world_state_id"])
        output_state = db.get(WorldState, world_model["output_world_state_id"])
        assert input_state is not None
        assert output_state is not None
        assert input_state.profile_id == output_state.profile_id
        assert input_state.metadata_json["simulation_run_id"] == response.json()["run_id"]
        assert output_state.metadata_json["simulation_run_id"] == response.json()["run_id"]
        assert len(
            output_state.metadata_json["evaluated_relationship_ids"]
        ) == 50
        assert input_state.joint_state["indicators"]["wellbeing"] == (
            response.json()["initial_metrics"]["wb"]
        )
        assert input_state.joint_state["domains"]["infrastructure"][
            "infrastructure_state"
        ]["housing"] == response.json()["initial_metrics"]["housing"]
        assert output_state.joint_state["simulation_year"] == world_model["output_year"]
        assert output_state.joint_state["domains"]["demographics"]["state"] == (
            response.json()["annual_history"][-1]["demographics"]
        )
        assert output_state.joint_state["domains"]["economics"]["state"] == (
            response.json()["annual_history"][-1]["economy"]
        )
        original_hash = input_state.source_hash
        original_output_id = output_state.id
        original_output_year = output_state.simulation_year
        assert input_state.joint_state["domains"]["infrastructure"][
            "infrastructure_state"
        ]["base_housing_units"] == 40
        assert len(db.scalars(
            select(InfrastructureData).where(InfrastructureData.map_id == map_id)
        ).all()) == 3
        assert len(db.scalars(
            select(EnvironmentData).where(EnvironmentData.map_id == map_id)
        ).all()) == 3
        assert len(db.scalars(
            select(GovernanceData).where(GovernanceData.map_id == map_id)
        ).all()) == 3

    repeat = client.post("/api/simulation/run", headers=headers, json=payload)
    assert repeat.status_code == 200, repeat.text
    with factory() as db:
        repeated_state = db.get(
            WorldState, repeat.json()["world_model"]["input_world_state_id"]
        )
        assert repeated_state.simulation_year == original_output_year
        assert (
            repeated_state.metadata_json["source_world_state_id"]
            == original_output_id
        )
        assert repeated_state.source_hash != original_hash
        repeated_hash = repeated_state.source_hash
        home = db.get(Building, "home")
        home.metadata_json = {**home.metadata_json, "provenance": "changed"}
        db.commit()
    changed = client.post("/api/simulation/run", headers=headers, json=payload)
    assert changed.status_code == 200, changed.text
    with factory() as db:
        changed_state = db.get(
            WorldState, changed.json()["world_model"]["input_world_state_id"]
        )
        assert changed_state.source_hash != repeated_hash


def test_world_model_failure_rolls_back_mapped_run(api, monkeypatch):
    from backend.models.city_map import CityMap
    from backend.models.environment_data import EnvironmentData
    from backend.models.governance_data import GovernanceData
    from backend.models.infrastructure_data import InfrastructureData
    from backend.models.world_state import WorldState
    from backend.services.world_state_builder import WorldStateBuilder

    client, factory = api
    with factory() as db:
        city_map = CityMap(name="Rollback map", metadata_json={"grid": {
            "width": 15, "height": 12, "cell_size": 1.18, "river": [14] * 12,
        }})
        db.add(city_map)
        db.commit()
        map_id = city_map.id

    headers = {"X-City-Map": map_id}
    payload = {"city_map_id": map_id, "placements": [{"x": 1, "y": 0, "type": "home"}]}
    save_city_for_simulation(client, payload, headers=headers)

    def fail_events(*_args, **_kwargs):
        raise RuntimeError("event persistence failed")

    monkeypatch.setattr(WorldStateBuilder, "_persist_observed_events", fail_events)
    with pytest.raises(RuntimeError, match="event persistence failed"):
        client.post("/api/simulation/run", headers=headers, json=payload)

    with factory() as db:
        assert db.scalars(select(SimulationRun).where(
            SimulationRun.city_map_id == map_id
        )).all() == []
        for model in (InfrastructureData, EnvironmentData, GovernanceData, WorldState):
            assert db.scalars(select(model).where(model.map_id == map_id)).all() == []


def test_simulation_failure_rolls_back_new_map_baseline(api, monkeypatch):
    from backend.models.city_map import CityMap
    from backend.models.infrastructure_data import InfrastructureData
    from backend.services.city_maps import CityMapGrid
    from backend.services.simulation_runs import run_and_save_city_simulation

    client, factory = api
    with factory() as db:
        city_map = CityMap(name="Early rollback map", metadata_json={"grid": {
            "width": 15, "height": 12, "cell_size": 1.18, "river": [14] * 12,
        }})
        db.add(city_map)
        db.commit()
        map_id = city_map.id
    headers = {"X-City-Map": map_id}
    payload = {"city_map_id": map_id, "placements": [{"x": 1, "y": 0, "type": "home"}]}
    save_city_for_simulation(client, payload, headers=headers)
    profile_id = client.get("/api/profile", headers=headers).json()["id"]

    def fail_timeline(_engine):
        raise RuntimeError("simulation failed")

    monkeypatch.setattr(CitySimulation, "timeline", fail_timeline)
    with factory() as db:
        city_map = db.get(CityMap, map_id)
        with pytest.raises(RuntimeError, match="simulation failed"):
            run_and_save_city_simulation(
                db,
                CityInput.model_validate(payload),
                CityMapGrid.model_validate(city_map.metadata_json["grid"]),
                profile_id=profile_id,
                city_map_id=map_id,
            )
        assert db.scalars(select(InfrastructureData).where(
            InfrastructureData.map_id == map_id
        )).all() == []


def test_admin_created_building_can_be_used_in_simulation(api, baseline_simulation_inputs):
    client, factory = api
    profile = client.get("/api/profile").json()
    with factory() as db:
        user = db.get(UserProfile, profile["id"])
        user.login_email = "building-manager@example.com"
        user.profile_role = 2
        user.profile_status = 1
        home = db.get(Building, "home")
        metadata = dict(home.metadata_json)
        impact = dict(home.impact_scores)
        db.commit()
    csrf = client.get("/api/auth/csrf").json()["csrfToken"]
    payload = {
        "key": "custom-home", "name": "Custom home", "purpose": "housing",
        "impact_scores": impact, "metadata_json": metadata,
        "language_json": {"en": {"name": "Custom home"}, "vi": {"name": "Nhà tùy chỉnh"}},
        "activity_log": {"en": ["Rest"], "vi": ["Nghỉ ngơi"]},
        "history": {}, "csrfToken": csrf,
    }
    created = client.post("/api/system/buildings", json=payload)
    assert created.status_code == 200, created.text
    csrf = client.get("/api/auth/csrf").json()["csrfToken"]
    updated = client.put(
        "/api/system/buildings/custom-home",
        json={**payload, "activity_log": {"en": ["Rest and read"], "vi": ["Nghỉ ngơi"]}, "csrfToken": csrf},
    )
    assert updated.status_code == 200, updated.text
    content = client.get("/api/content", params={"language": "en"}).json()
    assert content["buildings"]["custom-home"]["activities"] == ["Rest and read"]
    body = {"placements": [{"x": 1, "y": 0, "type": "home"}, {"x": 2, "y": 0, "type": "custom-home"}]}
    metrics = client.post("/api/simulation/metrics", json=body)
    assert metrics.status_code == 200, metrics.text
    save_city_for_simulation(client, body)
    result = client.post("/api/simulation/run", json=body)
    assert result.status_code == 200, result.text
    assert result.json()["initial_metrics"] == metrics.json()


def test_content_pagination_preserves_global_order_and_metadata(api):
    client, _factory = api
    expected = [
        lesson for lesson in get_all_content(client, "en", page_size=500)["lessons"]
        if lesson["difficulty"] == "easy"
    ]
    default_page = client.get("/api/content", params={"language": "en"}).json()

    first = client.get("/api/content", params={
        "language": "en", "difficulty": "easy", "page": 1, "page_size": 37,
    }).json()
    second = client.get("/api/content", params={
        "language": "en", "difficulty": "easy", "page": 2, "page_size": 37,
    }).json()
    out_of_range = client.get("/api/content", params={
        "language": "en", "difficulty": "easy", "page": 1000, "page_size": 37,
    }).json()

    assert default_page["difficulty"] == "easy"
    assert default_page["page"] == 1
    assert default_page["page_size"] == 6
    assert len(default_page["lessons"]) == 6
    assert (first["difficulty"], first["page"], first["page_size"], first["offset"], first["total"]) == (
        "easy", 1, 37, 0, len(expected)
    )
    assert (second["page"], second["page_size"], second["offset"], second["total"]) == (
        2, 37, 37, len(expected)
    )
    assert [lesson["id"] for lesson in first["lessons"] + second["lessons"]] == [
        lesson["id"] for lesson in expected[:74]
    ]
    assert out_of_range["lessons"] == []
    assert out_of_range["total"] == len(expected)
    assert client.get("/api/content", params={
        "language": "en", "page": 0,
    }).status_code == 422
    assert client.get("/api/content", params={
        "language": "en", "difficulty": "expert",
    }).status_code == 422
    assert client.get("/api/content", params={
        "language": "en", "page_size": 501,
    }).status_code == 422
    index = client.get("/api/content/index", params={"language": "en"})
    assert index.status_code == 200
    assert index.json()["total"] == len(expected) * 3
    assert not any("facts" in item or "questions" in item for item in index.json()["items"])

    path = client.get("/api/lesson-path").json()["lessons"]
    filtered_pages = [
        client.get("/api/content", params=[
            ("language", "en"), ("difficulty", "easy"),
            ("page", str(page)), ("page_size", "6"),
            *(("lesson_path", lesson_id) for lesson_id in path),
        ]).json()
        for page in range(1, 5)
    ]
    expected_order = path + [lesson["id"] for lesson in expected if lesson["id"] not in path]
    assert all(page["total"] == len(expected) for page in filtered_pages)
    assert [item["id"] for page in filtered_pages for item in page["lessons"]] == expected_order[:24]
    for difficulty in ("medium", "hard"):
        page = client.get("/api/content", params=[
            ("language", "en"), ("difficulty", difficulty), ("page_size", "6"),
            *(("lesson_path", lesson_id) for lesson_id in path),
        ])
        assert page.status_code == 200
        assert page.json()["total"] == len(expected)
        assert all(lesson["difficulty"] == difficulty for lesson in page.json()["lessons"])


def test_religion_content_unlock_and_stable_lesson_orders(api):
    client, factory = api
    catalog = load_catalog()
    religion = next(category for category in catalog["categories"] if category["id"] == "religion")
    community = next(category for category in catalog["categories"] if category["id"] == "community_services")
    worship = next(building for building in catalog["buildings"] if building["id"] == "place_of_worship")
    assert (religion["energyCost"], religion["impacts"]) == (community["energyCost"], community["impacts"])
    old_catalog = {**catalog, "categories": [c for c in catalog["categories"] if c["id"] != "religion"]}
    old_orders = {lesson["id"]: lesson["sort_order"] for lesson in generate_lessons(old_catalog, "en")}
    new_lessons = list(generate_lessons(catalog, "en"))
    assert all(lesson["sort_order"] == old_orders[lesson["id"]]
               for lesson in new_lessons if lesson["id"] in old_orders)
    assert len({lesson["sort_order"] for lesson in new_lessons}) == len(new_lessons)
    assert [lesson["sort_order"] for lesson in new_lessons] == list(range(len(new_lessons)))
    for language in ("en", "vi"):
        content = get_all_content(client, language)
        assert {"id": "religion", "label": religion[language]} in content["buildingCategories"]
        for building in (b for b in catalog["buildings"] if b["category"] == "religion"):
            assert (building["cost"], building["impacts"]) == (worship["cost"], worship["impacts"])
            definition = content["buildings"][building["id"]]
            assert definition["name"] == building[language]
            assert content["lessons"][definition["unlockLesson"]]["id"] == "religion-easy-001"
    with factory() as db:
        orders = {lesson.key: lesson.sort_order for lesson in db.scalars(
            select(Lesson).where(Lesson.language_code == "en")
        )}
        assert orders["religion-easy-001"] not in old_orders.values()
    placements = [{"x": 1, "y": 0, "type": "home"}, {"x": 2, "y": 0, "type": "mosque"}]
    for mastery, expected in [
        ({"housing-easy-002": 3}, 422),
        ({"religion-easy-001": 3}, 200),
    ]:
        response = client.post("/api/simulation/metrics", json={"placements": placements, "mastery": mastery})
        assert response.status_code == expected


def test_content_building_categories_follow_catalog(api):
    client, _factory = api
    catalog = load_catalog()
    expected_ids = list(dict.fromkeys(item["category"] for item in catalog["buildings"]))
    expected_labels = {
        category["id"]: category["en"]
        for category in catalog["categories"]
    }

    response = client.get("/api/content", params={"language": "en"})

    assert response.status_code == 200
    assert response.json()["buildingCategories"] == [
        {"id": category_id, "label": expected_labels[category_id]}
        for category_id in expected_ids
    ]


def test_vietnamese_content_uses_redis_query_cache(api, monkeypatch):
    class FakeRedis:
        def __init__(self):
            self.values = {}
            self.get_calls = []
            self.set_calls = []
            self.deleted = []

        def get(self, key):
            self.get_calls.append(key)
            return self.values.get(key)

        def setex(self, key, ttl, value):
            self.set_calls.append((key, ttl))
            self.values[key] = value

        def scan_iter(self, *, match):
            prefix = match.removesuffix("*")
            return iter(key for key in self.values if key.startswith(prefix))

        def delete(self, *keys):
            self.deleted.extend(keys)
            for key in keys:
                self.values.pop(key, None)

    redis = FakeRedis()
    monkeypatch.setattr("backend.utils.redis_utils.redis_client", redis)

    first = api[0].get("/api/content", params={
        "language": "vi", "page": 1, "page_size": 100,
    })
    second = api[0].get("/api/content", params={
        "language": "vi", "page": 1, "page_size": 100,
    })
    next_page = api[0].get("/api/content", params={
        "language": "vi", "page": 2, "page_size": 100,
    })

    assert first.status_code == second.status_code == next_page.status_code == 200
    assert first.json() == second.json()
    assert redis.get_calls == [
        "eudapolis:content:v6:vi:library-v2:easy:1:100:",
        "eudapolis:content:v6:vi:index",
        "eudapolis:content:v6:vi:library-v2:easy:1:100:",
        "eudapolis:content:v6:vi:library-v2:easy:2:100:",
        "eudapolis:content:v6:vi:index",
    ]
    assert redis.set_calls == [
        ("eudapolis:content:v6:vi:index", config.query_cache_ttl),
        ("eudapolis:content:v6:vi:library-v2:easy:1:100:", config.query_cache_ttl),
        ("eudapolis:content:v6:vi:library-v2:easy:2:100:", config.query_cache_ttl),
    ]
    redis.values["eudapolis:content:v6:en:easy:1:100:"] = "{}"
    redis_utils.invalidate_content_cache(["vi"])
    assert redis.deleted == [
        "eudapolis:content:v6:vi:index",
        "eudapolis:content:v6:vi:library-v2:easy:1:100:",
        "eudapolis:content:v6:vi:library-v2:easy:2:100:",
    ]
    assert "eudapolis:content:v6:en:easy:1:100:" in redis.values


def test_catalog_requires_minimum_building_coverage():
    catalog = load_catalog()
    category = catalog["categories"][0]["id"]
    catalog["buildings"] = [
        building for building in catalog["buildings"]
        if building["category"] != category
    ]

    with pytest.raises(ValueError, match="at least 3 buildings"):
        validate_catalog(catalog)


def test_catalog_impact_dimensions_match_simulation_metrics():
    catalog = load_catalog()
    catalog["impactModel"]["dimensions"][0] = "health"

    with pytest.raises(ValueError, match="impact dimensions"):
        validate_catalog(catalog)


def test_catalog_numeric_ranges_and_resident_units():
    catalog = load_catalog()
    buildings = catalog["buildings"]
    impacts = [value for building in buildings for value in building["impacts"]]
    assert catalog["impactModel"]["buildingImpacts"]["observedRange"] == [min(impacts), max(impacts)]
    assert all(type(building["cost"]) is int and building["cost"] >= 0 for building in buildings)
    home = next(building for building in buildings if building["id"] == "home")
    assert home["residents"] == 1
    assert home["capacity"] == 0


@pytest.mark.parametrize(("section", "field", "value", "message"), [
    ("categories", "index", True, "category index"),
    ("categories", "energyCost", -1, "energy cost"),
    ("categories", "impacts", [1, 0], "category impacts"),
    ("categories", "impacts", [True, 0, 0], "category impacts"),
    ("categories", "tradeoffs", {"en": "Only English"}, "tradeoffs"),
    ("buildings", "cost", -1, "building cost"),
    ("buildings", "cost", 1.5, "building cost"),
    ("buildings", "cost", True, "building cost"),
    ("buildings", "capacity", float("inf"), "building capacity"),
    ("buildings", "residents", float("nan"), "building residents"),
    ("buildings", "impacts", [0, 0, float("nan")], "building impacts"),
    ("buildings", "vi", "", "building name"),
])
def test_catalog_rejects_invalid_fields(section, field, value, message):
    catalog = load_catalog()
    catalog[section][0][field] = value
    with pytest.raises(ValueError, match=message):
        validate_catalog(catalog)


def test_dev_frontend_adds_app_cache_version(api, monkeypatch):
    client, _factory = api
    monkeypatch.setattr("backend.api_routers.frontend_api.DEV_MODE", True)
    monkeypatch.setattr("backend.api_routers.frontend_api.static_files.cache_enabled", False)

    response = client.get("/")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.text.count('src="app.js?v=') == 1


def test_incomplete_published_lessons_remain_playable(api):
    client, factory = api
    with factory() as db:
        missing_unlock_lesson = db.scalar(select(Lesson).where(
            Lesson.language_code == "en",
            Lesson.sort_order == 7,
        ))
        assert missing_unlock_lesson is not None
        db.delete(missing_unlock_lesson)
        db.commit()

    data = get_all_content(client, "en")
    assert data["buildings"]["school"]["unlockLesson"] == -2
    assert data["lessons"][5]["id"] == "green_space-easy-001"
    assert data["buildings"]["apartment"]["unlockLesson"] == 0

    metrics = client.post(
        "/api/simulation/metrics",
        json={"placements": [{"x": 1, "y": 0, "type": "home"}], "mastery": {}},
    )
    assert metrics.status_code == 200
    assert metrics.json()["pop"] > 0
    save_city_for_simulation(client, {"placements": [{"x": 1, "y": 0, "type": "home"}]})
    simulation = client.post(
        "/api/simulation/run",
        json={"placements": [{"x": 1, "y": 0, "type": "home"}], "mastery": {}},
    )
    assert simulation.status_code == 200
    locked = client.post(
        "/api/simulation/metrics",
        json={"placements": [{"x": 1, "y": 0, "type": "school"}], "mastery": {}},
    )
    assert locked.status_code == 422
    assert locked.json()["detail"] == "Building is locked: school"
    vietnamese = get_all_content(client, "vi")
    assert vietnamese["buildings"]["school"]["unlockLesson"] == -2
    assert vietnamese["buildings"]["apartment"]["unlockLesson"] == 0


def test_simulation_without_unavailable_unplaced_buildings(api):
    client, factory = api
    with factory() as db:
        lessons = db.scalars(select(Lesson).where(
            Lesson.language_code == "en",
            Lesson.sort_order.in_([0, 3]),
        )).all()
        assert len(lessons) == 2
        for lesson in lessons:
            db.delete(lesson)
        db.commit()

    city_data = {"placements": [{"x": 1, "y": 0, "type": "home"}], "mastery": {}}
    assert client.post("/api/simulation/metrics", json=city_data).status_code == 200
    save_city_for_simulation(client, city_data)
    assert client.post("/api/simulation/run", json=city_data).status_code == 200


def test_published_lesson_answers_are_private_and_server_graded(api):
    client, factory = api
    content = get_all_content(client, "en")
    lesson_data = content["lessons"][0]
    question = lesson_data["questions"][0]
    assert "answer_key" not in lesson_data
    assert "correct_option_id" not in question
    assert all("score" not in option for option in question["options"])

    with factory() as db:
        lesson = db.scalar(select(Lesson).where(
            Lesson.key == lesson_data["id"],
            Lesson.language_code == "en",
        ))
        answer = lesson.answer_key_json["questions"][0]
        correct_option_id = answer["correct_option_id"]
        wrong_option_id = next(
            option["id"] for option in question["options"]
            if option["id"] != correct_option_id
        )

    response = client.post(
        f"/api/lessons/{lesson_data['id']}/answer",
        json={
            "language_code": "en",
            "question_id": question["id"],
            "option_id": correct_option_id,
        },
    )
    assert response.status_code == 200
    assert response.json() == {
        "is_correct": True,
        "points": 3,
        "correct_option_id": correct_option_id,
        "feedback": answer["option_feedback"][correct_option_id],
    }

    response = client.post(
        f"/api/lessons/{lesson_data['id']}/answer",
        json={
            "language_code": "en",
            "question_id": question["id"],
            "option_id": wrong_option_id,
        },
    )
    assert response.status_code == 200
    assert response.json()["points"] == 0
    assert response.json()["is_correct"] is False
    assert client.post(
        f"/api/lessons/{lesson_data['id']}/answer",
        json={
            "language_code": "en",
            "question_id": "not-a-question",
            "option_id": wrong_option_id,
        },
    ).status_code == 422


def test_generated_lessons_have_correct_bilingual_answers():
    catalog = load_catalog()
    lessons_en = list(generate_lessons(catalog, "en"))
    lessons_vi = list(generate_lessons(catalog, "vi"))
    assert len(lessons_en) > 1000
    assert [item["id"] for item in lessons_en] == [item["id"] for item in lessons_vi]
    assert len({item["id"] for item in lessons_en}) == len(lessons_en)
    assert len({q["id"] for item in lessons_en for q in item["questions"]}) == len(lessons_en) * 2
    assert Counter(item["difficulty"] for item in lessons_en) == dict.fromkeys(
        DIFFICULTIES, len(catalog["categories"]) * SCENARIOS_PER_CATEGORY
    )
    for english, vietnamese in zip(lessons_en, lessons_vi):
        assert english["difficulty"] == vietnamese["difficulty"]
        assert [[option["score"] for option in question["options"]] for question in english["questions"]] == [
            [option["score"] for option in question["options"]] for question in vietnamese["questions"]
        ]
    for lesson in lessons_en:
        number = int(lesson["id"].rsplit("-", 1)[1]) - 1
        assert 0 <= number < SCENARIOS_PER_CATEGORY
        for index, question in enumerate(lesson["questions"]):
            units, capacity = 2 + (number + index) % 8, 5 + number + index
            if lesson["difficulty"] == "easy":
                expected = units * capacity
            elif lesson["difficulty"] == "medium":
                expected = 1 + (number * 3 + index) % (capacity * 2)
            else:
                gap = capacity * (1 + number % 4) + 1 + index
                expected = (gap + capacity - 1) // capacity
            assert len(question["options"]) == 3
            assert len({option["text"] for option in question["options"]}) == 3
            correct = [option for option in question["options"] if option["score"] == 3]
            assert len(correct) == 1
            assert int(correct[0]["text"]) == expected


def test_new_building_unlock_and_effect(api_without_infrastructure_penalties):
    api = api_without_infrastructure_penalties
    client, _ = api
    home = {"x": 1, "y": 0, "type": "home"}
    library = {"x": 2, "y": 0, "type": "library"}
    city_data = {"placements": [home, library], "mastery": {}}
    assert client.post("/api/simulation/metrics", json=city_data).status_code == 422
    city_data["mastery"]["education-easy-001"] = 6
    with_library = client.post("/api/simulation/metrics", json=city_data)
    assert with_library.status_code == 200
    city_data["placements"] = [home]
    without_library = client.post("/api/simulation/metrics", json=city_data)
    assert with_library.json()["ha"] > without_library.json()["ha"]


def test_expanded_catalog_buildings_are_seeded_and_use_existing_gameplay(api):
    client, _factory = api
    equivalents = {
        "townhouse": "social_housing", "student_housing": "shelter",
        "distribution_center": "warehouse", "repair_workshop": "workshop",
        "freight_terminal": "port", "ferry_terminal": "port",
        "urban_forest": "community_garden", "botanical_garden": "playground",
        "vocational_school": "university", "adult_learning_center": "library",
        "art_gallery": "museum", "swimming_pool": "sports_center",
        "solar_rooftop": "wind_turbine", "electrical_substation": "power_station",
        "rescue_station": "fire_station", "emergency_supply_depot": "emergency_center",
        "flood_pumping_station": "drainage_channel", "floodplain_park": "retention_pond",
        "fiber_exchange": "broadband_hub", "public_internet_center": "community_wifi",
        "municipal_service_center": "city_hall", "civil_registry_office": "post_office",
    }
    catalog = load_catalog()
    buildings = {item["id"]: item for item in catalog["buildings"]}
    counts = Counter(buildings[key]["category"] for key in equivalents)
    assert len(equivalents) == 22
    assert len(counts) == 11 and set(counts.values()) == {2}
    contents = {
        language: get_all_content(client, language)
        for language in ("en", "vi")
    }
    for key, reference in equivalents.items():
        building, original = buildings[key], buildings[reference]
        assert building["category"] == original["category"]
        for field in ("cost", "capacity", "residents", "unlock", "unlockCategoryId"):
            assert building[field] == original[field], (key, field)
        for language, content in contents.items():
            definition = content["buildings"][key]
            assert definition["name"] == building[language]
            assert definition["category"] == building["category"]
            assert content["lessons"][definition["unlockLesson"]]["id"] == (
                f"{building['category']}-easy-001"
            )
        location_x = (
            4
            if key in {"freight_terminal", "ferry_terminal", "flood_pumping_station"}
            else 2
        )
        body = {"placements": [{"x": 1, "y": 0, "type": "home"},
                               {"x": location_x, "y": 0, "type": key}],
                "mastery": {f"{building['category']}-easy-001": 6}}
        added = client.post("/api/simulation/metrics", json=body)
        body["placements"][1]["type"] = reference
        comparison = client.post("/api/simulation/metrics", json=body)
        assert added.status_code == comparison.status_code == 200, (
            key, added.text, comparison.text
        )
        assert added.json()["pop"] == comparison.json()["pop"], key


def test_catalog_balance_has_viable_distinct_alternatives():
    catalog = load_catalog()
    buildings = {item["id"]: item for item in catalog["buildings"]}
    core = {"home", "factory", "market", "bridge", "park", "clinic", "hall", "school"}
    generic = [item for item in buildings.values() if item["id"] not in core]
    for building in generic:
        assert all(-5 <= value <= 5 for value in building["impacts"]), building["id"]
        for alternative in generic:
            if (alternative["id"] == building["id"] or alternative["category"] != building["category"]
                    or alternative["residents"] != building["residents"]):
                continue
            dominates = (
                alternative["cost"] <= building["cost"]
                and all(left >= right for left, right in zip(alternative["impacts"], building["impacts"]))
                and (alternative["cost"] < building["cost"] or alternative["impacts"] != building["impacts"])
            )
    assert buildings["social_housing"]["cost"] < buildings["apartment"]["cost"]
    assert buildings["apartment"]["cost"] < buildings["home"]["cost"] * buildings["apartment"]["residents"]
    assert sum(buildings[key]["cost"] for key in ("home", "market", "park", "clinic")) <= 6 + 3 * 3


def test_faith_buildings_match_comparable_generic_worship(api):
    client, _factory = api
    catalog = load_catalog()
    faith_buildings = [item for item in catalog["buildings"] if item["category"] == "religion"]
    assert len(faith_buildings) == 14
    assert {item["capacity"] for item in faith_buildings} == {0}
    assert {(item["cost"], tuple(item["impacts"])) for item in faith_buildings} == {(4, (0, 0, 1))}
    home = {"x": 1, "y": 0, "type": "home"}
    results = []
    for kind, lesson in [("church", "religion-easy-001"),
                         ("place_of_worship", "community_services-easy-001")]:
        response = client.post("/api/simulation/metrics", json={
            "placements": [home, {"x": 2, "y": 0, "type": kind}, {"x": 3, "y": 0, "type": kind}],
            "mastery": {lesson: 6},
        })
        assert response.status_code == 200
        results.append(response.json())
    assert {key: results[0][key] for key in ("pop", "wb", "we", "ha", "housing")} == {
        key: results[1][key] for key in ("pop", "wb", "we", "ha", "housing")
    }
    assert results[0]["pop"] == 3
    assert results[0]["housing"]["housing_units"] == 1


def test_core_reference_city_remains_affordable_and_simulatable(api, baseline_simulation_inputs):
    client, _factory = api
    placements = [
        {"x": 1, "y": 0, "type": "home"}, {"x": 11, "y": 0, "type": "factory"},
        {"x": 2, "y": 0, "type": "market"}, {"x": 3, "y": 0, "type": "park"},
        {"x": 7, "y": 0, "type": "clinic"}, {"x": 8, "y": 0, "type": "hall"},
        {"x": 9, "y": 0, "type": "school"}, {"x": 5, "y": 0, "type": "bridge"},
    ]
    categories = ("industry_logistics", "local_business", "green_space", "healthcare",
                  "community_services", "education", "transport_networks")
    body = {"placements": placements, "mastery": {f"{category}-easy-001": 6 for category in categories}}
    costs = {building["id"]: building["cost"] for building in load_catalog()["buildings"]}
    assert sum(costs[item["type"]] for item in placements) == 35
    assert 35 <= 6 + len(categories) * 6
    metrics = client.post("/api/simulation/metrics", json=body)
    assert metrics.json()["pop"] == 3
    assert all(0 <= metrics.json()[key] <= 100 for key in ("wb", "we", "ha"))
    assert metrics.json()["housing"]["housing_occupancy_rate"] == 1
    save_city_for_simulation(client, body)
    run = client.post("/api/simulation/run", json=body)
    assert run.status_code == 200
    assert run.json()["timeline"][-1]["yr"] > 0
    assert run.json()["summary"]["outcome"] in {"collapsed", "surviving", "flourishing"}
    infrastructure_summary = run.json()["summary"]["essential_infrastructure"]
    assert infrastructure_summary["survival_services_sufficient"] is False
    assert any(
        item["building_id"] == "water_plant"
        and item["priority"] == "CRITICAL"
        for item in infrastructure_summary["recommendations"]
    )


def test_capacity_is_used_only_by_supported_building_formulas(api_without_infrastructure_penalties):
    api = api_without_infrastructure_penalties
    client, factory = api
    body = {
        "placements": [{"x": 1, "y": 0, "type": "home"}, {"x": 3, "y": 0, "type": "factory"},
                       {"x": 4, "y": 0, "type": "urban_farm"}],
        "mastery": {"industry_logistics-easy-001": 6, "food_systems-easy-001": 6},
    }
    initial = client.post("/api/simulation/metrics", json=body).json()
    with factory() as db:
        farm = db.scalar(select(Building).where(Building.key == "urban_farm"))
        farm.metadata_json = {**farm.metadata_json, "capacity": 500}
        db.commit()
    updated = client.post("/api/simulation/metrics", json=body).json()
    assert updated["infrastructure"]["systems"]["food"]["capacity"] > (
        initial["infrastructure"]["systems"]["food"]["capacity"]
    )
    assert all(updated[key] == initial[key] for key in ("pop", "wb", "we", "ha", "housing"))
    with factory() as db:
        factory_building = db.scalar(select(Building).where(
            Building.key == "factory"
        ))
        factory_building.metadata_json = {**factory_building.metadata_json, "capacity": 1}
        db.commit()
    assert client.post("/api/simulation/metrics", json=body).json()["we"] < initial["we"]


def test_market_capacity_contributes_to_employment_and_market_service(api):
    from backend.models.city_map import CityMap

    client, factory = api
    with factory() as db:
        city_map = CityMap(
            name="Market capacity city",
            base_population=70_000,
            base_housing_units=23_026,
            base_average_household_size=3.2,
            metadata_json={"grid": {
                "width": 15, "height": 12, "cell_size": 1.18, "river": [7] * 12,
                "natural_areas": [],
            }},
        )
        db.add(city_map)
        db.commit()
        map_id = city_map.id

    headers = {"X-City-Map": map_id}
    client.get("/api/profile", headers=headers)
    body = {
        "city_map_id": map_id,
        "placements": [
            {"x": 1, "y": 0, "type": "home"},
            {"x": 2, "y": 0, "type": "market"},
        ],
        "mastery": {"local_business-easy-001": 6},
    }

    initial = client.post("/api/simulation/metrics", headers=headers, json=body)
    assert initial.status_code == 200, initial.text
    initial_wealth = initial.json()["we"]
    with factory() as db:
        market = db.scalar(select(Building).where(Building.key == "market"))
        market.metadata_json = {**market.metadata_json, "capacity": 1}
        db.commit()

    reduced = client.post("/api/simulation/metrics", headers=headers, json=body)
    assert reduced.status_code == 200, reduced.text
    assert reduced.json()["we"] <= initial_wealth


def test_factory_capacity_has_visible_population_scaled_wealth_impact(api_without_infrastructure_penalties):
    api = api_without_infrastructure_penalties
    from backend.models.city_map import CityMap

    client, factory = api
    with factory() as db:
        city_map = CityMap(
            name="Factory-scale city",
            base_population=70_000,
            base_housing_units=23_026,
            base_average_household_size=3.2,
            metadata_json={"grid": {
                "width": 15, "height": 12, "cell_size": 1.18, "river": [7] * 12,
                "natural_areas": [],
            }},
        )
        rule = db.scalar(select(SimulationRule).where(
            SimulationRule.name == "baseline", SimulationRule.version == 1
        ))
        db.add(city_map)
        db.commit()
        map_id = city_map.id

    headers = {"X-City-Map": map_id}
    client.get("/api/profile", headers=headers)
    factory_positions = (1, 2, 3, 4, 5, 6, 8, 9)

    def wealth_for(factory_count):
        response = client.post("/api/simulation/metrics", headers=headers, json={
            "city_map_id": map_id,
            "rule_id": rule.id,
            "placements": [
                {"x": x, "y": 0, "type": "factory"}
                for x in factory_positions[:factory_count]
            ],
            "mastery": {"industry_logistics-easy-001": 6},
        })
        assert response.status_code == 200, response.text
        return response.json()["we"]

    assert 1 <= wealth_for(1) - wealth_for(0) <= 5


def test_empty_mapped_city_scores_zero_and_cannot_simulate(api):
    from backend.models.city_map import CityMap

    client, factory = api
    with factory() as db:
        city_map = CityMap(
            name="Unbuilt city",
            base_population=70_000,
            base_housing_units=23_026,
            base_average_household_size=3.2,
            base_gdp_per_capita=22_000,
            base_employment_rate=0.93,
            base_poverty_rate=0.15,
            base_food_security_rate=0.89,
            base_water_security_rate=0.94,
            base_healthcare_coverage_rate=0.84,
            base_education_access_rate=0.91,
            base_electricity_access_rate=0.97,
            base_governance_quality=66,
            base_social_cohesion=68,
            base_public_safety=70,
            base_social_trust=59,
            metadata_json={"grid": {
                "width": 15, "height": 12, "cell_size": 1.18, "river": [7] * 12,
                "natural_areas": [],
            }},
        )
        db.add(city_map)
        db.commit()
        map_id = city_map.id

    headers = {"X-City-Map": map_id}
    payload = {
        "city_map_id": map_id,
        "placements": [],
        "mastery": {"housing-easy-001": 6, "healthcare-easy-001": 6},
    }
    metrics = client.post("/api/simulation/metrics", headers=headers, json=payload)
    assert metrics.status_code == 200, metrics.text
    assert metrics.json()["pop"] == 70_000
    assert {key: metrics.json()[key] for key in ("wb", "we", "ha")} == {
        "wb": 0, "we": 0, "ha": 0,
    }

    save_city_for_simulation(client, payload, headers)
    run = client.post("/api/simulation/run", headers=headers, json=payload)
    assert run.status_code == 422
    assert run.json()["detail"] == "A residential building is required to run the simulation"


def test_hcm_full_building_layout_starts_above_health_targets(api_without_infrastructure_penalties):
    api = api_without_infrastructure_penalties
    from backend.models.city_map import CityMap
    from backend.services.city_maps import CityMapGrid

    client, factory = api
    counts = {
        "apartment": 4, "bridge": 1, "bus_station": 1, "cathedral": 1,
        "childcare": 1, "church": 1, "clinic": 1, "community_garden": 2,
        "community_kitchen": 1, "data_center": 1, "factory": 11,
        "food_market": 1, "grain_silo": 1, "hall": 1, "home": 2,
        "market": 5, "museum": 1, "park": 1, "port": 1, "school": 6,
        "social_housing": 1, "solar_plant": 1, "solar_rooftop": 1,
        "sports_center": 1, "swimming_pool": 1, "urban_farm": 1,
    }
    positions = [
        (x, y)
        for y in range(12)
        for x in range(15)
        if x != 7 and (x, y) not in {(8, 0), (8, 1)}
    ]
    placements = [{"x": 7, "y": 2, "type": "bridge"}, {"x": 8, "y": 1, "type": "port"}]
    for building_type, count in counts.items():
        if building_type in {"bridge", "port"}:
            continue
        for _ in range(count):
            x, y = positions.pop(0)
            placements.append({"x": x, "y": y, "type": building_type})

    with factory() as db:
        city_map = CityMap(
            name="Ho Chi Minh City scoring baseline",
            base_population=70_000,
            base_housing_units=23_026,
            base_average_household_size=3.2,
            base_population_growth_rate=0.009,
            base_birth_rate=0.015,
            base_death_rate=0.008,
            base_immigration_rate=0.004,
            base_emigration_rate=0.002,
            base_gdp_per_capita=22_000,
            base_employment_rate=0.93,
            base_poverty_rate=0.15,
            base_inflation_rate=0.03,
            base_food_security_rate=0.89,
            base_water_security_rate=0.94,
            base_healthcare_coverage_rate=0.84,
            base_education_access_rate=0.91,
            base_electricity_access_rate=0.97,
            base_environmental_quality=62,
            base_pollution_level=34,
            base_water_availability=68,
            base_natural_resource_level=58,
            base_governance_quality=66,
            base_social_cohesion=68,
            base_public_safety=70,
            base_social_trust=59,
            metadata_json={"grid": {
                "width": 15, "height": 12, "cell_size": 1.18, "river": [7] * 12,
                "natural_areas": [],
            }},
        )
        rule = db.scalar(select(SimulationRule).where(
            SimulationRule.name == "baseline", SimulationRule.version == 1
        ))
        rule.hyperparameters = {
            **rule.hyperparameters,
            "weather_disaster_probability": 0.0,
        }
        db.add(city_map)
        db.commit()
        map_id = city_map.id
        rule_id = rule.id

    mastery = {
        f"{category['id']}-easy-001": 6
        for category in load_catalog()["categories"]
    }
    headers = {"X-City-Map": map_id}
    client.get("/api/profile", headers=headers)
    response = client.post("/api/simulation/metrics", headers=headers, json={
        "city_map_id": map_id,
        "rule_id": rule_id,
        "placements": placements,
        "mastery": mastery,
    })
    assert response.status_code == 200, response.text
    assert all(0 <= response.json()[key] <= 100 for key in ("wb", "we", "ha"))
    with factory() as db:
        city_map = db.get(CityMap, map_id)
        grid = CityMapGrid.model_validate(city_map.metadata_json["grid"])
        timeline = CitySimulation(
            db,
            CityInput(
                city_map_id=map_id,
                rule_id=rule_id,
                placements=placements,
                mastery=mastery,
            ),
            grid,
        ).timeline()
    assert all(point["dead"] == 0 for point in timeline)


def test_factory_pollution_reduces_nearby_homes_without_changing_jobs(api_without_infrastructure_penalties):
    api = api_without_infrastructure_penalties
    client, _factory = api
    home = {"x": 1, "y": 0, "type": "home"}
    park = {"x": 3, "y": 0, "type": "park"}
    mastery = {
        "industry_logistics-easy-001": 3,
        "green_space-easy-001": 3,
    }

    def metrics(placements):
        response = client.post("/api/simulation/metrics", json={
            "placements": placements, "mastery": mastery,
        })
        assert response.status_code == 200
        return response.json()

    no_factory = metrics([home, park])
    distant = metrics([home, park, {"x": 4, "y": 0, "type": "factory"}])
    nearby = metrics([home, park, {"x": 2, "y": 0, "type": "factory"}])

    assert (distant["wb"], distant["ha"]) == (no_factory["wb"], no_factory["ha"])
    assert nearby["wb"] < distant["wb"]
    assert nearby["ha"] < distant["ha"]
    assert nearby["we"] == distant["we"] > no_factory["we"]


def test_apartment_provides_housing_and_can_be_simulated(api):
    client, _ = api
    data = {"placements": [{"x": 1, "y": 0, "type": "apartment"}],
            "mastery": {"housing-easy-001": 6}}
    metrics = client.post("/api/simulation/metrics", json=data)
    assert metrics.status_code == 200
    assert metrics.json()["pop"] == 11
    save_city_for_simulation(client, data)
    assert client.post("/api/simulation/run", json=data).status_code == 200


def test_lesson_impact_is_bounded(api_without_infrastructure_penalties):
    api = api_without_infrastructure_penalties
    client, _ = api
    catalog = load_catalog()
    lessons = list(generate_lessons(catalog, "en"))
    body = {"placements": [{"x": 1, "y": 0, "type": "home"}],
            "mastery": {lesson["id"]: 6 for lesson in lessons}}
    result = client.post("/api/simulation/metrics", json=body)
    assert result.status_code == 200
    assert {key: result.json()[key] for key in ("pop", "wb", "we", "ha")} == {
        "pop": 3, "wb": 20, "we": 10, "ha": 10,
    }
    assert result.json()["housing"]["average_people_per_occupied_home"] == 3


@pytest.mark.parametrize("url", [
    "postgresql+psycopg://user:pass@example.com:5601/game",
    "postgresql+psycopg://user:pass@127.0.0.1:5432/game",
    "postgresql+psycopg://user:pass@127.0.0.1:5601/postgres",
    "postgresql+psycopg://user:pass@127.0.0.1:5601/game?host=remote",
])
def test_reset_rejects_non_compose_targets(url):
    with pytest.raises(ValueError):
        reset_database(url)


def test_reset_targets_only_the_database_in_database_url(monkeypatch):
    statements = []
    disposed = []

    class IdentifierPreparer:
        def quote(self, name):
            return f'"{name}"'

    class Dialect:
        identifier_preparer = IdentifierPreparer()

    class Connection:
        dialect = Dialect()

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def exec_driver_sql(self, statement):
            statements.append(statement)

    class AdminEngine:
        dialect = Dialect()

        def connect(self):
            return Connection()

        def dispose(self):
            disposed.append(True)

    admin = AdminEngine()
    monkeypatch.setattr(
        "backend.scripts.reset_dev_database.create_engine",
        lambda *_args, **_kwargs: admin,
    )

    reset_database("postgresql+psycopg://user:pass@127.0.0.1:5601/local_test")

    assert statements == [
        'DROP DATABASE IF EXISTS "local_test" WITH (FORCE)',
        'CREATE DATABASE "local_test"',
    ]
    assert disposed == [True]


def test_reset_requires_explicit_confirmation():
    root = Path(__file__).resolve().parent.parent
    result = subprocess.run([str(root / "dev_start.sh"), "reset"], capture_output=True, text=True, check=False)
    assert result.returncode == 2
    assert "reset -y" in result.stderr


def test_metrics_use_building_lesson_and_demographics_data(api_without_infrastructure_penalties):
    api = api_without_infrastructure_penalties
    client, factory = api
    payload = city()
    baseline = client.post("/api/simulation/metrics", json=payload).json()
    assert baseline["pop"] == 3
    with factory() as db:
        clinic = db.scalar(select(Building).where(Building.key == "clinic"))
        clinic.impact_scores = {**clinic.impact_scores, "wellbeing": 0}
        demographic = db.scalar(select(DemographicsData).where(DemographicsData.name == "baseline_historical"))
        demographic.people_per_home = 50
        db.commit()
    changed = client.post("/api/simulation/metrics", json=payload).json()
    assert changed["pop"] == 50
    assert changed["wb"] < baseline["wb"]
    lesson_payload = {
        "placements": [
            {"x": 1, "y": 0, "type": "home"},
            {"x": 2, "y": 0, "type": "urban_farm"},
        ],
        "mastery": {"food_systems-easy-001": 3},
    }
    before = client.post("/api/simulation/metrics", json=lesson_payload).json()["we"]
    lesson_payload["mastery"]["food_systems-easy-001"] = 6
    assert client.post("/api/simulation/metrics", json=lesson_payload).json()["we"] > before


def test_random_inputs_are_used_and_saved_with_the_run(api, monkeypatch):
    client, factory = api
    with factory() as db:
        rule_id = db.scalars(select(SimulationRule.id).where(SimulationRule.name == "baseline")).one()
        demographic = db.scalars(select(DemographicsData).where(DemographicsData.name == "black_death_plague")).one()
        demographic.metadata_json = {**demographic.metadata_json, "private_test_key": "must not be exposed"}
        db.commit()
    draws = iter([0, 3, 0, 0, 1, 29, 10, 2])
    counts = []

    def choose(count):
        counts.append(count)
        return next(draws)

    monkeypatch.setattr("backend.services.simulation_inputs.secrets.randbelow", choose)
    planned_profiles = iter(["baseline"] * 20 + ["moderate_flood"] * 20)
    planned_demographics = iter(["baseline_historical"] * 20 + ["black_death_plague"] * 20)
    planned_economics = iter(["baseline"] * 20 + ["great_depression"] * 20)
    def choose_planned(profiles, _previous):
        name = next(planned_profiles)
        return next(profile for profile in profiles if profile.name == name)
    monkeypatch.setattr("backend.simulation.simulation._choose_weather_profile", choose_planned)
    def choose_demographics(profiles):
        name = next(planned_demographics)
        return next(profile for profile in profiles if profile.name == name)
    def choose_economics(profiles):
        name = next(planned_economics)
        return next(profile for profile in profiles if profile.name == name)
    monkeypatch.setattr("backend.simulation.simulation._choose_demographic_event", choose_demographics)
    monkeypatch.setattr("backend.simulation.simulation._choose_economic_event", choose_economics)
    body = {"placements": [{"x": 1, "y": 0, "type": "home"}], "rule_id": rule_id}
    preview = client.post("/api/simulation/metrics", json=body)
    assert preview.status_code == 200 and preview.json()["pop"] == 3
    save_city_for_simulation(client, body)
    first = client.post("/api/simulation/run", json=body)
    second = client.post("/api/simulation/run", json=body)
    assert first.status_code == second.status_code == 200
    assert counts == [25, 60, 17, 1, 25, 60, 17, 6]
    original, selected = first.json(), second.json()
    assert [original["inputs"][key]["name"] for key in ("demographics", "economics", "weather")] == [
        "baseline_historical", "baseline", "baseline"
    ]
    assert [selected["inputs"][key]["name"] for key in ("demographics", "economics", "weather")] == [
        "black_death_plague", "great_depression", "moderate_flood"
    ]
    assert selected["inputs"]["demographics"]["growth_per_decade"] == -0.15
    assert selected["inputs"]["demographics"]["people_per_home"] == 2.5
    assert selected["inputs"]["economics"]["recession_severity"] == 100
    assert selected["inputs"]["weather"]["weather_type"] == "river_flood"
    assert selected["inputs"]["weather"]["severity"] == 45
    assert selected["inputs"]["engine_type"] == "deterministic"
    assert selected["initial_metrics"]["pop"] == 3
    assert "private_test_key" not in selected["inputs"]["demographics"]["metadata"]
    assert original["historical_events"] == []
    assert {event["name"] for event in selected["historical_events"]} == {
        "black_death_plague",
        "great_depression",
    }
    assert any(
        event["type"] == "historical"
        for event in selected["timeline"][0]["events"]
    )
    assert client.post("/api/simulation/metrics", json=body).json() == preview.json()
    with factory() as db:
        demographic = db.get(DemographicsData, selected["inputs"]["demographics"]["id"])
        demographic.growth_per_decade = 0.1
        demographic.people_per_home = 20
        db.commit()
    saved = client.get(f"/api/simulation/runs/{selected['run_id']}")
    assert saved.status_code == 200
    assert saved.json()["inputs"] == selected["inputs"]
    assert saved.json()["timeline"] == selected["timeline"]
    assert saved.json()["historical_events"] == selected["historical_events"]
    assert saved.json()["annual_history"] == selected["annual_history"]
    assert saved.json()["inputs"]["economic_baseline"]["name"] == "baseline"
    assert saved.json()["inputs"]["economics"]["metadata"]["metadata_version"] == "3.0"


def test_simulation_uses_saved_city_and_snapshots_map_and_buildings(api, baseline_simulation_inputs):
    from backend.models.city_map import CityMap

    client, factory = api
    with factory() as db:
        city_map = CityMap(name="Saved city", base_population=6, metadata_json={"grid": {
            "width": 15, "height": 12, "cell_size": 1.18, "river": [7] * 12,
            "natural_areas": [{"x": 0, "y": 0, "type": "forest"}],
        }, "names": {"vi": "Thành phố"}})
        db.add(city_map)
        db.commit()
        map_id = city_map.id
    headers = {"X-City-Map": map_id}
    client.get("/api/profile", headers=headers)
    state = {
        **sample_game_state(),
        "cityMapId": map_id,
        "placements": [
            {"x": 1, "y": 0, "type": "home"},
            {"x": 2, "y": 0, "type": "home"},
            {"x": 3, "y": 0, "type": "market"},
        ],
        "mastery": {"local_business-easy-001": 3},
        "notes": [], "drafts": {}, "currentLesson": None, "quiz": None,
    }
    assert client.put("/api/game-state", headers=headers, json={"revision": 0, "state": state}).status_code == 200
    body = {"city_map_id": map_id, "placements": [{"x": 3, "y": 0, "type": "home"}]}
    response = client.post("/api/simulation/run", headers=headers, json=body)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["initial_metrics"]["pop"] == 6
    assert result["city_context"]["game_state_revision"] == 1
    assert result["city_context"]["initial_resilience"] == 20
    assert result["city_context"]["map"]["metadata"]["grid"]["river"] == [7] * 12
    assert result["city_context"]["buildings"]["home"]["metadata"]["residentMultiplier"] == 1
    assert set(result["city_context"]["buildings"]) == {"home", "market"}
    references = result["city_context"]["metric_reference_buildings"]
    assert set(references) == {"home", "factory", "market", "bridge", "park", "clinic", "hall", "school"}
    assert references["factory"]["impact_scores"]["wellbeing"] == -2
    assert result["city_context"]["lessons"]["local_business-easy-001"]["impact_scores"]
    assert result["city_context"]["rule"]["hyperparameters"]
    assert result["inputs"]["weather"]["profiles"][0]["metadata"]["hazard_family"] == "reference"
    run_id = result["run_id"]
    with factory() as db:
        city_map = db.get(CityMap, map_id)
        city_map.metadata_json = {"grid": {
            "width": 15, "height": 12, "cell_size": 1.18, "river": [8] * 12,
        }}
        factory_building = db.scalar(select(Building).where(
            Building.key == "factory",
        ))
        factory_building.impact_scores = {
            **factory_building.impact_scores, "wellbeing": -10,
        }
        db.commit()
    saved = client.get(f"/api/simulation/runs/{run_id}", headers=headers)
    assert saved.status_code == 200
    assert saved.json()["city_input"]["placements"] == state["placements"]
    assert saved.json()["city_context"] == result["city_context"]
    assert saved.json()["inputs"] == result["inputs"]
    client.cookies.clear()
    client.get("/api/profile", headers=headers)
    assert client.post("/api/simulation/run", headers=headers, json=body).status_code == 409


def test_simulation_requires_saved_city(api):
    client, _ = api
    client.get("/api/profile")
    response = client.post("/api/simulation/run", json={
        "placements": [{"x": 1, "y": 0, "type": "home"}],
    })
    assert response.status_code == 409
    assert "save your city" in response.json()["detail"].lower()


def test_hybrid_forecast_uses_selected_raw_inputs(api, monkeypatch):
    from backend.simulation.forecast import DefaultForecaster

    client, factory = api
    draws = iter([1, 29, 10, 2])
    monkeypatch.setattr("backend.services.simulation_inputs.secrets.randbelow", lambda count: next(draws))
    monkeypatch.setattr(
        "backend.simulation.simulation._choose_weather_profile",
        lambda profiles, _previous: next(profile for profile in profiles if profile.name == "moderate_flood"),
    )
    save_city_for_simulation(client, {"placements": [{"x": 1, "y": 0, "type": "home"}]})
    result = client.post("/api/simulation/run", json={"placements": [{"x": 1, "y": 0, "type": "home"}]})
    assert result.status_code == 200
    data = result.json()
    assert data["inputs"]["engine_type"] == "hybrid"
    assert data["forecast"]["model_id"] == "weather-forecast-v1"
    with factory() as db:
        rule = db.get(SimulationRule, data["rule_id"])
        forecaster = DefaultForecaster(rule.agent_config["model"])
    forecast_steps = data["forecast"]["steps"]
    assert [step["year"] for step in forecast_steps] == [
        stage["yr"] for stage in data["timeline"]
    ]
    for step in forecast_steps:
        plan_index = step["year"] // 5 - 1
        expected = forecaster.predict(
            data["inputs"]["weather_plan"][plan_index]["profile"]["severity"],
            data["inputs"]["economic_plan"][plan_index]["profile"]["recession_severity"],
            data["inputs"]["demographic_plan"][plan_index]["profile"]["growth_per_decade"],
            (step["year"] + 9) // 10,
        )
        assert step == {"year": step["year"], **expected}


def test_demographic_event_timing_is_saved_in_input_snapshot(api, monkeypatch):
    client, factory = api
    with factory() as db:
        demographic = db.scalars(select(DemographicsData).where(
            DemographicsData.name == "black_death_plague"
        )).one()
        demographic.metadata_json = {
            **demographic.metadata_json, "event_start_year": 5, "event_duration_years": 2
        }
        db.commit()
    draws = iter([1, 3, 0, 0])
    monkeypatch.setattr("backend.services.simulation_inputs.secrets.randbelow", lambda count: next(draws))
    monkeypatch.setattr(
        "backend.simulation.simulation._choose_demographic_event",
        lambda profiles: next(profile for profile in profiles if profile.name == "black_death_plague"),
    )
    save_city_for_simulation(client, {"placements": [{"x": 1, "y": 0, "type": "home"}]})
    result = client.post("/api/simulation/run", json={
        "placements": [{"x": 1, "y": 0, "type": "home"}],
    })
    assert result.status_code == 200
    data = result.json()
    metadata = data["inputs"]["demographics"]["metadata"]
    assert metadata["event_start_year"] == 5
    assert metadata["event_duration_years"] == 2
    event = next(event for event in data["historical_events"] if event["name"] == "black_death_plague")
    assert (event["start_year"], event["duration_years"]) == (5, 2)
    saved = client.get(f"/api/simulation/runs/{data['run_id']}")
    assert saved.status_code == 200
    assert saved.json()["inputs"]["demographics"]["metadata"] == metadata


def test_weather_schedule_and_actual_event_years_are_saved(api, monkeypatch):
    from backend.simulation.forecast import DefaultForecaster

    monkeypatch.setattr("backend.simulation.simulation.INITIAL_RESILIENCE", 100)
    client, factory = api
    from itertools import cycle
    planned_names = cycle(["minimal_flood", "heatwave_moderate", "drought_mild", "cold_wave_mild"])
    event_names = cycle(["minimal_flood", "heatwave_moderate", "drought_mild", "cold_wave_mild"])

    with factory() as db:
        for rule in db.scalars(select(SimulationRule)):
            rule.hyperparameters = {
                **rule.hyperparameters,
                "weather_disaster_probability": 1.0,
            }
        db.commit()

    def choose_weather(profiles, previous):
        name = next(planned_names)
        profile = next(profile for profile in profiles if profile.name == name)
        assert profile.weather_type != previous
        return profile

    def choose_disaster(profiles, previous, _popular_conditions):
        name = next(event_names)
        profile = next(profile for profile in profiles if profile.name == name)
        assert profile.weather_type != previous
        return profile

    monkeypatch.setattr("backend.simulation.simulation._choose_weather_profile", choose_weather)
    monkeypatch.setattr(
        "backend.simulation.simulation._choose_disaster_weather_profile",
        choose_disaster,
    )

    def select_inputs(db):
        return SimulationInputs(
            demographics=db.scalars(select(DemographicsData).where(DemographicsData.name == "baseline_historical")).one(),
            economics=db.scalars(select(EconomicsData).where(EconomicsData.name == "baseline")).one(),
            weather=db.scalars(select(WeatherData).where(WeatherData.name == "minimal_flood")).one(),
        )

    monkeypatch.setattr("backend.api_routers.simulation_api.select_random_inputs", select_inputs)
    body = {"placements": [{"x": 1, "y": 0, "type": "home"}]}
    save_city_for_simulation(client, body)
    response = client.post("/api/simulation/run", json=body)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["inputs"]["weather_years"] == list(range(5, 101, 5))
    assert data["inputs"]["weather_disaster_probability"] == 1
    assert data["inputs"]["weather_event_years"] == data["inputs"]["weather_years"]
    assert data["inputs"]["weather_year"] == 5
    assert data["annual_history"][4]["weather_events"][0]["event_year"] == 5
    assert data["annual_history"][9]["weather_events"][0]["event_year"] == 10
    assert [
        item["profile"]["name"] for item in data["inputs"]["weather_plan"][:4]
    ] == ["minimal_flood", "heatwave_moderate", "drought_mild", "cold_wave_mild"]
    assert data["annual_history"][4]["weather_events"][0]["weather"]["weather_type"] == "river_flood"
    heatwave = data["annual_history"][9]["weather_events"][0]["weather"]
    assert heatwave["weather_type"] == "heatwave"
    assert heatwave["input_profile_name"] == "heatwave_moderate"
    assert heatwave["forecast"]["p10"] <= heatwave["forecast"]["p50"] <= heatwave["forecast"]["p90"]
    with factory() as db:
        rule = db.get(SimulationRule, data["rule_id"])
        expected = DefaultForecaster(rule.agent_config["model"]).predict(55, 0, 0.06, 1)
    assert heatwave["forecast"] == expected["weather_severity"]
    saved = client.get(f"/api/simulation/runs/{data['run_id']}")
    assert saved.status_code == 200
    assert saved.json()["inputs"]["weather_years"] == data["inputs"]["weather_years"]
    assert saved.json()["inputs"]["weather_plan"] == data["inputs"]["weather_plan"]
    assert saved.json()["annual_history"] == data["annual_history"]


def test_five_year_scenario_plans_and_forecasts_are_saved(api, monkeypatch, baseline_simulation_inputs):
    from itertools import cycle

    monkeypatch.setattr("backend.simulation.simulation.INITIAL_RESILIENCE", 100)
    client, _ = api
    demographic_names = cycle(["black_death_plague", "refugee_influx"])
    economic_names = cycle(["great_depression", "economic_boom"])
    def select_demographic(profiles):
        name = next(demographic_names)
        return next(profile for profile in profiles if profile.name == name)
    def select_economic(profiles):
        name = next(economic_names)
        return next(profile for profile in profiles if profile.name == name)
    monkeypatch.setattr("backend.simulation.simulation._choose_demographic_event", select_demographic)
    monkeypatch.setattr("backend.simulation.simulation._choose_economic_event", select_economic)
    monkeypatch.setattr(
        "backend.simulation.simulation._choose_weather_profile",
        lambda profiles, _previous: next(profile for profile in profiles if profile.name == "minimal_flood"),
    )
    body = {"placements": [{"x": 1, "y": 0, "type": "home"}]}
    save_city_for_simulation(client, body)
    response = client.post("/api/simulation/run", json=body)
    assert response.status_code == 200, response.text
    result = response.json()
    assert [stage["yr"] for stage in result["timeline"][:2]] == [5, 10]
    assert [step["year"] for step in result["forecast"]["steps"][:2]] == [5, 10]
    assert result["inputs"]["demographic_plan"][0]["profile"]["name"] == "black_death_plague"
    assert result["inputs"]["economic_plan"][1]["profile"]["name"] == "economic_boom"
    assert result["inputs"]["weather_years"][:3] == [5, 10, 15]
    assert {
        event["historical_event"]["name"]
        for event in result["timeline"][1]["events"] if event["type"] == "historical"
    } == {"black_death_plague", "great_depression", "refugee_influx", "economic_boom"}
    saved = client.get(f"/api/simulation/runs/{result['run_id']}")
    assert saved.status_code == 200
    assert saved.json()["inputs"] == result["inputs"]
    assert saved.json()["timeline"] == result["timeline"]
    final = result["timeline"][-1]
    target_gaps = (
        ("wellbeing", 80 - final["wb"]),
        ("wealth", 80 - final["we"]),
        ("happiness", 80 - final["ha"]),
        ("resilience", 76 - final["R"]),
    )
    expected_focus = (
        None if result["summary"]["outcome"] == "flourishing"
        else max(target_gaps, key=lambda item: item[1])[0]
    )
    assert result["summary"]["planning_suggestion"] == expected_focus
    assert saved.json()["summary"] == result["summary"]


def test_invalid_random_input_fails_without_saving_run(api, monkeypatch):
    client, factory = api
    with factory() as db:
        weather = db.scalars(select(WeatherData).where(WeatherData.name == "moderate_flood")).one()
        weather.metadata_json = {"mitigation_categories": "invalid"}
        db.commit()
    draws = iter([0, 0, 10, 2])
    monkeypatch.setattr("backend.services.simulation_inputs.secrets.randbelow", lambda count: next(draws))
    body = {"placements": [{"x": 1, "y": 0, "type": "home"}]}
    save_city_for_simulation(client, body)
    response = client.post("/api/simulation/run", json=body)
    assert response.status_code == 503
    assert "mitigation categories" in response.json()["detail"]
    assert client.post("/api/simulation/metrics", json=body).status_code == 200
    with factory() as db:
        assert not list(db.scalars(select(SimulationRun)))


def test_rule_dataset_effects_and_timeline(api_without_infrastructure_penalties, baseline_simulation_inputs, monkeypatch):
    api = api_without_infrastructure_penalties
    client, factory = api
    monkeypatch.setattr("backend.simulation.simulation.INITIAL_RESILIENCE", 100)
    payload = city()
    payload["placements"] = [p for p in payload["placements"] if p["type"] not in ("school", "clinic", "park")]
    with factory() as db:
        payload["mastery"] = {lesson.key: 6 for lesson in db.scalars(select(Lesson).where(Lesson.language_code == "en"))}
        rule = db.scalar(select(SimulationRule).where(
            SimulationRule.name == "uat-hybrid", SimulationRule.version == 2
        ))
        payload["rule_id"] = rule.id
        rule.hyperparameters = {
            **rule.hyperparameters,
            "recession_year": 10,
            "weather_year": 20,
            "weather_disaster_probability": 1.0,
        }
        economics = db.scalar(select(EconomicsData).where(EconomicsData.name == "baseline"))
        economics.recession_severity = 0
        weather = db.scalar(select(WeatherData).where(WeatherData.name == "baseline"))
        moderate = db.scalar(select(WeatherData).where(WeatherData.name == "moderate_flood"))
        weather.weather_type = moderate.weather_type
        weather.severity = moderate.severity
        weather.wellbeing_impact = moderate.wellbeing_impact
        weather.wealth_impact = moderate.wealth_impact
        weather.happiness_impact = moderate.happiness_impact
        weather.duration_hours = moderate.duration_hours
        weather.recovery_days = moderate.recovery_days
        weather.metadata_json = moderate.metadata_json
        db.commit()
    save_city_for_simulation(client, payload)
    first = client.post("/api/simulation/run", json=payload)
    assert first.status_code == 200, first.text
    result = first.json()
    assert result["rule_version"] == 2
    assert set(result["summary"]) == {
        "score", "outcome", "planning_suggestion", "resilience_impacts",
        "essential_infrastructure",
    }
    assert result["forecast"]["model_id"] == "default-synthetic-forecast-v2"
    assert result["timeline"][0]["eventType"] == "weather"
    assert result["timeline"][1]["eventType"] == "weather"
    with factory() as db:
        db.scalar(select(EconomicsData).where(EconomicsData.name == "baseline")).recession_severity = 60
        weather = db.scalar(select(WeatherData).where(WeatherData.name == "baseline"))
        severe = db.scalar(select(WeatherData).where(WeatherData.name == "extreme_flood"))
        weather.severity = severe.severity
        weather.wellbeing_impact = severe.wellbeing_impact
        weather.wealth_impact = severe.wealth_impact
        weather.happiness_impact = severe.happiness_impact
        weather.duration_hours = severe.duration_hours
        weather.recovery_days = severe.recovery_days
        weather.metadata_json = severe.metadata_json
        db.commit()
    second = client.post("/api/simulation/run", json=payload).json()["timeline"]
    assert second[0]["we"] <= result["timeline"][0]["we"]
    assert second[1]["wb"] < result["timeline"][1]["wb"]


def test_invalid_city_and_missing_rule(api):
    client, _ = api
    save_city_for_simulation(client, {"placements": []})
    assert client.post("/api/simulation/run", json={"placements": []}).status_code == 422
    assert client.post("/api/simulation/metrics", json={"placements": [{"x": 5, "y": 0, "type": "home"}]}).status_code == 422
    assert client.post("/api/simulation/metrics", json={"placements": [{"x": 1, "y": 0, "type": "factory"}]}).status_code == 422
    assert client.post("/api/simulation/metrics", json={"placements": [], "mastery": {"fake": 5}}).status_code == 422
    assert client.post("/api/simulation/metrics", json={"placements": [], "rule_id": 9999}).status_code == 404


def test_hybrid_forecast_reproducibility_and_integrity(api, baseline_simulation_inputs, monkeypatch):
    client, factory = api
    payload = city()
    with factory() as db:
        rule = db.scalar(select(SimulationRule).where(
            SimulationRule.name == "uat-hybrid", SimulationRule.version == 2
        ))
        rule.hyperparameters = {**rule.hyperparameters, "weather_disaster_probability": 1.0}
        db.commit()
        payload["rule_id"] = rule.id
    monkeypatch.setattr(
        "backend.simulation.simulation._choose_demographic_event",
        lambda profiles: next(profile for profile in profiles if profile.name == "refugee_influx"),
    )
    monkeypatch.setattr(
        "backend.simulation.simulation._choose_economic_event",
        lambda profiles: next(profile for profile in profiles if profile.name == "economic_boom"),
    )
    monkeypatch.setattr(
        "backend.simulation.simulation._choose_weather_profile",
        lambda profiles, _previous: next(profile for profile in profiles if profile.name == "minimal_flood"),
    )
    monkeypatch.setattr(
        "backend.simulation.simulation._choose_disaster_weather_profile",
        lambda profiles, _previous, _conditions: next(
            profile for profile in profiles if profile.name == "minimal_flood"
        ),
    )
    save_city_for_simulation(client, payload)
    first = client.post("/api/simulation/run", json=payload)
    assert first.status_code == 200
    second = client.post("/api/simulation/run", json=payload).json()
    assert first.json()["run_id"] != second["run_id"]
    for key in ("timeline", "summary", "forecast", "initial_metrics", "inputs"):
        assert first.json()[key] == second[key]
    forecast = first.json()["forecast"]
    assert len(forecast["steps"]) == len(first.json()["timeline"])
    assert [step["year"] for step in forecast["steps"]] == [
        stage["yr"] for stage in first.json()["timeline"]
    ]
    for step in forecast["steps"]:
        for key in ("weather_severity", "recession_severity", "growth_per_decade"):
            assert step[key]["p10"] <= step[key]["p50"] <= step[key]["p90"]
    with factory() as db:
        rule = db.scalar(select(SimulationRule).where(
            SimulationRule.name == "uat-hybrid", SimulationRule.version == 2
        ))
        rule.agent_config = {**rule.agent_config, "model": {**rule.agent_config["model"], "sha256": "bad"}}
        db.commit()
    assert client.post("/api/simulation/run", json=payload).status_code == 503


def test_deterministic_rule_remains_selectable(api):
    client, factory = api
    with factory() as db:
        rule_id = db.scalar(select(SimulationRule.id).where(SimulationRule.name == "baseline"))
    payload = {**city(), "rule_id": rule_id}
    save_city_for_simulation(client, payload)
    response = client.post("/api/simulation/run", json=payload)
    assert response.status_code == 200
    assert response.json()["forecast"] is None


def test_original_hybrid_rule_remains_selectable(api):
    client, factory = api
    with factory() as db:
        rule_id = db.scalar(select(SimulationRule.id).where(
            SimulationRule.name == "uat-hybrid", SimulationRule.version == 1
        ))
    save_city_for_simulation(client, city())
    response = client.post("/api/simulation/run", json={**city(), "rule_id": rule_id})
    assert response.status_code == 200
    assert response.json()["rule_version"] == 1
    assert response.json()["forecast"]["model_id"] == "uat-synthetic-forecast-v1"


def test_existing_installation_keeps_new_hybrid_rule_inactive(api):
    client, factory = api
    with factory() as db:
        new_rule = db.scalar(select(SimulationRule).where(
            SimulationRule.name == "uat-hybrid", SimulationRule.version == 2
        ))
        db.delete(new_rule)
        default_rule = db.scalar(select(SimulationRule).where(
            SimulationRule.name == "uat-hybrid", SimulationRule.version == 3
        ))
        default_rule.active = False
        db.commit()
        seed_database(db)
        seed_database(db)
        new_rules = db.scalars(select(SimulationRule).where(
            SimulationRule.name == "uat-hybrid", SimulationRule.version == 2
        )).all()
        assert len(new_rules) == 1
        assert new_rules[0].active is False
    save_city_for_simulation(client, city())
    response = client.post("/api/simulation/run", json=city())
    assert response.status_code == 200
    assert response.json()["rule_version"] == 1


def test_synthetic_training_artifact_and_holdout():
    directory = Path(__file__).resolve().parent.parent / "data" / "ml"
    model = json.loads((directory / "uat_forecaster_v1.json").read_text())
    assert model["training"]["dataset_sha256"] == hashlib.sha256(
        (directory / "synthetic_forecasts_v1.csv").read_bytes()
    ).hexdigest()
    assert model["training"]["train_rows"] == 840
    assert model["training"]["test_rows"] == 120
    mae = model["training"]["holdout_mae"]
    assert mae["weather_severity"] < 0.5
    assert mae["recession_severity"] < 0.5
    assert mae["growth_per_decade"] < 0.0002


def test_flourishing_requires_all_objectives(api):
    _, factory = api
    with factory() as db:
        engine = CitySimulation(db, CityInput(placements=[{"x": 1, "y": 0, "type": "home"}]))
        final = {"wb": 80, "we": 80, "ha": 80, "R": 76, "dead": 0}
        flourishing = engine.summary([final])
        assert flourishing["outcome"] == "flourishing"
        assert flourishing["planning_suggestion"] is None
        for metric in ("wb", "we", "ha"):
            below_target = {**final, metric: 79}
            summary = engine.summary([below_target])
            assert summary["outcome"] == "fragile"
            assert summary["planning_suggestion"] == {
                "wb": "wellbeing",
                "we": "wealth",
                "ha": "happiness",
            }[metric]
        for resilience in (75, 74):
            below_resilience_target = {**final, "R": resilience}
            summary = engine.summary([below_resilience_target])
            assert summary["outcome"] == "fragile"
            assert summary["planning_suggestion"] == "resilience"


def test_weather_with_zero_projected_population(api, baseline_simulation_inputs, monkeypatch):
    client, factory = api
    with factory() as db:
        demographic = db.scalar(select(DemographicsData).where(DemographicsData.name == "baseline_historical"))
        demographic.people_per_home = 1
        demographic.growth_per_decade = -0.1
        rule = db.scalar(select(SimulationRule).where(SimulationRule.name == "baseline"))
        weather = db.scalar(select(WeatherData).where(WeatherData.name == "baseline"))
        severe = db.scalar(select(WeatherData).where(WeatherData.name == "extreme_flood"))
        weather.weather_type = severe.weather_type
        weather.severity = severe.severity
        weather.wellbeing_impact = severe.wellbeing_impact
        weather.wealth_impact = severe.wealth_impact
        weather.happiness_impact = severe.happiness_impact
        weather.duration_hours = severe.duration_hours
        weather.recovery_days = severe.recovery_days
        weather.metadata_json = severe.metadata_json
        rule.hyperparameters = {
            **rule.hyperparameters,
            "weather_year": 70,
            "unrest_year": 80,
            "weather_disaster_probability": 1.0,
        }
        rule_id = rule.id
        db.commit()
    monkeypatch.setattr(
        "backend.simulation.simulation._choose_disaster_weather_profile",
        lambda profiles, _previous, _conditions: next(
            profile for profile in profiles if profile.name == "extreme_flood"
        ),
    )
    payload = city()
    payload["mastery"] = {key: 6 for key in payload["mastery"]}
    payload["rule_id"] = rule_id
    save_city_for_simulation(client, payload)
    response = client.post("/api/simulation/run", json=payload)
    assert response.status_code == 200
    assert response.json()["timeline"]


def test_anonymous_profile_and_google_login(api, monkeypatch):
    client, factory = api
    profile = client.get("/api/profile").json()
    assert not profile["authenticated"]
    assert profile["profile_role"] == 1
    assert profile["profile_status"] == 0
    assert profile["created_at"]
    assert profile["updated_at"]
    assert profile["last_login_at"] is None
    assert client.get("/api/profile").json()["id"] == profile["id"]
    csrf = client.get("/api/auth/google/csrf").json()["csrfToken"]
    monkeypatch.setattr("backend.main.GOOGLE_CLIENT_ID", "test-client")
    monkeypatch.setattr("backend.main.id_token.verify_oauth2_token", lambda *args: {
        "sub": "google-user", "iss": "https://accounts.google.com",
        "name": "Test", "email": "test@example.com", "email_verified": True,
    })
    login = client.post("/api/auth/google", json={"credential": "test", "csrfToken": csrf})
    assert login.status_code == 200
    assert login.json()["user"]["id"] == profile["id"]
    assert login.json()["user"]["profile_role"] == 1
    assert login.json()["user"]["profile_status"] == 1
    assert login.json()["user"]["last_login_at"]
    assert client.get("/api/profile").json()["authenticated"]
    assert client.post("/api/auth/google", json={"credential": "test", "csrfToken": csrf}).status_code == 403
    with factory() as db:
        assert db.get(UserProfile, profile["id"]).google_sub == "google-user"
    csrf = client.get("/api/auth/csrf").json()["csrfToken"]
    assert client.post("/api/auth/logout", json={"csrfToken": csrf}).status_code == 200
    assert not client.get("/api/profile").json()["authenticated"]


def test_history_is_persistent_paginated_and_profile_scoped(api):
    client, factory = api
    assert client.get("/api/simulation/runs").status_code == 401
    payload = {"placements": [{"x": 1, "y": 0, "type": "home"}], "mastery": {}}
    save_city_for_simulation(client, payload)
    run_ids = []
    for _ in range(11):
        response = client.post("/api/simulation/run", json=payload)
        assert response.status_code == 200
        run_ids.append(response.json()["run_id"])
    listing = client.get("/api/simulation/runs")
    assert listing.headers["cache-control"] == "no-store"
    assert listing.json()["total"] == 11
    assert len(listing.json()["items"]) == 10
    assert listing.json()["items"][0]["id"] == run_ids[-1]
    assert client.get("/api/simulation/runs?page=2").json()["items"][0]["id"] == run_ids[0]
    assert client.get("/api/simulation/runs?page=0").status_code == 422
    detail = client.get(f"/api/simulation/runs/{run_ids[0]}")
    assert detail.json()["city_input"]["placements"] == payload["placements"]
    assert detail.json()["timeline"]
    assert detail.json()["created_at"].endswith("Z") or detail.json()["created_at"].endswith("+00:00")
    assert detail.headers["cache-control"] == "no-store"
    assert client.post("/api/simulation/run", json={"placements": []}).status_code == 200
    assert client.get("/api/simulation/runs").json()["total"] == 12
    client.cookies.clear()
    assert client.get(f"/api/simulation/runs/{run_ids[0]}").status_code == 401
    client.get("/api/profile")
    assert client.get("/api/simulation/runs").json()["total"] == 0
    assert client.get(f"/api/simulation/runs/{run_ids[0]}").status_code == 404
    with factory() as db:
        assert len(db.scalars(select(SimulationRun)).all()) == 12


def test_history_save_failure_does_not_report_success(api):
    client, factory = api
    save_city_for_simulation(client, {"placements": [{"x": 1, "y": 0, "type": "home"}]})

    def fail_insert(mapper, connection, target):
        raise RuntimeError("Storage unavailable")

    event.listen(SimulationRun, "before_insert", fail_insert)
    try:
        with pytest.raises(RuntimeError, match="Storage unavailable"):
            client.post("/api/simulation/run", json={"placements": [{"x": 1, "y": 0, "type": "home"}]})
    finally:
        event.remove(SimulationRun, "before_insert", fail_insert)
    with factory() as db:
        assert db.scalars(select(SimulationRun)).all() == []


def test_history_follows_google_profile_without_merging(api, monkeypatch):
    client, _ = api
    payload = {"placements": [{"x": 1, "y": 0, "type": "home"}]}
    monkeypatch.setattr("backend.main.GOOGLE_CLIENT_ID", "test-client")
    monkeypatch.setattr("backend.main.id_token.verify_oauth2_token", lambda *args: {
        "sub": "google-user", "iss": "https://accounts.google.com", "name": "Test",
    })
    save_city_for_simulation(client, payload)
    first = client.post("/api/simulation/run", json=payload).json()["run_id"]
    csrf = client.get("/api/auth/google/csrf").json()["csrfToken"]
    assert client.post("/api/auth/google", json={"credential": "test", "csrfToken": csrf}).status_code == 200
    assert client.get(f"/api/simulation/runs/{first}").status_code == 200
    csrf = client.get("/api/auth/csrf").json()["csrfToken"]
    assert client.post("/api/auth/logout", json={"csrfToken": csrf}).status_code == 200
    save_city_for_simulation(client, payload)
    second = client.post("/api/simulation/run", json=payload).json()["run_id"]
    csrf = client.get("/api/auth/google/csrf").json()["csrfToken"]
    assert client.post("/api/auth/google", json={"credential": "test", "csrfToken": csrf}).status_code == 200
    assert client.get(f"/api/simulation/runs/{first}").status_code == 200
    assert client.get(f"/api/simulation/runs/{second}").status_code == 404


def account_post(client, path, **body):
    token = client.get("/api/auth/csrf").json()["csrfToken"]
    return client.post(path, json={**body, "csrfToken": token})


def sample_game_state():
    return {
        "schemaVersion": 1, "catalogVersion": "scenarios-v1",
        "placements": [{"x": 1, "y": 0, "type": "home"}],
        "mastery": {"local_business-easy-001": 3}, "energy": 7,
        "notes": [{"lessonId": "local_business-easy-001", "x": "My note"}],
        "drafts": {"local_business-easy-001": "unfinished note"},
        "selectedBuilding": "home", "currentLesson": "local_business-easy-001",
        "quiz": {"lessonId": "local_business-easy-001", "question": 0, "points": 3,
                 "locked": True, "selectedOption": 0},
        "quizResult": None, "lessonLevel": "easy", "lessonPage": 0,
        "buildingCategory": "housing", "lastRunId": None,
        "camera": None,
        "previousSimulationScore": None, "cityChangesSinceRun": 0, "simulationAttemptCount": 0,
    }


def test_random_easy_lesson_path_unlocks_categories_in_order(api):
    client, _factory = api
    content = get_all_content(client, "en")
    lessons = {lesson["id"]: lesson for lesson in content["lessons"]}
    path = client.get("/api/lesson-path").json()["lessons"]
    assert len(path) == len(set(path)) == 21
    assert all(lessons[key]["difficulty"] == "easy" and key.endswith("-easy-001") for key in path)
    assert len({lessons[key]["unlockCategoryId"] for key in path}) == 21
    path.sort(key=lambda key: key != "education-easy-001")
    vietnamese = client.get("/api/content", params=[
        ("language", "vi"), ("difficulty", "easy"), ("page_size", "21"),
        *(("lesson_path", key) for key in path),
    ])
    assert vietnamese.status_code == 200
    assert [lesson["id"] for lesson in vietnamese.json()["lessons"]] == path
    assert all(
        lesson["unlockCategoryId"] == lessons[lesson["id"]]["unlockCategoryId"]
        for lesson in vietnamese.json()["lessons"]
    )
    catalog = load_catalog()
    category = lessons[path[0]]["unlockCategoryId"]
    building = next(item["id"] for item in catalog["buildings"]
                    if item["category"] == category and item["id"] not in ("home", "bridge"))
    placements = [{"x": 1, "y": 0, "type": "home"}, {"x": 2, "y": 0, "type": building}]
    base = {"placements": placements, "lesson_path": path}
    assert client.post("/api/simulation/metrics", json={**base, "mastery": {path[1]: 6}}).status_code == 422
    assert client.post("/api/simulation/metrics", json={**base, "mastery": {path[0]: 3}}).status_code == 200
    client.get("/api/profile")
    state = {**sample_game_state(), "placements": placements, "mastery": {path[0]: 3},
             "lessonPath": path, "notes": [], "drafts": {}, "currentLesson": None, "quiz": None}
    assert client.put("/api/game-state", json={"revision": 0, "state": state}).status_code == 200
    assert client.get("/api/game-state").json()["state"]["lessonPath"] == path
    assert client.put("/api/game-state", json={"revision": 1, "state": {
        **state, "mastery": {path[1]: 6},
    }}).status_code == 422
    extra_quiz = {"lessonId": "housing-hard-001", "question": 0, "points": 0,
                  "locked": False, "selectedOption": None}
    assert client.put("/api/game-state", json={"revision": 1, "state": {
        **state, "currentLesson": extra_quiz["lessonId"], "quiz": extra_quiz,
    }}).status_code == 200
    assert client.put("/api/game-state", json={"revision": 2, "state": {
        **state, "quiz": {**extra_quiz, "lessonId": path[2]},
    }}).status_code == 422
    assert client.put("/api/game-state", json={"revision": 2, "state": {
        **state, "mastery": {path[0]: 3, extra_quiz["lessonId"]: 6}, "energy": 13,
        "currentLesson": extra_quiz["lessonId"],
        "quizResult": {"lessonId": extra_quiz["lessonId"], "score": 6,
                       "energyEarned": 6, "unlockedBuildings": []},
    }}).status_code == 200
    saved = client.get("/api/game-state").json()["state"]
    assert saved["energy"] == 13
    assert saved["quizResult"]["unlockedBuildings"] == []
    assert client.put("/api/game-state", json={"revision": 3, "state": {
        **state, "mastery": dict.fromkeys(path, 3),
    }}).status_code == 200
    assert client.post("/api/simulation/metrics", json={
        **base, "lesson_path": path[:7] + [path[0]] + path[8:], "mastery": {path[0]: 3},
    }).status_code == 422


def test_simulation_uses_category_starter_mastery_with_additional_lessons(api):
    client, factory = api
    path = client.get("/api/lesson-path").json()["lessons"]
    path.sort(key=lambda key: key != "education-easy-001")
    placements = [{"x": 1, "y": 0, "type": "home"}, {"x": 2, "y": 0, "type": "library"}]
    mastery = {"education-easy-001": 3, "education-hard-001": 6}
    city = CityInput(placements=placements, mastery=mastery, lesson_path=path)

    with factory() as db:
        engine = CitySimulation(db, city)
        assert engine.mastery("home") == 1
        assert engine.mastery("library") == 1
        assert engine.metrics_calculator.effective_capacity("library") == (
            engine.buildings["library"].metadata_json["capacity"]
        )
        assert set(engine.lessons) == set(path) | set(mastery)
        effects = engine.metrics_calculator._lesson_effects()
        for metric in ("wellbeing", "wealth", "happiness"):
            assert effects[metric] == pytest.approx(
                (engine.lessons["education-easy-001"].impact_scores[metric] * 0.5
                 + engine.lessons["education-hard-001"].impact_scores[metric])
                * engine.p["lesson_impact_scale"]
            )
        path_metrics = engine.metrics()
        without_path = CitySimulation(db, CityInput(placements=placements, mastery=mastery))
        assert without_path.metrics() == path_metrics

    locked = client.post("/api/simulation/metrics", json={
        "placements": placements,
        "mastery": {"education-hard-001": 6},
        "lesson_path": path,
    })
    assert locked.status_code == 422
    assert locked.json()["detail"] == "Building is locked: library"


def test_lesson_path_requires_complete_bilingual_coverage(api):
    client, factory = api
    with factory() as db:
        rows = db.scalars(select(Lesson).where(
            Lesson.key.like("religion-%"), Lesson.language_code == "vi"
        )).all()
        for lesson in rows:
            lesson.status = "draft"
        db.commit()
    response = client.get("/api/lesson-path")
    assert response.status_code == 503
    assert "cannot cover" in response.json()["detail"]


def test_lesson_path_randomizes_categories_and_selects_first_easy_lessons(api, monkeypatch):
    import random
    from backend.services import lesson_progression

    client, _factory = api
    monkeypatch.setattr(lesson_progression.random, "SystemRandom", lambda: random.Random(17))
    first = client.get("/api/lesson-path").json()["lessons"]
    assert client.get("/api/lesson-path").json()["lessons"] == first
    monkeypatch.setattr(lesson_progression.random, "SystemRandom", lambda: random.Random(42))
    second = client.get("/api/lesson-path").json()["lessons"]
    assert second != first
    content = get_all_content(client, "en")
    lessons = {item["id"]: item for item in content["lessons"]}
    assert all(lessons[key]["difficulty"] == "easy" and key.endswith("-easy-001") for key in second)
    assert len({lessons[key]["unlockCategoryId"] for key in second}) == 21


def test_protected_natural_areas_are_rejected_by_game_state_and_simulations(api):
    from backend.models.city_map import CityMap

    client, factory = api
    types = ("forest", "mountain", "water", "wetland", "desert", "grassland")
    with factory() as db:
        city_map = CityMap(name="Nature", metadata_json={"grid": {
            "width": 15, "height": 12, "cell_size": 1.18, "river": [7] * 12,
            "natural_areas": [{"x": index, "y": 0, "type": kind} for index, kind in enumerate(types)],
        }})
        db.add(city_map)
        db.commit()
        map_id = city_map.id
    headers = {"X-City-Map": map_id}
    client.get("/api/profile")
    for x, kind in enumerate(types):
        state = {**sample_game_state(), "cityMapId": map_id,
                 "placements": [{"x": x, "y": 0, "type": "home"}]}
        assert client.put("/api/game-state", headers=headers, json={"revision": 0, "state": state}).status_code == 422, kind
        city = {"city_map_id": map_id, "placements": [{"x": x, "y": 0, "type": "home"}]}
        assert client.post("/api/simulation/metrics", headers=headers, json=city).status_code == 422, kind
        assert client.post("/api/simulation/run", headers=headers, json=city).status_code == 409, kind

    bridge_on_protected = {"city_map_id": map_id, "placements": [
        {"x": 8, "y": 0, "type": "home"}, {"x": 0, "y": 0, "type": "bridge"}
    ], "mastery": {"transport_networks-easy-001": 3}}
    assert client.post("/api/simulation/metrics", headers=headers, json=bridge_on_protected).status_code == 422

    placements = [{"x": 8, "y": 0, "type": "home"}, {"x": 7, "y": 0, "type": "bridge"}]
    mastery = {"transport_networks-easy-001": 3}
    state = {**sample_game_state(), "cityMapId": map_id, "placements": placements,
             "mastery": mastery, "notes": [], "drafts": {}, "currentLesson": None, "quiz": None}
    assert client.put("/api/game-state", headers=headers, json={"revision": 0, "state": state}).status_code == 200
    city = {"city_map_id": map_id, "placements": placements, "mastery": mastery}
    assert client.post("/api/simulation/metrics", headers=headers, json=city).status_code == 200
    assert client.post("/api/simulation/run", headers=headers, json=city).status_code == 200


def test_waterfront_buildings_must_be_on_land_next_to_the_river(api):
    from backend.models.city_map import CityMap

    client, factory = api
    with factory() as db:
        city_map = CityMap(name="Waterfront validation", metadata_json={"grid": {
            "width": 15, "height": 12, "cell_size": 1.18, "river": [7] * 12,
        }})
        db.add(city_map)
        db.commit()
        map_id = city_map.id

    headers = {"X-City-Map": map_id}
    client.get("/api/profile")
    waterfront_mastery = {
        "transport_networks-easy-001": 3,
        "flood_protection-easy-001": 3,
    }
    revision = 0
    for building_type in (
        "port", "ferry_terminal", "flood_barrier", "flood_pumping_station",
    ):
        valid_placements = [
            {"x": 9, "y": 1, "type": "home"},
            {"x": 8, "y": 1, "type": building_type},
        ]
        valid_city = {
            "city_map_id": map_id,
            "placements": valid_placements,
            "mastery": waterfront_mastery,
        }
        assert client.post("/api/simulation/metrics", headers=headers, json=valid_city).status_code == 200

        invalid_placements = [
            {"x": 9, "y": 1, "type": "home"},
            {"x": 4, "y": 1, "type": building_type},
        ]
        invalid_city = {**valid_city, "placements": invalid_placements}
        assert client.post("/api/simulation/metrics", headers=headers, json=invalid_city).status_code == 422
        river_city = {
            **valid_city,
            "placements": [
                {"x": 9, "y": 1, "type": "home"},
                {"x": 7, "y": 1, "type": building_type},
            ],
        }
        assert client.post("/api/simulation/metrics", headers=headers, json=river_city).status_code == 422

        valid_state = {
            **sample_game_state(),
            "cityMapId": map_id,
            "placements": valid_placements,
            "mastery": waterfront_mastery,
            "notes": [],
            "drafts": {},
            "currentLesson": None,
            "quiz": None,
        }
        assert client.put("/api/game-state", headers=headers, json={
            "revision": revision, "state": valid_state
        }).status_code == 200
        revision += 1
        assert client.post("/api/simulation/run", headers=headers, json=valid_city).status_code == 200
        invalid_state = {**valid_state, "placements": invalid_placements}
        assert client.put("/api/game-state", headers=headers, json={
            "revision": revision, "state": invalid_state
        }).status_code == 422


def test_street_lighting_requires_road_for_save_and_simulation(api):
    from backend.models.city_map import CityMap

    client, factory = api
    with factory() as db:
        city_map = CityMap(name="Street lighting validation", metadata_json={"grid": {
            "width": 15, "height": 12, "cell_size": 1.18, "river": [7] * 12,
            "natural_areas": [{"x": 2, "y": 2, "type": "forest"}],
        }})
        db.add(city_map)
        db.commit()
        map_id = city_map.id

    headers = {"X-City-Map": map_id}
    client.get("/api/profile")
    mastery = {"public_safety-easy-001": 3}
    state = {
        **sample_game_state(), "cityMapId": map_id, "mastery": mastery,
        "notes": [], "drafts": {}, "currentLesson": None, "quiz": None,
    }
    for x, y in ((1, 1), (7, 2), (2, 2)):
        placements = [
            {"x": 9, "y": 1, "type": "home"},
            {"x": x, "y": y, "type": "street_lighting"},
        ]
        city = {"city_map_id": map_id, "placements": placements, "mastery": mastery}
        assert client.post("/api/simulation/metrics", headers=headers, json=city).status_code == 422
        assert client.put("/api/game-state", headers=headers, json={
            "revision": 0, "state": {**state, "placements": placements},
        }).status_code == 422

    placements = [
        {"x": 9, "y": 1, "type": "home"},
        {"x": 2, "y": 1, "type": "street_lighting"},
    ]
    city = {"city_map_id": map_id, "placements": placements, "mastery": mastery}
    assert client.put("/api/game-state", headers=headers, json={
        "revision": 0, "state": {**state, "placements": placements},
    }).status_code == 200
    assert client.post("/api/simulation/metrics", headers=headers, json=city).status_code == 200
    result = client.post("/api/simulation/run", headers=headers, json=city)
    assert result.status_code == 200, result.text
    assert client.get("/api/game-state", headers=headers).json()["state"]["placements"] == placements


def test_selected_maps_have_independent_progress_and_geometry(api):
    from backend.models.city_map import CityMap

    client, factory = api
    with factory() as db:
        maps = [
            CityMap(name="West", metadata_json={
                "grid": {"width": 15, "height": 12, "cell_size": 1.18, "river": [3] * 12},
                "names": {"vi": "Phía Tây"},
            }),
            CityMap(name="East", metadata_json={"grid": {
                "width": 18, "height": 16, "cell_size": 1.18, "river": [10] * 16,
            }}),
        ]
        db.add_all(maps)
        db.commit()
        west, east = [item.id for item in maps]

    client.get("/api/profile")
    west_headers, east_headers = {"X-City-Map": west}, {"X-City-Map": east}
    west_state = {**sample_game_state(), "cityMapId": west, "energy": 10}
    east_state = {**sample_game_state(), "cityMapId": east, "energy": 20,
                  "placements": [{"x": 17, "y": 15, "type": "home"}]}
    assert client.get(f"/api/city-maps/{west}").json()["name"] == "West"
    assert client.get(f"/api/city-maps/{west}", params={"language": "vi"}).json()["name"] == "Phía Tây"
    assert client.get("/api/game-state", headers=west_headers).json()["state"] is None
    assert client.put("/api/game-state", headers=west_headers,
                      json={"revision": 0, "state": west_state}).status_code == 200
    assert client.put("/api/game-state", headers=east_headers,
                      json={"revision": 0, "state": east_state}).status_code == 200
    assert client.get("/api/game-state", headers=west_headers).json()["state"] == west_state
    assert client.get("/api/game-state", headers=east_headers).json()["state"] == east_state
    assert client.get("/api/game-state").json()["state"] is None
    assert client.put("/api/game-state", headers=west_headers,
                      json={"revision": 0, "state": west_state}).status_code == 409
    assert client.put("/api/game-state", headers=east_headers,
                      json={"revision": 1, "state": west_state}).status_code == 422
    water = {**west_state, "placements": [{"x": 3, "y": 0, "type": "home"}]}
    assert client.put("/api/game-state", headers=west_headers,
                      json={"revision": 1, "state": water}).status_code == 422

    input_city = {"city_map_id": east, "placements": east_state["placements"], "mastery": {}}
    run = client.post("/api/simulation/run", headers=east_headers, json=input_city)
    assert run.status_code == 200
    run_id = run.json()["run_id"]
    assert client.get(f"/api/simulation/runs/{run_id}", headers=east_headers).status_code == 200
    assert client.get(f"/api/simulation/runs/{run_id}", headers=west_headers).status_code == 404
    assert client.post("/api/simulation/metrics", headers=west_headers, json=input_city).status_code == 422
    assert client.get("/api/game-state", headers={"X-City-Map": "invalid"}).status_code == 400
    client.cookies.clear()
    client.get("/api/profile")
    assert client.get("/api/game-state", headers=east_headers).json()["state"] is None
    assert client.get(f"/api/simulation/runs/{run_id}", headers=east_headers).status_code == 404


def test_saved_map_states_produce_independent_current_metrics(api):
    from backend.models.city_map import CityMap

    client, factory = api
    with factory() as db:
        maps = [CityMap(name=name, metadata_json={"grid": {
            "width": 15, "height": 12, "cell_size": 1.18, "river": [5] * 12,
        }}) for name in ("Market city", "Housing city")]
        db.add_all(maps)
        db.commit()
        market_map, housing_map = [item.id for item in maps]

    inputs = [
        {"city_map_id": market_map, "placements": [
            {"x": 1, "y": 0, "type": "home"},
            {"x": 2, "y": 0, "type": "market"},
        ], "mastery": {"local_business-easy-001": 3}},
        {"city_map_id": housing_map, "placements": [
            {"x": 1, "y": 0, "type": "home"},
        ], "mastery": {}},
    ]
    scores = []
    for city_input in inputs:
        headers = {"X-City-Map": city_input["city_map_id"]}
        save_city_for_simulation(client, city_input, headers)
        state = client.get("/api/game-state", headers=headers).json()["state"]
        response = client.post("/api/simulation/metrics", headers=headers, json={
            "city_map_id": state["cityMapId"],
            "placements": state["placements"],
            "mastery": state["mastery"],
            "lesson_path": state.get("lessonPath", []),
        })
        assert response.status_code == 200
        scores.append(response.json())
    assert scores[0]["we"] > scores[1]["we"]
    client.cookies.clear()
    client.get("/api/profile")
    assert client.get("/api/game-state", headers={"X-City-Map": market_map}).json()["state"] is None


def test_city_map_list_supports_offsets_and_reports_total(api):
    from backend.models.city_map import CityMap

    client, factory = api
    with factory() as db:
        db.add_all([
            CityMap(name=f"Map {index}", metadata_json={"grid": {
                "width": 15, "height": 12, "cell_size": 1.18, "river": [5] * 12,
            }})
            for index in range(8)
        ])
        db.commit()
        expected_ids = [
            item.id for item in db.scalars(
                select(CityMap).order_by(CityMap.created_at, CityMap.id)
            )
        ]

    default_page = client.get("/api/city-maps").json()
    assert default_page["page_size"] == 6
    assert len(default_page["items"]) == 6
    assert default_page["total"] == 8
    first = client.get("/api/city-maps", params={"page_size": 5, "offset": 0}).json()
    second = client.get(
        "/api/city-maps",
        params={"page": 2, "page_size": 6, "offset": 5},
    ).json()
    assert first["total"] == second["total"] == 8
    assert first["items"] and len(first["items"]) == 5
    assert [item["id"] for item in first["items"]] == expected_ids[:5]
    assert [item["id"] for item in second["items"]] == expected_ids[5:]


def test_guest_map_progress_transfers_without_overwriting_account(api):
    from backend.models.city_map import CityMap

    client, factory = api
    with factory() as db:
        maps = [CityMap(name=name, metadata_json={"grid": {
            "width": 15, "height": 12, "cell_size": 1.18, "river": [5] * 12,
        }}) for name in ("First", "Second")]
        db.add_all(maps)
        db.commit()
        first, second = [item.id for item in maps]

    assert account_post(client, "/api/auth/register", name="Alice", email="alice@example.com",
                        password="password-for-alice").status_code == 200
    account_state = {**sample_game_state(), "cityMapId": first, "energy": 10}
    assert client.put("/api/game-state", headers={"X-City-Map": first},
                      json={"revision": 0, "state": account_state}).status_code == 200
    assert account_post(client, "/api/auth/logout").status_code == 200
    client.get("/api/profile")
    guest_first = {**account_state, "energy": 20}
    guest_second = {**account_state, "cityMapId": second, "energy": 30}
    for map_id, state in ((first, guest_first), (second, guest_second)):
        assert client.put("/api/game-state", headers={"X-City-Map": map_id},
                          json={"revision": 0, "state": state}).status_code == 200
    assert account_post(client, "/api/auth/login", email="alice@example.com",
                        password="password-for-alice").status_code == 200
    assert client.get("/api/game-state", headers={"X-City-Map": first}).json()["state"] == account_state
    assert client.get("/api/game-state", headers={"X-City-Map": second}).json()["state"] == guest_second


def test_linked_accounts_archive_conflicting_map_progress(api, monkeypatch):
    from backend.models.city_map import CityMap

    client, factory = api
    with factory() as db:
        city_map = CityMap(name="Map", metadata_json={"grid": {
            "width": 15, "height": 12, "cell_size": 1.18, "river": [5] * 12,
        }})
        db.add(city_map)
        db.commit()
        map_id = city_map.id
    headers = {"X-City-Map": map_id}
    monkeypatch.setattr("backend.main.GOOGLE_CLIENT_ID", "test-client")
    monkeypatch.setattr("backend.main.id_token.verify_oauth2_token", lambda *args: {
        "sub": "google-user", "iss": "https://accounts.google.com", "name": "Google Name",
    })
    assert account_post(client, "/api/auth/google", credential="valid").status_code == 200
    google_state = {**sample_game_state(), "cityMapId": map_id}
    assert client.put("/api/game-state", headers=headers,
                      json={"revision": 0, "state": google_state}).status_code == 200
    assert account_post(client, "/api/auth/logout").status_code == 200
    assert account_post(client, "/api/auth/register", name="Local", email="alice@example.com",
                        password="password-for-alice").status_code == 200
    local_state = {**google_state, "energy": 33}
    assert client.put("/api/game-state", headers=headers,
                      json={"revision": 0, "state": local_state}).status_code == 200
    assert account_post(client, "/api/auth/link/google", credential="valid", confirmMerge=True).status_code == 200
    assert client.get("/api/game-state", headers=headers).json()["state"] == local_state
    assert client.get("/api/game-state/archives").json()["items"] == []
    assert client.get("/api/game-state/archives", headers=headers).json()["items"][0]["state"] == google_state


def test_expanded_grid_save_simulation_and_bounds(api):
    client, _ = api
    client.get("/api/profile")
    placements = [
        {"x": x, "y": y, "type": "bridge" if x == RIVER[y] else "home"}
        for y in range(GRID_HEIGHT) for x in range(GRID_WIDTH)
    ]
    state = {
        **sample_game_state(),
        "placements": placements,
        "mastery": {"local_business-easy-001": 3, "transport_networks-easy-001": 3},
        "camera": {"zoom": 0.9, "yaw": 0, "pitch": .86,
                   "targetX": GRID_WIDTH * GRID_CELL_SIZE / 2,
                   "targetZ": GRID_HEIGHT * GRID_CELL_SIZE / 2, "mode": "pan"},
    }
    saved = client.put("/api/game-state", json={"revision": 0, "state": state})
    assert saved.status_code == 200
    assert client.get("/api/game-state").json()["state"] == state
    city = {"placements": placements, "mastery": state["mastery"]}
    assert client.post("/api/simulation/metrics", json=city).status_code == 200
    run = client.post("/api/simulation/run", json=city)
    assert run.status_code == 200
    assert run.json()["timeline"]

    too_many = placements + [placements[0]]
    assert client.put("/api/game-state", json={"revision": 1, "state": {
        **state, "placements": too_many,
    }}).status_code == 422
    assert client.post("/api/simulation/metrics", json={**city, "placements": too_many}).status_code == 422

    for placement in (
        {"x": GRID_WIDTH, "y": GRID_HEIGHT - 1, "type": "home"},
        {"x": GRID_WIDTH - 1, "y": GRID_HEIGHT, "type": "home"},
        {"x": RIVER[-1], "y": GRID_HEIGHT - 1, "type": "home"},
        {"x": GRID_WIDTH - 1, "y": GRID_HEIGHT - 1, "type": "bridge"},
    ):
        invalid = [placement]
        assert client.put("/api/game-state", json={"revision": 1, "state": {
            **state, "placements": invalid,
        }}).status_code == 422
        assert client.post("/api/simulation/metrics", json={**city, "placements": invalid}).status_code == 422

    for target, value in (
        ("targetX", GRID_WIDTH * GRID_CELL_SIZE / 2 + .001),
        ("targetZ", GRID_HEIGHT * GRID_CELL_SIZE / 2 + .001),
    ):
        camera = {**state["camera"], target: value}
        assert client.put("/api/game-state", json={"revision": 1, "state": {
            **state, "camera": camera,
        }}).status_code == 422


def test_game_state_survives_reload_registration_logout_and_login(api):
    client, factory = api
    assert client.get("/api/game-state").status_code == 401
    guest = client.get("/api/profile").json()
    initial = client.get("/api/game-state").json()
    assert initial["state"] is None and initial["revision"] == 0
    state = sample_game_state()
    saved = client.put("/api/game-state", json={"revision": 0, "state": state})
    assert saved.status_code == 200 and saved.json()["revision"] == 1
    assert client.get("/api/game-state").json()["state"] == state
    with factory() as db:
        from backend.models.user_session import UserSession
        session = db.scalar(select(UserSession).where(UserSession.profile_id == guest["id"]))
        assert session is not None
        assert session.metadata_json == {}
    assert account_post(client, "/api/auth/register", name="Alice", email="alice@example.com",
                        password="valid-password-123").status_code == 200
    assert client.get("/api/game-state").json()["state"] == state
    assert account_post(client, "/api/auth/logout").status_code == 200
    client.get("/api/profile")
    assert client.get("/api/game-state").json()["state"] is None
    assert account_post(client, "/api/auth/login", email="alice@example.com",
                        password="valid-password-123").status_code == 200
    assert client.get("/api/game-state").json()["state"] == state


def test_game_state_conflicts_invalid_inputs_and_isolation(api):
    client, _ = api
    client.get("/api/profile")
    state = sample_game_state()
    assert client.put("/api/game-state", json={"revision": 0, "state": state}).status_code == 200
    changed = {**state, "energy": 999}
    assert client.put("/api/game-state", json={"revision": 0, "state": changed}).status_code == 409
    assert client.get("/api/game-state").json()["state"]["energy"] == 7
    invalid = {**state, "placements": [{"x": 5, "y": 0, "type": "home"}]}
    assert client.put("/api/game-state", json={"revision": 1, "state": invalid}).status_code == 422
    invalid = {**state, "mastery": {"unknown": 3}}
    assert client.put("/api/game-state", json={"revision": 1, "state": invalid}).status_code == 422
    invalid = {**state, "lastRunId": "not-owned"}
    assert client.put("/api/game-state", json={"revision": 1, "state": invalid}).status_code == 422
    invalid = {**state, "selectedBuilding": "school"}
    assert client.put("/api/game-state", json={"revision": 1, "state": invalid}).status_code == 422
    invalid = {**state, "selectedBuilding": "erase"}
    assert client.put("/api/game-state", json={"revision": 1, "state": invalid}).status_code == 422
    invalid = {**state, "camera": {"zoom": 0.89, "yaw": 0, "pitch": .86,
                                  "targetX": 0, "targetZ": 0, "mode": "pan"}}
    assert client.put("/api/game-state", json={"revision": 1, "state": invalid}).status_code == 422
    invalid = {**state, "unknownProgressField": "do not discard"}
    assert client.put("/api/game-state", json={"revision": 1, "state": invalid}).status_code == 422
    client.cookies.clear()
    client.get("/api/profile")
    assert client.get("/api/game-state").json()["state"] is None


def test_existing_account_state_wins_over_guest_on_login(api):
    client, _ = api
    assert account_post(client, "/api/auth/register", name="Alice", email="alice@example.com",
                        password="valid-password-123").status_code == 200
    original = sample_game_state()
    assert client.put("/api/game-state", json={"revision": 0, "state": original}).status_code == 200
    assert account_post(client, "/api/auth/logout").status_code == 200
    client.get("/api/profile")
    guest_state = {**original, "energy": 100}
    assert client.put("/api/game-state", json={"revision": 0, "state": guest_state}).status_code == 200
    assert account_post(client, "/api/auth/login", email="alice@example.com",
                        password="valid-password-123").status_code == 200
    assert client.get("/api/game-state").json()["state"]["energy"] == 7


def test_guest_progress_copies_to_empty_account_without_deleting_guest(api):
    client, factory = api
    assert account_post(client, "/api/auth/register", name="Alice", email="alice@example.com",
                        password="valid-password-123").status_code == 200
    assert account_post(client, "/api/auth/logout").status_code == 200
    guest = client.get("/api/profile").json()["id"]
    state = sample_game_state()
    assert client.put("/api/game-state", json={"revision": 0, "state": state}).status_code == 200
    run = client.post("/api/simulation/run", json={"placements": [{"x": 1, "y": 0, "type": "home"}]}).json()
    state["lastRunId"] = run["run_id"]
    assert client.put("/api/game-state", json={"revision": 1, "state": state}).status_code == 200
    assert account_post(client, "/api/auth/login", email="alice@example.com",
                        password="valid-password-123").status_code == 200
    adopted = client.get("/api/game-state").json()["state"]
    assert adopted["energy"] == state["energy"] and adopted["lastRunId"] is None
    with factory() as db:
        assert db.get(UserProfile, guest).game_state == state


def test_link_preserves_other_saved_city_in_private_archive(api, monkeypatch):
    client, _ = api
    monkeypatch.setattr("backend.main.GOOGLE_CLIENT_ID", "test-client")
    monkeypatch.setattr("backend.main.id_token.verify_oauth2_token", lambda *args: {
        "sub": "google-user", "iss": "https://accounts.google.com", "name": "Google Name",
    })
    assert account_post(client, "/api/auth/google", credential="valid").status_code == 200
    google_state = sample_game_state()
    assert client.put("/api/game-state", json={"revision": 0, "state": google_state}).status_code == 200
    assert account_post(client, "/api/auth/logout").status_code == 200
    assert account_post(client, "/api/auth/register", name="Local", email="alice@example.com",
                        password="valid-password-123").status_code == 200
    local_state = {**google_state, "energy": 33}
    assert client.put("/api/game-state", json={"revision": 0, "state": local_state}).status_code == 200
    assert account_post(client, "/api/auth/link/google", credential="valid", confirmMerge=True).status_code == 200
    assert client.get("/api/game-state").json()["state"]["energy"] == 33
    archives = client.get("/api/game-state/archives").json()["items"]
    assert len(archives) == 1 and archives[0]["state"] == google_state
    assert account_post(client, "/api/auth/logout").status_code == 200
    assert client.get("/api/game-state/archives").status_code == 401


def test_local_registration_login_csrf_and_session_rotation(api):
    client, factory = api
    old_profile = client.get("/api/profile").json()
    payload = {"placements": [{"x": 1, "y": 0, "type": "home"}]}
    save_city_for_simulation(client, payload)
    run_id = client.post("/api/simulation/run", json=payload).json()["run_id"]
    assert client.get("/api/leaderboard").status_code == 403
    assert client.post("/api/auth/register", json={"email": "alice@example.com", "password": "valid-password-123",
                                                  "name": "Alice", "csrfToken": "invalid"}).status_code == 403
    result = account_post(client, "/api/auth/register", name="Alice", email="Alice@Example.com",
                          password="valid-password-123")
    assert result.status_code == 200
    assert result.json()["id"] == old_profile["id"]
    assert result.json()["local_email"] == "alice@example.com"
    assert result.json()["profile_status"] == 1
    assert result.json()["last_login_at"]
    assert result.json()["created_at"]
    assert result.json()["updated_at"]
    assert client.get(f"/api/simulation/runs/{run_id}").status_code == 200
    with factory() as db:
        user = db.get(UserProfile, old_profile["id"])
        assert user.password_hash.startswith("$argon2")
        assert "valid-password-123" not in user.password_hash
    assert client.post("/api/auth/logout", json={"csrfToken": "bad"}).status_code == 403
    assert account_post(client, "/api/auth/logout").status_code == 200
    assert account_post(client, "/api/auth/login", email="alice@example.com", password="wrong-password").status_code == 401
    login = account_post(client, "/api/auth/login", email="ALICE@example.com", password="valid-password-123")
    assert login.status_code == 200
    assert login.json()["id"] == old_profile["id"]
    assert client.get(f"/api/simulation/runs/{run_id}").status_code == 200


def test_registration_validation_duplicates_and_guest_leaderboard(api):
    client, _ = api
    assert client.get("/api/leaderboard").status_code == 401
    assert account_post(client, "/api/auth/register", name="A", email="not-an-email",
                        password="valid-password-123").status_code == 422
    assert account_post(client, "/api/auth/register", name="A", email="a@example.com",
                        password="short").status_code == 422
    assert account_post(client, "/api/auth/register", name="A", email="a@example.com",
                        password="valid-password-123").status_code == 200
    assert account_post(client, "/api/auth/logout").status_code == 200
    assert account_post(client, "/api/auth/register", name="Other", email="A@example.com",
                        password="valid-password-123").status_code == 409
    assert client.get("/api/leaderboard").status_code == 403


def test_leaderboard_routes_are_registered_once_in_their_own_router():
    from backend.api_routers import leaderboard_api

    expected = {
        ("/api/leaderboard", "GET"),
        ("/api/leaderboard/sharing", "POST"),
        ("/api/leaderboard/results/{run_id}", "GET"),
    }
    routes = [
        (route.path, method, route.endpoint.__module__)
        for route in leaderboard_api.router.routes
        for method in route.methods
    ]
    assert {(path, method) for path, method, _ in routes} == expected
    assert len(routes) == len(expected)
    assert all(module == leaderboard_api.__name__ for _, _, module in routes)
    assert not any(route.path.startswith("/api/leaderboard") for route in auth_router.router.routes)
    paths = app.openapi()["paths"]
    assert all(method.lower() in paths[path] for path, method in expected)


def test_leaderboard_best_scores_only_visible_to_registered_users(api):
    client, factory = api
    payload = {"placements": [{"x": 1, "y": 0, "type": "home"}]}
    assert account_post(client, "/api/auth/register", name="Alice", email="alice@example.com",
                        password="valid-password-123").status_code == 200
    alice = client.get("/api/profile").json()["id"]
    save_city_for_simulation(client, payload)
    first = client.post("/api/simulation/run", json=payload).json()["run_id"]
    second = client.post("/api/simulation/run", json=payload).json()["run_id"]
    with factory() as db:
        for rid, score in ((first, 12), (second, 37)):
            run = db.get(SimulationRun, rid)
            run.result = {**run.result, "summary": {**run.result["summary"], "score": score}}
        db.commit()
    board = client.get("/api/leaderboard")
    assert board.status_code == 200
    assert board.json()["players"] == [{"name": "Alice", "score": 37, "is_you": True, "result_id": None}]
    assert board.json()["sharing_enabled"] is False
    assert board.json()["total_profiles"] == 1
    assert client.get("/api/profile").json()["best_score"] == 37
    assert client.get("/api/profile").json()["run_count"] == 2
    with factory() as db:
        assert db.get(UserProfile, alice).login_email == "alice@example.com"
    assert account_post(client, "/api/auth/logout").status_code == 200
    assert client.get("/api/leaderboard").status_code == 401


def test_leaderboard_totals_best_score_per_map_including_default(api):
    from backend.models.city_map import CityMap
    from backend.models.user_profile import PROFILE_STATUS_ACTIVE

    client, factory = api
    assert account_post(client, "/api/auth/register", name="Bob", email="bob@example.com",
                        password="example-test-password").status_code == 200
    viewer_id = client.get("/api/profile").json()["id"]
    with factory() as db:
        rule = db.scalar(select(SimulationRule))
        alice = UserProfile(display_name="Alice", login_email="alice@example.com",
                            profile_status=PROFILE_STATUS_ACTIVE, leaderboard_sharing=True)
        bob = db.get(UserProfile, viewer_id)
        first_map = CityMap(name="Coast", metadata_json={})
        second_map = CityMap(name="Valley", metadata_json={})
        db.add_all([alice, first_map, second_map])
        db.flush()
        map_id = first_map.id
        for owner, city_map_id, score in [
            (alice.id, None, 45), (alice.id, None, 10),
            (alice.id, first_map.id, 30), (alice.id, first_map.id, 25),
            (alice.id, second_map.id, 35), (bob.id, None, 100),
        ]:
            db.add(SimulationRun(profile_id=owner, city_map_id=city_map_id, rule_id=rule.id,
                                 rule_version=rule.version, city_input={"secret": "private"},
                                 result={"summary": {"score": score}}))
        db.commit()
    board = client.get("/api/leaderboard").json()
    assert [(row["name"], row["score"]) for row in board["players"]] == [
        ("Alice", 110), ("Bob", 100),
    ]
    assert client.get("/api/leaderboard", headers={"X-City-Map": map_id}).json() == board
    result = client.get(f"/api/leaderboard/results/{board['players'][0]['result_id']}").json()
    assert result["score"] == 110
    assert {(item["name"], item["score"]) for item in result["maps"]} == {
        (None, 45), ("Coast", 30), ("Valley", 35),
    }
    assert "secret" not in str(result)
    assert map_id in [item["map_id"] for item in result["maps"]]


def test_leaderboard_pagination_excludes_guests_and_private_data(api):
    client, factory = api
    assert account_post(client, "/api/auth/register", name="Viewer", email="viewer@example.com",
                        password="valid-password-123").status_code == 200
    with factory() as db:
        rule = db.scalar(select(SimulationRule))
        for index in range(12):
            user = UserProfile(display_name=f"Player {index}", login_email=f"user{index}@example.com",
                               password_hash="opaque-hash", email=f"user{index}@example.com")
            db.add(user)
            db.flush()
            db.add(SimulationRun(profile_id=user.id, rule_id=rule.id, rule_version=rule.version,
                                 city_input={"placements": [{"type": "home"}]},
                                 result={"summary": {"score": index}}))
        guest = UserProfile()
        db.add(guest)
        db.flush()
        db.add(SimulationRun(profile_id=guest.id, rule_id=rule.id, rule_version=rule.version,
                             city_input={}, result={"summary": {"score": 999}}))
        db.commit()
    first = client.get("/api/leaderboard?page=1").json()
    second = client.get("/api/leaderboard?page=2").json()
    assert first["total_profiles"] == 13 and first["total_ranked"] == 12
    assert [row["score"] for row in first["players"]] == list(range(11, 1, -1))
    assert [row["score"] for row in second["players"]] == [1, 0]
    assert all(set(row) == {"name", "score", "is_you", "result_id"} and row["result_id"] is None
               for row in first["players"] + second["players"])


def test_leaderboard_sharing_is_opt_in_revocable_and_limited_to_map_scores(api, baseline_simulation_inputs):
    from backend.models.city_map import CityMap

    client, factory = api
    assert account_post(client, "/api/auth/register", name="Alice", email="alice@example.com",
                        password="example-password-123").status_code == 200
    body = {"placements": [{"x": 1, "y": 0, "type": "home"}]}
    save_city_for_simulation(client, body)
    old = client.post("/api/simulation/run", json=body).json()["run_id"]
    latest = client.post("/api/simulation/run", json=body).json()["run_id"]
    with factory() as db:
        old_run = db.get(SimulationRun, old)
        old_run.result = {**old_run.result, "summary": {**old_run.result["summary"], "score": 99}}
        db.commit()
    assert client.get(f"/api/leaderboard/results/{latest}").status_code == 404
    assert account_post(client, "/api/leaderboard/sharing", enabled=True).json()["sharing_enabled"] is True
    assert account_post(client, "/api/auth/logout").status_code == 200
    assert client.get(f"/api/leaderboard/results/{latest}").status_code == 401
    assert account_post(client, "/api/auth/register", name="Bob", email="bob@example.com",
                        password="example-password-456").status_code == 200
    board = client.get("/api/leaderboard").json()
    alice = next(player for player in board["players"] if player["name"] == "Alice")
    assert alice["score"] == 99 and alice["result_id"] == latest
    assert client.get(f"/api/leaderboard/results/{old}").status_code == 404
    response = client.get(f"/api/leaderboard/results/{latest}")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    result = response.json()
    assert set(result) == {"name", "score", "maps"}
    assert result["name"] == "Alice"
    assert result["score"] == 99
    assert result["maps"] == [{"map_id": None, "name": None, "score": 99}]
    assert "placements" not in str(result) and "mastery" not in str(result)
    with factory() as db:
        city_map = CityMap(name="Other", metadata_json={"grid": {
            "width": 15, "height": 12, "cell_size": 1.18, "river": [7] * 12,
            "natural_areas": [],
        }})
        db.add(city_map)
        db.commit()
        map_id = city_map.id
    assert client.get(f"/api/leaderboard/results/{latest}", headers={"X-City-Map": map_id}).status_code == 200
    with factory() as db:
        from datetime import timedelta
        prior = db.get(SimulationRun, latest)
        newer = SimulationRun(
            profile_id=prior.profile_id, city_map_id=None, rule_id=prior.rule_id,
            rule_version=prior.rule_version, city_input=prior.city_input, result=prior.result,
            created_at=prior.created_at + timedelta(seconds=1),
        )
        db.add(newer)
        db.commit()
        newer_id = newer.id
    assert client.get(f"/api/leaderboard/results/{latest}").status_code == 404
    assert client.get(f"/api/leaderboard/results/{newer_id}").status_code == 200
    assert client.get("/api/leaderboard").json()["players"][0]["result_id"] == newer_id
    assert account_post(client, "/api/auth/logout").status_code == 200
    assert account_post(client, "/api/auth/login", email="alice@example.com",
                        password="example-password-123").status_code == 200
    assert account_post(client, "/api/leaderboard/sharing", enabled=False).json()["sharing_enabled"] is False
    assert client.get(f"/api/leaderboard/results/{newer_id}").status_code == 404
    assert client.get("/api/leaderboard").json()["players"][0]["result_id"] is None


def test_leaderboard_sharing_requires_registered_session_and_csrf(api):
    client, _ = api
    client.get("/api/profile")
    assert client.get("/api/leaderboard/results/not-a-run").status_code == 403
    assert account_post(client, "/api/leaderboard/sharing", enabled=True).status_code == 403
    assert account_post(client, "/api/auth/register", name="Alice", email="alice@example.com",
                        password="example-password-123").status_code == 200
    assert client.post("/api/leaderboard/sharing", json={"enabled": True, "csrfToken": "bad"}).status_code == 403
    assert client.get("/api/leaderboard").json()["sharing_enabled"] is False


def test_explicit_google_link_merges_histories(api, monkeypatch):
    from backend.models.city_map import CityMap
    from backend.models.world_state import WorldState

    client, factory = api
    with factory() as db:
        city_map = CityMap(name="Merge map", metadata_json={"grid": {
            "width": 15, "height": 12, "cell_size": 1.18, "river": [14] * 12,
        }})
        db.add(city_map)
        db.commit()
        map_id = city_map.id
    headers = {"X-City-Map": map_id}
    monkeypatch.setattr("backend.main.GOOGLE_CLIENT_ID", "test-client")
    monkeypatch.setattr("backend.main.id_token.verify_oauth2_token", lambda *args: {
        "sub": "google-user", "iss": "https://accounts.google.com", "name": "Google Name",
    })
    payload = {"city_map_id": map_id, "placements": [{"x": 1, "y": 0, "type": "home"}]}
    save_city_for_simulation(client, payload, headers=headers)
    google_response = client.post("/api/simulation/run", headers=headers, json=payload).json()
    google_run = google_response["run_id"]
    world_state_ids = [
        google_response["world_model"]["input_world_state_id"],
        google_response["world_model"]["output_world_state_id"],
    ]
    assert account_post(client, "/api/auth/google", credential="valid").status_code == 200
    assert account_post(client, "/api/auth/logout").status_code == 200
    assert account_post(client, "/api/auth/register", name="Local", email="alice@example.com",
                        password="valid-password-123").status_code == 200
    save_city_for_simulation(client, payload, headers=headers)
    local_run = client.post("/api/simulation/run", headers=headers, json=payload).json()["run_id"]
    assert account_post(client, "/api/auth/link/google", credential="valid", confirmMerge=False).status_code == 409
    result = account_post(client, "/api/auth/link/google", credential="valid", confirmMerge=True)
    assert result.status_code == 200
    assert result.json()["google_linked"] and result.json()["local_linked"]
    assert client.get(f"/api/simulation/runs/{google_run}", headers=headers).status_code == 200
    assert client.get(f"/api/simulation/runs/{local_run}", headers=headers).status_code == 200
    assert client.get("/api/profile", headers=headers).json()["run_count"] == 2
    with factory() as db:
        assert all(
            db.get(WorldState, state_id).profile_id == result.json()["id"]
            for state_id in world_state_ids
        )


def test_google_account_link_to_local_requires_password_and_confirmation(api, monkeypatch):
    client, _ = api
    monkeypatch.setattr("backend.main.GOOGLE_CLIENT_ID", "test-client")
    monkeypatch.setattr("backend.main.id_token.verify_oauth2_token", lambda *args: {
        "sub": "google-user", "iss": "https://accounts.google.com", "name": "Google Name",
    })
    assert account_post(client, "/api/auth/register", name="Local", email="alice@example.com",
                        password="valid-password-123").status_code == 200
    assert account_post(client, "/api/auth/logout").status_code == 200
    assert account_post(client, "/api/auth/google", credential="valid").status_code == 200
    assert account_post(client, "/api/auth/link/local", email="alice@example.com", password="wrong",
                        confirmMerge=True).status_code == 401
    assert account_post(client, "/api/auth/link/local", email="alice@example.com",
                        password="valid-password-123", confirmMerge=False).status_code == 409
    result = account_post(client, "/api/auth/link/local", email="alice@example.com",
                          password="valid-password-123", confirmMerge=True)
    assert result.status_code == 200
    assert result.json()["google_linked"] and result.json()["local_linked"]


def test_google_sign_in_never_implicitly_links_email_account(api, monkeypatch):
    client, _ = api
    monkeypatch.setattr("backend.main.GOOGLE_CLIENT_ID", "test-client")
    monkeypatch.setattr("backend.main.id_token.verify_oauth2_token", lambda *args: {
        "sub": "google-user", "iss": "https://accounts.google.com", "name": "Google Name",
        "email": "alice@example.com", "email_verified": True,
    })
    local = account_post(client, "/api/auth/register", name="Local", email="alice@example.com",
                         password="valid-password-123").json()
    google = account_post(client, "/api/auth/google", credential="valid")
    assert google.status_code == 200
    assert google.json()["user"]["id"] != local["id"]
    profile = client.get("/api/profile").json()
    assert profile["google_linked"] and not profile["local_linked"]


def test_google_identity_cannot_be_taken_from_another_linked_local_account(api, monkeypatch):
    client, _ = api
    monkeypatch.setattr("backend.main.GOOGLE_CLIENT_ID", "test-client")
    monkeypatch.setattr("backend.main.id_token.verify_oauth2_token", lambda *args: {
        "sub": "google-user", "iss": "https://accounts.google.com", "name": "Google Name",
    })
    alice = account_post(client, "/api/auth/register", name="Alice", email="alice@example.com",
                         password="valid-password-123").json()["id"]
    assert account_post(client, "/api/auth/link/google", credential="valid", confirmMerge=True).status_code == 200
    assert account_post(client, "/api/auth/logout").status_code == 200
    bob = account_post(client, "/api/auth/register", name="Bob", email="bob@example.com",
                       password="valid-password-456").json()["id"]
    assert account_post(client, "/api/auth/link/google", credential="valid", confirmMerge=True).status_code == 409
    assert client.get("/api/profile").json()["id"] == bob
    assert account_post(client, "/api/auth/logout").status_code == 200
    assert account_post(client, "/api/auth/google", credential="valid").json()["user"]["id"] == alice


def test_login_rate_limit_and_invalid_csrf(api):
    client, _ = api
    assert client.post("/api/auth/login", json={"email": "a@example.com", "password": "wrong",
                                                "csrfToken": "bad"}).status_code == 403
    for _ in range(19):
        assert account_post(client, "/api/auth/login", email="a@example.com", password="wrong").status_code == 401
    assert account_post(client, "/api/auth/login", email="a@example.com", password="wrong").status_code == 429


def test_throttle_auth_uses_redis_counter(monkeypatch):
    class FakeRedis:
        def __init__(self):
            self.calls = []

        def eval(self, *args):
            self.calls.append(args)
            return 1

    redis = FakeRedis()
    monkeypatch.setattr(redis_utils, "redis_client", redis)

    auth_router.throttle_auth(Request({"type": "http", "client": ("192.0.2.10", 1234)}))

    assert len(redis.calls) == 1
    script, key_count, key, window = redis.calls[0]
    assert script == redis_utils.AUTH_RATE_SCRIPT
    assert key_count == 1
    assert key.startswith("eudapolis:auth-rate:")
    assert window == redis_utils.AUTH_RATE_WINDOW_SECONDS


def test_throttle_auth_rejects_when_redis_limit_is_exceeded(monkeypatch):
    class FakeRedis:
        def eval(self, *_args):
            return redis_utils.AUTH_RATE_LIMIT + 1

    monkeypatch.setattr(redis_utils, "redis_client", FakeRedis())

    with pytest.raises(HTTPException) as error:
        auth_router.throttle_auth(Request({"type": "http", "client": ("192.0.2.11", 1234)}))

    assert error.value.status_code == 429
    assert error.value.headers["Retry-After"] == str(redis_utils.AUTH_RATE_WINDOW_SECONDS)


def test_throttle_auth_fails_closed_when_redis_is_unavailable(monkeypatch):
    class FailingRedis:
        def eval(self, *_args):
            raise auth_router.RedisError("Redis unavailable")

    monkeypatch.setattr(redis_utils, "redis_client", FailingRedis())

    with pytest.raises(HTTPException) as error:
        auth_router.throttle_auth(Request({"type": "http", "client": ("192.0.2.12", 1234)}))

    assert error.value.status_code == 503
    assert str(error.value.detail) == "Authentication rate limiting is unavailable"


def test_optional_dev_account_is_created_once_and_never_resets_password(api, monkeypatch):
    _, factory = api
    monkeypatch.setenv("DEV_ACCOUNT_EMAIL", "developer@example.com")
    monkeypatch.setenv("DEV_ACCOUNT_PASSWORD", "public-dev-password-2026")
    monkeypatch.setenv("DEV_ACCOUNT_NAME", "Development Player")
    monkeypatch.setenv("COOKIE_SECURE", "false")
    local_url = make_url("postgresql+psycopg://user:pass@127.0.0.1:5601/game")
    with factory() as db:
        seed_dev_account(db, local_url)
        user = db.scalar(select(UserProfile).where(UserProfile.login_email == "developer@example.com"))
        assert user and verify_password("public-dev-password-2026", user.password_hash)
        monkeypatch.setenv("DEV_ACCOUNT_PASSWORD", "different-dev-password-2026")
        seed_dev_account(db, local_url)
        assert verify_password("public-dev-password-2026", user.password_hash)
        assert not verify_password("different-dev-password-2026", user.password_hash)
        with pytest.raises(RuntimeError, match="local database"):
            seed_dev_account(db, make_url("postgresql+psycopg://user:pass@remote.example:5432/game"))
