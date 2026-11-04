"""Select and describe simulation input records."""

import secrets
from dataclasses import dataclass
from typing import Any, TypeVar

from fastapi import HTTPException
from sqlalchemy import Table, func, select
from sqlalchemy.orm import Session

from backend.models.base import Base
from backend.models.demographics_data import DemographicsData
from backend.models.economics_data import EconomicsData
from backend.models.simulation_rule import SimulationRule
from backend.models.weather_data import WeatherData

Record = TypeVar("Record", bound=Base)


@dataclass(frozen=True)
class SimulationInputs:
    """The three input records chosen for one simulation run."""

    demographics: DemographicsData
    economics: EconomicsData
    weather: WeatherData


def _random_record(
    db: Session,
    model: type[Record],
    table: Table,
    criteria: tuple[Any, ...] = (),
) -> Record:
    count = db.scalar(select(func.count()).select_from(table).where(*criteria))
    if not count:
        raise HTTPException(503, f"Simulation input table {table.name} is empty")
    record = db.scalars(
        select(model)
        .where(*criteria)
        .order_by(table.c.id)
        .offset(secrets.randbelow(count))
        .limit(1)
    ).first()
    if record is None:
        raise HTTPException(503, f"Simulation inputs changed while selecting from {table.name}; retry the run")
    return record


def _random_weather_profile(db: Session) -> WeatherData:
    """Choose a weather type uniformly, then one of its severity profiles."""
    weather_types = list(db.scalars(
        select(WeatherData.weather_type).distinct().order_by(WeatherData.weather_type)
    ))
    if not weather_types:
        raise HTTPException(503, f"Simulation input table {WeatherData.__tablename__} is empty")
    weather_type = weather_types[secrets.randbelow(len(weather_types))]
    return _random_record(
        db,
        WeatherData,
        WeatherData.metadata.tables[WeatherData.__tablename__],
        (WeatherData.weather_type == weather_type,),
    )


def select_random_inputs(db: Session) -> SimulationInputs:
    """Choose random population/economy inputs and a type-balanced weather profile."""
    return SimulationInputs(
        demographics=_random_record(db, DemographicsData, DemographicsData.metadata.tables[DemographicsData.__tablename__]),
        economics=_random_record(db, EconomicsData, EconomicsData.metadata.tables[EconomicsData.__tablename__]),
        weather=_random_weather_profile(db),
    )


def _public_metadata(metadata: dict) -> dict[str, Any]:
    if not isinstance(metadata, dict):
        raise HTTPException(503, "Simulation input metadata is invalid")
    public = {
        key: metadata[key]
        for key in (
            "data_kind", "source", "description", "impact_note",
            "hazard_family", "severity_tier", "affected_systems",
            "mitigation_categories",
        )
        if isinstance(metadata.get(key), str)
        or (
            key in ("affected_systems", "mitigation_categories")
            and isinstance(metadata.get(key), list)
            and all(isinstance(value, str) for value in metadata[key])
        )
    }
    return public


def snapshot_inputs(inputs: SimulationInputs, rule: SimulationRule) -> dict:
    """Create a JSON-safe snapshot of selected values and simulation timing."""
    return {
        "demographics": {
            "id": inputs.demographics.id, "name": inputs.demographics.name,
            "growth_per_decade": inputs.demographics.growth_per_decade,
            "people_per_home": inputs.demographics.people_per_home,
            "metadata": _public_metadata(inputs.demographics.metadata_json),
        },
        "economics": {
            "id": inputs.economics.id, "name": inputs.economics.name,
            "recession_severity": inputs.economics.recession_severity,
            "metadata": _public_metadata(inputs.economics.metadata_json),
        },
        "weather": {
            "id": inputs.weather.id, "name": inputs.weather.name,
            "weather_type": inputs.weather.weather_type,
            "severity": inputs.weather.severity,
            "duration_hours": inputs.weather.duration_hours,
            "recovery_days": inputs.weather.recovery_days,
            "impacts": {
                "wellbeing": inputs.weather.wellbeing_impact,
                "wealth": inputs.weather.wealth_impact,
                "happiness": inputs.weather.happiness_impact,
            },
            "metadata": _public_metadata(inputs.weather.metadata_json),
        },
        "engine_type": rule.engine_type,
        "recession_year": rule.hyperparameters["recession_year"],
        "weather_year": rule.hyperparameters["weather_year"],
    }
