"""Deterministic historical demographic and economic scenario simulation.

All seed rates are synthetic model assumptions. The annual kernels are bounded,
use prior-year values for feedback, and retain the legacy per-decade population
trend as the target net population change.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace
from typing import Any

from fastapi import HTTPException
from pydantic import ValidationError

from backend.models.demographics_data import DemographicsData
from backend.models.economics_data import EconomicsData
from backend.services.economics_catalog import EconomicsMetadata
from backend.services.housing import HousingThresholds

AGE_BANDS = ("0_14", "15_24", "25_44", "45_64", "65_plus")
DEFAULT_AGE_SHARES = {
    "0_14": 0.22,
    "15_24": 0.14,
    "25_44": 0.32,
    "45_64": 0.22,
    "65_plus": 0.10,
}
DEFAULT_MORTALITY_PER_1000 = {
    "0_14": 1.5,
    "15_24": 0.6,
    "25_44": 1.2,
    "45_64": 4.5,
    "65_plus": 45.0,
}
DEFAULT_FERTILITY_PER_1000 = {"25_44": 35.0}
DEFAULT_ECONOMY = {
    "gdp_growth_pct": 2.0,
    "inflation_pct": 2.0,
    "unemployment_pct": 5.0,
    "wage_growth_pct": 2.5,
    "interest_rate_pct": 4.0,
    "business_closure_pct": 1.0,
    "investment_change_pct": 2.0,
}
PERSISTENT_ECONOMIC_SCENARIOS = frozenset({
    "economic_expansion",
    "industrial_transformation",
    "technology_expansion",
    "global_economic_integration",
})
DEMOGRAPHIC_MORTALITY_CATEGORIES = frozenset({
    "pandemic",
    "epidemic",
    "war",
    "conflict",
    "famine",
    "natural_disaster",
})
INFRASTRUCTURE_CATEGORIES = frozenset({
    "transport_networks",
    "public_transit",
    "energy_utilities",
    "water_supply",
    "sanitation_waste",
    "digital_connectivity",
})

MIN_HOUSING_CAPACITY_FOR_RATIO = 1.0
MAX_HOUSING_PRESSURE = 3.0
MAX_HOUSING_SURPLUS = 1.0

REFERENCE_UNEMPLOYMENT_PCT = 5.0
FERTILITY_UNEMPLOYMENT_PENALTY_PER_POINT = 0.012
FERTILITY_INCOME_GAP_PENALTY_PER_POINT = 0.003
MIN_FERTILITY_FACTOR = 0.25
MAX_FERTILITY_FACTOR = 1.1

MIGRATION_UNEMPLOYMENT_FACTOR = 0.0004
MIGRATION_REAL_WAGE_MIN_PCT = -20.0
MIGRATION_REAL_WAGE_MAX_PCT = 20.0
MIGRATION_REAL_WAGE_FACTOR = 0.0001
MIGRATION_GDP_GROWTH_FACTOR = 0.0001
MIN_MIGRATION_RATE = -0.03
MAX_MIGRATION_RATE = 0.03
INDUSTRIAL_MIGRATION_BONUS = 0.0015
DOMESTIC_MIGRATION_SHARE = 0.9
INTERNATIONAL_MIGRATION_SHARE = 0.1
DEFAULT_MIGRATION_SHARE = 0.7

DEPENDENCY_RATIO_PRODUCTIVITY_THRESHOLD = 0.7
AGING_PRODUCTIVITY_DRAG_PER_POINT = 1.2
REFERENCE_EDUCATION_ACCESS_INDEX = 50.0
EDUCATION_PRODUCTIVITY_PER_POINT = 0.015
REFERENCE_INFRASTRUCTURE_INDEX = 50.0
INFRASTRUCTURE_PRODUCTIVITY_PER_POINT = 0.02
REFERENCE_POVERTY_PCT = 10.0
POVERTY_PRODUCTIVITY_DRAG_PER_POINT = 0.025
MIN_PRODUCTIVITY_BONUS_PCT = -5.0
MAX_PRODUCTIVITY_BONUS_PCT = 5.0


def _clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(upper, value))


def _annual_closure_rate(
    cumulative_pct: float, duration_months: int, active_months: int, baseline_pct: float,
) -> float:
    """Convert cumulative closures into one year's active and baseline hazard."""
    if not 0 <= cumulative_pct <= 100 or not 0 <= baseline_pct <= 100:
        raise ValueError("Business closure percentage must be between 0 and 100")
    if duration_months <= 0 or not 0 <= active_months <= min(12, duration_months):
        raise ValueError("Business closure duration is invalid")
    active_survival = (1 - cumulative_pct / 100) ** (active_months / duration_months)
    baseline_survival = (1 - baseline_pct / 100) ** (1 - active_months / 12)
    return 100 * (1 - active_survival * baseline_survival)


def _metadata(record: Any) -> Mapping[str, Any]:
    value = getattr(record, "metadata_json", None)
    if not isinstance(value, Mapping):
        raise HTTPException(503, f"Simulation scenario metadata is invalid: {record.name}")
    return value


def _number(
    metadata: Mapping[str, Any],
    key: str,
    default: float,
    lower: float,
    upper: float,
) -> float:
    value = metadata.get(key, default)
    if (
        not isinstance(value, (int, float))
        or isinstance(value, bool)
        or not math.isfinite(value)
        or not lower <= value <= upper
    ):
        raise HTTPException(503, f"Simulation scenario value is invalid: {key}")
    return float(value)


@dataclass(frozen=True, slots=True)
class HistoricalEvent:
    """One reproducible citywide event derived from a selected scenario."""

    event_id: str
    name: str
    category: str
    historical_reference: str | None
    start_year: int
    duration_years: int
    severity: float
    geographic_scope: str
    affected_groups: tuple[str, ...]
    affected_sectors: tuple[str, ...]
    direct_demographic_impacts: Mapping[str, float]
    direct_economic_impacts: Mapping[str, float]
    indirect_impacts: Mapping[str, float]
    recovery_years: int
    dependencies: tuple[str, ...]
    interaction_rules: tuple[str, ...]
    structural: bool = False
    duration_months: int | None = None
    recovery_months: int | None = None
    onset_profile: str | None = None
    target_geography: str | None = None

    def monthly_factor(self, month: int) -> float:
        """Return scenario intensity for a zero-based month after the start."""
        if month < 0:
            return 0.0
        if self.duration_months is None:
            raise ValueError("Monthly timing is not configured for this event")
        if month < self.duration_months:
            onset_months = {"sudden": 1, "rapid": 3, "gradual": 12}.get(self.onset_profile or "", 1)
            return min(1.0, (month + 1) / onset_months)
        if not self.recovery_months:
            return 0.0
        return _clamp(1 - (month - self.duration_months + 1) / self.recovery_months, 0, 1)

    def active_fraction_at(self, year: int) -> float:
        """Return the fraction of this year within the active period."""
        if self.duration_months is None:
            return float(self.start_year <= year < self.start_year + self.duration_years)
        start = (year - self.start_year) * 12
        return sum(0 <= start + month < self.duration_months for month in range(12)) / 12

    def factor_at(self, year: int) -> float:
        """Return a bounded active/recovery factor for one simulation year."""
        if year < self.start_year:
            return 0.0
        if self.duration_months is not None:
            start = (year - self.start_year) * 12
            return sum(self.monthly_factor(start + month) for month in range(12)) / 12
        if self.structural:
            return 1.0
        elapsed = year - self.start_year
        if elapsed < self.duration_years:
            return 1.0
        if self.recovery_years == 0:
            return 0.0
        recovery_elapsed = elapsed - self.duration_years + 1
        return _clamp(1 - recovery_elapsed / self.recovery_years, 0.0, 1.0)

    def snapshot(self, year: int) -> dict[str, Any]:
        """Return a JSON-safe event description for a saved simulation year."""
        factor = self.factor_at(year)
        return {
            **asdict(self),
            "status": "active" if self.active_fraction_at(year) else "recovering",
            "current_factor": factor,
        }


class HistoricalEventEngine:
    """Build and resolve bounded events from the selected input profiles."""

    def __init__(
        self,
        demographics: DemographicsData,
        economics: EconomicsData,
        *,
        demographic_start_year: int,
        economic_start_year: int,
        horizon_years: int,
        city_map_id: str | None,
        scenario_plan: Sequence[tuple[int, DemographicsData, EconomicsData]] | None = None,
    ) -> None:
        self.demographic_metadata = _metadata(demographics)
        self.economic_metadata = _metadata(economics)
        self.event_profiles: dict[str, DemographicsData | EconomicsData] = {}
        if scenario_plan is None:
            pairs = (
                (self._demographic_event(demographics, demographic_start_year, horizon_years, city_map_id), demographics),
                (self._economic_event(economics, economic_start_year, horizon_years, city_map_id), economics),
            )
        else:
            planned = []
            for start_year, demographic, economic in scenario_plan:
                self.demographic_metadata = {
                    key: value for key, value in _metadata(demographic).items()
                    if key != "event_start_year"
                }
                self.economic_metadata = {
                    key: value for key, value in _metadata(economic).items()
                    if key != "event_start_year"
                }
                for event, profile in (
                    (self._demographic_event(demographic, start_year, horizon_years, city_map_id), demographic),
                    (self._economic_event(economic, start_year, horizon_years, city_map_id), economic),
                ):
                    if event is not None:
                        planned.append((
                            replace(
                                event, event_id=f"{event.event_id}:{start_year}",
                                start_year=start_year,
                                duration_years=horizon_years - start_year + 1
                                if event.structural else event.duration_years,
                            ),
                            profile,
                        ))
            pairs = planned
        self.events = tuple(event for event, _profile in pairs if event is not None)
        self.event_profiles = {
            event.event_id: profile for event, profile in pairs if event is not None
        }

    def _demographic_event(
        self,
        profile: DemographicsData,
        default_start_year: int,
        horizon_years: int,
        city_map_id: str | None,
    ) -> HistoricalEvent | None:
        metadata = self.demographic_metadata
        category = _text(metadata, "scenario_type", "legacy_demographic_scenario")
        shock = _number(metadata, "event_shock_pct", 0.0, -1.0, 1.0)
        if category in {"baseline", "baseline_historical"} and shock == 0:
            return None

        recovery = int(_number(metadata, "recovery_years", 0, 0, 500))
        structural = shock == 0 and category in {
            "fertility_boom",
            "demographic_transition",
            "industrialization",
            "population_pressure",
            "urban_regeneration",
            "healthcare_advancement",
        }
        duration = int(_number(metadata, "event_duration_years", 1, 0, 100))
        if structural:
            start_year, duration = 1, horizon_years
        else:
            start_year = int(_number(metadata, "event_start_year", default_start_year, 1, horizon_years))
            duration = max(1, duration)

        return HistoricalEvent(
            event_id=f"demographic:{profile.name}",
            name=profile.name,
            category=category,
            historical_reference=metadata.get("historical_reference"),
            start_year=start_year,
            duration_years=duration,
            severity=_clamp(abs(shock) * 100, 0, 100),
            geographic_scope=_text(metadata, "geographic_scope", "citywide_scenario"),
            affected_groups=_string_list(metadata, "affected_groups"),
            affected_sectors=_string_list(metadata, "affected_sectors"),
            direct_demographic_impacts={"event_shock_fraction": shock},
            direct_economic_impacts={},
            indirect_impacts={
                driver: 1.0 for driver in _string_list(metadata, "drivers")
            },
            recovery_years=recovery,
            dependencies=_string_list(metadata, "event_dependencies")
            or _string_list(metadata, "drivers"),
            interaction_rules=_string_list(metadata, "interaction_rules")
            or ("apply_direct_shock_once", "recovery_flow_is_capped"),
            structural=structural,
        )

    def _economic_event(
        self,
        profile: EconomicsData,
        default_start_year: int,
        horizon_years: int,
        city_map_id: str | None,
    ) -> HistoricalEvent | None:
        metadata = self.economic_metadata
        category = _text(metadata, "scenario_type", "legacy_economic_scenario")
        severity = _number(profile.__dict__, "recession_severity", 0.0, 0, 100)
        if category == "baseline":
            return None
        configured_duration = int(
            _number(metadata, "recession_duration_years", 0, 0, 100)
        )
        structural = configured_duration == 0 and category in PERSISTENT_ECONOMIC_SCENARIOS
        if structural:
            start_year, duration = 1, horizon_years
        else:
            start_year = int(_number(metadata, "event_start_year", default_start_year, 1, horizon_years))
            duration = max(1, configured_duration)
        recovery = int(_number(metadata, "recovery_years", 0, 0, 500))
        economic_keys = (
            "gdp_growth_pct",
            "inflation_pct",
            "interest_rate_pct",
            "unemployment_pct",
            "wage_growth_pct",
            "business_closure_pct",
            "investment_change_pct",
        )
        direct = {
            key: _number(metadata, key, DEFAULT_ECONOMY[key], *self._bounds_for(key))
            for key in economic_keys
        }
        return HistoricalEvent(
            event_id=f"economic:{profile.name}",
            name=profile.name,
            category=category,
            historical_reference=metadata.get("historical_reference"),
            start_year=start_year,
            duration_years=duration,
            severity=severity,
            geographic_scope=_text(metadata, "geographic_scope", "citywide_scenario"),
            affected_groups=_string_list(metadata, "affected_groups"),
            affected_sectors=_string_list(metadata, "affected_sectors"),
            direct_demographic_impacts={},
            direct_economic_impacts=direct,
            indirect_impacts={
                driver: 1.0 for driver in _string_list(metadata, "drivers")
            },
            recovery_years=recovery,
            dependencies=_string_list(metadata, "event_dependencies")
            or _string_list(metadata, "drivers"),
            interaction_rules=_string_list(metadata, "interaction_rules")
            or ("macroeconomic_rates_are_independent", "recover_to_baseline"),
            structural=structural,
            duration_months=metadata.get("duration_months"),
            recovery_months=metadata.get("recovery_months"),
            onset_profile=metadata.get("onset_profile"),
            target_geography=city_map_id or "default_city",
        )

    @staticmethod
    def _bounds_for(key: str) -> tuple[float, float]:
        return {
            "gdp_growth_pct": (-100, 100),
            "inflation_pct": (-100, 1000),
            "interest_rate_pct": (0, 100),
            "unemployment_pct": (0, 100),
            "wage_growth_pct": (-100, 500),
            "business_closure_pct": (0, 100),
            "investment_change_pct": (-100, 200),
        }[key]

    def factor(self, event_id: str, year: int) -> float:
        """Return the active factor for an event, or zero when absent."""
        event = next((item for item in self.events if item.event_id == event_id), None)
        return event.factor_at(year) if event else 0.0

    def active_events(self, year: int) -> list[dict[str, Any]]:
        """Return events with an active or recovering effect at this year."""
        return [
            event.snapshot(year)
            for event in self.events
            if event.factor_at(year) > 0
        ]

    def started_events(self, year: int) -> list[HistoricalEvent]:
        """Return events whose direct shock begins in this simulation year."""
        return [event for event in self.events if event.start_year == year and not event.structural]


@dataclass(slots=True)
class DemographicState:
    """Population counts for the five modeled age cohorts."""

    cohorts: dict[str, float]

    @property
    def population(self) -> float:
        return sum(self.cohorts.values())

    @property
    def working_age_population(self) -> float:
        return sum(self.cohorts[band] for band in ("15_24", "25_44", "45_64"))

    @property
    def dependency_ratio(self) -> float:
        workers = self.working_age_population
        dependents = self.cohorts["0_14"] + self.cohorts["65_plus"]
        return dependents / max(workers, 1.0)


@dataclass(frozen=True, slots=True)
class DemographicYear:
    """One annual population-accounting result and its explicit components."""

    year: int
    population: float
    births: float
    deaths: float
    domestic_migration: float
    international_migration: float
    natural_change: float
    target_growth_per_decade: float
    housing_pressure: float
    immigration: float
    emigration: float
    dependency_ratio: float
    working_age_population: float
    life_expectancy_years: float
    cohorts: Mapping[str, float]

    def snapshot(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class _DemographicYearState:
    """Mutable values accumulated while simulating one demographic year."""

    year: int
    before_population: float
    growth_per_decade: float
    fertility_rates: dict[str, float]
    mortality_rates: dict[str, float]
    births: float = 0.0
    deaths: float = 0.0
    baseline_immigration: float = 0.0
    baseline_emigration: float = 0.0
    survivors: dict[str, float] = field(default_factory=dict)
    domestic_migration: float = 0.0
    international_migration: float = 0.0


@dataclass(frozen=True, slots=True)
class EconomicState:
    """Annual macroeconomic state; rates are percent per year, indices start at 100."""

    year: int
    gdp_index: float
    gdp_growth_pct: float
    gdp_per_capita_index: float
    inflation_pct: float
    price_index: float
    interest_rate_pct: float
    unemployment_pct: float
    wage_growth_pct: float
    real_wage_growth_pct: float
    household_income_index: float
    disposable_income_index: float
    purchasing_power_index: float
    consumption_index: float
    business_count_index: float
    business_creation_pct: float
    business_closure_pct: float
    business_survival_pct: float
    investment_index: float
    investment_change_pct: float
    business_investment_index: float
    trade_volume_index: float
    property_value_index: float
    productive_capital_index: float
    net_migration_change_per_1000: float
    tax_revenue_pct_gdp: float
    government_spending_pct_gdp: float
    public_debt_pct_gdp: float
    poverty_pct: float
    income_inequality_index: float
    housing_affordability_index: float
    industrial_productivity_index: float
    healthcare_expenditure_pct_gdp: float
    human_capital_index: float
    financial_stress_index: float
    wealth_score_delta: float
    wellbeing_score_delta: float
    happiness_score_delta: float

    def snapshot(self) -> dict[str, float | int]:
        return asdict(self)


class DemographicEngine:
    """Advance age cohorts using births, capped deaths and separate migration flows."""

    def __init__(
        self,
        profile: DemographicsData,
        initial_population: float,
        annual_rates: Mapping[str, float] | None = None,
    ) -> None:
        if not math.isfinite(initial_population) or initial_population < 0:
            raise HTTPException(503, "Initial demographic population is invalid")
        if annual_rates is not None and (
            set(annual_rates) != {
                "base_population_growth_rate",
                "base_birth_rate",
                "base_death_rate",
                "base_immigration_rate",
                "base_emigration_rate",
            }
            or any(not _finite_number(value) for value in annual_rates.values())
        ):
            raise HTTPException(503, "City-map annual demographic rates are invalid")
        self.profile = profile
        self.annual_rates = annual_rates
        self.metadata = _metadata(profile)
        shares = self.metadata.get("age_cohort_shares", DEFAULT_AGE_SHARES)
        if not isinstance(shares, Mapping) or set(shares) != set(AGE_BANDS):
            raise HTTPException(503, "Demographic age cohort shares are invalid")
        if (
            any(not _finite_number(value) or value < 0 for value in shares.values())
            or not math.isclose(sum(shares.values()), 1, rel_tol=0, abs_tol=0.01)
        ):
            raise HTTPException(503, "Demographic age cohort shares must sum to 1")
        self.cohorts = DemographicState({
            band: initial_population * float(shares[band])
            for band in AGE_BANDS
        })
        self._fertility_rates = _rate_map(
            self.metadata.get("age_specific_fertility_per_1000"),
            DEFAULT_FERTILITY_PER_1000,
        )
        self._mortality_rates = _rate_map(
            self.metadata.get("age_specific_mortality_per_1000"),
            DEFAULT_MORTALITY_PER_1000,
        )
        self._recovery_flows: list[tuple[int, int, float, str]] = []

    def step(
        self,
        *,
        year: int,
        growth_per_decade: float,
        causal: CausalEffects,
        economy: EconomicState,
        events: Sequence[HistoricalEvent],
        event_profiles: (
            Mapping[str, DemographicsData | EconomicsData] | None
        ) = None,
    ) -> DemographicYear:
        """Advance one year while preserving population accounting.

        Args:
            year: Calendar year of the transition.
            growth_per_decade: Target long-term population growth.
            causal: Previous-year demographic and economic effects.
            economy: Economic state provided by the shared engine contract.
            events: Historical events active or starting this year.
            event_profiles: Optional profiles for demographic events.

        Returns:
            Population, migration, and cohort metrics for the year.
        """
        if (
            not isinstance(year, int)
            or year < 1
            or not _finite_number(growth_per_decade)
            or not -0.2 <= growth_per_decade <= 0.3
        ):
            raise HTTPException(
                503,
                "Annual demographic inputs are outside supported bounds",
            )

        demographic_events = [
            event for event in events
            if event.event_id.startswith("demographic:")
        ]
        (
            growth,
            fertility_rates,
            mortality_rates,
        ) = self._resolve_demographic_rates(
            year,
            growth_per_decade,
            demographic_events,
            event_profiles,
        )
        state = _DemographicYearState(
            year=year,
            before_population=self.cohorts.population,
            growth_per_decade=growth,
            fertility_rates=fertility_rates,
            mortality_rates=mortality_rates,
        )
        self._calculate_births_and_baseline_flows(state, causal)
        self._age_population(state)
        self._apply_migration_flows(state, causal)
        self._apply_started_events(state, events)
        self._update_cohorts(state)
        return self._build_year_result(state, causal)

    def _resolve_demographic_rates(
        self,
        year: int,
        growth_per_decade: float,
        demographic_events: Sequence[HistoricalEvent],
        event_profiles: Mapping[str, DemographicsData | EconomicsData] | None,
    ) -> tuple[float, dict[str, float], dict[str, float]]:
        """Resolve annual fertility and mortality rates from active events."""
        if event_profiles is None:
            fertility_rates, mortality_rates = self._default_event_rates(
                year, demographic_events
            )
            return growth_per_decade, fertility_rates, mortality_rates
        return self._profile_event_rates(
            year,
            growth_per_decade,
            demographic_events,
            event_profiles,
        )

    def _default_event_rates(
        self,
        year: int,
        demographic_events: Sequence[HistoricalEvent],
    ) -> tuple[dict[str, float], dict[str, float]]:
        """Blend the engine's rates with the first active demographic event."""
        demographic_event = (
            demographic_events[0] if demographic_events else None
        )
        event_factor = (
            demographic_event.factor_at(year) if demographic_event else 0.0
        )
        fertility_rates = {
            band: _blend(
                DEFAULT_FERTILITY_PER_1000.get(band, 0.0),
                self._fertility_rates.get(band, 0.0),
                event_factor,
            )
            for band in AGE_BANDS
        }
        mortality_rates = {
            band: _blend(
                DEFAULT_MORTALITY_PER_1000[band],
                self._mortality_rates[band],
                event_factor,
            )
            for band in AGE_BANDS
        }
        return fertility_rates, mortality_rates

    def _profile_event_rates(
        self,
        year: int,
        growth_per_decade: float,
        demographic_events: Sequence[HistoricalEvent],
        event_profiles: Mapping[str, DemographicsData | EconomicsData],
    ) -> tuple[float, dict[str, float], dict[str, float]]:
        """Blend active profile rates and adjust the target growth."""
        active = [
            (event.factor_at(year), event_profiles[event.event_id])
            for event in demographic_events
            if event.factor_at(year) > 0
        ]
        total = max(1.0, sum(factor for factor, _profile in active))
        fertility_rates = {
            band: DEFAULT_FERTILITY_PER_1000.get(band, 0.0)
            for band in AGE_BANDS
        }
        mortality_rates = dict(DEFAULT_MORTALITY_PER_1000)
        base_growth = growth_per_decade
        for factor, profile in active:
            if not isinstance(profile, DemographicsData):
                raise HTTPException(
                    503,
                    "Demographic event profile is invalid",
                )
            metadata = _metadata(profile)
            fertility = _rate_map(
                metadata.get("age_specific_fertility_per_1000"),
                DEFAULT_FERTILITY_PER_1000,
            )
            mortality = _rate_map(
                metadata.get("age_specific_mortality_per_1000"),
                DEFAULT_MORTALITY_PER_1000,
            )
            weight = factor / total
            for band in AGE_BANDS:
                fertility_rates[band] += weight * (
                    fertility.get(band, 0.0)
                    - DEFAULT_FERTILITY_PER_1000.get(band, 0.0)
                )
                mortality_rates[band] += weight * (
                    mortality[band] - DEFAULT_MORTALITY_PER_1000[band]
                )
            growth_per_decade += weight * (
                profile.growth_per_decade - base_growth
            )
        return growth_per_decade, fertility_rates, mortality_rates

    def _calculate_births_and_baseline_flows(
        self,
        state: _DemographicYearState,
        causal: CausalEffects,
    ) -> None:
        """Calculate births, adjusted mortality, and baseline migration."""
        if self.annual_rates is None:
            state.births = sum(
                self.cohorts.cohorts[band] * rate / 1000
                for band, rate in state.fertility_rates.items()
            ) * causal.fertility_factor
            return

        reference_birth_rate = self._crude_rate(DEFAULT_FERTILITY_PER_1000)
        scenario_birth_rate = self._crude_rate(state.fertility_rates)
        birth_rate_scale = (
            scenario_birth_rate / reference_birth_rate
            if reference_birth_rate
            else 1
        )
        state.births = (
            state.before_population
            * self.annual_rates["base_birth_rate"]
            * birth_rate_scale
            * causal.fertility_factor
        )
        crude_death_rate = self._crude_rate(state.mortality_rates)
        if crude_death_rate:
            death_rate_scale = (
                self.annual_rates["base_death_rate"] / crude_death_rate
            )
            state.mortality_rates = {
                band: rate * death_rate_scale
                for band, rate in state.mortality_rates.items()
            }
        else:
            state.mortality_rates = {
                band: self.annual_rates["base_death_rate"] * 1000
                for band in AGE_BANDS
            }
        state.baseline_immigration = (
            state.before_population
            * self.annual_rates["base_immigration_rate"]
        )
        state.baseline_emigration = (
            state.before_population
            * self.annual_rates["base_emigration_rate"]
        )

    def _age_population(self, state: _DemographicYearState) -> None:
        """Apply deaths, age survivors, and add births."""
        deaths_by_cohort = {
            band: min(
                self.cohorts.cohorts[band],
                self.cohorts.cohorts[band]
                * state.mortality_rates[band]
                / 1000,
            )
            for band in AGE_BANDS
        }
        state.deaths = sum(deaths_by_cohort.values())
        state.survivors = {
            band: max(
                0.0,
                self.cohorts.cohorts[band] - deaths_by_cohort[band],
            )
            for band in AGE_BANDS
        }
        self._age_survivors(state.survivors)
        state.survivors["0_14"] += state.births

    def _apply_migration_flows(
        self,
        state: _DemographicYearState,
        causal: CausalEffects,
    ) -> None:
        """Calculate annual domestic and international migration flows."""
        natural_change = state.births - state.deaths
        economic_migration = state.before_population * causal.migration_rate
        migration_cap = state.before_population * 0.1
        if self.annual_rates is None:
            target_net_change = state.before_population * (
                (1 + state.growth_per_decade) ** 0.1 - 1
            )
            base_migration = target_net_change - natural_change
            combined_migration = _clamp(
                base_migration + economic_migration,
                -migration_cap,
                migration_cap,
            )
            state.domestic_migration = (
                combined_migration * causal.domestic_migration_share
            )
            state.international_migration = (
                combined_migration - state.domestic_migration
            )
        else:
            scenario_growth = (1 + state.growth_per_decade) ** 0.1 - 1
            baseline_growth = (
                (1 + self.profile.growth_per_decade) ** 0.1 - 1
            )
            target_growth = _clamp(
                self.annual_rates["base_population_growth_rate"]
                + scenario_growth
                - baseline_growth,
                -0.3,
                0.3,
            )
            target_net_change = state.before_population * target_growth
            baseline_net_migration = (
                state.baseline_immigration - state.baseline_emigration
            )
            growth_adjustment = (
                target_net_change - natural_change - baseline_net_migration
            )
            adjusted_migration = growth_adjustment + economic_migration
            state.domestic_migration = (
                adjusted_migration * causal.domestic_migration_share
            )
            state.international_migration = (
                baseline_net_migration
                + adjusted_migration
                * (1 - causal.domestic_migration_share)
            )

        self._apply_migration_recovery(state)

    def _apply_migration_recovery(
        self,
        state: _DemographicYearState,
    ) -> None:
        """Apply recovery flows, cap migration, and update cohorts."""
        migration_cap = state.before_population * 0.1
        for start_year, recovery_years, annual_flow, flow_channel in (
            self._recovery_flows
        ):
            elapsed = state.year - start_year
            if 1 <= elapsed <= recovery_years:
                if flow_channel == "international":
                    state.international_migration += annual_flow
                else:
                    state.domestic_migration += annual_flow

        gross_migration = (
            abs(state.domestic_migration)
            + abs(state.international_migration)
        )
        if gross_migration > migration_cap:
            migration_scale = migration_cap / gross_migration
            state.domestic_migration *= migration_scale
            state.international_migration *= migration_scale
        _, state.domestic_migration = self._apply_migration(
            state.survivors,
            state.domestic_migration,
        )
        _, state.international_migration = self._apply_migration(
            state.survivors,
            state.international_migration,
        )

    def _apply_started_events(
        self,
        state: _DemographicYearState,
        events: Sequence[HistoricalEvent],
    ) -> None:
        """Apply direct shocks from demographic events beginning this year."""
        for event in events:
            if (
                event.event_id.startswith("demographic:")
                and event.start_year == state.year
            ):
                self._apply_started_event(state, event)

    def _apply_started_event(
        self,
        state: _DemographicYearState,
        event: HistoricalEvent,
    ) -> None:
        """Apply one event shock and schedule its recovery flow."""
        shock = _number(
            event.direct_demographic_impacts,
            "event_shock_fraction",
            0.0,
            -1,
            1,
        )
        if shock == 0:
            return

        event_direct_delta = 0.0
        flow_channel = "domestic"
        target_bands = _affected_bands(event.affected_groups)
        affected = sum(state.survivors[band] for band in target_bands)
        amount = min(affected, abs(shock) * affected)
        if shock < 0 and event.category in DEMOGRAPHIC_MORTALITY_CATEGORIES:
            removed = self._remove_from_bands(
                state.survivors,
                target_bands,
                amount,
            )
            state.deaths += removed
            event_direct_delta -= removed
        elif shock < 0:
            removed = self._remove_from_bands(
                state.survivors,
                target_bands,
                amount,
            )
            flow_channel = (
                "international"
                if any(
                    key in event.category
                    for key in ("migration", "emigration", "displacement")
                )
                else "domestic"
            )
            if flow_channel == "international":
                state.international_migration -= removed
            else:
                state.domestic_migration -= removed
            event_direct_delta -= removed
        elif event.category == "fertility_boom":
            state.births += amount
            state.survivors["0_14"] += amount
            event_direct_delta += amount
        else:
            flow_channel = (
                "international"
                if "migration" in event.category
                else "domestic"
            )
            self._add_migrants(state.survivors, amount)
            if flow_channel == "international":
                state.international_migration += amount
            else:
                state.domestic_migration += amount
            event_direct_delta += amount

        if event.recovery_years and event_direct_delta:
            self._recovery_flows.append((
                state.year,
                event.recovery_years,
                -event_direct_delta / event.recovery_years,
                flow_channel,
            ))

    def _update_cohorts(self, state: _DemographicYearState) -> None:
        """Persist the year's cohort counts and reject invalid populations."""
        self.cohorts = DemographicState({
            band: max(0.0, state.survivors[band])
            for band in AGE_BANDS
        })
        if (
            not math.isfinite(self.cohorts.population)
            or self.cohorts.population < 0
        ):
            raise HTTPException(503, "Demographic population became invalid")

    def _build_year_result(
        self,
        state: _DemographicYearState,
        causal: CausalEffects,
    ) -> DemographicYear:
        """Build the immutable result for one completed simulation year."""
        return DemographicYear(
            year=state.year,
            population=self.cohorts.population,
            births=state.births,
            deaths=state.deaths,
            domestic_migration=state.domestic_migration,
            international_migration=state.international_migration,
            natural_change=state.births - state.deaths,
            target_growth_per_decade=state.growth_per_decade,
            housing_pressure=causal.housing_pressure,
            immigration=state.baseline_immigration,
            emigration=state.baseline_emigration,
            dependency_ratio=self.cohorts.dependency_ratio,
            working_age_population=self.cohorts.working_age_population,
            life_expectancy_years=_life_expectancy(state.mortality_rates),
            cohorts=dict(self.cohorts.cohorts),
        )

    def _crude_rate(self, rates: Mapping[str, float]) -> float:
        """Return an age-weighted annual rate as a fraction of current population."""
        population = self.cohorts.population
        if population <= 0:
            return 0
        return sum(
            self.cohorts.cohorts[band] * rates.get(band, 0) / 1000
            for band in AGE_BANDS
        ) / population

    @staticmethod
    def _age_survivors(survivors: dict[str, float]) -> None:
        """Move surviving residents one year through fixed-width age cohorts."""
        transitions = (
            ("0_14", "15_24", 15),
            ("15_24", "25_44", 10),
            ("25_44", "45_64", 20),
            ("45_64", "65_plus", 20),
        )
        transfers = {
            source: survivors[source] / band_years
            for source, _target, band_years in transitions
        }
        for source, target, band_years in transitions:
            aging = transfers[source]
            survivors[source] -= aging
            survivors[target] += aging

    @staticmethod
    def _add_migrants(cohorts: dict[str, float], amount: float) -> None:
        cohorts["15_24"] += amount * 0.2
        cohorts["25_44"] += amount * 0.6
        cohorts["45_64"] += amount * 0.2

    @staticmethod
    def _remove_from_bands(
        cohorts: dict[str, float],
        bands: Sequence[str],
        amount: float,
    ) -> float:
        available = sum(cohorts[band] for band in bands)
        removed = min(max(amount, 0), available)
        if removed == 0 or available == 0:
            return 0.0
        remaining = removed
        for band in bands:
            share = removed * cohorts[band] / available
            applied = min(cohorts[band], share)
            cohorts[band] -= applied
            remaining -= applied
        if remaining > 1e-8:
            for band in bands:
                applied = min(cohorts[band], remaining)
                cohorts[band] -= applied
                remaining -= applied
                if remaining <= 1e-8:
                    break
        return removed - max(remaining, 0)

    @classmethod
    def _apply_migration(
        cls,
        cohorts: dict[str, float],
        amount: float,
    ) -> tuple[float, float]:
        if amount >= 0:
            cls._add_migrants(cohorts, amount)
            return 0.0, amount
        removed = cls._remove_from_bands(
            cohorts,
            ("15_24", "25_44", "45_64", "65_plus", "0_14"),
            -amount,
        )
        return 0.0, -removed


@dataclass(frozen=True, slots=True)
class CausalEffects:
    """Bounded previous-year dependencies shared by the annual engines."""

    housing_pressure: float
    housing_surplus: float
    fertility_factor: float
    migration_rate: float
    domestic_migration_share: float
    productivity_bonus_pct: float
    dependency_ratio: float


class CausalDependencyEngine:
    """Resolve explicit economic, housing, education, and infrastructure feedback."""

    @staticmethod
    def evaluate(
        *,
        demographics: DemographicState,
        economy: EconomicState,
        housing_capacity: float,
        infrastructure_index: float,
        education_access_index: float,
        drivers: Sequence[str],
        housing_responses: Mapping[str, float] | None = None,
    ) -> CausalEffects:
        """Calculate bounded effects using only previous-period state.

        Args:
            demographics: Population and age-cohort state from the prior year.
            economy: Economic state from the prior year.
            housing_capacity: Available housing capacity for the city.
            infrastructure_index: Current infrastructure score.
            education_access_index: Current education access score.
            drivers: Scenario drivers that affect migration behavior.
            housing_responses: Configured responses to housing pressure.

        Returns:
            The bounded causal inputs for the next simulation year.
        """
        responses = HousingThresholds.model_validate(
            housing_responses or {}
        ).model_dump()
        housing_pressure, housing_surplus = (
            CausalDependencyEngine._housing_conditions(
                demographics,
                housing_capacity,
            )
        )
        fertility_factor, migration_rate, domestic_share = (
            CausalDependencyEngine._economic_responses(
                economy,
                housing_pressure,
                housing_surplus,
                responses,
                drivers,
            )
        )
        aging_drag = max(
            0,
            demographics.dependency_ratio
            - DEPENDENCY_RATIO_PRODUCTIVITY_THRESHOLD,
        ) * AGING_PRODUCTIVITY_DRAG_PER_POINT
        education_gain = (
            education_access_index - REFERENCE_EDUCATION_ACCESS_INDEX
        ) * EDUCATION_PRODUCTIVITY_PER_POINT
        infrastructure_gain = (
            infrastructure_index - REFERENCE_INFRASTRUCTURE_INDEX
        ) * INFRASTRUCTURE_PRODUCTIVITY_PER_POINT
        poverty_drag = max(
            0,
            economy.poverty_pct - REFERENCE_POVERTY_PCT,
        ) * POVERTY_PRODUCTIVITY_DRAG_PER_POINT
        productivity_bonus = _clamp(
            infrastructure_gain
            + education_gain
            - aging_drag
            - poverty_drag
            - housing_pressure * responses["shortage_productivity_response"],
            MIN_PRODUCTIVITY_BONUS_PCT,
            MAX_PRODUCTIVITY_BONUS_PCT,
        )

        return CausalEffects(
            housing_pressure=housing_pressure,
            housing_surplus=housing_surplus,
            fertility_factor=fertility_factor,
            migration_rate=migration_rate,
            domestic_migration_share=domestic_share,
            productivity_bonus_pct=productivity_bonus,
            dependency_ratio=demographics.dependency_ratio,
        )

    @staticmethod
    def _housing_conditions(
        demographics: DemographicState,
        housing_capacity: float,
    ) -> tuple[float, float]:
        """Calculate bounded housing pressure and surplus ratios."""
        denominator = max(housing_capacity, MIN_HOUSING_CAPACITY_FOR_RATIO)
        housing_pressure = _clamp(
            (demographics.population - housing_capacity) / denominator,
            0,
            MAX_HOUSING_PRESSURE,
        )
        housing_surplus = _clamp(
            (housing_capacity - demographics.population) / denominator,
            0,
            MAX_HOUSING_SURPLUS,
        )
        return housing_pressure, housing_surplus

    @staticmethod
    def _economic_responses(
        economy: EconomicState,
        housing_pressure: float,
        housing_surplus: float,
        responses: Mapping[str, float],
        drivers: Sequence[str],
    ) -> tuple[float, float, float]:
        """Calculate fertility, migration, and domestic migration responses."""
        real_income_gap = max(
            0,
            economy.inflation_pct - economy.wage_growth_pct,
        )
        fertility_factor = _clamp(
            1
            - max(
                0,
                economy.unemployment_pct - REFERENCE_UNEMPLOYMENT_PCT,
            ) * FERTILITY_UNEMPLOYMENT_PENALTY_PER_POINT
            - real_income_gap * FERTILITY_INCOME_GAP_PENALTY_PER_POINT
            - housing_pressure * responses["shortage_fertility_response"],
            MIN_FERTILITY_FACTOR,
            MAX_FERTILITY_FACTOR,
        )
        migration_rate = _clamp(
            (REFERENCE_UNEMPLOYMENT_PCT - economy.unemployment_pct)
            * MIGRATION_UNEMPLOYMENT_FACTOR
            + _clamp(
                economy.real_wage_growth_pct,
                MIGRATION_REAL_WAGE_MIN_PCT,
                MIGRATION_REAL_WAGE_MAX_PCT,
            ) * MIGRATION_REAL_WAGE_FACTOR
            + max(0, economy.gdp_growth_pct) * MIGRATION_GDP_GROWTH_FACTOR
            - housing_pressure * responses["shortage_migration_response"]
            - housing_surplus * responses["oversupply_migration_response"],
            MIN_MIGRATION_RATE,
            MAX_MIGRATION_RATE,
        )
        driver_text = " ".join(drivers).lower()
        if any(
            key in driver_text
            for key in ("rural_to_urban", "domestic_migration", "urbanization")
        ):
            domestic_share = DOMESTIC_MIGRATION_SHARE
        elif any(
            key in driver_text
            for key in (
                "international_migration",
                "refugee",
                "brain_drain",
                "skilled_emigration",
            )
        ):
            domestic_share = INTERNATIONAL_MIGRATION_SHARE
        else:
            domestic_share = DEFAULT_MIGRATION_SHARE
        if any(
            key in driver_text
            for key in ("industrialization", "employment_growth")
        ):
            migration_rate = _clamp(
                migration_rate + INDUSTRIAL_MIGRATION_BONUS,
                MIN_MIGRATION_RATE,
                MAX_MIGRATION_RATE,
            )
        return fertility_factor, migration_rate, domestic_share


@dataclass(frozen=True, slots=True)
class EconomicBlend:
    """Bounded annual blend of independent active and recovering events."""

    macro: Mapping[str, float]
    impacts: Mapping[str, Mapping[str, float]]
    previous_impacts: Mapping[str, Mapping[str, float]]
    investment_deviation: float
    previous_investment_deviation: float
    closure_rate: float
    stress: float


class EconomicEngine:
    """Update macro indicators independently with bounded annual transitions."""

    def __init__(
        self,
        profile: EconomicsData,
        baseline_profile: EconomicsData | None,
        initial_population: float,
    ) -> None:
        self.profile = profile
        self.metadata = _metadata(profile)
        if self.metadata.get("metadata_version") == "3.0":
            try:
                EconomicsMetadata.model_validate(self.metadata)
            except ValidationError as error:
                raise HTTPException(503, f"Invalid economic scenario {profile.name}: {error}") from error
        self.baseline_metadata = _metadata(baseline_profile) if baseline_profile else {}
        self.initial_population = max(initial_population, 1)
        base = self._macro(self.baseline_metadata)
        if base["inflation_pct"] <= -100:
            raise HTTPException(503, "Baseline inflation must be greater than -100 percent")
        self.base_real_wage_growth_pct = (
            (1 + base["wage_growth_pct"] / 100)
            / (1 + base["inflation_pct"] / 100)
            - 1
        ) * 100
        self.state = EconomicState(
            year=0,
            gdp_index=100,
            gdp_growth_pct=base["gdp_growth_pct"],
            gdp_per_capita_index=100,
            inflation_pct=base["inflation_pct"],
            price_index=100,
            interest_rate_pct=base["interest_rate_pct"],
            unemployment_pct=base["unemployment_pct"],
            wage_growth_pct=base["wage_growth_pct"],
            real_wage_growth_pct=self.base_real_wage_growth_pct,
            household_income_index=100,
            disposable_income_index=100,
            purchasing_power_index=100,
            consumption_index=100,
            business_count_index=100,
            business_creation_pct=1,
            business_closure_pct=base["business_closure_pct"],
            business_survival_pct=100 - base["business_closure_pct"],
            investment_index=100,
            investment_change_pct=base["investment_change_pct"],
            business_investment_index=100,
            trade_volume_index=100,
            property_value_index=100,
            productive_capital_index=100,
            net_migration_change_per_1000=0,
            tax_revenue_pct_gdp=22,
            government_spending_pct_gdp=22,
            public_debt_pct_gdp=60,
            poverty_pct=12,
            income_inequality_index=35,
            housing_affordability_index=100,
            industrial_productivity_index=100,
            healthcare_expenditure_pct_gdp=5,
            human_capital_index=100,
            financial_stress_index=0,
            wealth_score_delta=0,
            wellbeing_score_delta=0,
            happiness_score_delta=0,
        )

    def step(
        self,
        *,
        year: int,
        population: float,
        causal: CausalEffects,
        event_factor: float,
        recession_severity: float,
        education_access_index: float,
        event: HistoricalEvent | None = None,
        blend: EconomicBlend | None = None,
        housing_responses: Mapping[str, float] | None = None,
    ) -> EconomicState:
        """Advance one annual period; limit rates before compounding indices."""
        responses = HousingThresholds.model_validate(housing_responses or {}).model_dump()
        previous = self.state
        baseline = self._macro(self.baseline_metadata)
        scenario = dict(blend.macro) if blend is not None else self._macro(self.metadata)
        factor = 1.0 if blend is not None else _clamp(event_factor, 0, 1)
        scenario_type = _text(self.metadata, "scenario_type", "legacy_economic_scenario")
        if blend is None and scenario_type == "baseline":
            factor = 0
        gdp_target = _blend(baseline["gdp_growth_pct"], scenario["gdp_growth_pct"], factor)
        inflation_target = _blend(baseline["inflation_pct"], scenario["inflation_pct"], factor)
        unemployment_target = _blend(
            baseline["unemployment_pct"],
            scenario["unemployment_pct"],
            factor,
        )
        wage_target = _blend(baseline["wage_growth_pct"], scenario["wage_growth_pct"], factor)
        stress = blend.stress if blend is not None else _clamp(recession_severity * factor, 0, 100)
        interest_target = _clamp(
            _blend(baseline["interest_rate_pct"], scenario["interest_rate_pct"], factor)
            + max(0, inflation_target - baseline["inflation_pct"]) * 0.15
            + stress * 0.025,
            0,
            100,
        )
        interest_rate = _clamp(
            previous.interest_rate_pct
            + 0.4 * (interest_target - previous.interest_rate_pct),
            0,
            100,
        )
        is_v3 = blend is not None or self.metadata.get("metadata_version") == "3.0"
        investment_change = _clamp(
            (baseline["investment_change_pct"] if is_v3 else
             _blend(baseline["investment_change_pct"], scenario["investment_change_pct"], factor))
            - stress * 0.02, -100, 200,
        )
        investment_change = _clamp(
            investment_change
            - max(0, interest_rate - baseline["interest_rate_pct"]) * 0.08
            - causal.housing_surplus * responses["oversupply_investment_penalty_pct"],
            -100,
            200,
        )
        scenario_closure = scenario["business_closure_pct"]
        if blend is not None:
            closure_target_rate = blend.closure_rate
        elif is_v3 and event and event.duration_months:
            active_fraction = event.active_fraction_at(year)
            closure_target_rate = _annual_closure_rate(
                scenario_closure, event.duration_months,
                round(12 * active_fraction), baseline["business_closure_pct"],
            )
        else:
            closure_target_rate = _blend(
                baseline["business_closure_pct"], scenario_closure, factor
            )
        impacts = blend.impacts if blend is not None else self.metadata["impact_effects"] if is_v3 else None
        economic_impacts = impacts["economic"] if impacts else {}
        previous_factor = event.factor_at(year - 1) if is_v3 and event else 0

        def deviation_ratio(value: float, previous_value: float | None = None) -> float:
            return max(0.01, 1 + value * factor / 100) / max(
                0.01, 1 + (previous_value if previous_value is not None else value * previous_factor) / 100
            )

        closure_target = _clamp(
            closure_target_rate
            + stress * 0.02
            + max(0, 100 - previous.consumption_index) * 0.02,
            0,
            50,
        )
        gdp_growth = _clamp(
            gdp_target
            + causal.productivity_bonus_pct
            + _clamp(investment_change, -20, 20) * 0.02,
            -30,
            20,
        )
        inflation = _clamp(previous.inflation_pct + 0.4 * (inflation_target - previous.inflation_pct), -20, 500)
        unemployment_goal = _clamp(
            unemployment_target
            + max(0, -gdp_growth) * 0.12
            + max(0, closure_target - baseline["business_closure_pct"]) * 0.12,
            0,
            100,
        )
        unemployment = _clamp(
            previous.unemployment_pct + 0.4 * (unemployment_goal - previous.unemployment_pct),
            0,
            100,
        )
        wage_growth = _clamp(
            previous.wage_growth_pct + 0.4 * (wage_target - previous.wage_growth_pct),
            -100,
            200,
        )
        real_wage = _clamp(((1 + wage_growth / 100) / (1 + inflation / 100) - 1) * 100, -200, 200)
        gdp_index = _clamp(previous.gdp_index * max(0.01, 1 + gdp_growth / 100), 1, 1e12)
        population_ratio = max(population / self.initial_population, 0.01)
        gdp_per_capita = _clamp(gdp_index / population_ratio, 1, 1e8)
        price_index = _clamp(
            previous.price_index * _clamp(1 + inflation / 100, 0.01, 6),
            0.1,
            1e12,
        )
        household_income = _clamp(
            previous.household_income_index * _clamp(1 + wage_growth / 100, 0.01, 3),
            0.1,
            1e12,
        )
        disposable_income = _clamp(
            household_income
            * _clamp(
                1 - unemployment * 0.002 - previous.poverty_pct * 0.001,
                0.1,
                1,
            )
            * max(0.01, 1 + economic_impacts.get("household_real_income_change_pct", 0) * factor / 100),
            0.1,
            1e12,
        )
        purchasing_power = _clamp(disposable_income / price_index * 100, 0.1, 1e8)
        disposable_real_growth = _clamp(
            (disposable_income / previous.disposable_income_index)
            / max(price_index / previous.price_index, 0.01)
            * 100
            - 100,
            -100,
            200,
        )
        consumption = _clamp(
            previous.consumption_index
            * _clamp(1 + disposable_real_growth * 0.6 / 100, 0.01, 3),
            0.1,
            1e8,
        )
        closure = _clamp(closure_target + max(0, unemployment - 10) * 0.08, 0, 60)
        creation = _clamp(
            1
            + max(gdp_growth, 0) * 0.3
            + max(investment_change, 0) * 0.05
            + max(0, previous.consumption_index - 100) * 0.01
            - unemployment * 0.08,
            0,
            20,
        )
        business_count = _clamp(
            previous.business_count_index * (1 + creation / 100) * (1 - closure / 100),
            0.1,
            1e8,
        )
        investment_index = _clamp(
            previous.investment_index
            * _clamp(1 + investment_change / 100, 0.01, 3)
            * (deviation_ratio(
                blend.investment_deviation if blend is not None else scenario["investment_change_pct"],
                blend.previous_investment_deviation if blend is not None else None,
            ) if is_v3 else 1),
            0.1, 1e8,
        )
        business_investment = _clamp(
            previous.business_investment_index * _clamp(1 + investment_change / 100, 0.01, 3)
            * deviation_ratio(
                economic_impacts.get("business_investment_change_pct", 0),
                blend.previous_impacts["economic"]["business_investment_change_pct"] if blend else None,
            ),
            0.1, 1e8,
        )
        trade_volume = _clamp(
            previous.trade_volume_index * deviation_ratio(
                economic_impacts.get("trade_volume_change_pct", 0),
                blend.previous_impacts["economic"]["trade_volume_change_pct"] if blend else None,
            ),
            0.1, 1e8,
        )
        property_value = _clamp(
            previous.property_value_index * deviation_ratio(
                impacts["asset_market"]["property_value_change_pct"] if impacts else 0,
                blend.previous_impacts["asset_market"]["property_value_change_pct"] if blend else None,
            ) * max(
                0.95,
                1 - causal.housing_surplus * responses["oversupply_property_value_response"],
            ),
            0.1,
            1e8,
        )
        productive_capital = _clamp(
            previous.productive_capital_index * deviation_ratio(
                impacts["asset_stock"]["capital_stock_change_pct"] if impacts else 0,
                blend.previous_impacts["asset_stock"]["capital_stock_change_pct"] if blend else None,
            ), 0.1, 1e8,
        )
        poverty_target = _clamp(
            8
            + max(0, unemployment - 5) * 0.55
            + max(0, inflation - wage_growth) * 0.25
            + causal.housing_pressure * 5,
            0,
            80,
        )
        poverty = _clamp(previous.poverty_pct + 0.25 * (poverty_target - previous.poverty_pct), 0, 100)
        inequality_target = _clamp(
            25 + unemployment * 0.6 + max(0, inflation - wage_growth) * 0.25,
            10,
            90,
        )
        inequality = _clamp(
            previous.income_inequality_index
            + 0.2 * (inequality_target - previous.income_inequality_index)
            + (
                impacts["distributional"]["inequality_change_gini_points"] * factor
                - (
                    blend.previous_impacts["distributional"]["inequality_change_gini_points"]
                    if blend else impacts["distributional"]["inequality_change_gini_points"] * previous_factor
                ) if impacts else 0
            ),
            0,
            100,
        )
        affordability = _clamp(
            previous.housing_affordability_index
            + real_wage * 0.25
            - causal.housing_pressure * responses["shortage_affordability_response"]
            + causal.housing_surplus * responses["oversupply_affordability_response"],
            0,
            200,
        )
        industrial_productivity = _clamp(
            previous.industrial_productivity_index
            * _clamp(1 + (gdp_growth + causal.productivity_bonus_pct) / 100, 0.5, 1.5)
            * deviation_ratio(
                economic_impacts.get("productivity_change_pct", 0),
                blend.previous_impacts["economic"]["productivity_change_pct"] if blend else None,
            ),
            1,
            1e6,
        )
        health_cost = _clamp(3 + causal.dependency_ratio * 4 + poverty * 0.04, 0, 40)
        public_spending = _clamp(
            15 + causal.dependency_ratio * 6 + poverty * 0.1 + health_cost,
            10,
            70,
        )
        tax_revenue = _clamp(
            (22 - poverty * 0.1 - unemployment * 0.05)
            * max(0, 1 + economic_impacts.get("public_revenue_change_pct", 0) * factor / 100),
            0, 40,
        )
        debt = _clamp(
            previous.public_debt_pct_gdp
            + (public_spending - tax_revenue) * 0.05
            + stress * 0.01,
            0,
            500,
        )
        human_capital = _clamp(
            previous.human_capital_index
            + (100 - poverty) * 0.015
            + (50 - unemployment) * 0.01
            + (education_access_index - 50) * 0.02,
            0,
            200,
        )
        self.state = EconomicState(
            year=year,
            gdp_index=gdp_index,
            gdp_growth_pct=gdp_growth,
            gdp_per_capita_index=gdp_per_capita,
            inflation_pct=inflation,
            price_index=price_index,
            interest_rate_pct=interest_rate,
            unemployment_pct=unemployment,
            wage_growth_pct=wage_growth,
            real_wage_growth_pct=real_wage,
            household_income_index=household_income,
            disposable_income_index=disposable_income,
            purchasing_power_index=purchasing_power,
            consumption_index=consumption,
            business_count_index=business_count,
            business_creation_pct=creation,
            business_closure_pct=closure,
            business_survival_pct=100 - closure,
            investment_index=investment_index,
            investment_change_pct=investment_change,
            business_investment_index=business_investment,
            trade_volume_index=trade_volume,
            property_value_index=property_value,
            productive_capital_index=productive_capital,
            net_migration_change_per_1000=(
                impacts["demographic"]["net_migration_change_per_1000"] * factor if impacts else 0
            ),
            tax_revenue_pct_gdp=tax_revenue,
            government_spending_pct_gdp=public_spending,
            public_debt_pct_gdp=debt,
            poverty_pct=poverty,
            income_inequality_index=inequality,
            housing_affordability_index=affordability,
            industrial_productivity_index=industrial_productivity,
            healthcare_expenditure_pct_gdp=health_cost,
            human_capital_index=human_capital,
            financial_stress_index=stress,
            wealth_score_delta=0,
            wellbeing_score_delta=0,
            happiness_score_delta=0,
        )
        self.state = EconomicState(
            **{
                **self.state.snapshot(),
                "wealth_score_delta": _clamp(
                    (gdp_per_capita - 100) * 0.025
                    + (5 - unemployment) * 0.3
                    + (real_wage - self.base_real_wage_growth_pct) * 0.1
                    - (poverty - 12) * 0.08,
                    -20,
                    20,
                ),
                "wellbeing_score_delta": _clamp(
                    -(poverty - 12) * 0.1 - (health_cost - 5) * 0.15,
                    -10,
                    5,
                ),
                "happiness_score_delta": _clamp(
                    -(unemployment - 5) * 0.12
                    - (100 - affordability) * 0.02
                    - (poverty - 12) * 0.05,
                    -10,
                    5,
                ),
            }
        )
        return self.state

    @staticmethod
    def _macro(metadata: Mapping[str, Any]) -> dict[str, float]:
        return {
            "gdp_growth_pct": _number(metadata, "gdp_growth_pct", DEFAULT_ECONOMY["gdp_growth_pct"], -100, 100),
            "inflation_pct": _number(metadata, "inflation_pct", DEFAULT_ECONOMY["inflation_pct"], -100, 1000),
            "unemployment_pct": _number(metadata, "unemployment_pct", DEFAULT_ECONOMY["unemployment_pct"], 0, 100),
            "wage_growth_pct": _number(metadata, "wage_growth_pct", DEFAULT_ECONOMY["wage_growth_pct"], -100, 500),
            "interest_rate_pct": _number(metadata, "interest_rate_pct", DEFAULT_ECONOMY["interest_rate_pct"], 0, 100),
            "business_closure_pct": _number(metadata, "business_closure_pct", DEFAULT_ECONOMY["business_closure_pct"], 0, 100),
            "investment_change_pct": _number(metadata, "investment_change_pct", DEFAULT_ECONOMY["investment_change_pct"], -100, 200),
        }


def _economic_blend(
    engine: EconomicEngine,
    events: Sequence[HistoricalEvent],
    profiles: Mapping[str, DemographicsData | EconomicsData],
    year: int,
) -> EconomicBlend:
    baseline = engine._macro(engine.baseline_metadata)
    keys = {
        "economic": (
            "household_real_income_change_pct", "business_investment_change_pct",
            "public_revenue_change_pct", "trade_volume_change_pct", "productivity_change_pct",
        ),
        "asset_market": ("property_value_change_pct",),
        "asset_stock": ("capital_stock_change_pct",),
        "demographic": ("net_migration_change_per_1000",),
        "distributional": ("inequality_change_gini_points",),
    }

    def values(at_year: int) -> tuple[dict[str, float], dict[str, dict[str, float]], float, float, float]:
        active = [(event, event.factor_at(at_year)) for event in events if event.factor_at(at_year) > 0]
        denominator = max(1.0, sum(factor for _event, factor in active))
        macro = dict(baseline)
        impacts = {group: {key: 0.0 for key in fields} for group, fields in keys.items()}
        investment = 0.0
        closure = baseline["business_closure_pct"]
        stress = 0.0
        for event, factor in active:
            profile = profiles[event.event_id]
            if not isinstance(profile, EconomicsData):
                raise HTTPException(503, "Economic event profile is invalid")
            metadata = _metadata(profile)
            weight = factor / denominator
            scenario = engine._macro(metadata)
            for key in macro:
                macro[key] += weight * (scenario[key] - baseline[key])
            scenario_impacts = metadata["impact_effects"]
            for group, fields in keys.items():
                for key in fields:
                    impacts[group][key] += weight * scenario_impacts[group][key]
            investment += weight * scenario["investment_change_pct"]
            if event.duration_months:
                rate = _annual_closure_rate(
                    scenario["business_closure_pct"], event.duration_months,
                    round(12 * event.active_fraction_at(at_year)), baseline["business_closure_pct"],
                )
                closure += weight * (rate - baseline["business_closure_pct"])
            stress += weight * profile.recession_severity
        return macro, impacts, investment, closure, _clamp(stress, 0, 100)

    macro, impacts, investment, closure, stress = values(year)
    _previous_macro, previous_impacts, previous_investment, _previous_closure, _previous_stress = values(year - 1)
    return EconomicBlend(macro, impacts, previous_impacts, investment, previous_investment, closure, stress)


class HistoricalSimulationEngine:
    """Coordinate annual demographic, economic, housing and event transitions."""

    def __init__(
        self,
        *,
        demographics: DemographicsData,
        economics: EconomicsData,
        baseline_economics: EconomicsData | None,
        initial_population: float,
        housing_capacity: float,
        infrastructure_index: float,
        education_access_index: float,
        demographic_event_year: int,
        recession_year: int,
        horizon_years: int,
        city_map_id: str | None,
        scenario_plan: Sequence[tuple[int, DemographicsData, EconomicsData]] | None = None,
        annual_rates: Mapping[str, float] | None = None,
        housing_responses: Mapping[str, float] | None = None,
    ) -> None:
        if (
            not _finite_number(initial_population)
            or initial_population <= 0
            or not _finite_number(housing_capacity)
            or housing_capacity <= 0
            or not 0 <= infrastructure_index <= 100
            or not 0 <= education_access_index <= 100
        ):
            raise HTTPException(503, "Historical simulation initial conditions are invalid")
        self.demographic_profile = demographics
        self.economic_profile = economics
        self.initial_population = initial_population
        self.housing_capacity = housing_capacity
        self.housing_responses = HousingThresholds.model_validate(
            housing_responses or {}
        ).model_dump()
        self.infrastructure_index = infrastructure_index
        self.education_access_index = education_access_index
        self.scenario_plan = scenario_plan
        self.events = HistoricalEventEngine(
            demographics,
            economics,
            demographic_start_year=demographic_event_year,
            economic_start_year=recession_year,
            horizon_years=horizon_years,
            city_map_id=city_map_id,
            scenario_plan=scenario_plan,
        )
        self.demographic_engine = DemographicEngine(
            demographics, initial_population, annual_rates=annual_rates,
        )
        self.economic_engine = EconomicEngine(
            economics,
            baseline_economics,
            initial_population,
        )
        self._drivers = tuple(dict.fromkeys(
            _string_list(_metadata(demographics), "drivers")
            + _string_list(_metadata(economics), "drivers")
        ))

    @property
    def historical_events(self) -> list[dict[str, Any]]:
        """Return the event definitions captured by this run."""
        return [
            event.snapshot(event.start_year)
            for event in self.events.events
        ]

    def advance_year(
        self,
        *,
        year: int,
        growth_per_decade: float,
        recession_severity: float,
        housing_capacity: float | None = None,
    ) -> dict[str, Any]:
        """Advance one year using prior-year state for causal feedback."""
        if housing_capacity is not None:
            if not _finite_number(housing_capacity) or housing_capacity <= 0:
                raise HTTPException(503, "Annual housing capacity is invalid")
            self.housing_capacity = housing_capacity
        previous_demographics = self.demographic_engine.cohorts
        previous_economy = self.economic_engine.state
        drivers = self._drivers
        if self.scenario_plan is not None:
            drivers = tuple(dict.fromkeys(
                driver
                for event in self.events.events
                if event.factor_at(year - 1) > 0
                for driver in _string_list(_metadata(self.events.event_profiles[event.event_id]), "drivers")
            ))
        causal = CausalDependencyEngine.evaluate(
            demographics=previous_demographics,
            economy=previous_economy,
            housing_capacity=self.housing_capacity,
            infrastructure_index=self.infrastructure_index,
            education_access_index=self.education_access_index,
            drivers=drivers,
            housing_responses=self.housing_responses,
        )
        economic_events = [event for event in self.events.events if event.event_id.startswith("economic:")]
        economic_event = economic_events[0] if economic_events else None
        economic_factor = economic_event.factor_at(year) if economic_event else 0.0
        blend = (
            _economic_blend(self.economic_engine, economic_events, self.events.event_profiles, year)
            if self.scenario_plan is not None else None
        )
        economy = self.economic_engine.step(
            year=year,
            population=previous_demographics.population,
            causal=causal,
            event_factor=economic_factor,
            recession_severity=recession_severity,
            education_access_index=self.education_access_index,
            event=economic_event if blend is None else None,
            blend=blend,
            housing_responses=self.housing_responses,
        )
        demographics = self.demographic_engine.step(
            year=year,
            growth_per_decade=growth_per_decade,
            causal=causal,
            economy=previous_economy,
            events=self.events.events,
            event_profiles=self.events.event_profiles if self.scenario_plan is not None else None,
        )
        return {
            "demographics": demographics.snapshot(),
            "economy": economy.snapshot(),
            "historicalEvents": self.events.active_events(year),
        }


def _blend(baseline: float, scenario: float, factor: float) -> float:
    return baseline + (scenario - baseline) * factor


def _finite_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _text(metadata: Mapping[str, Any], key: str, default: str = "") -> str:
    value = metadata.get(key, default)
    if not isinstance(value, str):
        raise HTTPException(503, f"Simulation scenario value is invalid: {key}")
    return value


def _string_list(metadata: Mapping[str, Any], key: str) -> tuple[str, ...]:
    value = metadata.get(key, [])
    if not isinstance(value, list) or any(not isinstance(item, str) or not item.strip() for item in value):
        raise HTTPException(503, f"Simulation scenario value is invalid: {key}")
    return tuple(value)


def _rate_map(value: Any, defaults: Mapping[str, float]) -> dict[str, float]:
    if value is None:
        return dict(defaults)
    if not isinstance(value, Mapping) or set(value) - set(AGE_BANDS):
        raise HTTPException(503, "Age-specific demographic rates are invalid")
    rates = dict(defaults)
    for band, rate in value.items():
        if not _finite_number(rate) or rate < 0 or rate > 1000:
            raise HTTPException(503, "Age-specific demographic rates are invalid")
        rates[band] = float(rate)
    return rates


def _life_expectancy(mortality_rates: Mapping[str, float]) -> float:
    """Estimate synthetic life expectancy from annual cohort mortality rates."""
    survival = 1.0
    expected_years = 0.0
    intervals = (("0_14", 15), ("15_24", 10), ("25_44", 20), ("45_64", 20))
    for band, width in intervals:
        hazard = mortality_rates[band] / 1000
        end_survival = survival * math.exp(-hazard * width)
        expected_years += width * (survival + end_survival) / 2
        survival = end_survival
    senior_hazard = mortality_rates["65_plus"] / 1000
    remaining_years = 1 / senior_hazard if senior_hazard else 100
    return _clamp(expected_years + survival * remaining_years, 0, 120)


def _affected_bands(groups: Sequence[str]) -> tuple[str, ...]:
    text = " ".join(groups).lower()
    if any(key in text for key in ("elderly", "older", "65_plus")):
        result = ["65_plus"]
    else:
        result = []
    if any(key in text for key in ("children", "infant", "child", "0_14")):
        result.append("0_14")
    if any(key in text for key in ("young_adult", "working_age", "worker", "civilian", "educated")):
        result.extend(("15_24", "25_44", "45_64"))
    return tuple(dict.fromkeys(result)) if result else AGE_BANDS
