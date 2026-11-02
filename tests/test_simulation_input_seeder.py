"""Verify illustrative simulation inputs and the non-destructive seed command."""

import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.game_agents.simulation import CityInput, CitySimulation, Placement
from backend.models.base import Base
from backend.models.demographics_data import DemographicsData
from backend.models.economics_data import EconomicsData
from backend.models.lesson import Lesson
from backend.models.simulation_rule import SimulationRule
from backend.models.weather_data import WeatherData
from backend.scripts.seed import seed_database
from backend.scripts.seed_simulation_inputs import SEED_DIR, seed_simulation_inputs

ROOT = Path(__file__).resolve().parents[1]
MODELS = (WeatherData, EconomicsData, DemographicsData)


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as session:
        yield session
    engine.dispose()


def test_seed_inputs_preserves_existing_rows_and_adds_missing_records(db):
    custom_baseline = WeatherData(
        name="baseline", flood_severity=42, metadata_json={"source": "custom baseline"}
    )
    custom = EconomicsData(
        name="local_custom", recession_severity=23, metadata_json={"source": "custom"}
    )
    db.add_all([custom_baseline, custom])
    seed_simulation_inputs(db)
    db.commit()
    baseline_id, custom_id = custom_baseline.id, custom.id

    for model in MODELS:
        items = list(db.scalars(select(model)))
        expected = 8 if model is EconomicsData else 7
        assert len(items) == expected
        assert len({item.name for item in items}) == expected
    weather = {item.name: item for item in db.scalars(select(WeatherData))}
    assert weather["baseline"].id == baseline_id
    assert weather["baseline"].flood_severity == 42
    assert weather["baseline"].metadata_json == {"source": "custom baseline"}
    db.delete(weather["mild_flood"])
    db.commit()

    seed_simulation_inputs(db)
    db.commit()
    assert len(list(db.scalars(select(WeatherData)))) == 7
    assert db.get(EconomicsData, custom_id).metadata_json == {"source": "custom"}
    seed_simulation_inputs(db)
    db.commit()
    assert [len(list(db.scalars(select(model)))) for model in MODELS] == [7, 8, 7]


def test_seeded_rows_match_the_three_files(db):
    seed_simulation_inputs(db)
    for model, filename, fields in [
        (WeatherData, "weather.json", ("flood_severity",)),
        (EconomicsData, "economics.json", ("recession_severity",)),
        (DemographicsData, "demographics.json", ("growth_per_decade", "people_per_home")),
    ]:
        expected = json.loads((SEED_DIR / filename).read_text(encoding="utf-8"))
        actual = {item.name: item for item in db.scalars(select(model))}
        assert len(expected) == len(actual) == 7
        assert set(actual) == {item["name"] for item in expected}
        for item in expected:
            row = actual[item["name"]]
            assert row.metadata_json == item["metadata_json"]
            assert row.metadata_json["data_kind"] == "synthetic"
            for field in fields:
                assert getattr(row, field) == item[field]


def test_seed_database_keeps_baseline_rule_and_inputs_unchanged(db):
    seed_database(db)
    rules = {rule.name + str(rule.version): (
        rule.id, rule.active, rule.weather_data_id, rule.economics_data_id,
        rule.demographics_data_id, rule.hyperparameters
    ) for rule in db.scalars(select(SimulationRule))}
    baseline = db.scalar(select(SimulationRule).where(SimulationRule.name == "baseline"))
    assert db.get(WeatherData, baseline.weather_data_id).flood_severity == 35
    assert db.get(EconomicsData, baseline.economics_data_id).recession_severity == 30
    demographic = db.get(DemographicsData, baseline.demographics_data_id)
    assert (demographic.growth_per_decade, demographic.people_per_home) == (0.06, 10)
    seed_database(db)
    assert {rule.name + str(rule.version): (
        rule.id, rule.active, rule.weather_data_id, rule.economics_data_id,
        rule.demographics_data_id, rule.hyperparameters
    ) for rule in db.scalars(select(SimulationRule))} == rules
    assert [len(list(db.scalars(select(model)))) for model in MODELS] == [7, 7, 7]


@pytest.mark.parametrize(("filename", "mutation"), [
    ("weather.json", lambda rows: rows[1].update(flood_severity=101)),
    ("weather.json", lambda rows: rows[1].update(flood_severity=True)),
    ("economics.json", lambda rows: rows[1].update(recession_severity=float("nan"))),
    ("demographics.json", lambda rows: rows[1].update(growth_per_decade=0.21)),
    ("demographics.json", lambda rows: rows[1].update(people_per_home=0)),
    ("demographics.json", lambda rows: rows[1].update(name=rows[0]["name"])),
    ("weather.json", lambda rows: rows.__delitem__(slice(-2, None))),
    ("economics.json", lambda rows: rows[0]["metadata_json"].update(data_kind="observed")),
])
def test_invalid_input_files_fail_before_any_insert(db, tmp_path, filename, mutation):
    for name in ("weather.json", "economics.json", "demographics.json"):
        shutil.copyfile(SEED_DIR / name, tmp_path / name)
    path = tmp_path / filename
    records = json.loads(path.read_text(encoding="utf-8"))
    mutation(records)
    path.write_text(json.dumps(records), encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid simulation seed file|must have 6-8 unique"):
        seed_simulation_inputs(db, tmp_path)
    assert all(not list(db.scalars(select(model))) for model in MODELS)


def test_scenario_inputs_drive_existing_simulation_rules(db):
    seed_database(db)
    db.add(Lesson(
        key="industry_logistics-easy-001", language_code="en", title="Industry",
        difficulty="easy", impact_scores={"wellbeing": 0, "wealth": 0, "happiness": 0},
        content_json={}, answer_key_json={}, metadata_json={}, status="published", sort_order=2,
    ))
    db.flush()
    baseline = db.scalar(select(SimulationRule).where(SimulationRule.name == "baseline"))

    def run(weather_name, economics_name, demographics_name):
        weather = db.scalar(select(WeatherData).where(WeatherData.name == weather_name))
        economics = db.scalar(select(EconomicsData).where(EconomicsData.name == economics_name))
        demographics = db.scalar(select(DemographicsData).where(DemographicsData.name == demographics_name))
        rule = SimulationRule(
            name=f"test_{weather_name}_{economics_name}_{demographics_name}", version=1,
            active=False, engine_type="deterministic", weather_data_id=weather.id,
            economics_data_id=economics.id, demographics_data_id=demographics.id,
            hyperparameters={**baseline.hyperparameters, "recession_year": 10, "flood_year": 20},
            metadata_json={}, agent_config={},
        )
        db.add(rule)
        db.flush()
        city = CityInput(rule_id=rule.id, placements=[
            Placement(x=1, y=0, type="home"), Placement(x=4, y=0, type="factory"),
        ], mastery={"industry_logistics-easy-001": 6})
        return CitySimulation(db, city).timeline()

    mild = run("minimal_flood", "minimal_shock", "stable_population")
    flood = run("extreme_flood", "minimal_shock", "stable_population")
    recession = run("minimal_flood", "extreme_shock", "stable_population")
    declining = run("minimal_flood", "minimal_shock", "population_decline")
    growing = run("minimal_flood", "minimal_shock", "high_density_growth")
    assert mild[1]["wb"] > flood[1]["wb"]
    assert mild[0]["we"] > recession[0]["we"]
    assert declining[0]["pop"] < growing[0]["pop"]


def test_simulation_inputs_command_is_idempotent_without_ai_key(tmp_path):
    database_path = tmp_path / "inputs.sqlite"
    environment = {
        **os.environ,
        "DATABASE_URL": f"sqlite:///{database_path}",
        "OPENAI_API_KEY": "",
        "OPEN_AI_KEY": "",
    }
    for _ in range(2):
        result = subprocess.run(
            [str(ROOT / "seed_data.sh"), "simulation-inputs"],
            cwd=ROOT, env=environment, capture_output=True, text=True, check=False,
        )
        assert result.returncode == 0, result.stderr
        assert "existing records were preserved" in result.stdout
    engine = create_engine(f"sqlite:///{database_path}")
    try:
        with Session(engine) as session:
            assert [len(list(session.scalars(select(model)))) for model in MODELS] == [7, 7, 7]
    finally:
        engine.dispose()


def test_simulation_inputs_command_rejects_extra_arguments(tmp_path):
    database_path = tmp_path / "unused.sqlite"
    result = subprocess.run(
        [str(ROOT / "seed_data.sh"), "simulation-inputs", "--unexpected"],
        cwd=ROOT, env={**os.environ, "DATABASE_URL": f"sqlite:///{database_path}"},
        capture_output=True, text=True, check=False,
    )
    assert result.returncode != 0
    assert "Usage: ./seed_data.sh simulation-inputs" in result.stderr
    assert not database_path.exists()


def test_simulation_inputs_command_works_without_dotenv_file(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    script = project / "seed_data.sh"
    shutil.copy2(ROOT / "seed_data.sh", script)
    for name in (".venv", "backend", "data"):
        (project / name).symlink_to(ROOT / name, target_is_directory=True)
    database_path = tmp_path / "inputs.sqlite"
    result = subprocess.run(
        [str(script), "simulation-inputs"], cwd=project,
        env={**os.environ, "DATABASE_URL": f"sqlite:///{database_path}",
             "OPENAI_API_KEY": "", "OPEN_AI_KEY": ""},
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "existing records were preserved" in result.stdout
