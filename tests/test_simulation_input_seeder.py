"""Verify illustrative simulation inputs and the non-destructive seed command."""

import csv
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
from backend.services.simulation_inputs import SimulationInputs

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
        name="baseline", weather_type="baseline", severity=42,
        metadata_json={"source": "custom baseline"},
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
        expected = 29 if model is EconomicsData else 50 if model is WeatherData else 25
        assert len(items) == expected
        assert len({item.name for item in items}) == expected
    weather = {item.name: item for item in db.scalars(select(WeatherData))}
    assert weather["baseline"].id == baseline_id
    assert weather["baseline"].severity == 42
    assert weather["baseline"].metadata_json == {"source": "custom baseline"}
    db.delete(weather["mild_flood"])
    db.commit()

    seed_simulation_inputs(db)
    db.commit()
    assert len(list(db.scalars(select(WeatherData)))) == 50
    assert db.get(EconomicsData, custom_id).metadata_json == {"source": "custom"}
    seed_simulation_inputs(db)
    db.commit()
    assert [len(list(db.scalars(select(model)))) for model in MODELS] == [50, 29, 25]


def test_seeded_rows_match_the_three_files(db):
    seed_simulation_inputs(db)
    for model, filename, fields in [
        (WeatherData, "edp_weather_data.csv", (
            "weather_type", "severity", "wellbeing_impact", "wealth_impact",
            "happiness_impact", "duration_hours", "recovery_days",
        )),
        (EconomicsData, "economics.json", ("recession_severity",)),
        (DemographicsData, "demographics.json", ("growth_per_decade", "people_per_home")),
    ]:
        if model is WeatherData:
            with (SEED_DIR / filename).open(newline="", encoding="utf-8") as file:
                expected = [
                    {
                        **row,
                        "id": int(row["id"]),
                        **{
                            field: float(row[field])
                            for field in fields
                            if field not in ("weather_type",)
                        },
                        "metadata_json": json.loads(row["metadata"]),
                    }
                    for row in csv.DictReader(file)
                ]
        else:
            expected = json.loads((SEED_DIR / filename).read_text(encoding="utf-8"))
        actual = {item.name: item for item in db.scalars(select(model))}
        expected_count = 50 if model is WeatherData else len(expected)
        assert len(expected) == len(actual) == expected_count
        assert set(actual) == {item["name"] for item in expected}
        for item in expected:
            row = actual[item["name"]]
            assert row.metadata_json == {
                key: value for key, value in item["metadata_json"].items() if value is not None
            }
            assert row.metadata_json["data_kind"] in {
                "synthetic",
                "historically_informed_synthetic",
                "synthetic_reference",
                "synthetic_game_scenario",
            }
            for field in fields:
                assert getattr(row, field) == item[field]


def test_seed_database_keeps_baseline_rule_and_inputs_unchanged(db):
    seed_database(db)
    rules = {rule.name + str(rule.version): (
        rule.id, rule.active, rule.weather_data_id, rule.economics_data_id,
        rule.demographics_data_id, rule.hyperparameters
    ) for rule in db.scalars(select(SimulationRule))}
    baseline = db.scalar(select(SimulationRule).where(SimulationRule.name == "baseline"))
    assert db.get(WeatherData, baseline.weather_data_id).severity == 0
    assert db.get(EconomicsData, baseline.economics_data_id).recession_severity == 20
    demographic = db.get(DemographicsData, baseline.demographics_data_id)
    assert (demographic.growth_per_decade, demographic.people_per_home) == (0.06, 2.8)
    seed_database(db)
    assert {rule.name + str(rule.version): (
        rule.id, rule.active, rule.weather_data_id, rule.economics_data_id,
        rule.demographics_data_id, rule.hyperparameters
    ) for rule in db.scalars(select(SimulationRule))} == rules
    assert [len(list(db.scalars(select(model)))) for model in MODELS] == [50, 28, 25]


@pytest.mark.parametrize(("filename", "mutation"), [
    ("edp_weather_data.csv", lambda rows: rows[1].update(severity="101")),
    ("edp_weather_data.csv", lambda rows: rows[1].update(severity="true")),
    ("edp_weather_data.csv", lambda rows: rows[1].update(name=rows[0]["name"])),
    ("demographics.json", lambda rows: rows.__delitem__(slice(-6, None))),
    ("economics.json", lambda rows: rows[1].update(recession_severity=float("nan"))),
    ("demographics.json", lambda rows: rows[1].update(growth_per_decade=0.31)),
    ("demographics.json", lambda rows: rows[1].update(people_per_home=0)),
    ("demographics.json", lambda rows: rows[1].update(name=rows[0]["name"])),
    ("economics.json", lambda rows: rows[0]["metadata_json"].update(data_kind="observed")),
])
def test_invalid_input_files_fail_before_any_insert(db, tmp_path, filename, mutation):
    for name in ("edp_weather_data.csv", "economics.json", "demographics.json"):
        shutil.copyfile(SEED_DIR / name, tmp_path / name)
    path = tmp_path / filename
    if path.suffix == ".csv":
        with path.open(newline="", encoding="utf-8") as file:
            reader = csv.DictReader(file)
            fieldnames = reader.fieldnames
            records = list(reader)
        mutation(records)
        with path.open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=fieldnames, lineterminator="\n")
            writer.writeheader()
            writer.writerows(records)
    else:
        records = json.loads(path.read_text(encoding="utf-8"))
        mutation(records)
        path.write_text(json.dumps(records), encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid .*seed file|at least 20 unique"):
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
            hyperparameters={**baseline.hyperparameters, "recession_year": 10, "weather_year": 20},
            metadata_json={}, agent_config={},
        )
        db.add(rule)
        db.flush()
        city = CityInput(rule_id=rule.id, placements=[
            Placement(x=1, y=0, type="home"), Placement(x=4, y=0, type="factory"),
        ], mastery={"industry_logistics-easy-001": 6})
        return CitySimulation(db, city).timeline()

    mild = run("minimal_flood", "economic_boom", "baseline_historical")
    flood = run("extreme_flood", "economic_boom", "baseline_historical")
    recession = run("minimal_flood", "economic_collapse", "baseline_historical")
    declining = run("minimal_flood", "economic_boom", "low_fertility_aging")
    growing = run("minimal_flood", "economic_boom", "high_fertility_population_boom")
    assert mild[1]["wb"] > flood[1]["wb"]
    assert mild[0]["we"] > recession[0]["we"]
    assert declining[0]["pop"] < growing[0]["pop"]


def test_every_seeded_weather_type_generates_a_typed_weather_event(db):
    seed_database(db)
    baseline_rule = db.scalar(select(SimulationRule).where(SimulationRule.name == "baseline"))
    baseline_rule.hyperparameters = {**baseline_rule.hyperparameters, "weather_year": 10}
    baseline_economics = db.scalar(select(EconomicsData).where(EconomicsData.name == "baseline"))
    baseline_demographics = db.scalar(select(DemographicsData).where(
        DemographicsData.name == "baseline_historical"
    ))
    representatives = {}
    for weather in db.scalars(select(WeatherData).order_by(WeatherData.id)):
        representatives.setdefault(weather.weather_type, weather)

    assert len(representatives) == 17
    for weather_type, weather in representatives.items():
        inputs = SimulationInputs(
            demographics=baseline_demographics,
            economics=baseline_economics,
            weather=weather,
        )
        timeline = CitySimulation(
            db,
            CityInput(
                rule_id=baseline_rule.id,
                placements=[Placement(x=1, y=0, type="home")],
            ),
            input_provider=lambda _db, inputs=inputs: inputs,
        ).timeline()

        if weather.metadata_json["hazard_family"] == "reference":
            assert timeline[0]["eventType"] is None
            assert timeline[0]["events"] == []
        else:
            assert timeline[0]["eventType"] == "weather"
            assert timeline[0]["events"][0]["weather"]["weather_type"] == weather_type


def test_neutral_weather_profile_does_not_create_hazard_or_extra_penalty(db):
    seed_database(db)
    rule = db.scalar(select(SimulationRule).where(SimulationRule.name == "baseline"))
    rule.hyperparameters = {**rule.hyperparameters, "weather_year": 10}
    db.flush()
    timeline = CitySimulation(
        db,
        CityInput(
            rule_id=rule.id,
            placements=[Placement(x=1, y=0, type="home")],
        ),
    ).timeline()

    assert timeline[0]["eventType"] is None
    assert timeline[0]["events"] == []
    assert timeline[0]["weatherEffect"] is None
    assert timeline[0]["R"] == 70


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
            assert [len(list(session.scalars(select(model)))) for model in MODELS] == [50, 28, 25]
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
