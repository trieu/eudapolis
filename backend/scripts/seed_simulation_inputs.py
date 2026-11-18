"""Seed illustrative simulation inputs without replacing existing records."""

import csv
import json
import math
import os
from pathlib import Path
from collections.abc import Sequence
from typing import Literal, TypeVar

from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError, model_validator
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session
from sqlalchemy.sql.schema import Table

import backend.models  # noqa: F401
from backend.models.base import Base
from backend.models.causal_relationship import CausalRelationship
from backend.models.city_map import CityMap
from backend.models.demographics_data import DemographicsData
from backend.models.economics_data import EconomicsData
from backend.models.environment_data import EnvironmentData
from backend.models.governance_data import GovernanceData
from backend.models.infrastructure_data import InfrastructureData
from backend.models.weather_data import WeatherData
from backend.services.economics_catalog import CANONICAL_NAMES, EconomicsSeed
from backend.services.world_baseline import seed_world_baseline

SEED_DIR = Path(__file__).resolve().parents[2] / "data" / "seed"

CAUSAL_RELATIONSHIPS = (
    {
        "relationship_key": "population_housing_demand",
        "cause_domain": "demographics",
        "cause_variable": "population",
        "effect_domain": "infrastructure",
        "effect_variable": "housing_demand",
        "expected_direction": "positive",
        "lag_period": "1 year",
        "mechanism": (
            "More residents generally increase housing demand, subject to "
            "household formation and existing occupancy."
        ),
    },
    {
        "relationship_key": "housing_demand_price_pressure",
        "cause_domain": "infrastructure",
        "cause_variable": "housing_demand",
        "effect_domain": "economics",
        "effect_variable": "housing_prices",
        "expected_direction": "context_dependent",
        "lag_period": "1 year",
        "mechanism": (
            "Demand pressure may raise housing prices when supply is "
            "constrained and construction cannot respond."
        ),
    },
    {
        "relationship_key": "housing_prices_affordability",
        "cause_domain": "economics",
        "cause_variable": "housing_prices",
        "effect_domain": "governance",
        "effect_variable": "housing_affordability",
        "expected_direction": "negative",
        "lag_period": "0 years",
        "mechanism": (
            "Higher prices relative to household income reduce housing "
            "affordability."
        ),
    },
    {
        "relationship_key": "investment_employment",
        "cause_domain": "economics",
        "cause_variable": "investment_index",
        "effect_domain": "economics",
        "effect_variable": "employment_rate",
        "expected_direction": "positive",
        "lag_period": "1 year",
        "mechanism": (
            "Investment may expand productive capacity and labor demand, "
            "depending on technology and utilization."
        ),
    },
    {
        "relationship_key": "employment_in_migration",
        "cause_domain": "economics",
        "cause_variable": "employment_rate",
        "effect_domain": "demographics",
        "effect_variable": "net_migration",
        "expected_direction": "positive",
        "lag_period": "1 year",
        "mechanism": (
            "Employment opportunities may attract migrants subject to wages, "
            "housing availability, and access."
        ),
    },
    {
        "relationship_key": "public_transport_road_congestion",
        "cause_domain": "infrastructure",
        "cause_variable": "public_transport_capacity",
        "effect_domain": "infrastructure",
        "effect_variable": "road_congestion",
        "expected_direction": "context_dependent",
        "lag_period": "1 year",
        "mechanism": (
            "Public transport capacity may reduce road congestion when "
            "reliable service attracts a mode shift."
        ),
    },
    {
        "relationship_key": "industrial_output_pollution",
        "cause_domain": "economics",
        "cause_variable": "industrial_output",
        "effect_domain": "environment",
        "effect_variable": "pollution_level",
        "expected_direction": "positive",
        "lag_period": "1 year",
        "mechanism": (
            "Industrial output may increase pollution depending on technology, "
            "energy mix, and regulation."
        ),
    },
    {
        "relationship_key": "water_availability_public_health",
        "cause_domain": "environment",
        "cause_variable": "water_availability",
        "effect_domain": "governance",
        "effect_variable": "public_health_capacity",
        "expected_direction": "positive",
        "lag_period": "0 years",
        "mechanism": (
            "Reliable safe water supports sanitation and public health while "
            "reducing exposure to water-borne disease."
        ),
    },
    {
        "relationship_key": "air_quality_wellbeing",
        "cause_domain": "environment",
        "cause_variable": "air_quality_index",
        "effect_domain": "governance",
        "effect_variable": "population_wellbeing",
        "expected_direction": "positive",
        "lag_period": "1 year",
        "mechanism": (
            "Improved ambient air quality can reduce respiratory harm and "
            "improve perceived wellbeing."
        ),
    },
    {
        "relationship_key": "public_trust_policy_execution",
        "cause_domain": "governance",
        "cause_variable": "public_trust",
        "effect_domain": "governance",
        "effect_variable": "policy_execution",
        "expected_direction": "positive",
        "lag_period": "1 year",
        "mechanism": (
            "Higher public trust can improve compliance and implementation of "
            "legitimate, well-designed policies."
        ),
    },
    {
        "relationship_key": "population_transport_demand",
        "cause_domain": "demographics",
        "cause_variable": "population",
        "effect_domain": "infrastructure",
        "effect_variable": "transport_demand",
        "expected_direction": "positive",
        "lag_period": "0 years",
        "mechanism": (
            "A larger population generally generates more daily travel, "
            "moderated by trip rates and land-use patterns."
        ),
    },
    {
        "relationship_key": "road_congestion_travel_time",
        "cause_domain": "infrastructure",
        "cause_variable": "road_congestion",
        "effect_domain": "infrastructure",
        "effect_variable": "average_travel_time",
        "expected_direction": "positive",
        "lag_period": "0 years",
        "mechanism": (
            "Congestion increases journey duration and travel-time variability."
        ),
    },
    {
        "relationship_key": "congestion_productivity",
        "cause_domain": "infrastructure",
        "cause_variable": "road_congestion",
        "effect_domain": "economics",
        "effect_variable": "labor_productivity",
        "expected_direction": "negative",
        "lag_period": "1 year",
        "mechanism": (
            "Long and unreliable commutes can reduce effective working time "
            "and access to productive opportunities."
        ),
    },
    {
        "relationship_key": "education_labor_productivity",
        "cause_domain": "infrastructure",
        "cause_variable": "education_access_rate",
        "effect_domain": "economics",
        "effect_variable": "labor_productivity",
        "expected_direction": "positive",
        "lag_period": "5 years",
        "mechanism": (
            "Improved education access may raise skills and productivity after "
            "learners enter or progress through the labor market."
        ),
    },
    {
        "relationship_key": "healthcare_coverage_mortality",
        "cause_domain": "infrastructure",
        "cause_variable": "healthcare_coverage_rate",
        "effect_domain": "demographics",
        "effect_variable": "mortality_rate",
        "expected_direction": "negative",
        "lag_period": "1 year",
        "mechanism": (
            "Access to effective preventive and clinical care can reduce "
            "avoidable mortality."
        ),
    },
    {
        "relationship_key": "water_security_public_health",
        "cause_domain": "infrastructure",
        "cause_variable": "water_security_rate",
        "effect_domain": "demographics",
        "effect_variable": "disease_burden",
        "expected_direction": "negative",
        "lag_period": "0 years",
        "mechanism": (
            "Reliable safe water and sanitation reduce exposure to water-borne "
            "and hygiene-related disease."
        ),
    },
    {
        "relationship_key": "electricity_business_output",
        "cause_domain": "infrastructure",
        "cause_variable": "electricity_access_rate",
        "effect_domain": "economics",
        "effect_variable": "business_output",
        "expected_direction": "positive",
        "lag_period": "1 year",
        "mechanism": (
            "Reliable electricity supports longer operating hours and reduces "
            "outage losses for households and businesses."
        ),
    },
    {
        "relationship_key": "food_security_social_cohesion",
        "cause_domain": "infrastructure",
        "cause_variable": "food_security_rate",
        "effect_domain": "governance",
        "effect_variable": "social_cohesion",
        "expected_direction": "positive",
        "lag_period": "1 year",
        "mechanism": (
            "Stable and equitable food access reduces deprivation and "
            "competition for essential resources."
        ),
    },
    {
        "relationship_key": "housing_affordability_out_migration",
        "cause_domain": "governance",
        "cause_variable": "housing_affordability",
        "effect_domain": "demographics",
        "effect_variable": "net_migration",
        "expected_direction": "positive",
        "lag_period": "1 year",
        "mechanism": (
            "Greater affordability can attract or retain households, subject "
            "to employment and service quality."
        ),
    },
    {
        "relationship_key": "social_cohesion_public_safety",
        "cause_domain": "governance",
        "cause_variable": "social_cohesion",
        "effect_domain": "governance",
        "effect_variable": "public_safety",
        "expected_direction": "positive",
        "lag_period": "1 year",
        "mechanism": (
            "Stronger trust networks and inclusion can support cooperation and "
            "reduce conditions associated with conflict."
        ),
    },
    {
        "relationship_key": "public_safety_tourism",
        "cause_domain": "governance",
        "cause_variable": "public_safety",
        "effect_domain": "economics",
        "effect_variable": "tourism_demand",
        "expected_direction": "positive",
        "lag_period": "1 year",
        "mechanism": (
            "Safer destinations can increase visitor confidence and tourism "
            "activity, provided other attractions remain accessible."
        ),
    },
    {
        "relationship_key": "tourism_business_revenue",
        "cause_domain": "economics",
        "cause_variable": "tourism_demand",
        "effect_domain": "economics",
        "effect_variable": "local_business_revenue",
        "expected_direction": "positive",
        "lag_period": "0 years",
        "mechanism": (
            "Visitor spending supports accommodation, transport, retail, and "
            "local cultural services."
        ),
    },
    {
        "relationship_key": "unemployment_social_trust",
        "cause_domain": "economics",
        "cause_variable": "unemployment_rate",
        "effect_domain": "governance",
        "effect_variable": "public_trust",
        "expected_direction": "negative",
        "lag_period": "1 year",
        "mechanism": (
            "Persistent unemployment can weaken confidence in institutions and "
            "economic opportunity."
        ),
    },
    {
        "relationship_key": "inflation_affordability",
        "cause_domain": "economics",
        "cause_variable": "inflation_rate",
        "effect_domain": "governance",
        "effect_variable": "household_affordability",
        "expected_direction": "negative",
        "lag_period": "0 years",
        "mechanism": (
            "Rising prices reduce real purchasing power when household incomes "
            "do not adjust at the same rate."
        ),
    },
    {
        "relationship_key": "income_poverty",
        "cause_domain": "economics",
        "cause_variable": "real_household_income",
        "effect_domain": "economics",
        "effect_variable": "poverty_rate",
        "expected_direction": "negative",
        "lag_period": "1 year",
        "mechanism": (
            "Higher real income reduces poverty risk when gains reach lower- "
            "income households and living costs remain contained."
        ),
    },
    {
        "relationship_key": "governance_quality_tax_revenue",
        "cause_domain": "governance",
        "cause_variable": "governance_quality",
        "effect_domain": "governance",
        "effect_variable": "tax_collection_capacity",
        "expected_direction": "positive",
        "lag_period": "1 year",
        "mechanism": (
            "More effective administration can improve compliance and broaden "
            "the effective tax base."
        ),
    },
    {
        "relationship_key": "tax_capacity_service_delivery",
        "cause_domain": "governance",
        "cause_variable": "tax_collection_capacity",
        "effect_domain": "infrastructure",
        "effect_variable": "public_service_capacity",
        "expected_direction": "positive",
        "lag_period": "1 year",
        "mechanism": (
            "Sustainable public revenue can support operations, maintenance, "
            "and investment in public services."
        ),
    },
    {
        "relationship_key": "service_capacity_public_trust",
        "cause_domain": "infrastructure",
        "cause_variable": "public_service_capacity",
        "effect_domain": "governance",
        "effect_variable": "public_trust",
        "expected_direction": "positive",
        "lag_period": "1 year",
        "mechanism": (
            "Reliable and accessible public services can strengthen confidence "
            "in institutions."
        ),
    },
    {
        "relationship_key": "green_space_heat_exposure",
        "cause_domain": "infrastructure",
        "cause_variable": "green_space_coverage",
        "effect_domain": "environment",
        "effect_variable": "urban_heat_exposure",
        "expected_direction": "negative",
        "lag_period": "0 years",
        "mechanism": (
            "Shade and evapotranspiration from green space can reduce local "
            "heat exposure."
        ),
    },
    {
        "relationship_key": "heat_exposure_health_burden",
        "cause_domain": "environment",
        "cause_variable": "urban_heat_exposure",
        "effect_domain": "demographics",
        "effect_variable": "heat_mortality_risk",
        "expected_direction": "positive",
        "lag_period": "0 years",
        "mechanism": (
            "Prolonged exposure to extreme heat increases physiological stress, "
            "especially among vulnerable populations."
        ),
    },
    {
        "relationship_key": "flood_risk_property_damage",
        "cause_domain": "environment",
        "cause_variable": "flood_risk",
        "effect_domain": "infrastructure",
        "effect_variable": "asset_damage_risk",
        "expected_direction": "positive",
        "lag_period": "0 years",
        "mechanism": (
            "Greater inundation likelihood or depth increases expected damage "
            "to exposed buildings and networks."
        ),
    },
    {
        "relationship_key": "asset_damage_public_repair_cost",
        "cause_domain": "infrastructure",
        "cause_variable": "asset_damage_risk",
        "effect_domain": "governance",
        "effect_variable": "infrastructure_repair_cost",
        "expected_direction": "positive",
        "lag_period": "0 years",
        "mechanism": (
            "Damage to exposed assets increases repair and replacement demands "
            "on public and private budgets."
        ),
    },
    {
        "relationship_key": "drainage_flood_exposure",
        "cause_domain": "infrastructure",
        "cause_variable": "drainage_capacity",
        "effect_domain": "environment",
        "effect_variable": "flood_risk",
        "expected_direction": "negative",
        "lag_period": "0 years",
        "mechanism": (
            "Adequately maintained drainage can reduce flood duration and depth "
            "when rainfall remains within design capacity."
        ),
    },
    {
        "relationship_key": "natural_resources_extraction_output",
        "cause_domain": "environment",
        "cause_variable": "natural_resource_level",
        "effect_domain": "economics",
        "effect_variable": "extractive_output",
        "expected_direction": "positive",
        "lag_period": "1 year",
        "mechanism": (
            "Accessible and economically recoverable resources can support "
            "extractive activity, subject to policy constraints."
        ),
    },
    {
        "relationship_key": "extraction_biodiversity",
        "cause_domain": "economics",
        "cause_variable": "extractive_output",
        "effect_domain": "environment",
        "effect_variable": "biodiversity_index",
        "expected_direction": "negative",
        "lag_period": "1 year",
        "mechanism": (
            "Poorly managed extraction can fragment habitats and reduce species "
            "diversity."
        ),
    },
    {
        "relationship_key": "biodiversity_flood_resilience",
        "cause_domain": "environment",
        "cause_variable": "biodiversity_index",
        "effect_domain": "infrastructure",
        "effect_variable": "flood_resilience",
        "expected_direction": "positive",
        "lag_period": "5 years",
        "mechanism": (
            "Healthy ecosystems can absorb rainfall, stabilize soils, and "
            "support nature-based flood mitigation."
        ),
    },
    {
        "relationship_key": "energy_reliability_productivity",
        "cause_domain": "infrastructure",
        "cause_variable": "energy_reliability",
        "effect_domain": "economics",
        "effect_variable": "labor_productivity",
        "expected_direction": "positive",
        "lag_period": "0 years",
        "mechanism": (
            "Reliable energy reduces downtime for digital systems, industry, "
            "and essential services."
        ),
    },
    {
        "relationship_key": "renewable_share_pollution",
        "cause_domain": "infrastructure",
        "cause_variable": "renewable_energy_share",
        "effect_domain": "environment",
        "effect_variable": "air_pollution_level",
        "expected_direction": "negative",
        "lag_period": "1 year",
        "mechanism": (
            "A larger clean-energy share can reduce combustion emissions, "
            "depending on what generation it displaces."
        ),
    },
    {
        "relationship_key": "pollution_healthcare_demand",
        "cause_domain": "environment",
        "cause_variable": "air_pollution_level",
        "effect_domain": "infrastructure",
        "effect_variable": "healthcare_demand",
        "expected_direction": "positive",
        "lag_period": "1 year",
        "mechanism": (
            "Higher air pollution can increase respiratory and cardiovascular "
            "disease burden."
        ),
    },
    {
        "relationship_key": "population_aging_healthcare_demand",
        "cause_domain": "demographics",
        "cause_variable": "median_age",
        "effect_domain": "infrastructure",
        "effect_variable": "healthcare_demand",
        "expected_direction": "positive",
        "lag_period": "5 years",
        "mechanism": (
            "Older populations generally require more frequent and complex "
            "healthcare services."
        ),
    },
    {
        "relationship_key": "education_access_income",
        "cause_domain": "infrastructure",
        "cause_variable": "education_access_rate",
        "effect_domain": "economics",
        "effect_variable": "real_household_income",
        "expected_direction": "positive",
        "lag_period": "5 years",
        "mechanism": (
            "Education can improve earnings opportunities after accounting for "
            "skill quality and labor-market matching."
        ),
    },
    {
        "relationship_key": "housing_density_transit_use",
        "cause_domain": "infrastructure",
        "cause_variable": "housing_density",
        "effect_domain": "infrastructure",
        "effect_variable": "public_transport_ridership",
        "expected_direction": "positive",
        "lag_period": "1 year",
        "mechanism": (
            "Compact development can make frequent transit service viable when "
            "walkability and route access are adequate."
        ),
    },
    {
        "relationship_key": "transit_ridership_road_demand",
        "cause_domain": "infrastructure",
        "cause_variable": "public_transport_ridership",
        "effect_domain": "infrastructure",
        "effect_variable": "private_vehicle_demand",
        "expected_direction": "negative",
        "lag_period": "1 year",
        "mechanism": (
            "Mode shift toward transit can reduce private vehicle travel when "
            "riders substitute rather than add trips."
        ),
    },
    {
        "relationship_key": "private_vehicle_demand_pollution",
        "cause_domain": "infrastructure",
        "cause_variable": "private_vehicle_demand",
        "effect_domain": "environment",
        "effect_variable": "air_pollution_level",
        "expected_direction": "positive",
        "lag_period": "0 years",
        "mechanism": (
            "More vehicle travel can increase combustion emissions, subject to "
            "fleet technology and traffic conditions."
        ),
    },
    {
        "relationship_key": "digital_access_employment",
        "cause_domain": "infrastructure",
        "cause_variable": "digital_access_rate",
        "effect_domain": "economics",
        "effect_variable": "employment_rate",
        "expected_direction": "positive",
        "lag_period": "1 year",
        "mechanism": (
            "Digital access can broaden job search, remote work, and access to "
            "digital services."
        ),
    },
    {
        "relationship_key": "remote_work_transport_demand",
        "cause_domain": "economics",
        "cause_variable": "remote_work_share",
        "effect_domain": "infrastructure",
        "effect_variable": "transport_demand",
        "expected_direction": "negative",
        "lag_period": "0 years",
        "mechanism": (
            "Remote work can reduce commuting trips while redistributing "
            "travel across time and location."
        ),
    },
    {
        "relationship_key": "climate_hazard_recovery_cost",
        "cause_domain": "environment",
        "cause_variable": "hazard_severity",
        "effect_domain": "governance",
        "effect_variable": "disaster_recovery_cost",
        "expected_direction": "positive",
        "lag_period": "0 years",
        "mechanism": (
            "More severe hazards increase expected emergency response, repair, "
            "and displacement costs."
        ),
    },
    {
        "relationship_key": "recovery_cost_public_investment",
        "cause_domain": "governance",
        "cause_variable": "disaster_recovery_cost",
        "effect_domain": "economics",
        "effect_variable": "public_investment_capacity",
        "expected_direction": "negative",
        "lag_period": "1 year",
        "mechanism": (
            "Unplanned recovery spending can crowd out planned investment when "
            "fiscal capacity is constrained."
        ),
    },
    {
        "relationship_key": "public_investment_infrastructure_quality",
        "cause_domain": "economics",
        "cause_variable": "public_investment_capacity",
        "effect_domain": "infrastructure",
        "effect_variable": "infrastructure_condition",
        "expected_direction": "positive",
        "lag_period": "5 years",
        "mechanism": (
            "Sustained public investment supports renewal and maintenance of "
            "aging infrastructure."
        ),
    },
    {
        "relationship_key": "infrastructure_condition_reliability",
        "cause_domain": "infrastructure",
        "cause_variable": "infrastructure_condition",
        "effect_domain": "infrastructure",
        "effect_variable": "service_reliability",
        "expected_direction": "positive",
        "lag_period": "0 years",
        "mechanism": (
            "Better-maintained assets experience fewer failures and deliver "
            "more reliable services."
        ),
    },
)


class SeedMetadata(BaseModel):
    """Validated, backward-compatible historical scenario parameters."""

    model_config = ConfigDict(extra="forbid")

    data_kind: Literal["synthetic", "historically_informed_synthetic"]
    source: str | None = Field(default=None, min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=500)
    scenario_type: str | None = Field(default=None, min_length=1, max_length=80)
    historical_reference: str | None = Field(default=None, max_length=200)
    period: str | None = Field(default=None, max_length=100)
    drivers: list[str] | None = None
    event_shock_pct: float | None = Field(default=None, ge=-1, le=1, allow_inf_nan=False)
    recovery_years: int | None = Field(default=None, ge=0, le=500, strict=True)
    affected_groups: list[str] | None = None
    affected_sectors: list[str] | None = None
    risk_factors: list[str] | None = None
    gdp_growth_pct: float | None = Field(default=None, ge=-100, le=100, allow_inf_nan=False)
    inflation_pct: float | None = Field(default=None, ge=-100, le=1000, allow_inf_nan=False)
    unemployment_pct: float | None = Field(default=None, ge=0, le=100, allow_inf_nan=False)
    wage_growth_pct: float | None = Field(default=None, ge=-100, le=500, allow_inf_nan=False)
    business_closure_pct: float | None = Field(default=None, ge=0, le=100, allow_inf_nan=False)
    investment_change_pct: float | None = Field(default=None, ge=-100, le=200, allow_inf_nan=False)
    recession_duration_years: int | None = Field(default=None, ge=0, le=100, strict=True)
    event_duration_years: int | None = Field(default=None, ge=0, le=100, strict=True)
    event_start_year: int | None = Field(default=None, ge=1, le=1000, strict=True)
    geographic_scope: str | None = Field(default=None, max_length=100)
    event_dependencies: list[str] | None = None
    interaction_rules: list[str] | None = None
    direct_demographic_impacts: dict[str, float] | None = None
    direct_economic_impacts: dict[str, float] | None = None
    indirect_impacts: dict[str, float] | None = None
    age_cohort_shares: dict[str, float] | None = None
    age_specific_fertility_per_1000: dict[str, float] | None = None
    age_specific_mortality_per_1000: dict[str, float] | None = None

    @model_validator(mode="after")
    def validate_structured_metadata(self):
        """Reject empty identifiers and non-finite numeric maps."""
        for field in (
            "drivers",
            "affected_groups",
            "affected_sectors",
            "risk_factors",
            "event_dependencies",
            "interaction_rules",
        ):
            values = getattr(self, field)
            if values is not None and any(not value.strip() for value in values):
                raise ValueError(f"{field} entries must be non-empty strings")

        for field in (
            "direct_demographic_impacts",
            "direct_economic_impacts",
            "indirect_impacts",
            "age_cohort_shares",
            "age_specific_fertility_per_1000",
            "age_specific_mortality_per_1000",
        ):
            values = getattr(self, field)
            if values is not None and any(
                not key.strip() or not math.isfinite(value) or value < 0 and field in (
                    "age_cohort_shares",
                    "age_specific_fertility_per_1000",
                    "age_specific_mortality_per_1000",
                )
                for key, value in values.items()
            ):
                raise ValueError(f"{field} contains invalid values")
        if self.age_cohort_shares is not None:
            total_share = sum(self.age_cohort_shares.values())
            if not math.isclose(total_share, 1.0, rel_tol=0, abs_tol=0.01):
                raise ValueError("age_cohort_shares must sum to 1")
        return self


class SeedRecord(BaseModel):
    """Common simulation input fields."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100, pattern=r"^[a-z0-9]+(?:_[a-z0-9]+)*$")
    metadata_json: SeedMetadata


class WeatherMetadata(BaseModel):
    """Validated provenance and mechanisms for a weather profile."""

    model_config = ConfigDict(extra="forbid")

    data_kind: Literal["synthetic_reference", "synthetic_game_scenario"]
    source: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=500)
    impact_scale: str = Field(min_length=1, max_length=100)
    impact_note: str = Field(min_length=1, max_length=1000)
    hazard_family: str = Field(min_length=1, max_length=100)
    severity_tier: str = Field(min_length=1, max_length=50)
    affected_systems: list[str]
    evidence_sources: list[str]
    mitigation_categories: list[str]
    mechanisms: str | None = Field(default=None, max_length=1000)


class WeatherSeed(SeedRecord):
    """A reusable weather scenario profile and its city-score effects."""

    id: int = Field(gt=0, strict=True)
    weather_type: str = Field(min_length=1, max_length=50, pattern=r"^[a-z0-9]+(?:_[a-z0-9]+)*$")
    severity: float = Field(ge=0, le=100, strict=True, allow_inf_nan=False)
    wellbeing_impact: float = Field(ge=-100, le=100, strict=True, allow_inf_nan=False)
    wealth_impact: float = Field(ge=-100, le=100, strict=True, allow_inf_nan=False)
    happiness_impact: float = Field(ge=-100, le=100, strict=True, allow_inf_nan=False)
    duration_hours: float = Field(gt=0, strict=True, allow_inf_nan=False)
    recovery_days: float = Field(ge=0, strict=True, allow_inf_nan=False)
    metadata_json: WeatherMetadata


class DemographicsSeed(SeedRecord):
    """Legacy population trend and realistic average household occupancy."""

    growth_per_decade: float = Field(ge=-0.2, le=0.3, strict=True, allow_inf_nan=False)
    people_per_home: float = Field(gt=0, le=100, strict=True, allow_inf_nan=False)


SeedType = TypeVar("SeedType", bound=SeedRecord)


def _load_seed_records(path: Path, adapter: TypeAdapter[list[SeedType]]) -> list[SeedType]:
    try:
        records = adapter.validate_python(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError, ValidationError) as error:
        raise ValueError(f"Invalid simulation seed file {path}: {error}") from error
    names = [record.name for record in records]
    baseline_names = {"baseline", "baseline_historical"}
    if len(records) < 20 or len(set(names)) != len(names) or not baseline_names.intersection(names):
        raise ValueError(
            f"Simulation seed file {path} must have at least 20 unique records including a baseline"
        )
    return records


def _load_economics_records(path: Path) -> list[EconomicsSeed]:
    """Load exactly the versioned canonical economic scenario definitions."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, list):
            raise ValueError("expected an array")
        records = []
        for index, row in enumerate(raw):
            try:
                records.append(EconomicsSeed.model_validate(row))
            except ValidationError as error:
                name = row.get("name", index) if isinstance(row, dict) else index
                raise ValueError(f"scenario {name}: {error}") from error
        names = [record.name for record in records]
        if len(names) != 60 or len(set(names)) != 60 or set(names) != CANONICAL_NAMES:
            raise ValueError("expected exactly the 60 unique canonical scenario names")
        return records
    except (OSError, json.JSONDecodeError, ValueError) as error:
        raise ValueError(f"Invalid simulation seed file {path}: {error}") from error


def _load_weather_records(path: Path) -> list[WeatherSeed]:
    """Load and validate weather profiles from the authoritative CSV catalog."""
    columns = (
        "id", "name", "weather_type", "severity", "wellbeing_impact",
        "wealth_impact", "happiness_impact", "duration_hours", "recovery_days",
        "metadata",
    )
    try:
        with path.open(newline="", encoding="utf-8-sig") as file:
            reader = csv.DictReader(file)
            if reader.fieldnames != list(columns):
                raise ValueError("CSV header does not match the weather profile contract")
            rows = []
            for line, row in enumerate(reader, start=2):
                if None in row:
                    raise ValueError(f"CSV line {line}: more values than header columns")
                try:
                    rows.append({
                        "id": int(row["id"]),
                        "name": row["name"],
                        "weather_type": row["weather_type"],
                        "severity": float(row["severity"]),
                        "wellbeing_impact": float(row["wellbeing_impact"]),
                        "wealth_impact": float(row["wealth_impact"]),
                        "happiness_impact": float(row["happiness_impact"]),
                        "duration_hours": float(row["duration_hours"]),
                        "recovery_days": float(row["recovery_days"]),
                        "metadata_json": json.loads(row["metadata"]),
                    })
                except (TypeError, ValueError, json.JSONDecodeError) as error:
                    raise ValueError(f"CSV line {line}: invalid weather profile value") from error
        records = TypeAdapter(list[WeatherSeed]).validate_python(rows)
    except (OSError, UnicodeDecodeError, csv.Error, ValidationError, ValueError) as error:
        raise ValueError(f"Invalid weather profile seed file {path}: {error}") from error

    names = [record.name for record in records]
    identifiers = [record.id for record in records]
    if (
        not records
        or len(set(names)) != len(names)
        or len(set(identifiers)) != len(identifiers)
        or "baseline" not in names
        or len({record.weather_type for record in records}) < 2
    ):
        raise ValueError(
            f"Invalid weather profile seed file {path}: expected unique profiles, a baseline, and multiple weather types"
        )
    return records


class SimulationInputSeeder:
    """Seed authoritative catalogs and World Model baseline definitions."""

    def __init__(self, db: Session, seed_dir: Path = SEED_DIR) -> None:
        """Create a seeder for one transaction and catalog directory."""
        self.db = db
        self.seed_dir = seed_dir
        dialect_name = db.get_bind().dialect.name
        if dialect_name == "postgresql":
            self.insert = postgres_insert
        elif dialect_name == "sqlite":
            self.insert = sqlite_insert
        else:
            raise ValueError(
                "Unsupported database dialect for simulation input seeding: "
                f"{dialect_name}"
            )

    def seed_all(self) -> None:
        """Seed all six core state catalogs and causal definitions."""
        self.db.flush()
        self._validate_existing_economics()
        self._seed_input_catalogs()
        self._seed_causal_relationships()
        self._seed_map_domains()

    def _validate_existing_economics(self) -> None:
        existing = self.db.scalars(select(EconomicsData)).all()
        if any(
            not isinstance(row.metadata_json, dict)
            or row.metadata_json.get("metadata_version") != "3.0"
            for row in existing
        ):
            raise ValueError(
                "Existing economics rows are not catalog v3.0; recreate the "
                "development database or explicitly replace its old economics "
                "catalog before seeding"
            )

    def _seed_input_catalogs(self) -> None:
        datasets = (
            (
                WeatherData,
                _load_weather_records(
                    self.seed_dir / "edp_weather_data.csv"
                ),
            ),
            (
                EconomicsData,
                _load_economics_records(self.seed_dir / "economics.json"),
            ),
            (
                DemographicsData,
                _load_seed_records(
                    self.seed_dir / "demographics.json",
                    TypeAdapter(list[DemographicsSeed]),
                ),
            ),
        )
        for model, records in datasets:
            self._insert_catalog(model, records)

    def _insert_catalog(
        self,
        model: type[WeatherData]
        | type[EconomicsData]
        | type[DemographicsData],
        records: Sequence[SeedRecord],
    ) -> None:
        table = model.metadata.tables[model.__tablename__]
        rows = []
        for record in records:
            row = record.model_dump(exclude={"metadata_json"})
            row["metadata"] = record.metadata_json.model_dump(
                exclude_none=model is not EconomicsData,
                exclude_unset=True,
            )
            rows.append(row)
        statement = self.insert(table).values(rows)
        self.db.execute(
            statement.on_conflict_do_nothing(index_elements=[table.c.name])
        )
        if model is WeatherData:
            self._synchronize_weather_sequence(table)

    def _synchronize_weather_sequence(self, table: Table) -> None:
        if self.db.get_bind().dialect.name != "postgresql":
            return
        maximum_id = self.db.scalar(select(func.max(table.c.id)))
        if maximum_id is None:
            return
        self.db.execute(
            text(
                "SELECT setval("
                "pg_get_serial_sequence(:table_name, 'id'), :last_id, true)"
            ),
            {"table_name": table.name, "last_id": maximum_id},
        )

    def _seed_causal_relationships(self) -> None:
        table = CausalRelationship.__table__
        rows = [
            {
                **definition,
                "conditions": {},
                "source_domains": list(dict.fromkeys((
                    definition["cause_domain"],
                    definition["effect_domain"],
                ))),
                "source_refs": [
                    {
                        "type": "implementation_guide",
                        "path": "docs/dev-plans/"
                        "world_model_implementation_guide.md",
                    }
                ],
                "confidence": None,
                "evidence": {
                    "status": "illustrative_hypothesis",
                    "calibration_required": True,
                },
                "is_active": True,
                "version": 1,
                "metadata": {
                    "seed_version": "1.0",
                    "data_kind": "illustrative_hypothesis",
                    "numeric_effects": False,
                },
            }
            for definition in CAUSAL_RELATIONSHIPS
        ]
        statement = self.insert(table).values(rows)
        self.db.execute(
            statement.on_conflict_do_nothing(
                index_elements=[
                    table.c.relationship_key,
                    table.c.version,
                ],
                index_where=text("relationship_key IS NOT NULL"),
            )
        )

    def _seed_map_domains(self) -> None:
        for city_map in self.db.scalars(
            select(CityMap).order_by(CityMap.id)
        ):
            seed_world_baseline(self.db, city_map)


def seed_simulation_inputs(
    db: Session,
    seed_dir: Path = SEED_DIR,
) -> None:
    """Seed catalogs, causal definitions, and existing map-domain baselines."""
    SimulationInputSeeder(db, seed_dir).seed_all()


def main() -> None:
    """Load database configuration and seed the illustrative input records."""
    load_dotenv()
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise RuntimeError("DATABASE_URL must be set")
    engine = create_engine(database_url, pool_pre_ping=True)
    try:
        required_tables = (
            CityMap,
            WeatherData,
            EconomicsData,
            DemographicsData,
            InfrastructureData,
            EnvironmentData,
            GovernanceData,
            CausalRelationship,
        )
        table_names = ", ".join(
            model.__tablename__ for model in required_tables
        )
        Base.metadata.create_all(engine)
        with Session(engine) as db, db.begin():
            seed_simulation_inputs(db)
        print(
            f"Seeded {table_names}; existing records were preserved and "
            "existing city maps received missing baseline snapshots."
        )
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
