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
        .execution_options(populate_existing=True)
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


def _weather_snapshot(profile: WeatherData) -> dict[str, Any]:
    return {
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
    }


def snapshot_inputs(
    inputs: SimulationInputs,
    rule: SimulationRule,
    *,
    baseline_economics: EconomicsData | None = None,
    weather_profiles: Sequence[WeatherData] = (),
    weather_years: Sequence[int],
    weather_plan: Sequence[tuple[int, WeatherData]] = (),
    weather_catalog: Sequence[WeatherData] = (),
    scenario_plan: Sequence[tuple[int, DemographicsData, EconomicsData]],
    weather_event_plan: Sequence[tuple[int, WeatherData]] = (),
    weather_disaster_probability: float = 0.05,
) -> dict[str, Any]:
    """Create a JSON-safe snapshot of selected values and simulation timing.

    Args:
        inputs: Chosen demographic, economic, and weather records.
        rule: Simulation rule used for the run.
        baseline_economics: Optional economic baseline profile.
        weather_profiles: Weather severity profiles for the selected type.
        weather_years: Years in which weather conditions are sampled.
        weather_plan: Scheduled weather profile for each simulation year.
        weather_catalog: All available profiles used to describe each stage.
        scenario_plan: Demographic and economic profiles by stage.
        weather_event_plan: Weather profiles selected for disaster events.
        weather_disaster_probability: Probability used to sample each stage.

    Returns:
        A JSON-safe snapshot of the inputs and their simulation schedule.
    """
    _validate_snapshot_plans(
        scenario_plan,
        weather_years,
        weather_event_plan,
        weather_disaster_probability,
    )
    return {
        **_selected_input_snapshots(
            inputs,
            baseline_economics,
            weather_profiles,
        ),
        **_scenario_snapshots(rule, scenario_plan),
        **_weather_schedule_snapshot(
            weather_years,
            weather_plan,
            weather_catalog,
            weather_event_plan,
            weather_disaster_probability,
        ),
    }


def _selected_input_snapshots(
    inputs: SimulationInputs,
    baseline_economics: EconomicsData | None,
    weather_profiles: Sequence[WeatherData],
) -> dict[str, Any]:
    """Serialize the selected demographic, economic, and weather inputs."""
    return {
        "demographics": _demographic_snapshot(inputs.demographics),
        "economics": _economic_snapshot(inputs.economics),
        "economic_baseline": (
            _economic_snapshot(baseline_economics)
            if baseline_economics is not None
            else None
        ),
        "weather": {
            **_weather_snapshot(inputs.weather),
            "profiles": [
                _weather_snapshot(profile) for profile in weather_profiles
            ],
        },
    }


def _scenario_snapshots(
    rule: SimulationRule,
    scenario_plan: Sequence[tuple[int, DemographicsData, EconomicsData]],
) -> dict[str, Any]:
    """Serialize the rule and demographic/economic profiles by stage."""
    return {
        "engine_type": rule.engine_type,
        "recession_year": scenario_plan[0][0],
        "demographic_plan": _demographic_plan_snapshot(scenario_plan),
        "economic_plan": _economic_plan_snapshot(scenario_plan),
    }


def _weather_schedule_snapshot(
    weather_years: Sequence[int],
    weather_plan: Sequence[tuple[int, WeatherData]],
    weather_catalog: Sequence[WeatherData],
    weather_event_plan: Sequence[tuple[int, WeatherData]],
    weather_disaster_probability: float,
) -> dict[str, Any]:
    """Serialize weather schedules and selected disaster profiles."""
    return {
        "weather_year": weather_years[0],
        "weather_years": list(weather_years),
        "weather_disaster_probability": weather_disaster_probability,
        "weather_event_years": [
            year for year, _profile in weather_event_plan
        ],
        "weather_event_plan": [
            {
                "year": year,
                "profile": _weather_snapshot(profile),
            }
            for year, profile in weather_event_plan
        ],
        "weather_plan": _weather_plan_snapshot(
            weather_plan,
            weather_catalog,
        ),
    }


def _validate_snapshot_plans(
    scenario_plan: Sequence[tuple[int, DemographicsData, EconomicsData]],
    weather_years: Sequence[int],
    weather_event_plan: Sequence[tuple[int, WeatherData]],
    weather_disaster_probability: float,
) -> None:
    """Validate plan presence and weather-disaster schedule consistency."""
    if not scenario_plan or not weather_years:
        raise ValueError("Simulation scenario and weather plans are required")
    if (
        not isinstance(weather_disaster_probability, (int, float))
        or isinstance(weather_disaster_probability, bool)
        or not math.isfinite(weather_disaster_probability)
        or not 0 <= weather_disaster_probability <= 1
        or any(
            year not in weather_years
            for year, _profile in weather_event_plan
        )
        or len(
            {year for year, _profile in weather_event_plan}
        ) != len(weather_event_plan)
    ):
        raise ValueError("Weather disaster plan is invalid")


def _demographic_snapshot(profile: DemographicsData) -> dict[str, Any]:
    """Serialize a demographic profile with public metadata."""
    return {
        "id": profile.id,
        "name": profile.name,
        "growth_per_decade": profile.growth_per_decade,
        "people_per_home": profile.people_per_home,
        "metadata": _public_metadata(profile.metadata_json),
    }


def _economic_snapshot(profile: EconomicsData) -> dict[str, Any]:
    """Serialize an economic profile with public metadata."""
    return {
        "id": profile.id,
        "name": profile.name,
        "recession_severity": profile.recession_severity,
        "metadata": _public_metadata(profile.metadata_json),
    }


def _demographic_plan_snapshot(
    scenario_plan: Sequence[tuple[int, DemographicsData, EconomicsData]],
) -> list[dict[str, Any]]:
    """Serialize demographic profiles selected for each scenario year."""
    return [
        {
            "year": year,
            "profile": _demographic_snapshot(demographic),
        }
        for year, demographic, _economic in scenario_plan
    ]


def _economic_plan_snapshot(
    scenario_plan: Sequence[tuple[int, DemographicsData, EconomicsData]],
) -> list[dict[str, Any]]:
    """Serialize economic profiles selected for each scenario year."""
    return [
        {
            "year": year,
            "profile": _economic_snapshot(economic),
        }
        for year, _demographic, economic in scenario_plan
    ]


def _weather_plan_snapshot(
    weather_plan: Sequence[tuple[int, WeatherData]],
    weather_catalog: Sequence[WeatherData],
) -> list[dict[str, Any]]:
    """Serialize scheduled weather and matching weather-type profiles."""
    snapshots = []
    for year, profile in weather_plan:
        matching_profiles = [
            _weather_snapshot(candidate)
            for candidate in weather_catalog
            if candidate.weather_type == profile.weather_type
        ]
        snapshots.append({
            "year": year,
            "profile": _weather_snapshot(profile),
            "profiles": matching_profiles,
        })
    return snapshots
