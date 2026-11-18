"""Map baseline domain snapshots used as simulation inputs."""

from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models.city_map import CityMap
from backend.models.environment_data import EnvironmentData
from backend.models.governance_data import GovernanceData
from backend.models.infrastructure_data import InfrastructureData


@dataclass(frozen=True)
class WorldBaseline:
    """The map's initial infrastructure, environment, and governance."""

    infrastructure: dict[str, Any]
    environment: dict[str, Any]
    resources: dict[str, Any]
    hazards: dict[str, Any]
    governance: dict[str, Any]
    political: dict[str, Any]
    public_finance: dict[str, Any]
    country_name: str


def baseline_from_map(city_map: CityMap) -> WorldBaseline:
    """Derive a unit-aware baseline from existing city-map game-scale fields."""
    service_access = {
        "food_security_rate": city_map.base_food_security_rate,
        "water_security_rate": city_map.base_water_security_rate,
        "healthcare_coverage_rate": city_map.base_healthcare_coverage_rate,
        "education_access_rate": city_map.base_education_access_rate,
        "electricity_access_rate": city_map.base_electricity_access_rate,
    }
    average_service_access = sum(service_access.values()) / len(service_access)
    weather_conditions = (
        city_map.popular_weather_conditions
        if isinstance(city_map.popular_weather_conditions, dict)
        else {}
    )
    return WorldBaseline(
        infrastructure={
            "base_housing_units": city_map.base_housing_units,
            "service_access": service_access,
            "utility_coverage_index": average_service_access,
        },
        environment={
            "environmental_quality_index": city_map.base_environmental_quality,
            "pollution_level_index": city_map.base_pollution_level,
            "environmental_quality": city_map.base_environmental_quality,
            "pollution_level": city_map.base_pollution_level,
        },
        resources={
            "water_availability_index": city_map.base_water_availability,
            "natural_resource_level_index": city_map.base_natural_resource_level,
            "water_availability": city_map.base_water_availability,
            "natural_resource_level": city_map.base_natural_resource_level,
        },
        hazards={
            "representative_weather_profiles": sorted(
                {
                    value
                    for value in weather_conditions.values()
                    if isinstance(value, str) and value
                }
            ),
            "active_hazards": [],
        },
        governance={
            "governance_quality_index": city_map.base_governance_quality,
            "social_cohesion_index": city_map.base_social_cohesion,
            "public_safety_index": city_map.base_public_safety,
            "public_trust_index": city_map.base_social_trust,
            "governance_quality": city_map.base_governance_quality,
            "social_cohesion": city_map.base_social_cohesion,
            "public_safety": city_map.base_public_safety,
            "public_trust": city_map.base_social_trust,
        },
        political={
            "profile": "unspecified",
            "source": "edp_city_maps",
        },
        public_finance={
            "currency": "synthetic",
            "amounts_available": False,
        },
        country_name=city_map.country_name,
    )


def seed_world_baseline(db: Session, city_map: CityMap) -> None:
    """Create missing version-one domain rows without overwriting existing data."""
    db.execute(select(CityMap.id).where(CityMap.id == city_map.id).with_for_update())
    baseline = baseline_from_map(city_map)
    for model, values in (
        (InfrastructureData, {
            "building_states": [],
            "infrastructure_state": baseline.infrastructure,
        }),
        (EnvironmentData, {
            "environment_state": baseline.environment,
            "resource_state": baseline.resources,
            "hazard_state": baseline.hazards,
        }),
        (GovernanceData, {
            "country_name": baseline.country_name,
            "political_state": baseline.political,
            "governance_state": baseline.governance,
            "public_finance_state": baseline.public_finance,
        }),
    ):
        existing = db.scalar(select(model).where(
            model.map_id == city_map.id, model.state_version == 1
        ))
        if existing is not None:
            if not isinstance(existing.metadata_json, dict) or (
                existing.metadata_json.get("kind") != "map_baseline"
            ):
                raise ValueError(
                    f"Version 1 of {model.__tablename__} is not a map baseline "
                    f"for map {city_map.id}"
                )
            continue
        db.add(model(
            map_id=city_map.id,
            state_version=1,
            simulation_year=city_map.base_year,
            metadata_json={
                "kind": "map_baseline",
                "source": "edp_city_maps",
                "schema_version": "1.0",
                "data_kind": "synthetic_game_scale",
                "units": {
                    "rates": "0_to_1",
                    "quality_indices": "0_to_100",
                },
            },
            **values,
        ))
    db.flush()


def load_world_baseline(db: Session, city_map: CityMap) -> WorldBaseline:
    """Load explicitly seeded baseline rows, or derive one for a custom map."""
    rows = [
        db.scalar(select(model).where(
            model.map_id == city_map.id, model.state_version == 1
        ))
        for model in (InfrastructureData, EnvironmentData, GovernanceData)
    ]
    seeded = [
        row is not None and isinstance(row.metadata_json, dict)
        and row.metadata_json.get("kind") == "map_baseline"
        for row in rows
    ]
    if not any(row is not None for row in rows):
        return baseline_from_map(city_map)
    if not all(seeded):
        raise ValueError("Map World Model baseline is incomplete")
    infrastructure, environment, governance = rows
    if (
        not isinstance(infrastructure, InfrastructureData)
        or not isinstance(environment, EnvironmentData)
        or not isinstance(governance, GovernanceData)
    ):
        raise ValueError("Map World Model baseline is incomplete")
    state = infrastructure.infrastructure_state
    if (
        not isinstance(state, dict)
        or type(state.get("base_housing_units")) is not int
        or not 0 <= state["base_housing_units"] <= 1_000_000_000
    ):
        raise ValueError("Map baseline housing units are invalid")
    if any(not isinstance(value, dict) for value in (
        environment.environment_state, environment.resource_state,
        environment.hazard_state, governance.governance_state,
        governance.political_state, governance.public_finance_state,
    )):
        raise ValueError("Map World Model baseline contains invalid domain state")
    return WorldBaseline(
        infrastructure=dict(state),
        environment=dict(environment.environment_state),
        resources=dict(environment.resource_state),
        hazards=dict(environment.hazard_state),
        governance=dict(governance.governance_state),
        political=dict(governance.political_state),
        public_finance=dict(governance.public_finance_state),
        country_name=governance.country_name,
    )
