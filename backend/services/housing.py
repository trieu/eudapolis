"""Housing demand, occupancy, and market indicators."""

import math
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
        if isinstance(values, dict) and any(isinstance(value, bool) for value in values.values()):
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


def calculate_housing_metrics(
    *,
    population: float,
    housing_units: float,
    average_household_size: float,
    residential_buildings: int,
    investment_index: float = 100,
    thresholds: HousingThresholds | None = None,
) -> dict[str, Any]:
    """Calculate housing supply and demand indicators with explicit denominators."""
    values = (population, housing_units, average_household_size, investment_index)
    if (
        any(not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value)
            for value in values)
        or population < 0
        or housing_units < 0
        or average_household_size <= 0
        or investment_index < 0
        or not isinstance(residential_buildings, int)
        or isinstance(residential_buildings, bool)
        or residential_buildings < 0
    ):
        raise ValueError("Housing inputs must be finite and non-negative")

    settings = thresholds or HousingThresholds()
    households = (
        max(1, math.floor(population / average_household_size + 0.5))
        if population else 0
    )
    occupied_units = min(housing_units, households)
    vacant_units = max(0, housing_units - occupied_units)
    occupancy_rate = occupied_units / housing_units if housing_units else 0
    vacancy_rate = vacant_units / housing_units if housing_units else 0
    supply_demand_ratio = housing_units / households if households else 0
    availability = min(1, housing_units / households) if households else 1
    surplus = max(0, supply_demand_ratio - settings.healthy_supply_demand_max)
    surplus_span = settings.oversupply_ratio - settings.healthy_supply_demand_max
    investment_attractiveness = (
        max(0, 1 - surplus / surplus_span)
        * min(1, investment_index / 100)
        * 100
    )
    construction_incentive = (
        max(0, min(1, (settings.healthy_supply_demand_min - supply_demand_ratio)
                   / settings.healthy_supply_demand_min))
        * min(1, investment_index / 100)
        * 100
    )
    status = (
        "no_demand" if households == 0
        else "no_supply" if housing_units == 0
        else "shortage" if housing_units < households
        else "oversupply" if supply_demand_ratio >= settings.oversupply_ratio
        or vacancy_rate > settings.warning_vacancy_rate
        else "healthy" if (
            settings.healthy_supply_demand_min <= supply_demand_ratio
            <= settings.healthy_supply_demand_max
            and settings.healthy_occupancy_min <= occupancy_rate <= settings.healthy_occupancy_max
        )
        else "adequate"
    )

    return {
        "residential_buildings": residential_buildings,
        "housing_units": housing_units,
        "households": households,
        "occupied_housing_units": occupied_units,
        "vacant_housing_units": vacant_units,
        "average_household_size": average_household_size,
        "average_people_per_occupied_home": population / occupied_units if occupied_units else 0,
        "housing_occupancy_rate": occupancy_rate,
        "vacant_housing_rate": vacancy_rate,
        "housing_supply_demand_ratio": supply_demand_ratio,
        "housing_shortage_units": max(0, households - housing_units),
        "housing_availability_rate": availability,
        "construction_incentive": construction_incentive,
        "residential_investment_attractiveness": investment_attractiveness,
        "status": status,
    }
