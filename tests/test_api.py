from contextlib import asynccontextmanager
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.database import get_db
from backend.catalog import DIFFICULTIES, SCENARIOS_PER_TOPIC, generate_lessons, load_catalog
from backend.main import app
from backend.models import Base, Building, DemographicsData, EconomicsData, Lesson, SimulationRule, SimulationRun, UserProfile, WeatherData
from backend.reset_dev_database import reset_database
from backend.seed import seed_database
from backend.simulation import CityInput, CitySimulation


@pytest.fixture
def api():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as db:
        seed_database(db)
        seed_database(db)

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
                        ("jobs", "transport", "green", "health", "community", "education")}}


def test_seed_content_and_languages(api):
    client, factory = api
    assert {item["code"] for item in client.get("/api/languages").json()} == {"en", "vi"}
    for language in ("en", "vi"):
        response = client.get("/api/content", params={"language": language})
        assert response.status_code == 200
        assert len(response.json()["buildings"]) == 51
        assert len(response.json()["lessons"]) == 1080
        assert Counter(lesson["difficulty"] for lesson in response.json()["lessons"]) == {
            "easy": 360, "medium": 360, "hard": 360
        }
    assert client.get("/api/content", params={"language": "../en"}).status_code == 400
    with factory() as db:
        assert len(db.scalars(select(Building)).all()) == 102
        assert len(db.scalars(select(Lesson)).all()) == 2160


def test_generated_lessons_have_correct_bilingual_answers():
    catalog = load_catalog()
    lessons_en = list(generate_lessons(catalog, "en"))
    lessons_vi = list(generate_lessons(catalog, "vi"))
    assert len(lessons_en) > 1000
    assert [item["id"] for item in lessons_en] == [item["id"] for item in lessons_vi]
    assert len({item["id"] for item in lessons_en}) == len(lessons_en)
    assert len({q["id"] for item in lessons_en for q in item["questions"]}) == len(lessons_en) * 2
    assert Counter(item["difficulty"] for item in lessons_en) == dict.fromkeys(DIFFICULTIES, 360)
    for english, vietnamese in zip(lessons_en, lessons_vi):
        assert english["difficulty"] == vietnamese["difficulty"]
        assert [[option["score"] for option in question["options"]] for question in english["questions"]] == [
            [option["score"] for option in question["options"]] for question in vietnamese["questions"]
        ]
    for lesson in lessons_en:
        number = int(lesson["id"].rsplit("-", 1)[1]) - 1
        assert 0 <= number < SCENARIOS_PER_TOPIC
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


def test_new_building_unlock_and_effect(api):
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


def test_apartment_provides_housing_and_can_be_simulated(api):
    client, _ = api
    data = {"placements": [{"x": 1, "y": 0, "type": "apartment"}],
            "mastery": {"housing-easy-001": 6}}
    metrics = client.post("/api/simulation/metrics", json=data)
    assert metrics.status_code == 200
    assert metrics.json()["pop"] == 40
    assert client.post("/api/simulation/run", json=data).status_code == 200


def test_lesson_impact_is_bounded(api):
    client, _ = api
    catalog = load_catalog()
    lessons = list(generate_lessons(catalog, "en"))
    body = {"placements": [{"x": 1, "y": 0, "type": "home"}],
            "mastery": {lesson["id"]: 6 for lesson in lessons}}
    result = client.post("/api/simulation/metrics", json=body)
    assert result.status_code == 200
    assert result.json() == {"pop": 10, "wb": 40, "we": 10, "ha": 35}


@pytest.mark.parametrize("url,dbname,user", [
    ("postgresql+psycopg://user:pass@example.com:5601/game", "game", "user"),
    ("postgresql+psycopg://user:pass@127.0.0.1:5601/other", "game", "user"),
    ("postgresql+psycopg://user:pass@127.0.0.1:5601/postgres", "postgres", "user"),
    ("postgresql+psycopg://user:pass@127.0.0.1:5601/game?host=remote", "game", "user"),
    ("postgresql+psycopg://user:pass@127.0.0.1:5601/game", "game", "other"),
])
def test_reset_rejects_non_compose_targets(url, dbname, user):
    with pytest.raises(ValueError):
        reset_database(url, dbname, user)


def test_reset_requires_explicit_confirmation():
    root = Path(__file__).resolve().parent.parent
    result = subprocess.run([str(root / "dev_start.sh"), "reset"], capture_output=True, text=True, check=False)
    assert result.returncode == 2
    assert "reset -y" in result.stderr


def test_metrics_use_building_lesson_and_demographics_data(api):
    client, factory = api
    payload = city()
    baseline = client.post("/api/simulation/metrics", json=payload).json()
    assert baseline["pop"] == 10
    with factory() as db:
        clinic = db.scalar(select(Building).where(Building.key == "clinic", Building.language_code == "en"))
        clinic.impact_scores = {**clinic.impact_scores, "wellbeing": 0}
        demographic = db.scalar(select(DemographicsData))
        demographic.people_per_home = 50
        db.commit()
    changed = client.post("/api/simulation/metrics", json=payload).json()
    assert changed["pop"] == 50
    assert changed["wb"] < baseline["wb"]
    before = changed["we"]
    payload["mastery"]["jobs-easy-001"] = 6
    assert client.post("/api/simulation/metrics", json=payload).json()["we"] > before


def test_rule_dataset_effects_and_timeline(api):
    client, factory = api
    payload = city()
    payload["placements"] = [p for p in payload["placements"] if p["type"] not in ("school", "clinic", "park")]
    with factory() as db:
        payload["mastery"] = {lesson.key: 6 for lesson in db.scalars(select(Lesson).where(Lesson.language_code == "en"))}
        rule = db.scalar(select(SimulationRule).where(SimulationRule.name == "uat-hybrid"))
        rule.hyperparameters = {**rule.hyperparameters, "recession_year": 10, "flood_year": 20}
        economics = db.scalar(select(EconomicsData))
        economics.recession_severity = 0
        weather = db.scalar(select(WeatherData))
        weather.flood_severity = 0
        db.commit()
    first = client.post("/api/simulation/run", json=payload)
    assert first.status_code == 200, first.text
    result = first.json()
    assert result["rule_version"] == 1
    assert set(result["summary"]) == {"score", "outcome"}
    assert result["forecast"]["model_id"] == "uat-synthetic-forecast-v1"
    assert result["timeline"][0]["eventType"] == "recession"
    assert result["timeline"][1]["eventType"] == "flood"
    with factory() as db:
        db.scalar(select(EconomicsData)).recession_severity = 60
        db.scalar(select(WeatherData)).flood_severity = 100
        db.commit()
    second = client.post("/api/simulation/run", json=payload).json()["timeline"]
    assert second[0]["we"] < result["timeline"][0]["we"]
    assert second[1]["wb"] < result["timeline"][1]["wb"]


def test_invalid_city_and_missing_rule(api):
    client, _ = api
    assert client.post("/api/simulation/run", json={"placements": []}).status_code == 422
    assert client.post("/api/simulation/metrics", json={"placements": [{"x": 5, "y": 0, "type": "home"}]}).status_code == 422
    assert client.post("/api/simulation/metrics", json={"placements": [{"x": 1, "y": 0, "type": "factory"}]}).status_code == 422
    assert client.post("/api/simulation/metrics", json={"placements": [], "mastery": {"fake": 5}}).status_code == 422
    assert client.post("/api/simulation/metrics", json={"placements": [], "rule_id": 9999}).status_code == 404


def test_hybrid_forecast_reproducibility_and_integrity(api):
    client, factory = api
    payload = city()
    first = client.post("/api/simulation/run", json=payload)
    assert first.status_code == 200
    second = client.post("/api/simulation/run", json=payload).json()
    assert first.json()["run_id"] != second["run_id"]
    for key in ("timeline", "summary", "forecast", "initial_metrics"):
        assert first.json()[key] == second[key]
    forecast = first.json()["forecast"]
    assert len(forecast["steps"]) == len(first.json()["timeline"])
    for step in forecast["steps"]:
        for key in ("flood_severity", "recession_severity", "growth_per_decade"):
            assert step[key]["p10"] <= step[key]["p50"] <= step[key]["p90"]
    with factory() as db:
        rule = db.scalar(select(SimulationRule).where(SimulationRule.name == "uat-hybrid"))
        rule.agent_config = {**rule.agent_config, "model": {**rule.agent_config["model"], "sha256": "bad"}}
        db.commit()
    assert client.post("/api/simulation/run", json=payload).status_code == 503


def test_deterministic_rule_remains_selectable(api):
    client, factory = api
    with factory() as db:
        rule_id = db.scalar(select(SimulationRule.id).where(SimulationRule.name == "baseline"))
    payload = {**city(), "rule_id": rule_id}
    response = client.post("/api/simulation/run", json=payload)
    assert response.status_code == 200
    assert response.json()["forecast"] is None


def test_synthetic_training_artifact_and_holdout():
    directory = Path(__file__).resolve().parent.parent / "data" / "ml"
    model = json.loads((directory / "uat_forecaster_v1.json").read_text())
    assert model["training"]["dataset_sha256"] == hashlib.sha256(
        (directory / "synthetic_forecasts_v1.csv").read_bytes()
    ).hexdigest()
    assert model["training"]["train_rows"] == 840
    assert model["training"]["test_rows"] == 120
    mae = model["training"]["holdout_mae"]
    assert mae["flood_severity"] < 0.5
    assert mae["recession_severity"] < 0.5
    assert mae["growth_per_decade"] < 0.0002


def test_flourishing_requires_all_objectives(api):
    _, factory = api
    with factory() as db:
        engine = CitySimulation(db, CityInput(placements=[{"x": 1, "y": 0, "type": "home"}]))
        final = {"wb": 69, "we": 95, "ha": 95, "R": 90, "dead": 0}
        assert engine.summary([final])["outcome"] == "fragile"
        final["wb"] = 70
        assert engine.summary([final])["outcome"] == "flourishing"


def test_flood_with_zero_projected_population(api):
    client, factory = api
    with factory() as db:
        demographic = db.scalar(select(DemographicsData))
        demographic.people_per_home = 1
        demographic.growth_per_decade = -0.1
        rule = db.scalar(select(SimulationRule).where(SimulationRule.name == "baseline"))
        rule.hyperparameters = {**rule.hyperparameters, "flood_year": 70, "unrest_year": 80}
        rule_id = rule.id
        db.commit()
    payload = city()
    payload["mastery"] = {key: 6 for key in payload["mastery"]}
    payload["rule_id"] = rule_id
    response = client.post("/api/simulation/run", json=payload)
    assert response.status_code == 200
    flood = next(step for step in response.json()["timeline"] if step["eventType"] == "flood")
    assert flood["pop"] == 0


def test_anonymous_profile_and_google_login(api, monkeypatch):
    client, factory = api
    profile = client.get("/api/profile").json()
    assert not profile["authenticated"]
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
    assert client.get("/api/profile").json()["authenticated"]
    assert client.post("/api/auth/google", json={"credential": "test", "csrfToken": csrf}).status_code == 403
    with factory() as db:
        assert db.get(UserProfile, profile["id"]).google_sub == "google-user"
    assert client.post("/api/auth/logout").status_code == 200
    assert not client.get("/api/profile").json()["authenticated"]


def test_history_is_persistent_paginated_and_profile_scoped(api):
    client, factory = api
    assert client.get("/api/simulation/runs").status_code == 401
    payload = {"placements": [{"x": 1, "y": 0, "type": "home"}], "mastery": {}}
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
    assert client.post("/api/simulation/run", json={"placements": []}).status_code == 422
    assert client.get("/api/simulation/runs").json()["total"] == 11
    client.cookies.clear()
    assert client.get(f"/api/simulation/runs/{run_ids[0]}").status_code == 401
    client.get("/api/profile")
    assert client.get("/api/simulation/runs").json()["total"] == 0
    assert client.get(f"/api/simulation/runs/{run_ids[0]}").status_code == 404
    with factory() as db:
        assert len(db.scalars(select(SimulationRun)).all()) == 11


def test_history_save_failure_does_not_report_success(api):
    client, factory = api
    client.get("/api/profile")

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
    first = client.post("/api/simulation/run", json=payload).json()["run_id"]
    csrf = client.get("/api/auth/google/csrf").json()["csrfToken"]
    assert client.post("/api/auth/google", json={"credential": "test", "csrfToken": csrf}).status_code == 200
    assert client.get(f"/api/simulation/runs/{first}").status_code == 200
    client.post("/api/auth/logout")
    second = client.post("/api/simulation/run", json=payload).json()["run_id"]
    csrf = client.get("/api/auth/google/csrf").json()["csrfToken"]
    assert client.post("/api/auth/google", json={"credential": "test", "csrfToken": csrf}).status_code == 200
    assert client.get(f"/api/simulation/runs/{first}").status_code == 200
    assert client.get(f"/api/simulation/runs/{second}").status_code == 404
