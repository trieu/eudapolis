"""Verify illustrative simulation inputs and the non-destructive seed command."""

import csv
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.simulation.simulation import (
    CityInput, CitySimulation, Placement, _choose_weather_profile, _weather_event_years,
)
from backend.models.base import Base
from backend.models.building import Building
from backend.models.causal_relationship import CausalRelationship
from backend.models.city_map import CityMap
from backend.models.demographics_data import DemographicsData
from backend.models.economics_data import EconomicsData
from backend.models.environment_data import EnvironmentData
from backend.models.governance_data import GovernanceData
from backend.models.infrastructure_data import InfrastructureData
from backend.models.lesson import Lesson
from backend.models.simulation_rule import SimulationRule
from backend.models.weather_data import WeatherData
from backend.scripts.seed import seed_database
from backend.scripts.seed_simulation_inputs import SEED_DIR, seed_simulation_inputs
from backend.services.simulation_inputs import SimulationInputs
from backend.services.weather_simulation import weather_effect_at_year
from backend.utils.catalog import load_catalog

ROOT = Path(__file__).resolve().parents[1]
MODELS = (WeatherData, EconomicsData, DemographicsData)


def test_seed_inputs_adds_causal_definitions_and_map_baselines_once(db):
    city_map = CityMap(
        name="Realistic seed map",
        base_housing_units=120,
        base_environmental_quality=72,
        base_pollution_level=28,
        base_water_availability=68,
        base_governance_quality=64,
        base_social_trust=58,
    )
    db.add(city_map)
    db.commit()

    seed_simulation_inputs(db)
    db.commit()

    relationships = list(db.scalars(select(CausalRelationship)))
    assert len(relationships) == 50
    assert len({row.relationship_key for row in relationships}) == 50
    assert all(
        row.evidence == {
            "status": "illustrative_hypothesis",
            "calibration_required": True,
        }
        and row.confidence is None
        and row.conditions == {}
        for row in relationships
    )

    infrastructure = db.scalar(
        select(InfrastructureData).where(
            InfrastructureData.map_id == city_map.id
        )
    )
    environment = db.scalar(
        select(EnvironmentData).where(
            EnvironmentData.map_id == city_map.id
        )
    )
    governance = db.scalar(
        select(GovernanceData).where(
            GovernanceData.map_id == city_map.id
        )
    )
    assert infrastructure.infrastructure_state["base_housing_units"] == 120
    assert "service_access" in infrastructure.infrastructure_state
    assert environment.environment_state["environmental_quality_index"] == 72
    assert environment.resource_state["water_availability_index"] == 68
    assert governance.governance_state["public_trust_index"] == 58

    seed_simulation_inputs(db)
    db.commit()
    assert len(list(db.scalars(select(CausalRelationship)))) == 50
    assert len(list(db.scalars(
        select(InfrastructureData).where(
            InfrastructureData.map_id == city_map.id
        )
    ))) == 1


@pytest.fixture
def db(monkeypatch):
    monkeypatch.setattr(
        "backend.simulation.simulation._choose_demographic_event",
        lambda profiles: next(profile for profile in profiles if profile.name == "baseline_historical"),
    )
    monkeypatch.setattr(
        "backend.simulation.simulation._choose_economic_event",
        lambda profiles: next(profile for profile in profiles if profile.name == "baseline"),
    )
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
    metadata = json.loads((SEED_DIR / "economics.json").read_text(encoding="utf-8"))[0]["metadata_json"]
    custom = EconomicsData(name="local_custom", recession_severity=23, metadata_json=metadata)
    db.add_all([custom_baseline, custom])
    seed_simulation_inputs(db)
    db.commit()
    baseline_id, custom_id = custom_baseline.id, custom.id

    for model in MODELS:
        items = list(db.scalars(select(model)))
        expected = 61 if model is EconomicsData else 50 if model is WeatherData else 25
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
    assert db.get(EconomicsData, custom_id).metadata_json == metadata
    seed_simulation_inputs(db)
    db.commit()
    assert [len(list(db.scalars(select(model)))) for model in MODELS] == [50, 61, 25]


def test_seed_rejects_old_economic_catalog_without_overwriting(db):
    old = EconomicsData(name="baseline", recession_severity=20, metadata_json={})
    db.add(old)
    db.flush()
    with pytest.raises(ValueError, match="recreate the development database"):
        seed_simulation_inputs(db)
    assert db.get(EconomicsData, old.id).recession_severity == 20
    assert not list(db.scalars(select(WeatherData)))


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
            assert row.metadata_json == (
                item["metadata_json"] if model is EconomicsData else
                {key: value for key, value in item["metadata_json"].items() if value is not None}
            )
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
    assert db.get(EconomicsData, baseline.economics_data_id).recession_severity == 0
    demographic = db.get(DemographicsData, baseline.demographics_data_id)
    assert (demographic.growth_per_decade, demographic.people_per_home) == (0.06, 2.8)
    seed_database(db)
    assert {rule.name + str(rule.version): (
        rule.id, rule.active, rule.weather_data_id, rule.economics_data_id,
        rule.demographics_data_id, rule.hyperparameters
    ) for rule in db.scalars(select(SimulationRule))} == rules
    assert [len(list(db.scalars(select(model)))) for model in MODELS] == [50, 60, 25]


def test_seed_database_refreshes_existing_catalog_building_stats(db):
    seed_database(db)
    catalog_building = next(
        item for item in load_catalog()["buildings"] if item["id"] == "park"
    )
    building = db.scalar(select(Building).where(
        Building.key == "park",
    ))
    original_unlock = building.metadata_json["unlockLesson"]
    building.impact_scores = {"wellbeing": 0, "wealth": 0, "happiness": 0}
    building.metadata_json = {
        **building.metadata_json,
        "cost": 999,
        "capacity": 999,
        "unlockLesson": 999,
        "seed_test_metadata": "preserved",
    }
    building.language_json = {
        **building.language_json,
        "en": {**building.language_json["en"], "name": "Old name", "extra": "preserved"},
        "fr": {"name": "Parc"},
    }
    building.activity_log = {"en": ["Walk"]}
    building.history = {"events": [{"date": "1900", "description": {"en": "Opened"}, "source": "Archive"}]}
    db.commit()

    seed_database(db)

    assert building.impact_scores == dict(zip(
        ("wellbeing", "wealth", "happiness"),
        catalog_building["impacts"],
    ))
    assert building.metadata_json["cost"] == catalog_building["cost"]
    assert building.metadata_json["capacity"] == catalog_building["capacity"]
    assert building.metadata_json["unlockLesson"] == original_unlock
    assert building.metadata_json["seed_test_metadata"] == "preserved"
    assert building.language_json["en"]["name"] == catalog_building["en"]
    assert building.language_json["vi"]["name"] == catalog_building["vi"]
    assert building.language_json["en"]["extra"] == "preserved"
    assert building.language_json["fr"]["name"] == "Parc"
    assert building.activity_log == {"en": ["Walk"]}
    assert building.history["events"][0]["source"] == "Archive"


def test_seed_database_invalidates_content_after_commit(db, monkeypatch):
    invalidations = []

    def invalidate(languages):
        invalidations.append((languages, db.in_transaction()))

    monkeypatch.setattr("backend.scripts.seed.redis_utils.invalidate_content_cache", invalidate)
    seed_database(db)

    assert invalidations == [(["en", "vi"], False)]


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


def test_scenario_inputs_drive_existing_simulation_rules(db, monkeypatch):
    seed_database(db)
    db.add(Lesson(
        key="industry_logistics-easy-001", language_code="en", title="Industry",
        difficulty="easy", impact_scores={"wellbeing": 0, "wealth": 0, "happiness": 0},
        content_json={}, answer_key_json={},
        metadata_json={"unlock_category_id": "industry_logistics"}, status="published", sort_order=2,
    ))
    db.flush()
    baseline = db.scalar(select(SimulationRule).where(SimulationRule.name == "baseline"))

    def run(weather_name, economics_name, demographics_name):
        monkeypatch.setattr(
            "backend.simulation.simulation._choose_weather_profile",
            lambda profiles, _previous: next(profile for profile in profiles if profile.name == weather_name),
        )
        monkeypatch.setattr(
            "backend.simulation.simulation._choose_disaster_weather_profile",
            lambda profiles, _previous, _conditions: next(
                profile for profile in profiles if profile.name == weather_name
            ),
        )
        monkeypatch.setattr(
            "backend.simulation.simulation._choose_economic_event",
            lambda profiles: next(profile for profile in profiles if profile.name == economics_name),
        )
        monkeypatch.setattr(
            "backend.simulation.simulation._choose_demographic_event",
            lambda profiles: next(profile for profile in profiles if profile.name == demographics_name),
        )
        weather = db.scalar(select(WeatherData).where(WeatherData.name == weather_name))
        economics = db.scalar(select(EconomicsData).where(EconomicsData.name == economics_name))
        demographics = db.scalar(select(DemographicsData).where(DemographicsData.name == demographics_name))
        rule = SimulationRule(
            name=f"test_{weather_name}_{economics_name}_{demographics_name}", version=1,
            active=False, engine_type="deterministic", weather_data_id=weather.id,
            economics_data_id=economics.id, demographics_data_id=demographics.id,
            hyperparameters={
                **baseline.hyperparameters,
                "recession_year": 10,
                "weather_year": 20,
                "weather_disaster_probability": 1.0,
                "infrastructure_penalties": {},
            },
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
    assert mild[0]["wb"] > flood[0]["wb"]
    assert mild[0]["we"] >= recession[0]["we"]
    assert declining[0]["pop"] < growing[0]["pop"]


def test_economic_scenario_is_reported_once_without_legacy_recession(db, monkeypatch):
    seed_database(db)
    rule = db.scalar(select(SimulationRule).where(SimulationRule.name == "baseline"))
    rule.hyperparameters = {
        **rule.hyperparameters, "recession_year": 10, "weather_disaster_probability": 0,
    }
    inputs = SimulationInputs(
        demographics=db.scalar(select(DemographicsData).where(DemographicsData.name == "baseline_historical")),
        economics=db.scalar(select(EconomicsData).where(EconomicsData.name == "economic_boom")),
        weather=db.scalar(select(WeatherData).where(WeatherData.name == "baseline")),
    )
    monkeypatch.setattr(
        "backend.simulation.simulation._choose_economic_event",
        lambda profiles: next(profile for profile in profiles if profile.name == "economic_boom"),
    )
    monkeypatch.setattr(
        "backend.simulation.simulation._choose_weather_profile",
        lambda profiles, _previous: next(profile for profile in profiles if profile.name == "baseline"),
    )
    monkeypatch.setattr(
        "backend.simulation.simulation._choose_demographic_event",
        lambda profiles: next(profile for profile in profiles if profile.name == "baseline_historical"),
    )
    city = CityInput(rule_id=rule.id, placements=[Placement(x=1, y=0, type="home")])
    timeline = CitySimulation(db, city, input_provider=lambda _db: inputs).timeline()

    assert timeline[0]["eventType"] == "historical"
    assert [event["type"] for event in timeline[0]["events"]] == ["historical"]
    assert timeline[0]["events"][0]["historical_event"]["name"] == "economic_boom"


def test_repeated_weather_shocks_use_five_year_stages(db, monkeypatch):
    monkeypatch.setattr("backend.simulation.simulation.INITIAL_RESILIENCE", 100)
    seed_database(db)
    rule = db.scalar(select(SimulationRule).where(SimulationRule.name == "baseline"))
    rule.hyperparameters = {**rule.hyperparameters, "weather_disaster_probability": 1.0}
    db.flush()
    inputs = SimulationInputs(
        demographics=db.scalar(select(DemographicsData).where(DemographicsData.name == "baseline_historical")),
        economics=db.scalar(select(EconomicsData).where(EconomicsData.name == "baseline")),
        weather=db.scalar(select(WeatherData).where(WeatherData.name == "minimal_flood")),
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
    city = CityInput(rule_id=rule.id, placements=[Placement(x=1, y=0, type="home")])
    engine = CitySimulation(db, city, input_provider=lambda _db: inputs)
    timeline = engine.timeline()

    assert engine.weather_years[:3] == [5, 10, 15]
    assert not engine.annual_history[3]["weather_events"]
    assert engine.annual_history[4]["weather_events"][0]["event_year"] == 5
    assert engine.annual_history[9]["weather_events"][0]["event_year"] == 10
    assert engine.annual_history[4]["weatherEffect"]["wellbeing"] < 0
    assert engine.annual_history[5]["weatherEffect"]["wellbeing"] == 0
    assert timeline[0]["events"][0]["event_year"] == 5
    assert timeline[1]["events"][0]["event_year"] == 10


def test_sanitation_capacity_changes_simulated_flood_effect(db, monkeypatch):
    seed_database(db)
    db.add(Lesson(
        key="sanitation_waste-easy-001", language_code="en", title="Sanitation",
        difficulty="easy", impact_scores={"wellbeing": 0, "wealth": 0, "happiness": 0},
        content_json={}, answer_key_json={},
        metadata_json={"unlock_category_id": "sanitation_waste"}, status="published", sort_order=11,
    ))
    db.flush()
    rule = db.scalar(select(SimulationRule).where(SimulationRule.name == "baseline"))
    rule.hyperparameters = {**rule.hyperparameters, "weather_disaster_probability": 1.0}
    db.flush()
    weather = db.scalar(select(WeatherData).where(WeatherData.name == "moderate_flood"))
    inputs = SimulationInputs(
        demographics=db.scalar(select(DemographicsData).where(DemographicsData.name == "baseline_historical")),
        economics=db.scalar(select(EconomicsData).where(EconomicsData.name == "baseline")),
        weather=weather,
    )
    monkeypatch.setattr(
        "backend.simulation.simulation._choose_weather_profile",
        lambda _profiles, _previous: weather,
    )
    monkeypatch.setattr(
        "backend.simulation.simulation._choose_disaster_weather_profile",
        lambda _profiles, _previous, _conditions: weather,
    )
    city = CityInput(
        rule_id=rule.id,
        placements=[
            *[Placement(x=x, y=0, type="home") for x in (0, 1, 2, 3, 4, 6, 7, 8, 9)],
            Placement(x=1, y=1, type="recycling_center"),
        ],
        mastery={"sanitation_waste-easy-001": 3},
    )
    protected_engine = CitySimulation(db, city, input_provider=lambda _db: inputs)
    protected_engine.timeline()
    protected = protected_engine.annual_history[4]["weather_events"][0]["weather"]

    building = db.scalar(select(Building).where(
        Building.key == "recycling_center",
    ))
    building.metadata_json = {**building.metadata_json, "capacity": 0}
    db.flush()
    unprotected_engine = CitySimulation(db, city, input_provider=lambda _db: inputs)
    unprotected_engine.timeline()
    unprotected = unprotected_engine.annual_history[4]["weather_events"][0]["weather"]

    assert protected["resilience_factors"]["wellbeing"] > 0
    assert unprotected["resilience_factors"]["wellbeing"] == 0
    assert protected["effective_impacts"]["wellbeing"] > unprotected["effective_impacts"]["wellbeing"]


def test_weather_opportunities_use_different_selected_types(db, monkeypatch):
    monkeypatch.setattr("backend.simulation.simulation.INITIAL_RESILIENCE", 100)
    seed_database(db)
    rule = db.scalar(select(SimulationRule).where(SimulationRule.name == "baseline"))
    rule.hyperparameters = {**rule.hyperparameters, "weather_disaster_probability": 1.0}
    db.flush()
    inputs = SimulationInputs(
        demographics=db.scalar(select(DemographicsData).where(DemographicsData.name == "baseline_historical")),
        economics=db.scalar(select(EconomicsData).where(EconomicsData.name == "baseline")),
        weather=db.scalar(select(WeatherData).where(WeatherData.name == "minimal_flood")),
    )
    from itertools import cycle
    types = cycle(["river_flood", "heatwave", "drought", "cold_wave"])

    def select_weather(profiles, previous_type):
        selected_type = next(types)
        assert selected_type != previous_type
        return next(profile for profile in profiles if profile.weather_type == selected_type)

    monkeypatch.setattr("backend.simulation.simulation._choose_weather_profile", select_weather)
    disaster_types = cycle(["river_flood", "heatwave", "drought", "cold_wave"])

    def select_disaster(profiles, previous_type, _conditions):
        selected_type = next(disaster_types)
        assert selected_type != previous_type
        return next(profile for profile in profiles if profile.weather_type == selected_type)

    monkeypatch.setattr(
        "backend.simulation.simulation._choose_disaster_weather_profile",
        select_disaster,
    )
    engine = CitySimulation(
        db, CityInput(rule_id=rule.id, placements=[Placement(x=1, y=0, type="home")]),
        input_provider=lambda _db: inputs,
    )
    engine.timeline()
    assert engine.annual_history[4]["weather_events"][0]["weather"]["weather_type"] == "river_flood"
    assert engine.annual_history[9]["weather_events"][0]["weather"]["weather_type"] == "heatwave"
    assert [profile.weather_type for _, profile in engine.weather_plan[:4]] == [
        "river_flood", "heatwave", "drought", "cold_wave"
    ]


def test_weather_schedule_uses_five_year_intervals():
    assert _weather_event_years(100) == list(range(5, 101, 5))


def test_weather_picker_excludes_reference_and_previous_type(db):
    seed_database(db)
    profiles = list(db.scalars(select(WeatherData).order_by(WeatherData.id)))
    previous_type = None
    for _ in range(50):
        selected = _choose_weather_profile(profiles, previous_type)
        assert selected.metadata_json["hazard_family"] != "reference"
        assert selected.weather_type != previous_type
        previous_type = selected.weather_type


def test_weather_picker_handles_single_type_and_missing_scenarios(db):
    seed_database(db)
    heatwaves = list(db.scalars(select(WeatherData).where(WeatherData.weather_type == "heatwave")))
    assert _choose_weather_profile(heatwaves, "heatwave").weather_type == "heatwave"
    baseline = db.scalar(select(WeatherData).where(WeatherData.name == "baseline"))
    with pytest.raises(HTTPException) as error:
        _choose_weather_profile([baseline], None)
    assert error.value.status_code == 503


def test_weather_recovery_overlaps_later_event_without_reapplying_first(db, monkeypatch):
    monkeypatch.setattr("backend.simulation.simulation.INITIAL_RESILIENCE", 100)
    seed_database(db)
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
    weather = db.scalar(select(WeatherData).where(WeatherData.name == "minimal_flood"))
    weather.recovery_days = 20 * 365
    inputs = SimulationInputs(
        demographics=db.scalar(select(DemographicsData).where(DemographicsData.name == "baseline_historical")),
        economics=db.scalar(select(EconomicsData).where(EconomicsData.name == "baseline")),
        weather=weather,
    )
    rule = db.scalar(select(SimulationRule).where(SimulationRule.name == "baseline"))
    rule.hyperparameters = {**rule.hyperparameters, "weather_disaster_probability": 1.0}
    db.flush()
    engine = CitySimulation(
        db, CityInput(rule_id=rule.id, placements=[Placement(x=1, y=0, type="home")]),
        input_provider=lambda _db: inputs,
    )
    timeline = engine.timeline()
    first = engine.annual_history[4]["weather_events"][0]["weather"]
    second = engine.annual_history[9]["weather_events"][0]["weather"]
    first_remaining = weather_effect_at_year(first, event_year=5, current_year=10)
    second_remaining = weather_effect_at_year(second, event_year=10, current_year=10)
    for metric in ("wellbeing", "wealth", "happiness"):
        assert timeline[1]["weatherEffect"][metric] == pytest.approx(
            first_remaining[metric] + second_remaining[metric]
        )
    assert {event["type"] for event in timeline[1]["events"]} == {"weather", "weather_recovery"}


def test_non_v3_economic_scenario_fails_explicitly(db):
    seed_database(db)
    rule = db.scalar(select(SimulationRule).where(SimulationRule.name == "baseline"))
    economic = db.scalar(select(EconomicsData).where(EconomicsData.name == "economic_boom"))
    economic.metadata_json = {"scenario_type": "economic_expansion"}
    inputs = SimulationInputs(
        demographics=db.scalar(select(DemographicsData).where(DemographicsData.name == "baseline_historical")),
        economics=economic,
        weather=db.scalar(select(WeatherData).where(WeatherData.name == "baseline")),
    )
    city = CityInput(rule_id=rule.id, placements=[Placement(x=1, y=0, type="home")])
    with pytest.raises(HTTPException) as error:
        CitySimulation(db, city, input_provider=lambda _db: inputs).timeline()
    assert error.value.status_code == 503
    assert "economic" in error.value.detail.lower()


def test_invalid_v3_baseline_fails_explicitly(db):
    seed_database(db)
    rule = db.scalar(select(SimulationRule).where(SimulationRule.name == "baseline"))
    baseline = db.scalar(select(EconomicsData).where(EconomicsData.name == "baseline"))
    baseline.metadata_json = {**baseline.metadata_json, "metadata_version": "2.0"}
    city = CityInput(rule_id=rule.id, placements=[Placement(x=1, y=0, type="home")])
    with pytest.raises(HTTPException) as error:
        CitySimulation(db, city).timeline()
    assert error.value.status_code == 503
    assert "baseline" in error.value.detail.lower()


def test_missing_economic_baseline_fails_explicitly(db):
    seed_database(db)
    rule = db.scalar(select(SimulationRule).where(SimulationRule.name == "baseline"))
    baseline = db.scalar(select(EconomicsData).where(EconomicsData.name == "baseline"))
    economic = db.scalar(select(EconomicsData).where(EconomicsData.name == "economic_boom"))
    baseline.name = "renamed_baseline"
    db.flush()
    inputs = SimulationInputs(
        demographics=db.scalar(select(DemographicsData).where(DemographicsData.name == "baseline_historical")),
        economics=economic,
        weather=db.scalar(select(WeatherData).where(WeatherData.name == "baseline")),
    )
    city = CityInput(rule_id=rule.id, placements=[Placement(x=1, y=0, type="home")])
    with pytest.raises(HTTPException) as error:
        CitySimulation(db, city, input_provider=lambda _db: inputs).timeline()
    assert error.value.status_code == 503
    assert "baseline" in error.value.detail.lower()


@pytest.mark.parametrize(
    ("key", "value", "message"),
    [
        ("lesson_impact_scale", -1, "lesson impact scale"),
        ("pollution_normalizer", 0, "pollution normalizer"),
    ],
)
def test_invalid_rule_hyperparameters_fail_before_simulation(db, key, value, message):
    seed_database(db)
    rule = db.scalar(select(SimulationRule).where(SimulationRule.name == "baseline"))
    rule.hyperparameters = {**rule.hyperparameters, key: value}
    city = CityInput(rule_id=rule.id, placements=[Placement(x=1, y=0, type="home")])

    with pytest.raises(HTTPException) as error:
        CitySimulation(db, city)

    assert error.value.status_code == 422
    assert message in error.value.detail.lower()


def test_non_object_rule_hyperparameters_fail_explicitly(db):
    seed_database(db)
    rule = db.scalar(select(SimulationRule).where(SimulationRule.name == "baseline"))
    rule.hyperparameters = None
    city = CityInput(rule_id=rule.id, placements=[Placement(x=1, y=0, type="home")])

    with pytest.raises(HTTPException) as error:
        CitySimulation(db, city)

    assert error.value.status_code == 422
    assert "hyperparameters" in error.value.detail.lower()


def test_metrics_rejects_non_numeric_growth(db):
    seed_database(db)
    rule = db.scalar(select(SimulationRule).where(SimulationRule.name == "baseline"))
    engine = CitySimulation(
        db,
        CityInput(rule_id=rule.id, placements=[Placement(x=1, y=0, type="home")]),
    )

    with pytest.raises(HTTPException) as error:
        engine.metrics("not-a-number")

    assert error.value.status_code == 422
    assert "growth" in error.value.detail.lower()


def test_reusing_engine_resets_market_conditions(db):
    seed_database(db)
    rule = db.scalar(select(SimulationRule).where(SimulationRule.name == "baseline"))
    rule.hyperparameters = {
        **rule.hyperparameters,
        "decades": 1,
        "unrest_year": 10,
        "weather_disaster_probability": 0.0,
    }
    db.flush()
    engine = CitySimulation(
        db,
        CityInput(rule_id=rule.id, placements=[Placement(x=1, y=0, type="home")]),
    )
    initial = engine.metrics()

    engine.timeline()

    assert engine.metrics() == initial


def test_summary_rejects_empty_timeline(db):
    seed_database(db)
    rule = db.scalar(select(SimulationRule).where(SimulationRule.name == "baseline"))
    engine = CitySimulation(
        db,
        CityInput(rule_id=rule.id, placements=[Placement(x=1, y=0, type="home")]),
    )

    with pytest.raises(ValueError, match="timeline cannot be empty"):
        engine.summary([])


def test_every_seeded_hazard_type_can_generate_a_typed_weather_event(db, monkeypatch):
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
        is_disaster = weather.metadata_json["hazard_family"] not in {
            "reference", "benign_weather",
        }
        baseline_rule.hyperparameters = {
            **baseline_rule.hyperparameters,
            "weather_disaster_probability": 1.0 if is_disaster else 0.0,
        }
        db.flush()
        monkeypatch.setattr(
            "backend.simulation.simulation._choose_weather_profile",
            lambda _profiles, _previous, weather=weather: weather,
        )
        monkeypatch.setattr(
            "backend.simulation.simulation._choose_disaster_weather_profile",
            lambda _profiles, _previous, _conditions, weather=weather: weather,
        )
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

        if not is_disaster:
            assert not any(event["type"] == "weather" for event in timeline[0]["events"])
            assert timeline[0]["weatherEffect"] is None
        else:
            assert timeline[0]["eventType"] == "weather"
            assert timeline[0]["events"][0]["weather"]["weather_type"] == weather_type


def test_neutral_weather_profile_does_not_create_hazard_or_extra_penalty(db, monkeypatch):
    monkeypatch.setattr("backend.simulation.simulation.INITIAL_RESILIENCE", 100)
    seed_database(db)
    monkeypatch.setattr(
        "backend.simulation.simulation._choose_weather_profile",
        lambda profiles, _previous: next(profile for profile in profiles if profile.name == "baseline"),
    )
    rule = db.scalar(select(SimulationRule).where(SimulationRule.name == "baseline"))
    rule.hyperparameters = {
        **rule.hyperparameters,
        "weather_year": 10,
        "weather_disaster_probability": 0.0,
    }
    db.flush()
    engine = CitySimulation(
        db,
        CityInput(
            rule_id=rule.id,
            placements=[Placement(x=1, y=0, type="home")],
        ),
    )
    timeline = engine.timeline()

    assert timeline[0]["eventType"] is None
    assert timeline[0]["events"] == []
    assert timeline[0]["weatherEffect"] is None
    assert timeline[0]["R"] == 70
    assert all(not year["weather_events"] for year in engine.annual_history)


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
            assert [len(list(session.scalars(select(model)))) for model in MODELS] == [50, 60, 25]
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
