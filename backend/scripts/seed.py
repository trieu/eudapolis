"""Seed simulation inputs and localized building data."""

import hashlib
import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.utils.catalog import (
    SCENARIOS_PER_CATEGORY, impact_scores, infrastructure_penalties,
    lesson_sort_order, load_catalog,
)
from backend.utils import redis_utils
from backend.models.building import Building
from backend.models.demographics_data import DemographicsData
from backend.models.economics_data import EconomicsData
from backend.models.simulation_rule import SimulationRule
from backend.models.weather_data import WeatherData
from backend.scripts.seed_simulation_inputs import seed_simulation_inputs

ROOT = Path(__file__).resolve().parents[2]


def seed_database(db: Session):
    """Create baseline rules and synchronize catalog-backed building data."""
    has_existing_rules = db.scalar(select(SimulationRule.id).limit(1)) is not None
    seed_simulation_inputs(db)
    weather = db.scalar(select(WeatherData).where(WeatherData.name == "baseline"))
    economics = db.scalar(select(EconomicsData).where(EconomicsData.name == "baseline"))
    demographics = db.scalar(select(DemographicsData).where(
        DemographicsData.name.in_(("baseline", "baseline_historical"))
    ))
    if weather is None or economics is None or demographics is None:
        raise RuntimeError("Baseline simulation inputs were not seeded")
    if not db.scalar(select(SimulationRule.id).where(SimulationRule.name == "baseline", SimulationRule.version == 1)):
        db.add(SimulationRule(
            name="baseline", version=1, active=True, engine_type="deterministic",
            weather_data_id=weather.id, economics_data_id=economics.id, demographics_data_id=demographics.id,
            hyperparameters={"decades": 10,
                             "unrest_year": 70, "unrest_threshold": 55, "unrest_loss": 15,
                             "weather_disaster_probability": 0.05,
                             "lesson_impact_scale": 1.0,
                             "weather_resilience_cap": 0.75, "pollution_normalizer": 1.2,
                             "infrastructure_penalties": infrastructure_penalties()},
            metadata_json={"description": "Original century simulation with lesson effects"},
            agent_config={"agents": [], "model": None, "schema_version": 1},
        ))
    db.flush()
    baseline = db.scalar(select(SimulationRule).where(SimulationRule.name == "baseline", SimulationRule.version == 1))
    if baseline is None:
        raise RuntimeError("Baseline simulation rule was not created")
    for version, filename in (
        (1, "uat_forecaster_v1.json"),
        (2, "default_forecaster_v2.json"),
        (3, "weather_forecaster_v1.json"),
    ):
        if db.scalar(select(SimulationRule.id).where(
            SimulationRule.name == "uat-hybrid", SimulationRule.version == version
        )):
            continue
        model_path = ROOT / "data" / "ml" / filename
        model_bytes = model_path.read_bytes()
        model = json.loads(model_bytes)
        description = (
            "Synthetic weather-profile forecast with deterministic game kernel"
            if version == 3
            else "Synthetic UAT forecast with deterministic game kernel"
        )
        db.add(SimulationRule(
            name="uat-hybrid", version=version,
            active=version == 1 or not has_existing_rules, engine_type="hybrid",
            weather_data_id=weather.id, economics_data_id=economics.id, demographics_data_id=demographics.id,
            hyperparameters=dict(baseline.hyperparameters),
            metadata_json={"description": description, "data_kind": "synthetic"},
            agent_config={"schema_version": 1, "model": {
                "model_id": model["model_id"], "model_file": model_path.name,
                "sha256": hashlib.sha256(model_bytes).hexdigest(),
            }, "agents": [{"agent_id": "uat_forecaster", "agent_type": "ml_predictor",
                           "outputs": ["weather_severity", "recession_severity", "growth_per_decade"],
                           "enabled": True}]},
        ))
    catalog = load_catalog()
    religion_index = next((i for i, category in enumerate(catalog["categories"])
                           if category["id"] == "religion"), None)
    catalog_ids = [item["id"] for item in catalog["buildings"]]
    categories = {category["id"]: category for category in catalog["categories"]}
    existing_buildings = {
        building.key: building
        for building in db.scalars(select(Building).where(Building.key.in_(catalog_ids))).all()
    }
    for item in catalog["buildings"]:
        key = item["id"]
        unlock = item["unlock"]
        if unlock >= 0:
            unlock = lesson_sort_order(unlock, len(catalog["categories"]), 0, 0,
                                       SCENARIOS_PER_CATEGORY, religion_index)
        catalog_metadata = {
            "icon": item["icon"],
            "cost": item["cost"],
            "unlockLesson": unlock,
            "capacity": item.get("capacity", 0),
            "residentMultiplier": item.get("residents", 0),
            "category": item["category"],
            "infrastructureServices": item.get("infrastructureServices", []),
        }
        category = categories[item["category"]]
        translations = {
            language: {
                "name": item[language],
                "categoryLabel": category[language],
                "tradeoffs": category["tradeoffs"][language],
            }
            for language in ("en", "vi")
        }
        existing = existing_buildings.get(key)
        if existing is None:
            db.add(Building(
                key=key,
                name=item["en"],
                purpose=item["category"],
                creator_type="human",
                impact_scores=impact_scores(item["impacts"]),
                metadata_json=catalog_metadata,
                language_json=translations,
            ))
            continue
        if not isinstance(existing.metadata_json, dict):
            raise RuntimeError(f"Building seed metadata is invalid: {key}")
        if not isinstance(existing.language_json, dict) or any(
            language in existing.language_json and not isinstance(existing.language_json[language], dict)
            for language in translations
        ):
            raise RuntimeError(f"Building seed translations are invalid: {key}")
        existing.name = item["en"]
        existing.purpose = item["category"]
        existing.impact_scores = impact_scores(item["impacts"])
        existing.metadata_json = {**existing.metadata_json, **catalog_metadata}
        existing.language_json = {
            **existing.language_json,
            **{language: {**existing.language_json.get(language, {}), **translation}
               for language, translation in translations.items()},
        }
    db.commit()
    redis_utils.invalidate_content_cache(["en", "vi"])
