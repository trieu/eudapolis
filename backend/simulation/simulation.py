"""City simulation inputs, validation, and forecasting."""

import math
import random
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, TypeGuard

from fastapi import HTTPException
from pydantic import BaseModel, Field, ValidationError, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session, load_only

from backend.config import config
from backend.simulation.forecast import DefaultForecaster
from backend.models.building import Building
from backend.models.city_map import CityMap
from backend.models.demographics_data import DemographicsData
from backend.models.economics_data import EconomicsData
from backend.models.lesson import Lesson
from backend.models.simulation_rule import SimulationRule
from backend.models.weather_data import WeatherData
from backend.services.city_maps import (
    CityMapAnnualRates,
    CityMapBaseDemographics,
    CityMapGeography,
    CityMapGrid,
    CITY_MAP_INITIAL_RESILIENCE_KEY,
    validate_city_map_configuration,
    validate_city_map_geography,
    valid_placement_footprint,
)
from backend.services.economics_catalog import EconomicsSeed
from backend.services.historical_simulation import (
    INFRASTRUCTURE_CATEGORIES,
    HistoricalSimulationEngine,
)
from backend.services.housing import (
    HousingThresholds,
    calculate_housing_metrics,
)
from backend.services.infrastructure import InfrastructureAssessment, validate_penalties
from backend.services.lesson_progression import unlocked_category_scores
from backend.services.simulation_inputs import SimulationInputs
from backend.services.weather_simulation import (
    ResolvedWeatherProfile,
    calculate_weather_effect,
    resolve_weather_profile,
    weather_effect_at_year,
)
from backend.services.world_baseline import load_world_baseline
from backend.simulation.world_model import load_world_model_context
from backend.simulation.world_model_transition import WorldModelTransition
from backend.utils.catalog import building_impact_scale, infrastructure_penalties
from backend.utils.building_footprints import building_footprint_cells
from backend.utils.logging_utils import get_logger

logger = get_logger(__name__)

GRID_WIDTH = config.grid_width
GRID_HEIGHT = config.grid_height
GRID_CELL_SIZE = 1.18
GRID_CAPACITY = GRID_WIDTH * GRID_HEIGHT
CITY_SCORE_TARGET = 80
RESILIENCE_TARGET = 76
SIMULATION_STEP_YEARS = 5
YEARS_PER_DECADE = 10
MIN_DECADES = 1
MAX_DECADES = 10
MIN_SCORE = 0
MAX_SCORE = 100
INITIAL_RESILIENCE = 20
INITIAL_INVESTMENT_INDEX = 100.0
MAX_LESSON_MASTERY_SCORE = 6
BASE_MASTERY_MULTIPLIER = 0.5
CHEBYSHEV_ACCESS_RADIUS = 2
HOUSING_AVAILABILITY_WELLBEING_WEIGHT = 10
HOUSING_SURPLUS_WEALTH_WEIGHT = 20
HOUSING_SHORTAGE_HAPPINESS_WEIGHT = 15
MAX_HOUSING_METRIC_PENALTY = 10
MAX_LESSON_METRIC_EFFECT = 10
BASE_INFRASTRUCTURE_INDEX = 50
INFRASTRUCTURE_CAPACITY_WEIGHT = 50
EDUCATION_ACCESS_CAPACITY_WEIGHT = 100
MIN_DEMOGRAPHIC_GROWTH = -0.2
MAX_DEMOGRAPHIC_GROWTH = 0.3
MAX_PEOPLE_PER_HOME = 100
CRITICAL_METRIC_THRESHOLD = 50
WEATHER_CRITICAL_PENALTY = 10
WEATHER_MODERATE_PENALTY = 5
ECONOMIC_LOW_WEALTH_PENALTY = 5
EVENT_SEVERE_PENALTY = 10
EVENT_SEVERE_THRESHOLD = 35
SEVERE_WEATHER_SEVERITY = 50
MAJOR_ECONOMIC_SEVERITY = 70
SEVERE_POPULATION_SHOCK = 0.1
RAPID_POPULATION_GROWTH = 0.1
UNREST_PENALTY = 10
RESILIENCE_THRIVING_THRESHOLD = 70
RESILIENCE_STABLE_THRESHOLD = 50
RESILIENCE_FRAGILE_THRESHOLD = 35
RESILIENCE_THRIVING_GAIN = 6
RESILIENCE_STABLE_LOSS = -4
RESILIENCE_FRAGILE_LOSS = -15
RESILIENCE_CRITICAL_LOSS = -30
SUMMARY_CITY_METRICS_WEIGHT = 0.5
SUMMARY_RESILIENCE_WEIGHT = 0.3
SUMMARY_MASTERY_WEIGHT = 20
DEFAULT_WEATHER_DISASTER_PROBABILITY = 0.05
BUILDING_IMPACT_SCALE = building_impact_scale()
INFRASTRUCTURE_PENALTIES = infrastructure_penalties()
_BASE_RIVER = [5, 5, 6, 6, 5, 4, 4, 5, 5, 5, 5, 5]
RIVER = _BASE_RIVER + [_BASE_RIVER[-1]] * (GRID_HEIGHT - len(_BASE_RIVER))
CONTENT_UNAVAILABLE_DETAIL = "Game content is not available for this language"
CORE_BUILDINGS = frozenset(
    {"home", "factory", "market", "bridge", "park", "clinic", "hall", "school"}
)
SERVICE_BUILDINGS = ("clinic", "market", "school", "hall")
EMPLOYMENT_BUILDINGS = ("factory", "market")
GREEN_ACCESS_BUILDINGS = ("park", "market")
METRIC_KEYS = ("wellbeing", "wealth", "happiness")
REPORTABLE_EVENT_TYPES = (
    "recession",
    "weather",
    "weather_recovery",
    "unrest",
    "historical",
)


class Placement(BaseModel):
    """Describe one validated building placement on the city grid."""

    x: int = Field(ge=0, lt=30)
    y: int = Field(ge=0, lt=30)
    type: str = Field(min_length=1, max_length=80)


class CityInput(BaseModel):
    """Define the validated city state accepted by the simulation engine."""

    placements: list[Placement] = Field(max_length=900)
    mastery: dict[str, int] = Field(default_factory=dict)
    lesson_path: list[str] = Field(default_factory=list, max_length=21)
    rule_id: int | None = None
    city_map_id: str | None = Field(default=None, max_length=36)

    @model_validator(mode="after")
    def validate_default_grid(self) -> "CityInput":
        """Retain the configured bounds for requests without a map."""
        has_out_of_bounds_placement = any(
            item.x >= GRID_WIDTH or item.y >= GRID_HEIGHT
            for item in self.placements
        )
        if self.city_map_id is None and (
            len(self.placements) > GRID_CAPACITY
            or has_out_of_bounds_placement
        ):
            raise ValueError("Placement is outside the configured grid")
        return self


def rounded(value: float) -> int:
    """Round a simulation value using half-up behavior."""
    return math.floor(value + 0.5)


def _is_finite_number(value: Any) -> TypeGuard[int | float]:
    """Return True when value is a finite int or float and not a boolean."""
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def _weather_event_years(horizon: int) -> list[int]:
    """Return each five-year weather event year in the simulation horizon."""
    return list(
        range(SIMULATION_STEP_YEARS, horizon + 1, SIMULATION_STEP_YEARS)
    )


def _sample_weather_disaster_years(
    opportunity_years: Sequence[int],
    probability: float,
    generator: random.Random | None = None,
) -> list[int]:
    """Apply an independent disaster trial per five-year opportunity."""
    if not _is_finite_number(probability) or not 0 <= probability <= 1:
        raise ValueError(
            "Weather disaster probability must be between 0 and 1"
        )
    random_generator = generator or random.SystemRandom()
    return [
        year
        for year in opportunity_years
        if random_generator.random() < probability
    ]


def _validate_non_baseline_scenarios(
    profiles: Sequence[ Any],
    domain_label: str,
    missing_message: str,
) -> list[Any]:
    """Return non-baseline scenario profiles after validating metadata."""
    eligible = []
    for profile in profiles:
        metadata = profile.metadata_json
        if not isinstance(metadata, dict) or not isinstance(
            metadata.get("scenario_type"), str
        ):
            raise HTTPException(
                503,
                f"{domain_label} scenario metadata is invalid: {profile.name}",
            )
        if metadata["scenario_type"] != "baseline":
            eligible.append(profile)
    if not eligible:
        raise HTTPException(503, missing_message)
    return eligible


def _choose_demographic_event(
    profiles: Sequence[DemographicsData],
) -> DemographicsData:
    """Select one non-baseline demographic scenario profile at random."""
    eligible = _validate_non_baseline_scenarios(
        profiles,
        "Demographic",
        "No demographic event profiles are available",
    )
    return random.SystemRandom().choice(eligible)


def _choose_economic_event(
    profiles: Sequence[EconomicsData],
) -> EconomicsData:
    """Select one non-baseline economic scenario profile at random."""
    eligible = _validate_non_baseline_scenarios(
        profiles,
        "Economic",
        "No economic event profiles are available",
    )
    return random.SystemRandom().choice(eligible)


def _validate_weather_hazard_family(profile: WeatherData) -> str:
    """Return the validated hazard family for a weather profile."""
    if not isinstance(profile.metadata_json, dict):
        raise HTTPException(
            503, f"Weather metadata is invalid: {profile.name}"
        )
    family = profile.metadata_json.get("hazard_family")
    if not isinstance(family, str) or not family:
        raise HTTPException(
            503, f"Weather hazard family is invalid: {profile.name}"
        )
    return family


def _choose_weather_from_groups(
    grouped_profiles: Mapping[str, Sequence[WeatherData]],
    previous_type: str | None,
    missing_profiles_message: str,
) -> WeatherData:
    """Choose a profile by weather type while avoiding the previous type."""
    if not grouped_profiles:
        raise HTTPException(503, missing_profiles_message)
    available_types = sorted(grouped_profiles)
    if (
        len(available_types) > 1
        and previous_type is not None
        and previous_type in grouped_profiles
    ):
        available_types.remove(previous_type)
    generator = random.SystemRandom()
    selected_type = generator.choice(available_types)
    return generator.choice(grouped_profiles[selected_type])


def _choose_weather_profile(
    profiles: Sequence[WeatherData],
    previous_type: str | None,
) -> WeatherData:
    """Choose a non-reference weather type, then a profile of that type."""
    grouped: dict[str, list[WeatherData]] = {}
    for profile in profiles:
        family = _validate_weather_hazard_family(profile)
        if family != "reference":
            grouped.setdefault(profile.weather_type, []).append(profile)
    return _choose_weather_from_groups(
        grouped,
        previous_type,
        "No weather scenario profiles are available",
    )


def _choose_city_weather_profile(
    profiles: Sequence[WeatherData],
    previous_type: str | None,
    popular_conditions: Mapping[str, str],
) -> WeatherData:
    """Choose from the city's configured WeatherData profile names."""
    profiles_by_name = {profile.name: profile for profile in profiles}
    grouped: dict[str, list[WeatherData]] = {}
    for profile_name in dict.fromkeys(popular_conditions.values()):
        profile = profiles_by_name.get(profile_name)
        if profile is None:
            raise HTTPException(
                503, f"City weather profile is unavailable: {profile_name}"
            )
        family = _validate_weather_hazard_family(profile)
        if family != "reference":
            grouped.setdefault(profile.weather_type, []).append(profile)
    return _choose_weather_from_groups(
        grouped,
        previous_type,
        "No popular city weather profiles are available",
    )


def _choose_disaster_weather_profile(
    profiles: Sequence[WeatherData],
    previous_type: str | None,
    popular_conditions: Mapping[str, str] | None,
) -> WeatherData:
    """Choose a city-eligible hazard profile, excluding neutral weather."""
    popular_names = (
        set(popular_conditions.values()) if popular_conditions else None
    )
    grouped: dict[str, list[WeatherData]] = {}
    for profile in profiles:
        if popular_names is not None and profile.name not in popular_names:
            continue
        family = _validate_weather_hazard_family(profile)
        if family in {"reference", "benign_weather"}:
            continue
        grouped.setdefault(profile.weather_type, []).append(profile)
    return _choose_weather_from_groups(
        grouped,
        previous_type,
        "No disaster weather profiles are available",
    )


@dataclass(frozen=True, slots=True)
class _StaticCityMetrics:
    """Cache metric inputs that depend only on the fixed city layout."""

    pollution_ratio: float
    green_ratio: float
    employment_capacity: float
    service_capacities: Mapping[str, float]
    lesson_effects: Mapping[str, float]
    isolation: float
    custom_buildings: tuple[str, ...]


@dataclass(slots=True)
class _TimelineState:
    """Mutable state shared by the annual simulation and stage reporting."""

    initial_population: float
    horizon: int
    historical_engine: HistoricalSimulationEngine
    scheduled_weather: Mapping[int, WeatherData]
    scheduled_weather_events: Mapping[int, WeatherData]
    active_annual_inputs: dict[str, float]
    active_household_size: float
    resilience: int
    world_model: WorldModelTransition
    results: list[dict[str, Any]] = field(default_factory=list)
    active_weather: list[tuple[int, dict[str, Any]]] = field(
        default_factory=list
    )
    pending_weather_events: list[dict[str, Any]] = field(default_factory=list)
    pending_weather_penalty: int = 0
    pending_historical_penalty: int = 0
    pending_resilience_impacts: list[dict[str, Any]] = field(default_factory=list)
    weather_occurred: bool = False
    collapse_year: int = 0
    stage_inputs: dict[str, float] = field(default_factory=dict)
    stage_forecast: dict[str, dict[str, float]] | None = None
    demographic_scenario: DemographicsData | None = None


@dataclass(frozen=True, slots=True)
class _AnnualStepContext:
    """Data produced by one annual transition for weather and stage scoring."""

    current_year: int
    stage_year: int
    annual_state: dict[str, Any]
    population_scale: float
    metrics: dict[str, Any] = field(default_factory=dict)
    weather_effect: dict[str, float] = field(default_factory=dict)


@dataclass(slots=True)
class _TimelineStageOutcome:
    """Scores and events accumulated for one five-year report."""

    wellbeing: int | float
    wealth: int | float
    happiness: int | float
    events: list[dict[str, Any]]
    historical_events: list[dict[str, Any]]
    penalty: int
    resilience_impacts: list[dict[str, Any]] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class CityMetricsConfig:
    """Validated layout, catalog, and demographic inputs for city metrics."""

    city: CityInput
    buildings: Mapping[str, Building]
    lessons: Mapping[str, Lesson]
    demographics: DemographicsData
    parameters: Mapping[str, Any]
    base_population: int | None
    base_housing_units: int
    average_household_size: float
    housing_thresholds: HousingThresholds
    river: list[int]
    counts: Counter[str]
    unlocked_categories: Mapping[str, int]


class CityMetricsCalculator:
    """Calculate city metrics and isolate layout-dependent calculations.

    The calculator owns the mutable market conditions used while a timeline
    advances. Layout-derived values are cached, while population and economic
    values are recomputed for each requested growth state.
    """

    def __init__(
        self,
        metrics_config: CityMetricsConfig | CityInput,
        **legacy_kwargs: Any,
    ) -> None:
        """Initialize layout state, housing stock, and market conditions."""
        resolved = (
            metrics_config
            if isinstance(metrics_config, CityMetricsConfig)
            else CityMetricsConfig(city=metrics_config, **legacy_kwargs)
        )
        self.city = resolved.city
        self.buildings = resolved.buildings
        self.lessons = resolved.lessons
        self.demographics = resolved.demographics
        self.parameters = resolved.parameters
        self.base_population = resolved.base_population
        self.average_household_size = resolved.average_household_size
        self._initial_average_household_size = resolved.average_household_size
        self.investment_index = INITIAL_INVESTMENT_INDEX
        self.housing_thresholds = resolved.housing_thresholds
        self.river = resolved.river
        self.counts = resolved.counts
        self.unlocked_categories = resolved.unlocked_categories
        self._resident_multipliers = {
            key: building.metadata_json.get(
                "residentMultiplier", 1 if key == "home" else 0
            )
            for key, building in self.buildings.items()
        }
        self._residential_buildings = sum(
            count
            for key, count in self.counts.items()
            if self.residents_multiplier(key) > 0
        )
        self._placed_housing_units = sum(
            count * self.residents_multiplier(key)
            for key, count in self.counts.items()
        )
        self._housing_units = (
            resolved.base_housing_units + self._placed_housing_units
        )
        self.has_residential_building = self._residential_buildings > 0
        self._static_metrics: _StaticCityMetrics | None = None
        self.infrastructure = InfrastructureAssessment(
            self.buildings,
            self.city.placements,
            self.counts,
            self.river,
            self.effective_capacity,
            validate_penalties(
                self.parameters.get("infrastructure_penalties", INFRASTRUCTURE_PENALTIES)
            ),
        )

    @property
    def housing_units(self) -> float:
        """Return map housing stock plus placed residential units."""
        return self._housing_units

    @property
    def initial_population(self) -> float:
        """Return map population, or the legacy capacity-based estimate."""
        if self.base_population is not None:
            return float(self.base_population)
        return self.demographics.people_per_home * self._housing_units

    @property
    def housing_capacity(self) -> float:
        """Return residential unit capacity expressed in people."""
        return self._housing_units * self.average_household_size

    def set_market_conditions(
        self, average_household_size: float, investment_index: float
    ) -> None:
        """Update household assumptions and economic conditions."""
        if (
            not _is_finite_number(average_household_size)
            or average_household_size <= 0
            or not _is_finite_number(investment_index)
            or investment_index < 0
        ):
            raise HTTPException(
                503, "Housing market inputs are outside supported bounds"
            )
        self.average_household_size = float(average_household_size)
        self.investment_index = float(investment_index)

    def reset_market_conditions(self) -> None:
        """Restore the initial market assumptions after a timeline run."""
        self.set_market_conditions(
            self._initial_average_household_size, INITIAL_INVESTMENT_INDEX
        )

    def mastery(self, building: str) -> float:
        """Return the lesson-based mastery multiplier for a building."""
        unlock = self.buildings[building].metadata_json["unlockLesson"]
        if unlock == -1:
            return 1.0
        category = self.buildings[building].metadata_json.get("category")
        if (
            not isinstance(category, str)
            or category not in self.unlocked_categories
        ):
            raise HTTPException(
                503, "Building category is unavailable for mastery"
            )
        return (
            BASE_MASTERY_MULTIPLIER
            + self.unlocked_categories[category] / MAX_LESSON_MASTERY_SCORE
        )

    def impact(self, building: str, metric: str) -> float:
        """Return a building's configured impact for one metric."""
        return self.buildings[building].impact_scores[metric]

    def residents_multiplier(self, building: str) -> float:
        """Return the population multiplier for a building."""
        return self._resident_multipliers[building]

    def effective_capacity(self, building: str) -> float:
        """Return capacity contributed by placed buildings after mastery."""
        count = self.counts[building]
        if not count:
            return 0.0
        capacity = self.buildings[building].metadata_json.get("capacity", 0)
        if not _is_finite_number(capacity) or capacity < 0:
            raise HTTPException(
                503, f"Building capacity is invalid: {building}"
            )
        return count * capacity * self.mastery(building)

    def metrics(self, growth: float = 1) -> dict[str, Any]:
        """Calculate city population and wellbeing metrics."""
        if not _is_finite_number(growth) or growth < 0:
            raise HTTPException(
                422, "Population growth scale must be finite and non-negative"
            )
        population = rounded(self.initial_population * growth)
        housing = calculate_housing_metrics(
            population=population,
            housing_units=self._housing_units,
            average_household_size=self.average_household_size,
            residential_buildings=self._residential_buildings,
            investment_index=self.investment_index,
            thresholds=self.housing_thresholds,
        )
        infrastructure = self.infrastructure.assess(population, housing)
        if not population:
            return {"pop": 0, "wb": 0, "we": 0, "ha": 0, "housing": housing,
                    "infrastructure": infrastructure}
        if not self.counts:
            return {
                "pop": population,
                "wb": 0,
                "we": 0,
                "ha": 0,
                "housing": housing,
                "infrastructure": infrastructure,
            }

        static = self._get_static_metrics()
        values = self._compute_raw_metric_scores(population, housing, static)
        for metric, penalty in infrastructure["penalties"].items():
            values[metric] -= penalty
        return {
            "pop": population,
            "wb": self._clamp_metric_score(values["wellbeing"]),
            "we": self._clamp_metric_score(values["wealth"]),
            "ha": self._clamp_metric_score(values["happiness"]),
            "housing": housing,
            "infrastructure": infrastructure,
        }

    def _compute_raw_metric_scores(
        self,
        population: int,
        housing: Mapping[str, Any],
        static: _StaticCityMetrics,
    ) -> dict[str, float]:
        """Compute un-clamped wellbeing, wealth, and happiness scores."""
        clinic_coverage = min(
            1.0, static.service_capacities["clinic"] / population
        )
        market_coverage = min(
            1.0, static.service_capacities["market"] / population
        )
        school_coverage = min(
            1.0, static.service_capacities["school"] / population
        )
        hall_coverage = min(
            1.0, static.service_capacities["hall"] / population
        )
        employment = min(1.0, static.employment_capacity / population)

        values = {
            "wellbeing": (
                self.impact("clinic", "wellbeing") * clinic_coverage
                + self.impact("park", "wellbeing") * static.green_ratio
                + self.impact("factory", "wellbeing") * static.pollution_ratio
            ),
            "wealth": (
                self.impact("factory", "wealth") * employment
                + self.impact("school", "wealth") * school_coverage
                + self.impact("market", "wealth") * market_coverage
            ),
            "happiness": (
                self.impact("park", "happiness") * static.green_ratio
                + self.impact("hall", "happiness") * hall_coverage
                + self.impact("factory", "happiness") * static.pollution_ratio
                + self.impact("market", "happiness") * market_coverage
                - static.isolation
            ),
        }
        self._apply_housing_and_custom_effects(values, housing, static)
        return values

    def _apply_housing_and_custom_effects(
        self,
        values: dict[str, float],
        housing: Mapping[str, Any],
        static: _StaticCityMetrics,
    ) -> None:
        """Apply housing, lesson, and custom-building effects to scores."""
        housing_shortage = max(0.0, 1 - housing["housing_availability_rate"])
        housing_surplus = max(
            0.0,
            housing["housing_supply_demand_ratio"]
            - self.housing_thresholds.healthy_supply_demand_max,
        )
        if self._residential_buildings:
            values["wellbeing"] += (
                HOUSING_AVAILABILITY_WELLBEING_WEIGHT
                * housing["housing_availability_rate"]
            )
        values["wealth"] -= min(
            MAX_HOUSING_METRIC_PENALTY,
            housing_surplus * HOUSING_SURPLUS_WEALTH_WEIGHT,
        )
        values["happiness"] -= min(
            MAX_HOUSING_METRIC_PENALTY,
            housing_shortage * HOUSING_SHORTAGE_HAPPINESS_WEIGHT,
        )
        for metric, effect in static.lesson_effects.items():
            values[metric] += max(
                -MAX_LESSON_METRIC_EFFECT,
                min(MAX_LESSON_METRIC_EFFECT, effect),
            )
        for key in static.custom_buildings:
            building_weight = (
                self.counts[key] * self.mastery(key) * BUILDING_IMPACT_SCALE
            )
            for metric in values:
                values[metric] += building_weight * self.impact(key, metric)

    @staticmethod
    def _clamp_metric_score(value: float) -> int:
        """Clamp and round a city metric score to the 0..100 scale."""
        return max(MIN_SCORE, min(MAX_SCORE, rounded(value)))

    def _get_static_metrics(self) -> _StaticCityMetrics:
        """Build the unchanged-layout metrics once on first populated step."""
        if self._static_metrics is not None:
            return self._static_metrics

        placements = self.city.placements
        pollution_ratio, green_ratio = self._residential_access_ratios(
            placements
        )
        service_capacities = {
            kind: self.effective_capacity(kind) for kind in SERVICE_BUILDINGS
        }
        lesson_effects = self._lesson_effects()

        has_left_bank = any(
            item.type != "bridge" and item.x < self.river[item.y]
            for item in placements
        )
        has_right_bank = any(
            item.type != "bridge" and item.x > self.river[item.y]
            for item in placements
        )
        isolation = (
            self.impact("bridge", "happiness")
            if has_left_bank and has_right_bank and not self.counts["bridge"]
            else 0.0
        )
        self._static_metrics = _StaticCityMetrics(
            pollution_ratio=pollution_ratio,
            green_ratio=green_ratio,
            employment_capacity=sum(
                self.effective_capacity(kind) for kind in EMPLOYMENT_BUILDINGS
            ),
            service_capacities=service_capacities,
            lesson_effects=lesson_effects,
            isolation=isolation,
            custom_buildings=tuple(self.counts.keys() - CORE_BUILDINGS),
        )
        return self._static_metrics

    def _residential_access_ratios(
        self,
        placements: Sequence[Placement],
    ) -> tuple[float, float]:
        """Calculate factory exposure and nearby green access for homes."""
        if not self._placed_housing_units:
            return 0.0, 0.0

        placement_indexes = {
            (placement.x, placement.y): index
            for index, placement in enumerate(placements)
        }
        pollution = 0.0
        green = 0.0
        homes = [
            placement
            for placement in placements
            if self.residents_multiplier(placement.type) > 0
        ]
        for home in homes:
            # Limit lookups to the Chebyshev radius and preserve order.
            nearby_indexes = sorted(
                index
                for x in range(
                    max(0, home.x - CHEBYSHEV_ACCESS_RADIUS),
                    home.x + CHEBYSHEV_ACCESS_RADIUS + 1,
                )
                for y in range(
                    max(0, home.y - CHEBYSHEV_ACCESS_RADIUS),
                    home.y + CHEBYSHEV_ACCESS_RADIUS + 1,
                )
                if (index := placement_indexes.get((x, y))) is not None
            )
            near_green = False
            home_residents = self.residents_multiplier(home.type)
            for index in nearby_indexes:
                other = placements[index]
                distance = max(abs(other.x - home.x), abs(other.y - home.y))
                if other.type == "factory":
                    pollution += home_residents / max(distance, 1)
                if other.type in GREEN_ACCESS_BUILDINGS:
                    near_green = True
            green += near_green * home_residents

        normalizer = (
            self._placed_housing_units
            * self.parameters["pollution_normalizer"]
        )
        pollution_ratio = min(1.0, pollution / max(normalizer, 1))
        return pollution_ratio, green / self._placed_housing_units

    def _lesson_effects(self) -> dict[str, float]:
        """Sum lesson effects for categories represented in the placed city."""
        lesson_effects = {metric: 0.0 for metric in METRIC_KEYS}
        placed_categories = {
            self.buildings[key].metadata_json["category"]
            for key, count in self.counts.items()
            if count
            and isinstance(
                self.buildings[key].metadata_json.get("category"), str
            )
        }
        lesson_scale = self.parameters["lesson_impact_scale"]
        for key, score in self.city.mastery.items():
            category = key.split("-", 1)[0]
            if category not in placed_categories:
                continue
            for metric in lesson_effects:
                lesson_effects[metric] += (
                    self.lessons[key].impact_scores[metric]
                    * score
                    / MAX_LESSON_MASTERY_SCORE
                    * lesson_scale
                )
        return lesson_effects


@dataclass(frozen=True, slots=True)
class _WeatherPlan:
    """Capture scheduled weather profiles and the subset that become events."""

    years: tuple[int, ...]
    scheduled: tuple[tuple[int, WeatherData], ...]
    event_years: tuple[int, ...]
    events: tuple[tuple[int, WeatherData], ...]

    @property
    def scheduled_by_year(self) -> dict[int, WeatherData]:
        """Return scheduled weather profiles keyed by simulation year."""
        return dict(self.scheduled)

    @property
    def events_by_year(self) -> dict[int, WeatherData]:
        """Return actual weather events keyed by simulation year."""
        return dict(self.events)


@dataclass(frozen=True, slots=True)
class _SimulationScenarioPlanner:
    """Plan five-year scenarios and resolve optional hybrid forecasts.

    This object has no database or engine state. It only transforms the
    catalogs and map preferences supplied by ``CitySimulation`` into plans
    that the timeline can execute.
    """

    demographic_catalog: Sequence[DemographicsData]
    economic_catalog: Sequence[EconomicsData]
    weather_catalog: Sequence[WeatherData]
    popular_weather_conditions: Mapping[str, str]
    weather_disaster_probability: float
    forecaster: DefaultForecaster | None

    def plan_scenarios(
        self, horizon: int
    ) -> list[tuple[int, DemographicsData, EconomicsData]]:
        """Select and validate demographic and economic scenarios per stage."""
        plan = []
        for event_year in _weather_event_years(horizon):
            demographic = _choose_demographic_event(self.demographic_catalog)
            economic = _choose_economic_event(self.economic_catalog)
            self._validate_demographic_scenario(demographic)
            self._validate_economic_scenario(economic)
            plan.append((event_year, demographic, economic))
        return plan

    @staticmethod
    def _validate_demographic_scenario(demographic: DemographicsData) -> None:
        """Verify that a selected demographic profile is within bounds."""
        if (
            not math.isfinite(demographic.growth_per_decade)
            or not (
                MIN_DEMOGRAPHIC_GROWTH
                <= demographic.growth_per_decade
                <= MAX_DEMOGRAPHIC_GROWTH
            )
            or not math.isfinite(demographic.people_per_home)
            or not 0 < demographic.people_per_home <= MAX_PEOPLE_PER_HOME
        ):
            raise HTTPException(
                503,
                f"Demographic scenario {demographic.name} "
                "is outside supported bounds",
            )

    @staticmethod
    def _validate_economic_scenario(economic: EconomicsData) -> None:
        """Verify that a selected economic profile matches the v3 schema."""
        try:
            EconomicsSeed.model_validate({
                "name": economic.name,
                "recession_severity": economic.recession_severity,
                "metadata_json": economic.metadata_json,
            })
        except ValidationError as error:
            raise HTTPException(
                503,
                f"Economic scenario {economic.name} "
                "does not match the v3 catalog schema",
            ) from error

    def plan_weather(self, horizon: int) -> _WeatherPlan:
        """Select weather profiles and sample those that become disasters."""
        weather_years = _weather_event_years(horizon)
        weather_plan: list[tuple[int, WeatherData]] = []
        previous_weather_type: str | None = None
        for event_year in weather_years:
            if self.popular_weather_conditions:
                profile = _choose_city_weather_profile(
                    self.weather_catalog,
                    previous_weather_type,
                    self.popular_weather_conditions,
                )
            else:
                profile = _choose_weather_profile(
                    self.weather_catalog,
                    previous_weather_type,
                )
            weather_plan.append((event_year, profile))
            previous_weather_type = profile.weather_type

        scheduled_weather = dict(weather_plan)
        weather_event_years = _sample_weather_disaster_years(
            weather_years,
            self.weather_disaster_probability,
        )
        weather_event_plan: list[tuple[int, WeatherData]] = []
        previous_disaster_type: str | None = None
        for event_year in weather_event_years:
            stage_profile = scheduled_weather[event_year]
            hazard_family = stage_profile.metadata_json.get("hazard_family")
            disaster_profile = (
                _choose_disaster_weather_profile(
                    self.weather_catalog,
                    previous_disaster_type,
                    self.popular_weather_conditions,
                )
                if hazard_family in {"reference", "benign_weather"}
                else stage_profile
            )
            weather_event_plan.append((event_year, disaster_profile))
            previous_disaster_type = disaster_profile.weather_type

        return _WeatherPlan(
            years=tuple(weather_years),
            scheduled=tuple(weather_plan),
            event_years=tuple(weather_event_years),
            events=tuple(weather_event_plan),
        )

    def forecast_stage(
        self,
        year: int,
        scheduled_weather: Mapping[int, WeatherData],
        scenario_plan: Sequence[tuple[int, DemographicsData, EconomicsData]],
    ) -> tuple[
        DemographicsData,
        EconomicsData,
        dict[str, float],
        dict[str, dict[str, float]] | None,
    ]:
        """Resolve one stage's scenarios and optional forecast values."""
        _, demographic, economic = scenario_plan[
            year // SIMULATION_STEP_YEARS - 1
        ]
        weather = scheduled_weather[year]
        stage_inputs = {
            "growth": demographic.growth_per_decade,
            "weather": weather.severity,
            "recession": economic.recession_severity,
        }
        stage_forecast = None
        if self.forecaster:
            forecast_horizon = math.ceil(year / YEARS_PER_DECADE)
            stage_forecast = self.forecaster.predict(
                stage_inputs["weather"],
                stage_inputs["recession"],
                stage_inputs["growth"],
                forecast_horizon,
            )
            stage_inputs = {
                "growth": stage_forecast["growth_per_decade"]["p50"],
                "weather": stage_forecast["weather_severity"]["p50"],
                "recession": stage_forecast["recession_severity"]["p50"],
            }
        return demographic, economic, stage_inputs, stage_forecast


class CitySimulation:
    """Orchestrate validation, planning, execution, and reporting for a city.

    Database access and engine-owned state stay in this application service.
    Scenario planning is delegated to ``_SimulationScenarioPlanner`` and metric
    formulas are delegated to ``CityMetricsCalculator``.
    """

    def __init__(
        self,
        db: Session,
        city: CityInput,
        grid: CityMapGrid | None = None,
        input_provider: Callable[[Session], SimulationInputs] | None = None,
        profile_id: str | None = None,
        load_world_model: bool = True,
    ) -> None:
        """Load and validate simulation inputs for a city."""
        self.city = city
        self.profile_id = profile_id
        self.load_world_model = load_world_model
        self.rule = self._load_rule(db, city.rule_id)
        if self.rule.engine_type not in {"deterministic", "hybrid"}:
            raise HTTPException(422, "Simulation engine type is not supported")

        self.forecaster = (
            DefaultForecaster(self.rule.agent_config.get("model", {}))
            if self.rule.engine_type == "hybrid"
            else None
        )
        inputs = input_provider(db) if input_provider else None
        self._load_simulation_data(db, inputs)
        self._load_city_map_configuration(db, city.city_map_id)
        self._validate_rule_parameters(inputs is not None)
        self._configure_city_layout(db, city, grid)
        self.forecasts: list[dict[str, Any]] = []
        logger.info(
            "Initialized city simulation rule_id=%s engine=%s placements=%d",
            self.rule.id,
            self.rule.engine_type,
            len(city.placements),
        )

    @staticmethod
    def _load_rule(db: Session, rule_id: int | None) -> SimulationRule:
        """Load the selected rule or the newest active rule."""
        query = select(SimulationRule)
        if rule_id is None:
            query = query.where(SimulationRule.active.is_(True)).order_by(
                SimulationRule.id.desc()
            )
        else:
            query = query.where(SimulationRule.id == rule_id)
        rule = db.scalars(query).first()
        if rule is None:
            raise HTTPException(404, "Simulation rule not found")
        return rule

    def _load_simulation_data(
        self,
        db: Session,
        inputs: SimulationInputs | None,
    ) -> None:
        """Load the selected inputs and ordered catalogs used during a run."""
        weather = (
            inputs.weather
            if inputs
            else db.get(WeatherData, self.rule.weather_data_id)
        )
        economics = (
            inputs.economics
            if inputs
            else db.get(EconomicsData, self.rule.economics_data_id)
        )
        demographics = (
            inputs.demographics
            if inputs
            else db.get(DemographicsData, self.rule.demographics_data_id)
        )
        if weather is None or economics is None or demographics is None:
            raise HTTPException(
                500, "Simulation rule references missing input data"
            )
        self.weather: WeatherData = weather
        self.economics: EconomicsData = economics
        self.demographics: DemographicsData = demographics
        self._load_simulation_catalogs(db)

    def _load_simulation_catalogs(self, db: Session) -> None:
        """Load ordered weather, economic, and demographic catalogs."""
        self.weather_catalog = list(
            db.scalars(
                select(WeatherData).order_by(
                    WeatherData.weather_type,
                    WeatherData.severity,
                    WeatherData.id,
                )
            )
        )
        self.weather_profiles = [
            profile
            for profile in self.weather_catalog
            if profile.weather_type == self.weather.weather_type
        ]
        self.economic_catalog = list(
            db.scalars(select(EconomicsData).order_by(EconomicsData.id))
        )
        self.baseline_economics = db.scalars(
            select(EconomicsData).where(EconomicsData.name == "baseline")
        ).first()
        self.demographic_catalog = list(
            db.scalars(select(DemographicsData).order_by(DemographicsData.id))
        )

    def _load_city_map_configuration(
        self, db: Session, city_map_id: str | None
    ) -> None:
        """Load map demographics and validate preferred weather profiles."""
        self.city_map = db.get(CityMap, city_map_id) if city_map_id else None
        if city_map_id and self.city_map is None:
            raise HTTPException(404, "City map not found")
        self.world_baseline = None
        if self.city_map is None:
            self.initial_resilience = INITIAL_RESILIENCE
            self.base_demographics: CityMapBaseDemographics | None = None
            self.city_annual_rates: CityMapAnnualRates | None = None
            self.housing_thresholds = HousingThresholds()
            self.geography: CityMapGeography | None = None
            self.popular_weather_conditions: dict[str, str] = {}
            self.world_model_context = load_world_model_context(
                db,
                map_id=None,
                profile_id=self.profile_id,
            )
            self.simulation_base_year = 0
            return

        self.initial_resilience = INITIAL_RESILIENCE
        metadata = self.city_map.metadata_json
        if isinstance(metadata, dict) and CITY_MAP_INITIAL_RESILIENCE_KEY in metadata:
            initial_resilience = metadata[CITY_MAP_INITIAL_RESILIENCE_KEY]
            if (
                type(initial_resilience) is not int
                or not 1 <= initial_resilience <= 30
            ):
                raise HTTPException(503, "City map initial resilience is invalid")
            self.initial_resilience = initial_resilience

        (
            self.base_demographics,
            self.city_annual_rates,
            self.housing_thresholds,
        ) = validate_city_map_configuration(self.city_map)
        try:
            self.world_baseline = load_world_baseline(db, self.city_map)
            self.base_demographics = CityMapBaseDemographics.model_validate({
                **self.base_demographics.model_dump(),
                "base_housing_units": self.world_baseline.infrastructure["base_housing_units"],
            })
        except (ValueError, KeyError) as error:
            raise HTTPException(503, "World Model baseline is invalid") from error
        self.world_model_context = load_world_model_context(
            db,
            map_id=self.city_map.id if self.load_world_model else None,
            profile_id=self.profile_id,
        )
        self.simulation_base_year = (
            self.world_model_context.world_state.simulation_year
            if self.world_model_context.world_state is not None
            else self.city_map.base_year
        )
        self.geography = validate_city_map_geography(self.city_map)
        self.popular_weather_conditions = (
            self._validate_popular_weather_conditions(
                self.city_map.popular_weather_conditions
            )
        )

    def _validate_popular_weather_conditions(
        self,
        raw_conditions: Any,
    ) -> dict[str, str]:
        """Validate map weather condition mappings against the catalog."""
        popular_conditions = {} if raw_conditions is None else raw_conditions
        if not isinstance(popular_conditions, dict) or any(
            not isinstance(label, str)
            or not label.strip()
            or not isinstance(profile_name, str)
            or not profile_name.strip()
            for label, profile_name in popular_conditions.items()
        ):
            raise HTTPException(
                503, "City map popular weather conditions are invalid"
            )

        known_weather_names = {
            profile.name for profile in self.weather_catalog
        }
        unknown_weather_names = (
            set(popular_conditions.values()) - known_weather_names
        )
        if unknown_weather_names:
            unknown_list = ", ".join(sorted(unknown_weather_names))
            raise HTTPException(
                503,
                "City map references unknown WeatherData names: "
                + unknown_list,
            )

        eligible_profiles = (
            profile
            for profile in self.weather_catalog
            if profile.name in popular_conditions.values()
        )
        has_disaster_profile = False
        for profile in eligible_profiles:
            family = _validate_weather_hazard_family(profile)
            if family not in {"reference", "benign_weather"}:
                has_disaster_profile = True
        if popular_conditions and not has_disaster_profile:
            raise HTTPException(
                503,
                "City map popular weather conditions "
                "do not include a hazard profile",
            )
        return dict(popular_conditions)

    def _validate_rule_parameters(self, has_selected_inputs: bool) -> None:
        """Validate simulation rule and selected input values."""
        self.inputs = SimulationInputs(
            demographics=self.demographics,
            economics=self.economics,
            weather=self.weather,
        )
        self.p = self.rule.hyperparameters
        if not isinstance(self.p, dict):
            raise HTTPException(
                422, "Simulation hyperparameters must be an object"
            )
        decades = self.p.get("decades")
        if (
            not isinstance(decades, int)
            or isinstance(decades, bool)
            or not MIN_DECADES <= decades <= MAX_DECADES
        ):
            raise HTTPException(
                422, "Simulation horizon must be between 1 and 10 decades"
            )

        probability = self.p.get(
            "weather_disaster_probability",
            DEFAULT_WEATHER_DISASTER_PROBABILITY,
        )
        if not _is_finite_number(probability) or not 0 <= probability <= 1:
            raise HTTPException(
                422, "Weather disaster probability must be between 0 and 1"
            )
        self.weather_disaster_probability = float(probability)

        self._validate_selected_scenario_bounds(has_selected_inputs)
        self.weather_profile: ResolvedWeatherProfile = resolve_weather_profile(
            self.weather_profiles,
            self.weather.weather_type,
            self.weather.severity,
        )
        self._validate_hyperparameter_bounds(decades)

    def _validate_selected_scenario_bounds(
        self, has_selected_inputs: bool
    ) -> None:
        """Verify initial economic and demographic records are in bounds."""
        if (
            not math.isfinite(self.economics.recession_severity)
            or not MIN_SCORE <= self.economics.recession_severity <= MAX_SCORE
            or not math.isfinite(self.demographics.growth_per_decade)
            or not (
                MIN_DEMOGRAPHIC_GROWTH
                <= self.demographics.growth_per_decade
                <= MAX_DEMOGRAPHIC_GROWTH
            )
            or not math.isfinite(self.demographics.people_per_home)
            or not 0 < self.demographics.people_per_home <= MAX_PEOPLE_PER_HOME
        ):
            status_code = 503 if has_selected_inputs else 422
            raise HTTPException(
                status_code, "Simulation data is outside supported bounds"
            )

    def _validate_hyperparameter_bounds(self, decades: int) -> None:
        """Verify weather resilience, unrest, lesson, and pollution bounds."""
        resilience_cap = self.p.get("weather_resilience_cap")
        if (
            not _is_finite_number(resilience_cap)
            or not 0 <= resilience_cap <= 1
        ):
            raise HTTPException(
                422, "Weather resilience cap is outside supported bounds"
            )
        self.weather_resilience_cap = float(resilience_cap)

        unrest_year = self.p.get("unrest_year")
        if (
            not isinstance(unrest_year, int)
            or isinstance(unrest_year, bool)
            or not 1 <= unrest_year <= decades * YEARS_PER_DECADE
            or unrest_year % YEARS_PER_DECADE
        ):
            raise HTTPException(
                422,
                "Unrest year is outside the simulation horizon",
            )
        for key in ("unrest_threshold", "unrest_loss"):
            value = self.p.get(key)
            if (
                not _is_finite_number(value)
                or not MIN_SCORE <= value <= MAX_SCORE
            ):
                label = key.replace("_", " ").capitalize()
                raise HTTPException(
                    422,
                    f"{label} is outside supported bounds",
                )
        lesson_scale = self.p.get("lesson_impact_scale")
        if not _is_finite_number(lesson_scale) or lesson_scale < 0:
            raise HTTPException(
                422, "Lesson impact scale must be finite and non-negative"
            )
        pollution_normalizer = self.p.get("pollution_normalizer")
        if (
            not _is_finite_number(pollution_normalizer)
            or pollution_normalizer <= 0
        ):
            raise HTTPException(
                422,
                "Pollution normalizer must be finite and greater than 0",
            )

    def _configure_city_layout(
        self,
        db: Session,
        city: CityInput,
        grid: CityMapGrid | None,
    ) -> None:
        """Load building and lesson data and validate the submitted layout."""
        self.buildings = {
            building.key: building for building in db.scalars(select(Building))
        }
        lesson_keys = set(city.mastery) | set(city.lesson_path)
        self.lessons = {
            lesson.key: lesson
            for lesson in db.scalars(
                select(Lesson).options(load_only(
                    Lesson.key, Lesson.difficulty, Lesson.metadata_json, Lesson.impact_scores
                )).where(
                    Lesson.language_code == "en",
                    Lesson.status == "published",
                    Lesson.key.in_(lesson_keys),
                )
            )
        }
        self.river = grid.river if grid else RIVER
        self._validate_placements_and_mastery(city, grid)

        self.counts = Counter(placement.type for placement in city.placements)
        self.unlocked_categories = unlocked_category_scores(
            city.lesson_path, city.mastery, self.lessons
        )
        self._validate_building_unlocks(city)
        self.metrics_calculator = self._create_metrics_calculator(city)

    def _validate_placements_and_mastery(
        self,
        city: CityInput,
        grid: CityMapGrid | None,
    ) -> None:
        """Validate placement coordinates, terrain, and mastery bounds."""
        width, height = (
            (grid.width, grid.height) if grid else (GRID_WIDTH, GRID_HEIGHT)
        )
        protected = (
            {(area.x, area.y) for area in grid.natural_areas}
            if grid
            else set()
        )
        if len(city.placements) > width * height:
            raise HTTPException(422, "Too many placements for this map")

        occupied: set[tuple[int, int]] = set()
        for placement in city.placements:
            if placement.type not in self.buildings:
                raise HTTPException(
                    422, f"Unknown building: {placement.type}"
                )
            cells = building_footprint_cells(
                placement.type, placement.x, placement.y, self.river
            )
            if not valid_placement_footprint(
                cells, placement.type, width, height, self.river, protected, occupied
            ):
                raise HTTPException(
                    422, "Duplicate placement or invalid terrain"
                )
            occupied.update(cells)

        if any(
            key not in self.lessons
            or score < 0
            or score > MAX_LESSON_MASTERY_SCORE
            for key, score in city.mastery.items()
        ):
            raise HTTPException(422, "Invalid lesson mastery")

    def _create_metrics_calculator(
        self, city: CityInput
    ) -> CityMetricsCalculator:
        """Build the CityMetricsCalculator for the validated layout."""
        base_population = (
            self.base_demographics.base_population
            if self.base_demographics
            else None
        )
        base_housing_units = (
            self.base_demographics.base_housing_units
            if self.base_demographics
            else 0
        )
        average_household_size = (
            self.base_demographics.base_average_household_size
            if self.base_demographics
            else self.demographics.people_per_home
        )
        return CityMetricsCalculator(
            CityMetricsConfig(
                city=city,
                buildings=self.buildings,
                lessons=self.lessons,
                demographics=self.demographics,
                parameters=self.p,
                base_population=base_population,
                base_housing_units=base_housing_units,
                average_household_size=average_household_size,
                housing_thresholds=self.housing_thresholds,
                river=self.river,
                counts=self.counts,
                unlocked_categories=self.unlocked_categories,
            )
        )

    def _validate_building_unlocks(self, city: CityInput) -> None:
        """Reject placed buildings whose lesson unlock requirement fails."""
        for placement in city.placements:
            building = self.buildings[placement.type]
            unlock = building.metadata_json["unlockLesson"]
            if unlock == -1:
                continue
            category = building.metadata_json.get("category")
            if category not in self.unlocked_categories:
                raise HTTPException(
                    422, f"Building is locked: {placement.type}"
                )

    def mastery(self, building: str) -> float:
        """Return the lesson-based mastery multiplier for a building."""
        return self.metrics_calculator.mastery(building)

    def impact(self, building: str, metric: str) -> float:
        """Return a building's configured impact for one metric."""
        return self.metrics_calculator.impact(building, metric)

    def residents_multiplier(self, building: str) -> float:
        """Return the population multiplier for a building."""
        return self.metrics_calculator.residents_multiplier(building)

    def metrics(self, growth: float = 1) -> dict[str, Any]:
        """Calculate city population and wellbeing metrics."""
        return self.metrics_calculator.metrics(growth)

    def _validate_timeline_inputs(self) -> float:
        """Validate prerequisites and return the initial population."""
        if not self.metrics_calculator.has_residential_building:
            raise HTTPException(
                422,
                "A residential building is required to run the simulation",
            )
        if self.baseline_economics is None:
            raise HTTPException(
                503, "Economic baseline scenario is unavailable"
            )
        for profile in (self.economics, self.baseline_economics):
            _SimulationScenarioPlanner._validate_economic_scenario(profile)

        initial_population = self.metrics_calculator.initial_population
        if not math.isfinite(initial_population) or initial_population <= 0:
            raise HTTPException(
                503, "Initial demographic population is invalid"
            )
        return initial_population

    def _infrastructure_indices(
        self, initial_population: float
    ) -> tuple[float, float]:
        """Calculate starting infrastructure and education access indices."""
        infrastructure_capacity = 0.0
        education_capacity = 0.0
        for key, count in self.counts.items():
            if not count:
                continue
            category = self.buildings[key].metadata_json.get("category")
            capacity = self.metrics_calculator.effective_capacity(key)
            if category in INFRASTRUCTURE_CATEGORIES:
                infrastructure_capacity += capacity
            if category == "education":
                education_capacity += capacity

        infrastructure_index = min(
            MAX_SCORE,
            BASE_INFRASTRUCTURE_INDEX
            + infrastructure_capacity
            / initial_population
            * INFRASTRUCTURE_CAPACITY_WEIGHT,
        )
        education_access_index = min(
            MAX_SCORE,
            education_capacity
            / initial_population
            * EDUCATION_ACCESS_CAPACITY_WEIGHT,
        )
        return infrastructure_index, education_access_index

    def _scenario_planner(self) -> _SimulationScenarioPlanner:
        """Build a stateless planner from the engine's current catalogs."""
        return _SimulationScenarioPlanner(
            demographic_catalog=self.demographic_catalog,
            economic_catalog=self.economic_catalog,
            weather_catalog=self.weather_catalog,
            popular_weather_conditions=self.popular_weather_conditions,
            weather_disaster_probability=self.weather_disaster_probability,
            forecaster=self.forecaster,
        )

    def _plan_scenarios(
        self,
        horizon: int,
    ) -> list[tuple[int, DemographicsData, EconomicsData]]:
        """Delegate demographic and economic planning to the planner object."""
        return self._scenario_planner().plan_scenarios(horizon)

    def _plan_weather(
        self,
        horizon: int,
    ) -> tuple[dict[int, WeatherData], dict[int, WeatherData]]:
        """Delegate weather planning and expose the plan on the engine."""
        plan = self._scenario_planner().plan_weather(horizon)
        self.weather_years = list(plan.years)
        self.weather_plan = list(plan.scheduled)
        self.weather_event_years = list(plan.event_years)
        self.weather_event_plan = list(plan.events)
        self.weather = self.weather_plan[0][1]
        self.weather_profiles = [
            profile
            for profile in self.weather_catalog
            if profile.weather_type == self.weather.weather_type
        ]
        self.weather_profile = resolve_weather_profile(
            self.weather_profiles,
            self.weather.weather_type,
            self.weather.severity,
        )
        self.inputs = SimulationInputs(
            demographics=self.demographics,
            economics=self.economics,
            weather=self.weather,
        )
        return plan.scheduled_by_year, plan.events_by_year

    def _forecast_stage(
        self,
        year: int,
        scheduled_weather: Mapping[int, WeatherData],
    ) -> tuple[
        DemographicsData,
        EconomicsData,
        dict[str, float],
        dict[str, dict[str, float]] | None,
    ]:
        """Delegate stage input resolution to the planner object."""
        return self._scenario_planner().forecast_stage(
            year,
            scheduled_weather,
            self.scenario_plan,
        )

    def timeline(self) -> list[dict[str, Any]]:
        """Run annual transitions and report five-year stages."""
        self.metrics_calculator.reset_market_conditions()
        initial_population = self._validate_timeline_inputs()
        logger.info(
            "Running city simulation rule_id=%s horizon=%d",
            self.rule.id,
            self.p["decades"],
        )
        state = self._initialize_timeline_state(initial_population)
        for current_year in range(1, state.horizon + 1):
            self._step_timeline_year(state, current_year)
            if state.collapse_year:
                break
        self.world_model_input_domain_state = dict(
            state.world_model.input_domain_state
        )
        self.world_model_domain_state = dict(
            state.world_model.domain_state
        )
        self.applied_world_model_event_ids = set(
            state.world_model.applied_event_ids
        )
        self.applied_world_model_relationship_ids = set(
            state.world_model.applied_relationship_ids
        )
        self.evaluated_world_model_relationship_ids = set(
            state.world_model.evaluated_relationship_ids
        )
        logger.info(
            "Completed city simulation rule_id=%s steps=%d collapsed=%s",
            self.rule.id,
            len(state.results),
            bool(state.collapse_year),
        )
        return state.results

    def _step_timeline_year(
        self, state: _TimelineState, current_year: int
    ) -> None:
        """Advance one year and record a checkpoint at stage boundaries."""
        stage_year = (
            (current_year - 1) // SIMULATION_STEP_YEARS + 1
        ) * SIMULATION_STEP_YEARS
        stage_start = stage_year - SIMULATION_STEP_YEARS + 1
        if current_year == stage_start:
            self._prepare_timeline_stage(state, stage_year)
        if current_year == stage_year:
            self._activate_timeline_stage(state)

        annual_state, population_scale = self._advance_timeline_year(
            state, current_year
        )
        state.world_model.process_year(
            current_year=current_year,
            base_year=self.simulation_base_year,
            annual_state=annual_state,
            active_annual_inputs=state.active_annual_inputs,
        )
        population = annual_state.get("demographics", {}).get("population")
        if isinstance(population, (int, float)):
            population_scale = float(population) / state.initial_population
        step = _AnnualStepContext(
            current_year=current_year,
            stage_year=stage_year,
            annual_state=annual_state,
            population_scale=population_scale,
        )
        metrics, weather_events, weather_effect = self._process_weather_year(
            state, step
        )
        self._apply_historical_event_penalties(
            state, current_year, metrics, annual_state["economy"], weather_effect
        )
        annual_state["housing"] = metrics["housing"]
        annual_state["weather_events"] = weather_events
        annual_state["weatherEffect"] = (
            weather_effect if state.weather_occurred else None
        )
        self.annual_history.append({"year": current_year, **annual_state})
        if current_year == stage_year:
            completed_step = _AnnualStepContext(
                current_year=current_year,
                stage_year=stage_year,
                annual_state=annual_state,
                population_scale=population_scale,
                metrics=metrics,
                weather_effect=weather_effect,
            )
            self._record_timeline_stage(state, completed_step)

    def _initialize_timeline_state(
        self, initial_population: float
    ) -> _TimelineState:
        """Prepare simulation plans and annual state before stepping."""
        world_model = WorldModelTransition(self.world_model_context)
        world_population = world_model.read_indicator(
            "population",
            initial_population,
        )
        if math.isfinite(float(world_population)) and world_population > 0:
            initial_population = float(world_population)
        horizon = self.p["decades"] * YEARS_PER_DECADE
        (
            infrastructure_index,
            education_access_index,
        ) = self._infrastructure_indices(initial_population)
        self.scenario_plan = self._plan_scenarios(horizon)
        historical_engine = self._create_historical_engine(
            initial_population,
            horizon,
            infrastructure_index,
            education_access_index,
        )
        self.historical_events = historical_engine.historical_events
        self.annual_history = []
        (
            scheduled_weather,
            scheduled_weather_events,
        ) = self._plan_weather(horizon)
        self.forecasts = []
        initial_resilience = int(max(
            MIN_SCORE,
            min(
                MAX_SCORE,
                world_model.read_indicator("resilience", self.initial_resilience),
            ),
        ))
        return _TimelineState(
            initial_population=initial_population,
            horizon=horizon,
            historical_engine=historical_engine,
            scheduled_weather=scheduled_weather,
            scheduled_weather_events=scheduled_weather_events,
            active_annual_inputs={
                "growth": self.demographics.growth_per_decade,
                "recession": self.economics.recession_severity,
            },
            active_household_size=(
                self.metrics_calculator.average_household_size
            ),
            resilience=initial_resilience,
            world_model=world_model,
        )

    def _create_historical_engine(
        self,
        initial_population: float,
        horizon: int,
        infrastructure_index: float,
        education_access_index: float,
    ) -> HistoricalSimulationEngine:
        """Create the HistoricalSimulationEngine for a timeline run."""
        if self.baseline_economics is None:
            raise HTTPException(
                503, "Economic baseline scenario is unavailable"
            )
        annual_rates = (
            self.city_annual_rates.model_dump()
            if self.city_annual_rates
            else None
        )
        return HistoricalSimulationEngine(
            demographics=self.demographics,
            economics=self.economics,
            baseline_economics=self.baseline_economics,
            annual_rates=annual_rates,
            housing_responses=self.housing_thresholds.model_dump(),
            initial_population=initial_population,
            housing_capacity=self.metrics_calculator.housing_capacity,
            infrastructure_index=infrastructure_index,
            education_access_index=education_access_index,
            demographic_event_year=SIMULATION_STEP_YEARS,
            recession_year=SIMULATION_STEP_YEARS,
            horizon_years=horizon,
            city_map_id=self.city.city_map_id,
            scenario_plan=self.scenario_plan,
        )

    def _prepare_timeline_stage(
        self, state: _TimelineState, year: int
    ) -> None:
        """Resolve demographic, economic, and forecast inputs for a stage."""
        (
            state.demographic_scenario,
            _,
            state.stage_inputs,
            state.stage_forecast,
        ) = self._forecast_stage(year, state.scheduled_weather)

    def _activate_timeline_stage(self, state: _TimelineState) -> None:
        """Apply stage inputs when the five-year stage reaches its boundary."""
        if state.demographic_scenario is None:
            raise RuntimeError(
                "Demographic scenario is unavailable at stage boundary"
            )
        state.active_annual_inputs = {
            "growth": state.stage_inputs["growth"],
            "recession": state.stage_inputs["recession"],
        }
        state.active_household_size = (
            state.demographic_scenario.people_per_home
        )
        self.metrics_calculator.set_market_conditions(
            state.active_household_size,
            self.metrics_calculator.investment_index,
        )

    def _advance_timeline_year(
        self, state: _TimelineState, current_year: int
    ) -> tuple[dict[str, Any], float]:
        """Advance the historical simulation and update market conditions."""
        annual_state = state.historical_engine.advance_year(
            year=current_year,
            growth_per_decade=state.active_annual_inputs["growth"],
            recession_severity=state.active_annual_inputs["recession"],
            housing_capacity=(
                self.metrics_calculator.housing_units
                * state.active_household_size
            ),
        )
        economy_state = annual_state["economy"]
        population_scale = (
            annual_state["demographics"]["population"]
            / state.initial_population
        )
        self.metrics_calculator.set_market_conditions(
            state.active_household_size,
            economy_state["investment_index"],
        )
        return annual_state, population_scale

    def _scheduled_weather_effect(
        self,
        state: _TimelineState,
        current_year: int,
        stage_year: int,
        population_scale: float,
    ) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
        """Calculate an eligible weather event and its city impact."""
        selected_weather = state.scheduled_weather_events.get(current_year)
        if selected_weather is None:
            return None, None
        weather_profile, weather_forecast = self._resolve_event_weather(
            state, stage_year, selected_weather
        )
        if weather_profile.metadata.get("hazard_family") == "reference":
            return None, None

        metrics = self.metrics(population_scale)
        weather_effect = calculate_weather_effect(
            weather_profile,
            placements=self.city.placements,
            buildings=self.buildings,
            mastery=self.mastery,
            population=metrics["pop"],
            resilience_cap=self.weather_resilience_cap,
        )
        weather_effect["input_profile_id"] = selected_weather.id
        weather_effect["input_profile_name"] = selected_weather.name
        if weather_forecast is not None:
            weather_effect["forecast"] = weather_forecast
        return metrics, weather_effect

    def _resolve_event_weather(
        self,
        state: _TimelineState,
        stage_year: int,
        selected_weather: WeatherData,
    ) -> tuple[ResolvedWeatherProfile, dict[str, float] | None]:
        """Resolve the profile and optional forecast for a weather event."""
        matching_profiles = [
            profile
            for profile in self.weather_catalog
            if profile.weather_type == selected_weather.weather_type
        ]
        weather_forecast = None
        if (
            state.stage_forecast is not None
            and state.scheduled_weather[stage_year].weather_type
            == selected_weather.weather_type
        ):
            weather_forecast = state.stage_forecast["weather_severity"]
        weather_severity = (
            weather_forecast["p50"]
            if weather_forecast
            else selected_weather.severity
        )
        weather_profile = resolve_weather_profile(
            matching_profiles,
            selected_weather.weather_type,
            weather_severity,
        )
        return weather_profile, weather_forecast

    def _record_weather_event(
        self,
        state: _TimelineState,
        current_year: int,
        weather_effect: dict[str, Any],
    ) -> dict[str, Any]:
        """Add a calculated weather effect to the active and pending events."""
        effects = weather_effect["effective_impacts"]
        outcome = (
            "beneficial_conditions"
            if any(value > 0 for value in effects.values())
            else "protective_infrastructure_reduced_impact"
            if any(value < 0 for value in effects.values())
            and any(
                value > 0
                for value in weather_effect["resilience_factors"].values()
            )
            else "citywide_weather_scenario"
        )
        event = {
            "type": "weather",
            "outcome": outcome,
            "event_year": current_year,
            "weather": weather_effect,
        }
        state.weather_occurred = True
        state.active_weather.append((current_year, weather_effect))
        state.pending_weather_events.append(event)
        return event

    def _process_weather_year(
        self,
        state: _TimelineState,
        step: _AnnualStepContext,
    ) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, float]]:
        """Apply scheduled weather events and lingering annual effects."""
        metrics, weather_effect = self._scheduled_weather_effect(
            state,
            step.current_year,
            step.stage_year,
            step.population_scale,
        )
        weather_events = []
        if weather_effect is not None:
            weather_events.append(
                self._record_weather_event(
                    state, step.current_year, weather_effect
                )
            )

        current_weather_effect = self._update_active_weather_effects(
            state, step.current_year
        )
        if weather_events:
            if metrics is None:
                raise RuntimeError("Weather event metrics are unavailable")
            self._apply_weather_safety_penalty(
                state,
                metrics,
                step.annual_state["economy"],
                weather_events[0]["weather"],
                current_weather_effect,
                step.current_year,
            )
        if metrics is None:
            metrics = self.metrics(step.population_scale)
        return metrics, weather_events, current_weather_effect

    @staticmethod
    def _update_active_weather_effects(
        state: _TimelineState,
        current_year: int,
    ) -> dict[str, float]:
        """Decay active weather effects and return net impact for this year."""
        current_weather_effect = {metric: 0.0 for metric in METRIC_KEYS}
        remaining_weather = []
        for event_year, effect in state.active_weather:
            remaining = weather_effect_at_year(
                effect,
                event_year=event_year,
                current_year=current_year,
            )
            if any(remaining.values()):
                remaining_weather.append((event_year, effect))
                for indicator, value in remaining.items():
                    current_weather_effect[indicator] += value
        state.active_weather = remaining_weather
        return current_weather_effect

    @staticmethod
    def _apply_weather_safety_penalty(
        state: _TimelineState,
        metrics: Mapping[str, Any],
        economy_state: Mapping[str, Any],
        weather: Mapping[str, Any],
        current_weather_effect: Mapping[str, float],
        year: int,
    ) -> None:
        """Penalize a qualifying harmful weather event once at its onset."""
        penalty = (
            WEATHER_CRITICAL_PENALTY
            if weather["severity"] >= SEVERE_WEATHER_SEVERITY
            else WEATHER_MODERATE_PENALTY
        )
        weather_impacts = weather["effective_impacts"]
        base_scores = {
            "wellbeing": (
                metrics["wb"] + rounded(economy_state["wellbeing_score_delta"])
            ),
            "wealth": (
                metrics["we"] + rounded(economy_state["wealth_score_delta"])
            ),
            "happiness": (
                metrics["ha"] + rounded(economy_state["happiness_score_delta"])
            ),
        }
        for indicator, current_effect in current_weather_effect.items():
            weather_impact = weather_impacts[indicator]
            base_score = base_scores[indicator] + rounded(current_effect)
            if weather_impact < 0 and base_score < CRITICAL_METRIC_THRESHOLD:
                state.pending_weather_penalty += penalty
                state.pending_resilience_impacts.append({
                    "type": "weather",
                    "name": weather["weather_type"],
                    "year": year,
                    "penalty": penalty,
                })
                break

    def _apply_historical_event_penalties(
        self,
        state: _TimelineState,
        year: int,
        metrics: Mapping[str, Any],
        economy: Mapping[str, Any],
        weather_effect: Mapping[str, float],
    ) -> None:
        """Accumulate qualifying demographic and economic penalties at onset."""
        wellbeing = (
            metrics["wb"] + rounded(economy["wellbeing_score_delta"])
            + rounded(weather_effect["wellbeing"])
        )
        wealth = (
            metrics["we"] + rounded(economy["wealth_score_delta"])
            + rounded(weather_effect["wealth"])
        )
        happiness = (
            metrics["ha"] + rounded(economy["happiness_score_delta"])
            + rounded(weather_effect["happiness"])
        )
        for event in state.historical_engine.events.events:
            if event.start_year != year:
                continue
            profile = state.historical_engine.events.event_profiles[event.event_id]
            if event.event_id.startswith("economic:"):
                if not isinstance(profile, EconomicsData):
                    raise HTTPException(503, "Economic event profile is invalid")
                effects = profile.metadata_json["impact_effects"]["economic"]
                if self.baseline_economics is None:
                    raise HTTPException(503, "Economic baseline scenario is unavailable")
                baseline = self.baseline_economics.metadata_json
                current = profile.metadata_json
                economic_stress = (
                    current["gdp_growth_pct"] < baseline["gdp_growth_pct"]
                    or current["wage_growth_pct"] < baseline["wage_growth_pct"]
                    or current["investment_change_pct"] < baseline["investment_change_pct"]
                    or current["unemployment_pct"] > baseline["unemployment_pct"]
                    or current["business_closure_pct"] > baseline["business_closure_pct"]
                    or current["inflation_pct"] > baseline["inflation_pct"]
                )
                negative = (
                    profile.recession_severity > 0
                    and (economic_stress or any(value < 0 for value in effects.values()))
                )
                major = negative and profile.recession_severity >= MAJOR_ECONOMIC_SEVERITY
                penalty = 0
                if major and wealth < EVENT_SEVERE_THRESHOLD:
                    penalty = EVENT_SEVERE_PENALTY
                elif negative and EVENT_SEVERE_THRESHOLD <= wealth < CRITICAL_METRIC_THRESHOLD:
                    penalty = ECONOMIC_LOW_WEALTH_PENALTY
                if penalty:
                    state.pending_historical_penalty += penalty
                    state.pending_resilience_impacts.append({
                        "type": "economic", "name": event.name,
                        "year": year, "penalty": penalty,
                    })
                continue
            if not event.event_id.startswith("demographic:"):
                continue
            if not isinstance(profile, DemographicsData):
                raise HTTPException(503, "Demographic event profile is invalid")
            weakest = min(wellbeing, happiness)
            if weakest >= CRITICAL_METRIC_THRESHOLD:
                continue
            shock = event.direct_demographic_impacts["event_shock_fraction"]
            pressure = (
                (shock >= SEVERE_POPULATION_SHOCK
                 or profile.growth_per_decade >= RAPID_POPULATION_GROWTH)
                and metrics["housing"]["status"] == "shortage"
            )
            severe = abs(shock) >= SEVERE_POPULATION_SHOCK and (shock < 0 or pressure)
            moderate = shock < 0 or profile.growth_per_decade < 0 or pressure
            if not moderate:
                continue
            penalty = 0
            if weakest < EVENT_SEVERE_THRESHOLD and severe:
                penalty = EVENT_SEVERE_PENALTY
            elif EVENT_SEVERE_THRESHOLD <= weakest < CRITICAL_METRIC_THRESHOLD:
                penalty = ECONOMIC_LOW_WEALTH_PENALTY
            if penalty:
                state.pending_historical_penalty += penalty
                state.pending_resilience_impacts.append({
                    "type": "demographic", "name": event.name,
                    "year": year, "penalty": penalty,
                })

    def _create_timeline_stage_outcome(
        self,
        state: _TimelineState,
        step: _AnnualStepContext,
    ) -> _TimelineStageOutcome:
        """Gather metric changes, penalties, and events for a report."""
        economy_state = step.annual_state["economy"]
        world_model_effects = state.world_model.consume_stage_effects()
        outcome = _TimelineStageOutcome(
            wellbeing=(
                step.metrics["wb"]
                + rounded(economy_state["wellbeing_score_delta"])
            ),
            wealth=(
                step.metrics["we"]
                + rounded(economy_state["wealth_score_delta"])
            ),
            happiness=(
                step.metrics["ha"]
                + rounded(economy_state["happiness_score_delta"])
            ),
            events=[
                *state.pending_weather_events,
                *world_model_effects.events,
            ],
            historical_events=step.annual_state["historicalEvents"],
            penalty=state.pending_weather_penalty + state.pending_historical_penalty,
            resilience_impacts=state.pending_resilience_impacts,
        )
        outcome.wellbeing += rounded(
            world_model_effects.modifiers.get("wellbeing", 0.0)
        )
        outcome.wealth += rounded(
            world_model_effects.modifiers.get("wealth", 0.0)
        )
        outcome.happiness += rounded(
            world_model_effects.modifiers.get("happiness", 0.0)
        )
        resilience_modifier = rounded(
            world_model_effects.modifiers.get("resilience", 0.0)
        )
        if resilience_modifier:
            state.resilience = max(
                MIN_SCORE,
                min(MAX_SCORE, state.resilience + resilience_modifier),
            )
        state.pending_weather_events = []
        state.pending_weather_penalty = 0
        state.pending_historical_penalty = 0
        state.pending_resilience_impacts = []

        self._apply_weather_stage_effects(
            state, step.stage_year, step.weather_effect, outcome
        )
        self._append_unrest_and_historical_events(step.stage_year, outcome)
        return outcome

    def _apply_weather_stage_effects(
        self,
        state: _TimelineState,
        year: int,
        current_weather_effect: dict[str, float],
        outcome: _TimelineStageOutcome,
    ) -> None:
        """Apply lingering weather impacts and add recovery events."""
        if not state.weather_occurred:
            return
        outcome.wellbeing += rounded(current_weather_effect["wellbeing"])
        outcome.wealth += rounded(current_weather_effect["wealth"])
        outcome.happiness += rounded(current_weather_effect["happiness"])
        outcome.events.extend(
            {
                "type": "weather_recovery",
                "outcome": "weather_effect_recovering",
                "event_year": event_year,
                "weather": effect,
            }
            for event_year, effect in state.active_weather
            if event_year != year
        )

    def _append_unrest_and_historical_events(
        self,
        year: int,
        outcome: _TimelineStageOutcome,
    ) -> None:
        """Apply the unrest rule and append active historical events."""
        if year == self.p["unrest_year"]:
            if outcome.happiness < self.p["unrest_threshold"]:
                outcome.happiness -= self.p["unrest_loss"]
                outcome.penalty += UNREST_PENALTY
                outcome.resilience_impacts.append({
                    "type": "unrest", "name": "unrest",
                    "year": year, "penalty": UNREST_PENALTY,
                })
                unrest_outcome = "unrest_after_low_happiness"
            else:
                unrest_outcome = "city_remained_calm"
            outcome.events.append({
                "type": "unrest",
                "outcome": unrest_outcome,
            })

        outcome.events.extend(
            {
                "type": "historical",
                "outcome": (
                    "historical_event_active"
                    if historical_event["status"] == "active"
                    else "historical_event_recovering"
                ),
                "historical_event": historical_event,
            }
            for historical_event in outcome.historical_events
        )

    def _record_timeline_stage(
        self,
        state: _TimelineState,
        step: _AnnualStepContext,
    ) -> None:
        """Apply five-year scoring rules and append the stage report."""
        year = step.stage_year
        if state.stage_forecast is not None:
            self.forecasts.append({"year": year, **state.stage_forecast})
        outcome = self._create_timeline_stage_outcome(state, step)
        weakest = self._update_timeline_resilience(state, year, outcome)
        event_type, event_outcome = self._summarize_timeline_events(
            outcome.events
        )
        state.results.append({
            "yr": year,
            "wb": outcome.wellbeing,
            "we": outcome.wealth,
            "ha": outcome.happiness,
            "R": state.resilience,
            "pop": step.metrics["pop"],
            "housing": step.metrics["housing"],
            "infrastructure": {
                "survival_services_sufficient": step.metrics["infrastructure"][
                    "survival_services_sufficient"
                ],
                "recommendations": step.metrics["infrastructure"][
                    "recommendations"
                ],
            } if "infrastructure" in step.metrics else None,
            "eventType": event_type,
            "eventOutcome": event_outcome,
            "events": outcome.events,
            "demographics": step.annual_state["demographics"],
            "economy": step.annual_state["economy"],
            "historicalEvents": outcome.historical_events,
            "resilience_impacts": outcome.resilience_impacts,
            "weatherEffect": (
                step.weather_effect if state.weather_occurred else None
            ),
            "w": weakest,
            "dead": state.collapse_year,
        })

    def _update_timeline_resilience(
        self,
        state: _TimelineState,
        year: int,
        outcome: _TimelineStageOutcome,
    ) -> list[str | int | float]:
        """Clamp stage scores and apply resilience and collapse rules."""
        outcome.wellbeing = max(MIN_SCORE, min(MAX_SCORE, outcome.wellbeing))
        outcome.wealth = max(MIN_SCORE, min(MAX_SCORE, outcome.wealth))
        outcome.happiness = max(MIN_SCORE, min(MAX_SCORE, outcome.happiness))
        minimum_score = min(
            outcome.wellbeing,
            outcome.wealth,
            outcome.happiness,
        )
        resilience_change = (
            RESILIENCE_THRIVING_GAIN
            if minimum_score >= RESILIENCE_THRIVING_THRESHOLD
            else RESILIENCE_STABLE_LOSS
            if minimum_score >= RESILIENCE_STABLE_THRESHOLD
            else RESILIENCE_FRAGILE_LOSS
            if minimum_score >= RESILIENCE_FRAGILE_THRESHOLD
            else RESILIENCE_CRITICAL_LOSS
        )
        state.resilience = min(
            MAX_SCORE,
            state.resilience + resilience_change - outcome.penalty,
        )
        weakest: list[str | int | float] = min(
            [
                ["wellbeing", outcome.wellbeing],
                ["wealth", outcome.wealth],
                ["happiness", outcome.happiness],
            ],
            key=lambda pair: pair[1],
        )
        if state.resilience <= 0:
            state.resilience = 0
            state.collapse_year = year
        return weakest

    @staticmethod
    def _summarize_timeline_events(
        events: list[dict[str, Any]],
    ) -> tuple[str | None, str | None]:
        """Summarize reportable event types and outcomes for a stage."""
        reportable_events = [
            event
            for event in events
            if event["type"] in REPORTABLE_EVENT_TYPES
        ]
        if len(reportable_events) == 1:
            event = reportable_events[0]
            return event["type"], event["outcome"]
        if reportable_events:
            return "multiple", None
        return None, None

    def summary(
        self, timeline: list[dict[str, Any]]
    ) -> dict[str, Any]:
        """Summarize final outcomes, essential infrastructure, and target gaps.

        Args:
            timeline: Ordered five-year checkpoints from a simulation run.

        Returns:
            The score, outcome, infrastructure recommendations, and planning focus.
        """
        if not timeline:
            raise ValueError("Simulation timeline cannot be empty")
        last = timeline[-1]
        self._validate_summary_checkpoint(last)
        mastery = list(self.city.mastery.values())
        average = (
            sum(mastery) / (MAX_LESSON_MASTERY_SCORE * len(mastery))
            if mastery
            else 0.0
        )
        average_city_score = (last["wb"] + last["we"] + last["ha"]) / 3
        raw_score = (
            average_city_score * SUMMARY_CITY_METRICS_WEIGHT
            + last["R"] * SUMMARY_RESILIENCE_WEIGHT
            + average * SUMMARY_MASTERY_WEIGHT
        )
        collapse_factor = (
            last["dead"] / MAX_SCORE if last["dead"] else 1.0
        )
        score = rounded(raw_score * collapse_factor)
        infrastructure = last.get("infrastructure")
        minimum_city_score = min(last["wb"], last["we"], last["ha"])
        outcome = (
            "collapsed"
            if last["dead"]
            else "flourishing"
            if minimum_city_score >= CITY_SCORE_TARGET
            and last["R"] >= RESILIENCE_TARGET
            and (
                last.get("infrastructure") is None
                or last["infrastructure"]["survival_services_sufficient"] is True
            )
            else "fragile"
        )
        return {
            "score": score,
            "outcome": outcome,
            "planning_suggestion": (
                None if outcome == "flourishing"
                else self._suggest_planning_focus(last)
            ),
            "resilience_impacts": [
                impact
                for checkpoint in timeline
                for impact in checkpoint.get("resilience_impacts", [])
            ],
            "essential_infrastructure": (
                {
                    "survival_services_sufficient": infrastructure.get(
                        "survival_services_sufficient"
                    ),
                    "recommendations": infrastructure.get("recommendations", []),
                }
                if isinstance(infrastructure, Mapping)
                else None
            ),
        }

    @staticmethod
    def _validate_summary_checkpoint(checkpoint: Mapping[str, Any]) -> None:
        """Reject missing or invalid values used to calculate the summary."""
        if not isinstance(checkpoint, Mapping):
            raise ValueError("Simulation final checkpoint must be an object")
        for field in ("wb", "we", "ha", "R"):
            value = checkpoint.get(field)
            if (
                not _is_finite_number(value)
                or not MIN_SCORE <= value <= MAX_SCORE
            ):
                raise ValueError(f"Invalid final checkpoint {field}")
        collapse_year = checkpoint.get("dead")
        if (
            not isinstance(collapse_year, int)
            or isinstance(collapse_year, bool)
            or not 0 <= collapse_year <= MAX_DECADES * YEARS_PER_DECADE
        ):
            raise ValueError("Invalid final checkpoint dead")

    @staticmethod
    def _suggest_planning_focus(checkpoint: Mapping[str, Any]) -> str:
        """Choose the largest absolute gap to a flourishing target."""
        target_gaps = (
            ("wellbeing", CITY_SCORE_TARGET - checkpoint["wb"]),
            ("wealth", CITY_SCORE_TARGET - checkpoint["we"]),
            ("happiness", CITY_SCORE_TARGET - checkpoint["ha"]),
            ("resilience", RESILIENCE_TARGET - checkpoint["R"]),
        )
        return max(target_gaps, key=lambda metric: metric[1])[0]
