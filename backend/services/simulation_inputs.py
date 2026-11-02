"""Select and describe simulation input records."""

import secrets
from dataclasses import dataclass
from typing import TypeVar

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


def _random_record(db: Session, model: type[Record], table: Table) -> Record:
    count = db.scalar(select(func.count()).select_from(table))
    if not count:
        raise HTTPException(503, f"Simulation input table {table.name} is empty")
    record = db.scalars(select(model).order_by(table.c.id).offset(secrets.randbelow(count)).limit(1)).first()
    if record is None:
        raise HTTPException(503, f"Simulation inputs changed while selecting from {table.name}; retry the run")
    return record


def select_random_inputs(db: Session) -> SimulationInputs:
    """Choose one record independently and uniformly from each input table."""
    return SimulationInputs(
        demographics=_random_record(db, DemographicsData, DemographicsData.metadata.tables[DemographicsData.__tablename__]),
        economics=_random_record(db, EconomicsData, EconomicsData.metadata.tables[EconomicsData.__tablename__]),
        weather=_random_record(db, WeatherData, WeatherData.metadata.tables[WeatherData.__tablename__]),
    )


def _public_metadata(metadata: dict) -> dict[str, str]:
    if not isinstance(metadata, dict):
        raise HTTPException(503, "Simulation input metadata is invalid")
    return {key: metadata[key] for key in ("data_kind", "source", "description")
            if isinstance(metadata.get(key), str)}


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
            "flood_severity": inputs.weather.flood_severity,
            "metadata": _public_metadata(inputs.weather.metadata_json),
        },
        "engine_type": rule.engine_type,
        "recession_year": rule.hyperparameters["recession_year"],
        "flood_year": rule.hyperparameters["flood_year"],
    }
