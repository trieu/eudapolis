"""Validation contract for the synthetic economics scenario catalog."""

import math
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

CANONICAL_NAMES = frozenset("""
ai_automation_disruption asian_financial_crisis banking_system_crisis baseline
brain_drain climate_economic_crisis commodity_export_boom commodity_export_crash
corruption_and_inequality credit_crunch currency_devaluation_crisis
cyberattack_economic_disruption deindustrialization dotcom_bubble drought_and_crop_failure
earthquake_disaster economic_boom economic_collapse economic_recovery_and_reconstruction
education_and_skills_mismatch energy_supply_crisis european_debt_crisis fiscal_austerity
fiscal_mismanagement flood_disaster food_security_crisis global_financial_crisis
global_inflation_shock globalization_boom great_depression high_unemployment
housing_bubble_collapse hyperinflation imported_commodity_cost_shock industrial_revolution
informal_economy_expansion infrastructure_failure insurance_market_failure
japanese_asset_bubble land_and_housing_speculation latin_american_debt_crisis
migration_influx monetary_tightening oil_price_inflation_shock oil_supply_shock
pandemic_economic_crisis population_aging productivity_stagnation public_investment_boom
sanctions_and_embargo shipping_route_disruption social_unrest_and_strike sovereign_default
sudden_capital_outflow technology_productivity_boom tourism_collapse trade_war_protectionism
war_economy water_scarcity_crisis youth_population_bulge
""".split())

FAMILIES = frozenset("""
agriculture_food asset_market baseline climate_natural_hazards commodity_energy
conflict_social_disruption currency_capital_markets demographic_transition financial_system
fiscal_governance fiscal_sovereign_finance health_tourism industry_productivity
infrastructure_reconstruction labor_human_capital macroeconomic_cycle monetary_prices
systemic_crisis technology_productivity trade_geopolitics
""".split())
SECTORS = frozenset("""
agriculture_food arts_culture business_personal_services construction_real_estate
cross_sector_business_segment education extractives_energy_materials finance_insurance
healthcare information_communication manufacturing public_administration
tourism_hospitality trade_and_retail transportation_logistics utilities_infrastructure all
""".split())
DOMAINS = frozenset("""
agriculture businesses culture demographics distributional_outcomes energy environment
financial_system geopolitics governance health households human_capital industry
infrastructure labor_market natural_resources public_finance public_services real_estate
technology tourism trade all
""".split())
ASSETS = frozenset("""
commercial_property financial_assets household_assets human_capital intangible_assets
inventories land natural_capital productive_capital public_infrastructure residential_property all
""".split())


class StrictModel(BaseModel):
    """Reject unknown fields and implicit type coercions."""

    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class EconomicEffects(StrictModel):
    household_real_income_change_pct: float
    business_investment_change_pct: float
    public_revenue_change_pct: float
    trade_volume_change_pct: float
    productivity_change_pct: float


class AssetMarketEffects(StrictModel):
    property_value_change_pct: float


class AssetStockEffects(StrictModel):
    capital_stock_change_pct: float


class DemographicEffects(StrictModel):
    net_migration_change_per_1000: float


class DistributionalEffects(StrictModel):
    inequality_change_gini_points: float


class ImpactEffects(StrictModel):
    economic: EconomicEffects
    asset_market: AssetMarketEffects
    asset_stock: AssetStockEffects
    demographic: DemographicEffects
    distributional: DistributionalEffects


class EconomicsMetadata(StrictModel):
    """Validated v3 scenario metadata; rates are synthetic assumptions."""

    data_kind: Literal["historically_informed_synthetic"]
    scenario_type: str = Field(min_length=1)
    scenario_family: str
    historical_reference: str | None
    historical_sources: list[str]
    description: str = Field(min_length=1)
    drivers: list[str] = Field(min_length=1)
    gdp_growth_pct: float
    inflation_pct: float = Field(gt=-100)
    unemployment_pct: float = Field(ge=0, le=100)
    wage_growth_pct: float
    business_closure_pct: float = Field(ge=0, le=100)
    investment_change_pct: float
    duration_months: int = Field(ge=0)
    duration_years: int = Field(ge=0)
    recession_duration_years: int = Field(ge=0)
    recovery_months: int = Field(ge=0)
    recovery_years: int = Field(ge=0)
    onset_profile: Literal["sudden", "rapid", "gradual", "none"]
    spatial_scope: Literal["local", "city", "regional", "national", "global", "multi_scale"]
    spatial_scope_basis: str = Field(min_length=1)
    transmission_channels: list[str] = Field(min_length=1)
    affected_assets: list[str] = Field(min_length=1)
    affected_sectors: list[str] = Field(min_length=1)
    sector_groups: list[str] = Field(min_length=1)
    affected_domains: list[str] = Field(min_length=1)
    policy_levers: list[str]
    compounding_risks: list[str]
    impact_effects: ImpactEffects
    metric_basis: dict[str, str] = Field(min_length=1)
    parameter_status: Literal["synthetic_calibration_requires_localization"]
    simulation_notes: list[str]
    metadata_version: Literal["3.0"]
    risk_factors: list[str] | None = None

    @field_validator("scenario_family")
    @classmethod
    def valid_family(cls, value: str) -> str:
        if value not in FAMILIES:
            raise ValueError("unrecognized scenario family")
        return value

    @model_validator(mode="after")
    def validate_exposure_and_timing(self):
        if self.duration_years != math.ceil(self.duration_months / 12):
            raise ValueError("duration_years must be the ceiling of duration_months / 12")
        if self.recession_duration_years != self.duration_years:
            raise ValueError("recession_duration_years must equal duration_years")
        if self.recovery_years != math.ceil(self.recovery_months / 12):
            raise ValueError("recovery_years must be the ceiling of recovery_months / 12")
        for field, allowed in (
            ("affected_assets", ASSETS), ("affected_domains", DOMAINS),
            ("sector_groups", SECTORS), ("affected_sectors", None),
        ):
            values = getattr(self, field)
            if any(not item.strip() for item in values):
                raise ValueError(f"{field} contains an empty value")
            if "all" in values and values != ["all"]:
                raise ValueError(f"{field}: all must appear alone")
            if allowed is not None and not set(values) <= allowed:
                raise ValueError(f"{field} contains an unknown value")
        for field in ("drivers", "transmission_channels", "historical_sources",
                      "policy_levers", "compounding_risks", "simulation_notes", "risk_factors"):
            if any(not value.strip() for value in (getattr(self, field) or [])):
                raise ValueError(f"{field} contains an empty value")
        return self


class EconomicsSeed(StrictModel):
    """A single stable catalog definition."""

    name: str = Field(pattern=r"^[a-z0-9]+(?:_[a-z0-9]+)*$", max_length=100)
    recession_severity: float = Field(ge=0, le=100)
    metadata_json: EconomicsMetadata

    @model_validator(mode="after")
    def validate_baseline(self):
        baseline = self.name == "baseline"
        metadata = self.metadata_json
        if baseline:
            if metadata.duration_months or metadata.recovery_months or metadata.onset_profile != "none":
                raise ValueError("baseline must have zero duration and recovery and onset none")
        elif not metadata.duration_months or metadata.onset_profile == "none":
            raise ValueError("non-baseline scenarios require duration and onset")
        return self
