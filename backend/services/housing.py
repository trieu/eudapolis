"""Housing demand, occupancy, and market indicators."""

import math
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


class HousingThresholds(BaseModel):
    """Configurable map-level ranges used to interpret housing indicators."""

    model_config = ConfigDict(extra="forbid")

    warning_occupancy_rate: float = Field(default=0.70, ge=0, le=1, allow_inf_nan=False)
    healthy_occupancy_min: float = Field(default=0.85, ge=0, le=1, allow_inf_nan=False)
    healthy_occupancy_max: float = Field(default=0.95, ge=0, le=1, allow_inf_nan=False)
    warning_vacancy_rate: float = Field(default=0.30, ge=0, le=1, allow_inf_nan=False)
    healthy_supply_demand_min: float = Field(default=1.05, gt=0, allow_inf_nan=False)
    healthy_supply_demand_max: float = Field(default=1.15, gt=0, allow_inf_nan=False)
    oversupply_ratio: float = Field(default=1.30, gt=0, allow_inf_nan=False)
    oversupply_investment_penalty_pct: float = Field(default=1.5, ge=0, le=20, allow_inf_nan=False)
    oversupply_property_value_response: float = Field(default=0.01, ge=0, le=0.05, allow_inf_nan=False)
    oversupply_affordability_response: float = Field(default=1.0, ge=0, le=20, allow_inf_nan=False)
    shortage_affordability_response: float = Field(default=2.0, ge=0, le=20, allow_inf_nan=False)
    shortage_migration_response: float = Field(default=0.01, ge=0, le=0.1, allow_inf_nan=False)
    oversupply_migration_response: float = Field(default=0.001, ge=0, le=0.1, allow_inf_nan=False)
    shortage_fertility_response: float = Field(default=0.12, ge=0, le=1, allow_inf_nan=False)
    shortage_productivity_response: float = Field(default=0.5, ge=0, le=10, allow_inf_nan=False)

    @model_validator(mode="before")
    @classmethod
    def reject_boolean_values(cls, values: Any) -> Any:
        if isinstance(values, dict) and any(
            isinstance(value, bool) for value in values.values()
        ):
            raise ValueError("Housing thresholds must be numeric, not boolean")
        return values

    @model_validator(mode="after")
    def validate_ranges(self) -> "HousingThresholds":
        if not (
            self.warning_occupancy_rate
            < self.healthy_occupancy_min
            <= self.healthy_occupancy_max
            <= 1
            and self.healthy_supply_demand_min
            <= self.healthy_supply_demand_max
            < self.oversupply_ratio
        ):
            raise ValueError("Housing threshold ranges are inconsistent")
        return self


@dataclass(frozen=True, slots=True)
class _HousingSupply:
    """Calculated supply, demand, occupancy, and availability indicators."""

    households: int
    housing_units: float
    occupied_units: float
    vacant_units: float
    occupancy_rate: float
    vacancy_rate: float
    supply_demand_ratio: float
    availability: float


def calculate_housing_metrics(
    *,
    population: float,
    housing_units: float,
    average_household_size: float,
    residential_buildings: int,
    investment_index: float = 100,
    thresholds: HousingThresholds | None = None,
) -> dict[str, Any]:
    """Calculate housing supply and demand indicators.

    Args:
        population: Current city population.
        housing_units: Available housing units.
        average_household_size: People per household used for demand.
        residential_buildings: Number of placed residential buildings.
        investment_index: Current market investment index.
        thresholds: Optional map-specific interpretation thresholds.

    Returns:
        Housing indicators with their explicit denominators.
    """
    _validate_housing_inputs(
        population,
        housing_units,
        average_household_size,
        residential_buildings,
        investment_index,
    )
    settings = thresholds or HousingThresholds()
    supply = _calculate_housing_supply(
        population,
        housing_units,
        average_household_size,
    )
    investment, construction = _calculate_market_incentives(
        supply.supply_demand_ratio,
        investment_index,
        settings,
    )
    return _housing_metrics_result(
        population,
        housing_units,
        average_household_size,
        residential_buildings,
        supply,
        _housing_status(supply, settings),
        construction,
        investment,
    )


def _validate_housing_inputs(
    population: float,
    housing_units: float,
    average_household_size: float,
    residential_buildings: int,
    investment_index: float,
) -> None:
    """Reject invalid or non-finite housing calculation inputs."""
    values = (population, housing_units, average_household_size, investment_index)
    if (
        any(
            not isinstance(value, (int, float))
            or isinstance(value, bool)
            or not math.isfinite(value)
            for value in values
        )
        or population < 0
        or housing_units < 0
        or average_household_size <= 0
        or investment_index < 0
        or not isinstance(residential_buildings, int)
        or isinstance(residential_buildings, bool)
        or residential_buildings < 0
    ):
        raise ValueError("Housing inputs must be finite and non-negative")


def _calculate_housing_supply(
    population: float,
    housing_units: float,
    average_household_size: float,
) -> _HousingSupply:
    """Calculate household demand and housing supply indicators."""
    households = (
        max(1, math.floor(population / average_household_size + 0.5))
        if population
        else 0
    )
    occupied_units = min(housing_units, households)
    vacant_units = max(0, housing_units - occupied_units)
    occupancy_rate = occupied_units / housing_units if housing_units else 0
    vacancy_rate = vacant_units / housing_units if housing_units else 0
    supply_demand_ratio = housing_units / households if households else 0
    availability = min(1, housing_units / households) if households else 1
    return _HousingSupply(
        households=households,
        housing_units=housing_units,
        occupied_units=occupied_units,
        vacant_units=vacant_units,
        occupancy_rate=occupancy_rate,
        vacancy_rate=vacancy_rate,
        supply_demand_ratio=supply_demand_ratio,
        availability=availability,
    )


def _calculate_market_incentives(
    supply_demand_ratio: float,
    investment_index: float,
    settings: HousingThresholds,
) -> tuple[float, float]:
    """Calculate investment attractiveness and construction incentive."""
    surplus = max(0, supply_demand_ratio - settings.healthy_supply_demand_max)
    surplus_span = (
        settings.oversupply_ratio - settings.healthy_supply_demand_max
    )
    investment_attractiveness = (
        max(0, 1 - surplus / surplus_span)
        * min(1, investment_index / 100)
        * 100
    )
    construction_incentive = (
        max(
            0,
            min(
                1,
                (settings.healthy_supply_demand_min - supply_demand_ratio)
                / settings.healthy_supply_demand_min,
            ),
        )
        * min(1, investment_index / 100)
        * 100
    )
    return investment_attractiveness, construction_incentive


def _housing_status(
    supply: _HousingSupply,
    settings: HousingThresholds,
) -> str:
    """Classify housing supply using configured ratio and occupancy ranges."""
    if supply.households == 0:
        return "no_demand"
    if supply.housing_units == 0:
        return "no_supply"
    if supply.housing_units < supply.households:
        return "shortage"
    if (
        supply.supply_demand_ratio >= settings.oversupply_ratio
        or supply.vacancy_rate > settings.warning_vacancy_rate
    ):
        return "oversupply"
    if (
        settings.healthy_supply_demand_min
        <= supply.supply_demand_ratio
        <= settings.healthy_supply_demand_max
        and settings.healthy_occupancy_min
        <= supply.occupancy_rate
        <= settings.healthy_occupancy_max
    ):
        return "healthy"
    return "adequate"


def _housing_metrics_result(
    population: float,
    housing_units: float,
    average_household_size: float,
    residential_buildings: int,
    supply: _HousingSupply,
    status: str,
    construction_incentive: float,
    investment_attractiveness: float,
) -> dict[str, Any]:
    """Assemble the public housing metric fields."""
    return {
        "residential_buildings": residential_buildings,
        "housing_units": housing_units,
        "households": supply.households,
        "occupied_housing_units": supply.occupied_units,
        "vacant_housing_units": supply.vacant_units,
        "average_household_size": average_household_size,
        "average_people_per_occupied_home": (
            population / supply.occupied_units if supply.occupied_units else 0
        ),
        "housing_occupancy_rate": supply.occupancy_rate,
        "vacant_housing_rate": supply.vacancy_rate,
        "housing_supply_demand_ratio": supply.supply_demand_ratio,
        "housing_shortage_units": max(0, supply.households - housing_units),
        "housing_availability_rate": supply.availability,
        "construction_incentive": construction_incentive,
        "residential_investment_attractiveness": investment_attractiveness,
        "status": status,
    }
