"""Select and describe simulation input records."""

import math
import secrets
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, TypeVar

from fastapi import HTTPException
from sqlalchemy import Table, func, select
from sqlalchemy.orm import Session
from pydantic import ValidationError

from backend.models.base import Base
from backend.models.demographics_data import DemographicsData
from backend.models.economics_data import EconomicsData
from backend.models.simulation_rule import SimulationRule
from backend.models.weather_data import WeatherData
from backend.services.economics_catalog import EconomicsMetadata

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
    if metadata.get("metadata_version") == "3.0":
        try:
            return EconomicsMetadata.model_validate(metadata).model_dump(exclude_unset=True)
        except ValidationError as error:
            raise HTTPException(503, f"Simulation economic metadata is invalid: {error}") from error
    string_fields = (
        "data_kind", "source", "description", "scenario_type",
        "historical_reference", "period", "geographic_scope", "hazard_family",
        "severity_tier", "impact_scale", "impact_note", "mechanisms",
    )
    list_fields = (
        "drivers", "affected_groups", "affected_sectors", "risk_factors",
        "event_dependencies", "interaction_rules", "affected_systems",
        "evidence_sources", "mitigation_categories",
    )
    numeric_fields = (
        "event_shock_pct", "recovery_years", "gdp_growth_pct", "inflation_pct",
        "unemployment_pct", "wage_growth_pct", "business_closure_pct",
        "investment_change_pct", "recession_duration_years",
        "event_start_year", "event_duration_years",
    )
    map_fields = (
        "direct_demographic_impacts", "direct_economic_impacts", "indirect_impacts",
        "age_cohort_shares", "age_specific_fertility_per_1000",
        "age_specific_mortality_per_1000",
    )
    public = {key: metadata[key] for key in string_fields if isinstance(metadata.get(key), str)}
    public.update({
        key: value
        for key in list_fields
        if isinstance((value := metadata.get(key)), list)
        and all(isinstance(item, str) for item in value)
    })
    public.update({
        key: value
        for key in numeric_fields
        if isinstance((value := metadata.get(key)), (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    })
    public.update({
        key: value
        for key in map_fields
        if isinstance((value := metadata.get(key)), dict)
        and all(
            isinstance(name, str)
            and isinstance(number, (int, float))
            and not isinstance(number, bool)
            and math.isfinite(number)
            for name, number in value.items()
        )
    })
    return public


def snapshot_inputs(
    inputs: SimulationInputs,
    rule: SimulationRule,
    *,
    baseline_economics: EconomicsData | None = None,
    weather_profiles: Sequence[WeatherData] = (),
    weather_years: Sequence[int],
) -> dict:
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
        "economic_baseline": {
            "id": baseline_economics.id,
            "name": baseline_economics.name,
            "recession_severity": baseline_economics.recession_severity,
            "metadata": _public_metadata(baseline_economics.metadata_json),
        } if baseline_economics is not None else None,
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
            "profiles": [{
                "id": profile.id,
                "name": profile.name,
                "weather_type": profile.weather_type,
                "severity": profile.severity,
                "duration_hours": profile.duration_hours,
                "recovery_days": profile.recovery_days,
                "impacts": {
                    "wellbeing": profile.wellbeing_impact,
                    "wealth": profile.wealth_impact,
                    "happiness": profile.happiness_impact,
                },
                "metadata": _public_metadata(profile.metadata_json),
            } for profile in weather_profiles],
        },
        "engine_type": rule.engine_type,
        "recession_year": rule.hyperparameters["recession_year"],
        "weather_year": weather_years[0],
        "weather_years": list(weather_years),
    }
