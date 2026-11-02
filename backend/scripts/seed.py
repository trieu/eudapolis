"""Seed simulation inputs and localized building data."""

import hashlib
import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.utils.catalog import SCENARIOS_PER_CATEGORY, impact_scores, lesson_sort_order, load_catalog
from backend.models.building import Building
from backend.models.demographics_data import DemographicsData
from backend.models.economics_data import EconomicsData
from backend.models.simulation_rule import SimulationRule
from backend.models.weather_data import WeatherData

ROOT = Path(__file__).resolve().parents[2]


def seed_database(db: Session):
    """Create baseline simulation rules and building records."""
    has_existing_rules = db.scalar(select(SimulationRule.id).limit(1)) is not None
    weather = db.scalar(select(WeatherData).where(WeatherData.name == "baseline"))
    if weather is None:
        weather = WeatherData(name="baseline", flood_severity=35, metadata_json={"source": "game baseline"})
        db.add(weather)
    economics = db.scalar(select(EconomicsData).where(EconomicsData.name == "baseline"))
    if economics is None:
        economics = EconomicsData(name="baseline", recession_severity=30, metadata_json={"source": "game baseline"})
        db.add(economics)
    demographics = db.scalar(select(DemographicsData).where(DemographicsData.name == "baseline"))
    if demographics is None:
        demographics = DemographicsData(name="baseline", growth_per_decade=0.06, people_per_home=10, metadata_json={"source": "game baseline"})
        db.add(demographics)
    db.flush()
    if not db.scalar(select(SimulationRule.id).where(SimulationRule.name == "baseline", SimulationRule.version == 1)):
        db.add(SimulationRule(
            name="baseline", version=1, active=True, engine_type="deterministic",
            weather_data_id=weather.id, economics_data_id=economics.id, demographics_data_id=demographics.id,
            hyperparameters={"decades": 10, "recession_year": 30, "flood_year": 50,
                             "unrest_year": 70, "unrest_threshold": 55, "unrest_loss": 15,
                             "lesson_impact_scale": 1.0, "market_service_capacity": 40,
                             "flood_park_capacity": 10, "pollution_normalizer": 1.2},
            metadata_json={"description": "Original century simulation with lesson effects"},
            agent_config={"agents": [], "model": None, "schema_version": 1},
        ))
    db.flush()
    baseline = db.scalar(select(SimulationRule).where(SimulationRule.name == "baseline", SimulationRule.version == 1))
    if baseline is None:
        raise RuntimeError("Baseline simulation rule was not created")
    for version, filename in ((1, "uat_forecaster_v1.json"), (2, "default_forecaster_v2.json")):
        if db.scalar(select(SimulationRule.id).where(
            SimulationRule.name == "uat-hybrid", SimulationRule.version == version
        )):
            continue
        model_path = ROOT / "data" / "ml" / filename
        model_bytes = model_path.read_bytes()
        model = json.loads(model_bytes)
        db.add(SimulationRule(
            name="uat-hybrid", version=version,
            active=version == 1 or not has_existing_rules, engine_type="hybrid",
            weather_data_id=weather.id, economics_data_id=economics.id, demographics_data_id=demographics.id,
            hyperparameters=dict(baseline.hyperparameters),
            metadata_json={"description": "Synthetic UAT forecast with deterministic game kernel", "data_kind": "synthetic"},
            agent_config={"schema_version": 1, "model": {
                "model_id": model["model_id"], "model_file": model_path.name,
                "sha256": hashlib.sha256(model_bytes).hexdigest(),
            }, "agents": [{"agent_id": "uat_forecaster", "agent_type": "ml_predictor",
                           "outputs": ["climate", "economics", "demographics"], "enabled": True}]},
        ))
    catalog = load_catalog()
    religion_index = next((i for i, category in enumerate(catalog["categories"])
                           if category["id"] == "religion"), None)
    existing_buildings = set(db.execute(select(Building.key, Building.language_code)).all())
    for language in ("en", "vi"):
        for item in catalog["buildings"]:
            key = item["id"]
            if (key, language) not in existing_buildings:
                unlock = item["unlock"]
                if unlock >= 0:
                    unlock = lesson_sort_order(unlock, len(catalog["categories"]), 0, 0,
                                               SCENARIOS_PER_CATEGORY, religion_index)
                db.add(Building(key=key, language_code=language, name=item[language],
                                purpose=item["category"], creator_type="human",
                                impact_scores=impact_scores(item["impacts"]),
                                metadata_json={"icon": item["icon"], "cost": item["cost"],
                                               "unlockLesson": unlock,
                                               "capacity": item.get("capacity", 0),
                                               "residentMultiplier": item.get("residents", 0),
                                               "category": item["category"]}))
    db.commit()
