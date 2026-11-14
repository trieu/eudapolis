"""Verify catalog-backed infrastructure gaps and scoring."""

from collections import Counter
import os
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.game_agents.simulation import CityInput, CitySimulation, Placement
from backend.models.base import Base
from backend.models.building import Building
from backend.models.lesson import Lesson
from backend.models.simulation_rule import SimulationRule
from backend.scripts.seed import seed_database
from backend.services.infrastructure import InfrastructureAssessment, validate_penalties
from backend.utils.catalog import infrastructure_penalties, load_catalog, validate_catalog


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as session:
        seed_database(session)
        yield session
    engine.dispose()


def assessment(db, placements):
    buildings = {item.key: item for item in db.scalars(select(Building))}
    counts = Counter(item.type for item in placements)
    return InfrastructureAssessment(
        buildings, placements, counts, [5] * 12,
        lambda key: counts[key] * buildings[key].metadata_json["capacity"],
        validate_penalties(infrastructure_penalties()),
    )


def test_seed_synchronizes_service_roles(db):
    rule = db.scalar(select(SimulationRule).where(SimulationRule.name == "baseline"))
    assert rule.hyperparameters["infrastructure_penalties"] == infrastructure_penalties()
    building = db.get(Building, "water_plant")
    assert building.metadata_json["infrastructureServices"] == ["water"]
    building.metadata_json = {**building.metadata_json, "infrastructureServices": []}
    db.commit()
    seed_database(db)
    assert building.metadata_json["infrastructureServices"] == ["water"]
    assert db.get(Building, "water_tower").metadata_json["infrastructureServices"] == []


def test_unclassified_placed_buildings_do_not_produce_false_deficits(db):
    building = db.get(Building, "water_plant")
    building.metadata_json = {
        key: value for key, value in building.metadata_json.items()
        if key != "infrastructureServices"
    }
    db.flush()

    with pytest.raises(HTTPException, match="infrastructure classification"):
        assessment(db, [Placement(x=0, y=0, type="water_plant")])


def test_assessment_counts_every_placement_and_requires_both_sanitation_components(db):
    placements = [
        Placement(x=0, y=0, type="water_plant"),
        Placement(x=1, y=0, type="water_plant"),
        Placement(x=2, y=0, type="water_tower"),
        Placement(x=3, y=0, type="wastewater_plant"),
    ]
    result = assessment(db, placements).assess(
        100, {"households": 25, "housing_units": 25}
    )
    assert len(result["inventory"]) == 4
    assert result["systems"]["water"]["capacity"] == 80
    assert result["systems"]["water"]["deficit_ratio"] == pytest.approx(0.2)
    assert result["penalties"]["wellbeing"] >= 2
    assert result["systems"]["sanitation"]["components"] == {
        "wastewater": 40, "waste": 0,
    }
    assert {item["service"] for item in result["recommendations"]} >= {
        "water", "wastewater", "waste",
    }
    assert all(item["building_id"] != "water_tower" for item in result["recommendations"])


def test_sufficient_services_are_not_recommended_and_deficits_scale(db):
    placements = [
        Placement(x=0, y=0, type="water_plant"),
        Placement(x=1, y=0, type="water_plant"),
        Placement(x=2, y=0, type="urban_farm"),
    ]
    checker = assessment(db, placements)
    housing = {"households": 10, "housing_units": 10}
    sufficient = checker.assess(20, housing)
    insufficient = checker.assess(100, housing)
    assert sufficient["systems"]["water"]["sufficient"]
    assert not any(item["service"] == "water" for item in sufficient["recommendations"])
    assert insufficient["systems"]["water"]["deficit_ratio"] == pytest.approx(0.2)
    assert insufficient["systems"]["food"]["deficit_ratio"] == pytest.approx(0.8)
    assert insufficient["penalties"]["wellbeing"] > sufficient["penalties"]["wellbeing"]
    assert checker.assess(0, {"households": 0, "housing_units": 0})["recommendations"] == []


def test_complete_deficits_have_configured_penalties_without_duplicate_housing(db):
    result = assessment(db, []).assess(
        100, {"households": 20, "housing_units": 10}
    )
    assert result["penalties"] == {
        "wellbeing": 47.5, "wealth": 5, "happiness": 15,
    }


def test_future_catalog_provider_can_cover_multiple_roles_without_duplicate_recommendations(db):
    db.add(Building(
        key="integrated_utility", name="Integrated utility", purpose="energy_utilities",
        impact_scores={"wellbeing": 0, "wealth": 0, "happiness": 0},
        language_json={}, metadata_json={
            "category": "energy_utilities", "cost": 1, "capacity": 1000,
            "residentMultiplier": 0, "unlockLesson": 0,
            "infrastructureServices": ["water", "energy"],
        },
    ))
    db.flush()
    result = assessment(db, []).assess(100, {"households": 0, "housing_units": 0})
    matching = [
        item for item in result["recommendations"] if item["building_id"] == "integrated_utility"
    ]
    assert len(matching) == 1
    assert matching[0]["services"] == ["water", "energy"]


def test_capacity_is_independent_of_catalog_row_order():
    keys = ("large", "small_a", "small_b")
    buildings = {
        key: Building(key=key, name=key, metadata_json={"infrastructureServices": ["water"]})
        for key in keys
    }
    capacities = {"large": 1e16, "small_a": 1.0, "small_b": 1.0}

    def total(order):
        return InfrastructureAssessment(
            {key: buildings[key] for key in order},
            [], Counter(keys), [5], capacities.__getitem__, {},
        ).capacities["water"]

    assert total(keys) == total(("small_a", "small_b", "large"))


@pytest.mark.parametrize("kind", ["building_role", "penalty_service"])
def test_catalog_rejects_unknown_infrastructure_services(kind):
    catalog = load_catalog()
    if kind == "building_role":
        catalog["buildings"][0]["infrastructureServices"] = ["unknown"]
    else:
        catalog["infrastructureModel"]["penalties"]["unknown"] = {"wellbeing": 1}

    with pytest.raises(ValueError, match="infrastructure"):
        validate_catalog(catalog)


def test_bridge_recommendation_depends_on_actual_banks(db):
    housing = {"households": 2, "housing_units": 2}
    placements = [
        Placement(x=1, y=0, type="home"),
        Placement(x=7, y=0, type="home"),
    ]
    result = assessment(db, placements).assess(2, housing)
    assert any(item["building_id"] == "bridge" for item in result["recommendations"])
    placements.append(Placement(x=5, y=0, type="bridge"))
    result = assessment(db, placements).assess(2, housing)
    assert not any(item["building_id"] == "bridge" for item in result["recommendations"])


def test_simulation_applies_configurable_water_penalty(db):
    db.add(Lesson(
        key="housing-easy-001", language_code="en", title="Housing",
        difficulty="easy", impact_scores={"wellbeing": 0, "wealth": 0, "happiness": 0},
        content_json={}, answer_key_json={},
        metadata_json={"unlock_category_id": "housing"}, status="published", sort_order=0,
    ))
    db.flush()
    rule = db.scalar(select(SimulationRule).where(SimulationRule.name == "baseline"))
    city = CityInput(
        rule_id=rule.id,
        placements=[{"x": x, "y": 0, "type": "apartment"} for x in range(5)],
        mastery={"housing-easy-001": 6},
    )
    rule.hyperparameters = {**rule.hyperparameters, "infrastructure_penalties": {}}
    unpenalized = CitySimulation(db, city).metrics()
    rule.hyperparameters = {
        **rule.hyperparameters,
        "infrastructure_penalties": {"water": {"wellbeing": 10}},
    }
    penalized = CitySimulation(db, city).metrics()
    assert unpenalized["wb"] - penalized["wb"] == 10
    assert penalized["we"] == unpenalized["we"]
    assert penalized["infrastructure"]["penalties"]["wellbeing"] == 10


def test_service_deficits_reduce_resilience_through_existing_timeline(db, monkeypatch):
    monkeypatch.setattr(
        "backend.game_agents.simulation._choose_demographic_event",
        lambda profiles: next(item for item in profiles if item.name == "baseline_historical"),
    )
    monkeypatch.setattr(
        "backend.game_agents.simulation._choose_economic_event",
        lambda profiles: next(item for item in profiles if item.name == "baseline"),
    )
    db.add(Lesson(
        key="housing-easy-001", language_code="en", title="Housing",
        difficulty="easy", impact_scores={"wellbeing": 0, "wealth": 0, "happiness": 0},
        content_json={}, answer_key_json={},
        metadata_json={"unlock_category_id": "housing"}, status="published", sort_order=0,
    ))
    db.flush()
    rule = db.scalar(select(SimulationRule).where(SimulationRule.name == "baseline"))
    rule.hyperparameters = {
        **rule.hyperparameters, "decades": 1, "unrest_year": 10,
        "weather_disaster_probability": 0, "infrastructure_penalties": {},
    }
    positions = [(x, y) for y in range(2) for x in range(15) if x != 5][:24]
    city = CityInput(
        rule_id=rule.id,
        placements=[{"x": x, "y": y, "type": "apartment"} for x, y in positions],
        mastery={"housing-easy-001": 6},
    )
    unpenalized = CitySimulation(db, city).timeline()[0]
    rule.hyperparameters = {
        **rule.hyperparameters, "infrastructure_penalties": infrastructure_penalties(),
    }
    penalized = CitySimulation(db, city).timeline()[0]
    assert penalized["ha"] < unpenalized["ha"]
    assert penalized["R"] < unpenalized["R"]


@pytest.mark.skipif(
    os.getenv("EUDAPOLIS_TEST_POSTGRES") != "1",
    reason="requires local PostgreSQL",
)
def test_postgres_seed_and_simulation_use_infrastructure_metadata():
    from backend.utils.database import engine

    url = engine.url
    assert url.host in ("127.0.0.1", "localhost") and url.port == 5601
    name = f"edp_infrastructure_test_{uuid4().hex}"
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    quoted = admin.dialect.identifier_preparer.quote(name)
    with admin.connect() as connection:
        connection.exec_driver_sql(f"CREATE DATABASE {quoted}")
    test_engine = create_engine(url.set(database=name))
    try:
        Base.metadata.create_all(test_engine)
        with Session(test_engine, expire_on_commit=False) as db:
            seed_database(db)
            rule = db.scalar(select(SimulationRule).where(SimulationRule.name == "baseline"))
            assert rule.hyperparameters["infrastructure_penalties"] == infrastructure_penalties()
            assert db.get(Building, "water_plant").metadata_json["infrastructureServices"] == ["water"]
            result = CitySimulation(
                db, CityInput(rule_id=rule.id, placements=[{"x": 1, "y": 0, "type": "home"}])
            ).metrics()
            assert result["infrastructure"]["systems"]["water"]["deficit_ratio"] == 1
            assert result["infrastructure"]["penalties"]["wellbeing"] > 0
    finally:
        test_engine.dispose()
        with admin.connect() as connection:
            connection.exec_driver_sql(f"DROP DATABASE IF EXISTS {quoted} WITH (FORCE)")
        admin.dispose()


@pytest.mark.parametrize("weights", [
    {"water": {"wellbeing": float("nan")}},
    {"water": {"wellbeing": -1}},
    {"water": {"invalid": 5}},
])
def test_invalid_penalties_are_rejected(weights):
    with pytest.raises(HTTPException, match="Infrastructure penalties"):
        validate_penalties(weights)
