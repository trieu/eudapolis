"""City simulation inputs, validation, and forecasting."""

import math
import random
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from fastapi import HTTPException
from pydantic import BaseModel, Field, ValidationError, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.config import config
from backend.game_agents.forecast import DefaultForecaster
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
    CityMapGrid,
    validate_city_map_configuration,
    validate_city_map_geography,
    valid_placement_terrain,
)
from backend.services.economics_catalog import EconomicsSeed
from backend.services.housing import HousingThresholds, calculate_housing_metrics
from backend.services.lesson_progression import category_scores
from backend.services.simulation_inputs import SimulationInputs
from backend.services.historical_simulation import (
    HistoricalSimulationEngine,
    INFRASTRUCTURE_CATEGORIES,
)
from backend.services.weather_simulation import (
    calculate_weather_effect,
    resolve_weather_profile,
    weather_effect_at_year,
)
from backend.utils.logging_utils import get_logger
from backend.utils.catalog import building_impact_scale

logger = get_logger(__name__)

GRID_WIDTH = config.grid_width
GRID_HEIGHT = config.grid_height
GRID_CELL_SIZE = 1.18
GRID_CAPACITY = GRID_WIDTH * GRID_HEIGHT
CITY_SCORE_TARGET = 80
RESILIENCE_TARGET = 76
SIMULATION_STEP_YEARS = 5
DEFAULT_WEATHER_DISASTER_PROBABILITY = 0.05
BUILDING_IMPACT_SCALE = building_impact_scale()
_BASE_RIVER = [5, 5, 6, 6, 5, 4, 4, 5, 5, 5, 5, 5]
RIVER = _BASE_RIVER + [_BASE_RIVER[-1]] * (GRID_HEIGHT - len(_BASE_RIVER))
CONTENT_UNAVAILABLE_DETAIL = "Game content is not available for this language"
CORE_BUILDINGS = frozenset(
    {"home", "factory", "market", "bridge", "park", "clinic", "hall", "school"}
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
        if self.city_map_id is None and (
            len(self.placements) > GRID_CAPACITY
            or any(item.x >= GRID_WIDTH or item.y >= GRID_HEIGHT for item in self.placements)
        ):
            raise ValueError("Placement is outside the configured grid")
        return self


def rounded(value: float) -> int:
    """Round a simulation value using half-up behavior."""
    return math.floor(value + 0.5)


def _weather_event_years(horizon: int) -> list[int]:
    """Return each five-year weather event year within the simulation horizon."""
    return list(range(SIMULATION_STEP_YEARS, horizon + 1, SIMULATION_STEP_YEARS))


def _sample_weather_disaster_years(
    opportunity_years: Sequence[int],
    probability: float,
    generator: random.Random | None = None,
) -> list[int]:
    """Apply one independent disaster trial per five-year weather opportunity."""
    if (
        not isinstance(probability, (int, float))
        or isinstance(probability, bool)
        or not math.isfinite(probability)
        or not 0 <= probability <= 1
    ):
        raise ValueError("Weather disaster probability must be between 0 and 1")
    rng = generator or random.SystemRandom()
    return [year for year in opportunity_years if rng.random() < probability]


def _choose_demographic_event(profiles: Sequence[DemographicsData]) -> DemographicsData:
    eligible = []
    for profile in profiles:
        if not isinstance(profile.metadata_json, dict) or not isinstance(profile.metadata_json.get("scenario_type"), str):
            raise HTTPException(503, f"Demographic scenario metadata is invalid: {profile.name}")
        if profile.metadata_json["scenario_type"] != "baseline":
            eligible.append(profile)
    if not eligible:
        raise HTTPException(503, "No demographic event profiles are available")
    return random.SystemRandom().choice(eligible)


def _choose_economic_event(profiles: Sequence[EconomicsData]) -> EconomicsData:
    eligible = []
    for profile in profiles:
        if not isinstance(profile.metadata_json, dict) or not isinstance(profile.metadata_json.get("scenario_type"), str):
            raise HTTPException(503, f"Economic scenario metadata is invalid: {profile.name}")
        if profile.metadata_json["scenario_type"] != "baseline":
            eligible.append(profile)
    if not eligible:
        raise HTTPException(503, "No economic event profiles are available")
    return random.SystemRandom().choice(eligible)


def _choose_weather_from_groups(
    grouped_profiles: Mapping[str, Sequence[WeatherData]],
    previous_type: str | None,
    missing_profiles_message: str,
) -> WeatherData:
    """Choose a profile by weather type while avoiding the previous type when possible."""
    if not grouped_profiles:
        raise HTTPException(503, missing_profiles_message)
    available_types = sorted(grouped_profiles)
    if len(available_types) > 1 and previous_type in grouped_profiles:
        available_types.remove(previous_type)
    generator = random.SystemRandom()
    selected_type = generator.choice(available_types)
    return generator.choice(grouped_profiles[selected_type])


def _choose_weather_profile(
    profiles: Sequence[WeatherData], previous_type: str | None,
) -> WeatherData:
    """Choose a non-reference weather type, then a profile of that type."""
    grouped: dict[str, list[WeatherData]] = {}
    for profile in profiles:
        if not isinstance(profile.metadata_json, dict):
            raise HTTPException(503, f"Weather metadata is invalid: {profile.name}")
        family = profile.metadata_json.get("hazard_family")
        if not isinstance(family, str) or not family:
            raise HTTPException(503, f"Weather hazard family is invalid: {profile.name}")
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
            raise HTTPException(503, f"City weather profile is unavailable: {profile_name}")
        if not isinstance(profile.metadata_json, dict):
            raise HTTPException(503, f"Weather metadata is invalid: {profile.name}")
        family = profile.metadata_json.get("hazard_family")
        if not isinstance(family, str) or not family:
            raise HTTPException(503, f"Weather hazard family is invalid: {profile.name}")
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
    """Choose one city-eligible hazard profile, excluding neutral/benign weather."""
    popular_names = set(popular_conditions.values()) if popular_conditions else None
    grouped: dict[str, list[WeatherData]] = {}
    for profile in profiles:
        if popular_names is not None and profile.name not in popular_names:
            continue
        if not isinstance(profile.metadata_json, dict):
            raise HTTPException(503, f"Weather metadata is invalid: {profile.name}")
        family = profile.metadata_json.get("hazard_family")
        if not isinstance(family, str) or not family:
            raise HTTPException(503, f"Weather hazard family is invalid: {profile.name}")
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
    results: list[dict[str, Any]] = field(default_factory=list)
    active_weather: list[tuple[int, dict[str, Any]]] = field(default_factory=list)
    pending_weather_events: list[dict[str, Any]] = field(default_factory=list)
    pending_weather_penalty: int = 0
    weather_occurred: bool = False
    resilience: int = 100
    collapse_year: int = 0
    stage_inputs: dict[str, float] = field(default_factory=dict)
    stage_forecast: dict[str, dict[str, float]] | None = None
    demographic_scenario: DemographicsData | None = None


@dataclass(slots=True)
class _TimelineStageOutcome:
    """Scores and events accumulated for one five-year report."""

    wellbeing: int | float
    wealth: int | float
    happiness: int | float
    events: list[dict[str, Any]]
    historical_events: list[dict[str, Any]]
    penalty: int


class CityMetricsCalculator:
    """Calculate city metrics and isolate layout-dependent calculations.

    The calculator owns the mutable market conditions used while a timeline
    advances. Layout-derived values are cached, while population and economic
    values are recomputed for each requested growth state.
    """

    def __init__(
        self,
        city: CityInput,
        buildings: Mapping[str, Building],
        lessons: Mapping[str, Lesson],
        demographics: DemographicsData,
        parameters: Mapping[str, Any],
        base_population: int | None,
        base_housing_units: int,
        average_household_size: float,
        housing_thresholds: HousingThresholds,
        river: list[int],
        counts: Counter[str],
        lesson_by_order: Mapping[int, str],
        unlocked_categories: Mapping[str, int] | None,
    ) -> None:
        self.city = city
        self.buildings = buildings
        self.lessons = lessons
        self.demographics = demographics
        self.parameters = parameters
        self.base_population = base_population
        self.average_household_size = average_household_size
        self._initial_average_household_size = average_household_size
        self.investment_index = 100.0
        self.housing_thresholds = housing_thresholds
        self.river = river
        self.counts = counts
        self.lesson_by_order = lesson_by_order
        self.unlocked_categories = unlocked_categories
        self._resident_multipliers = {
            key: building.metadata_json.get(
                "residentMultiplier", 1 if key == "home" else 0
            )
            for key, building in buildings.items()
        }
        self._residential_buildings = sum(
            count for key, count in counts.items()
            if self.residents_multiplier(key) > 0
        )
        self._placed_housing_units = sum(
            count * self.residents_multiplier(key)
            for key, count in counts.items()
        )
        self._housing_units = base_housing_units + self._placed_housing_units
        self.has_residential_building = self._residential_buildings > 0
        self._static_metrics: _StaticCityMetrics | None = None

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

    def set_market_conditions(self, average_household_size: float, investment_index: float) -> None:
        """Update household assumptions and economic conditions for the current year."""
        if (
            not isinstance(average_household_size, (int, float))
            or isinstance(average_household_size, bool)
            or not math.isfinite(average_household_size)
            or average_household_size <= 0
            or not isinstance(investment_index, (int, float))
            or isinstance(investment_index, bool)
            or not math.isfinite(investment_index)
            or investment_index < 0
        ):
            raise HTTPException(503, "Housing market inputs are outside supported bounds")
        self.average_household_size = float(average_household_size)
        self.investment_index = float(investment_index)

    def reset_market_conditions(self) -> None:
        """Restore the initial market assumptions after a timeline run."""
        self.set_market_conditions(self._initial_average_household_size, 100.0)

    def mastery(self, building: str) -> float:
        """Return the lesson-based mastery multiplier for a building."""
        unlock = self.buildings[building].metadata_json["unlockLesson"]
        if unlock < 0:
            return 1
        if self.unlocked_categories is not None:
            category = self.buildings[building].metadata_json.get("category")
            if not isinstance(category, str) or category not in self.unlocked_categories:
                raise HTTPException(503, "Building category is unavailable for mastery")
            return 0.5 + self.unlocked_categories[category] / 6
        lesson_key = self.lesson_by_order.get(unlock)
        if lesson_key is None:
            raise HTTPException(503, CONTENT_UNAVAILABLE_DETAIL)
        return 0.5 + self.city.mastery.get(lesson_key, 0) / 6

    def impact(self, building: str, metric: str) -> float:
        """Return a building's configured impact for one metric."""
        return self.buildings[building].impact_scores[metric]

    def residents_multiplier(self, building: str) -> float:
        """Return the population multiplier for a building."""
        return self._resident_multipliers[building]

    def effective_capacity(self, building: str) -> float:
        """Return the capacity contributed by placed buildings after mastery."""
        count = self.counts[building]
        if not count:
            return 0.0
        capacity = self.buildings[building].metadata_json.get("capacity", 0)
        if (
            not isinstance(capacity, (int, float))
            or isinstance(capacity, bool)
            or not math.isfinite(capacity)
            or capacity < 0
        ):
            raise HTTPException(503, f"Building capacity is invalid: {building}")
        return count * capacity * self.mastery(building)

    def metrics(self, growth: float = 1) -> dict[str, Any]:
        """Calculate city population and wellbeing metrics."""
        if (
            not isinstance(growth, (int, float))
            or isinstance(growth, bool)
            or not math.isfinite(growth)
            or growth < 0
        ):
            raise HTTPException(422, "Population growth scale must be finite and non-negative")
        population = rounded(self.initial_population * growth)
        housing = calculate_housing_metrics(
            population=population,
            housing_units=self._housing_units,
            average_household_size=self.average_household_size,
            residential_buildings=self._residential_buildings,
            investment_index=self.investment_index,
            thresholds=self.housing_thresholds,
        )
        if not population:
            return {"pop": 0, "wb": 0, "we": 0, "ha": 0, "housing": housing}
        if not self.counts:
            return {"pop": population, "wb": 0, "we": 0, "ha": 0, "housing": housing}

        static = self._get_static_metrics()

        def coverage(kind: str) -> float:
            return min(1, static.service_capacities[kind] / population)

        market_coverage = coverage("market")
        employment = min(1, static.employment_capacity / population)
        values = {
            "wellbeing": self.impact("clinic", "wellbeing") * coverage("clinic")
            + self.impact("park", "wellbeing") * static.green_ratio
            + self.impact("factory", "wellbeing") * static.pollution_ratio,
            "wealth": self.impact("factory", "wealth") * employment
            + self.impact("school", "wealth") * coverage("school")
            + self.impact("market", "wealth") * market_coverage,
            "happiness": self.impact("park", "happiness") * static.green_ratio
            + self.impact("hall", "happiness") * coverage("hall")
            + self.impact("factory", "happiness") * static.pollution_ratio
            + self.impact("market", "happiness") * market_coverage
            - static.isolation,
        }
        housing_shortage = max(0, 1 - housing["housing_availability_rate"])
        housing_surplus = max(
            0,
            housing["housing_supply_demand_ratio"]
            - self.housing_thresholds.healthy_supply_demand_max,
        )
        if self._residential_buildings:
            values["wellbeing"] += 10 * housing["housing_availability_rate"]
        values["wealth"] -= min(10, housing_surplus * 20)
        values["happiness"] -= min(10, housing_shortage * 15)
        for metric, effect in static.lesson_effects.items():
            values[metric] += max(-10, min(10, effect))
        for key in static.custom_buildings:
            for metric in values:
                values[metric] += (
                    self.counts[key]
                    * self.mastery(key)
                    * self.impact(key, metric)
                    * BUILDING_IMPACT_SCALE
                )

        def clamp(value: float) -> int:
            return max(0, min(100, rounded(value)))

        return {
            "pop": population,
            "wb": clamp(values["wellbeing"]),
            "we": clamp(values["wealth"]),
            "ha": clamp(values["happiness"]),
            "housing": housing,
        }

    def _get_static_metrics(self) -> _StaticCityMetrics:
        """Build the unchanged-layout metrics once, on the first populated step."""
        if self._static_metrics is not None:
            return self._static_metrics

        placements = self.city.placements
        pollution_ratio, green_ratio = self._residential_access_ratios(placements)
        service_capacities = {
            kind: self.effective_capacity(kind)
            for kind in ("clinic", "market", "school", "hall")
        }
        lesson_effects = self._lesson_effects()

        left = any(
            item.type != "bridge" and item.x < self.river[item.y]
            for item in placements
        )
        right = any(
            item.type != "bridge" and item.x > self.river[item.y]
            for item in placements
        )
        isolation = (
            self.impact("bridge", "happiness")
            if left and right and not self.counts["bridge"]
            else 0
        )
        self._static_metrics = _StaticCityMetrics(
            pollution_ratio=pollution_ratio,
            green_ratio=green_ratio,
            employment_capacity=sum(
                self.effective_capacity(kind) for kind in ("factory", "market")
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
        """Calculate factory exposure and nearby green access for placed homes."""
        if not self._placed_housing_units:
            return 0.0, 0.0

        placement_indexes = {
            (placement.x, placement.y): index
            for index, placement in enumerate(placements)
        }
        pollution = 0.0
        green = 0.0
        homes = [
            placement for placement in placements
            if self.residents_multiplier(placement.type) > 0
        ]
        for home in homes:
            # Limit lookups to the existing radius and preserve placement order.
            nearby_indexes = sorted(
                index
                for x in range(max(0, home.x - 2), home.x + 3)
                for y in range(max(0, home.y - 2), home.y + 3)
                if (index := placement_indexes.get((x, y))) is not None
            )
            near_green = False
            for index in nearby_indexes:
                other = placements[index]
                distance = max(abs(other.x - home.x), abs(other.y - home.y))
                if other.type == "factory":
                    pollution += self.residents_multiplier(home.type) / max(distance, 1)
                if other.type in ("park", "market"):
                    near_green = True
            green += near_green * self.residents_multiplier(home.type)

        pollution_ratio = min(
            1,
            pollution / max(
                self._placed_housing_units * self.parameters["pollution_normalizer"],
                1,
            ),
        )
        return pollution_ratio, green / self._placed_housing_units

    def _lesson_effects(self) -> dict[str, float]:
        """Sum lesson effects for categories represented in the placed city."""
        lesson_effects = {"wellbeing": 0.0, "wealth": 0.0, "happiness": 0.0}
        placed_categories = {
            self.buildings[key].metadata_json["category"]
            for key, count in self.counts.items()
            if count and isinstance(self.buildings[key].metadata_json.get("category"), str)
        }
        for key, score in self.city.mastery.items():
            category = key.split("-", 1)[0]
            if category not in placed_categories:
                continue
            for metric in lesson_effects:
                lesson_effects[metric] += (
                    self.lessons[key].impact_scores[metric]
                    * score
                    / 6
                    * self.parameters["lesson_impact_scale"]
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
        for event_year in range(SIMULATION_STEP_YEARS, horizon + 1, SIMULATION_STEP_YEARS):
            demographic = _choose_demographic_event(self.demographic_catalog)
            economic = _choose_economic_event(self.economic_catalog)
            if (
                not math.isfinite(demographic.growth_per_decade)
                or not -0.2 <= demographic.growth_per_decade <= 0.3
                or not math.isfinite(demographic.people_per_home)
                or not 0 < demographic.people_per_home <= 100
            ):
                raise HTTPException(
                    503,
                    f"Demographic scenario {demographic.name} is outside supported bounds",
                )
            try:
                EconomicsSeed.model_validate({
                    "name": economic.name,
                    "recession_severity": economic.recession_severity,
                    "metadata_json": economic.metadata_json,
                })
            except ValidationError as error:
                raise HTTPException(
                    503,
                    f"Economic scenario {economic.name} does not match the v3 catalog schema",
                ) from error
            plan.append((event_year, demographic, economic))
        return plan

    def plan_weather(self, horizon: int) -> _WeatherPlan:
        """Select weather profiles and sample the profiles that become disasters."""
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
            forecast_horizon = math.ceil(year / 10)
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
    """Orchestrate validation, planning, execution and reporting for a city.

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
    ) -> None:
        """Load and validate simulation inputs for a city."""
        self.city = city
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
            query = query.where(SimulationRule.active.is_(True)).order_by(SimulationRule.id.desc())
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
        self.weather = inputs.weather if inputs else db.get(WeatherData, self.rule.weather_data_id)
        self.economics = inputs.economics if inputs else db.get(
            EconomicsData, self.rule.economics_data_id
        )
        self.demographics = inputs.demographics if inputs else db.get(
            DemographicsData, self.rule.demographics_data_id
        )
        if self.weather is None or self.economics is None or self.demographics is None:
            raise HTTPException(500, "Simulation rule references missing input data")

        self.weather_catalog = list(db.scalars(
            select(WeatherData)
            .order_by(WeatherData.weather_type, WeatherData.severity, WeatherData.id)
        ))
        self.weather_profiles = [
            profile for profile in self.weather_catalog
            if profile.weather_type == self.weather.weather_type
        ]
        self.economic_catalog = list(db.scalars(
            select(EconomicsData).order_by(EconomicsData.id)
        ))
        self.baseline_economics = db.scalars(
            select(EconomicsData).where(EconomicsData.name == "baseline")
        ).first()
        self.demographic_catalog = list(db.scalars(
            select(DemographicsData).order_by(DemographicsData.id)
        ))

    def _load_city_map_configuration(self, db: Session, city_map_id: str | None) -> None:
        """Load map demographics and validate its preferred weather profiles."""
        self.city_map = db.get(CityMap, city_map_id) if city_map_id else None
        if city_map_id and self.city_map is None:
            raise HTTPException(404, "City map not found")
        if self.city_map is None:
            self.base_demographics = None
            self.city_annual_rates = None
            self.housing_thresholds = HousingThresholds()
            self.geography = None
            self.popular_weather_conditions = {}
            return

        self.base_demographics, self.city_annual_rates, self.housing_thresholds = (
            validate_city_map_configuration(self.city_map)
        )
        self.geography = validate_city_map_geography(self.city_map)
        popular_conditions = self.city_map.popular_weather_conditions
        if popular_conditions is None:
            popular_conditions = {}
        if not isinstance(popular_conditions, dict) or any(
            not isinstance(label, str)
            or not label.strip()
            or not isinstance(profile_name, str)
            or not profile_name.strip()
            for label, profile_name in popular_conditions.items()
        ):
            raise HTTPException(503, "City map popular weather conditions are invalid")

        known_weather_names = {profile.name for profile in self.weather_catalog}
        unknown_weather_names = set(popular_conditions.values()) - known_weather_names
        if unknown_weather_names:
            raise HTTPException(
                503,
                "City map references unknown WeatherData names: "
                + ", ".join(sorted(unknown_weather_names)),
            )

        eligible_profiles = (
            profile for profile in self.weather_catalog
            if profile.name in popular_conditions.values()
        )
        has_disaster_profile = False
        for profile in eligible_profiles:
            if not isinstance(profile.metadata_json, dict):
                raise HTTPException(503, f"Weather metadata is invalid: {profile.name}")
            family = profile.metadata_json.get("hazard_family")
            if not isinstance(family, str) or not family:
                raise HTTPException(503, f"Weather hazard family is invalid: {profile.name}")
            if family not in {"reference", "benign_weather"}:
                has_disaster_profile = True
        if popular_conditions and not has_disaster_profile:
            raise HTTPException(
                503,
                "City map popular weather conditions do not include a hazard profile",
            )
        self.popular_weather_conditions = dict(popular_conditions)

    def _validate_rule_parameters(self, has_selected_inputs: bool) -> None:
        """Validate simulation rule and selected input values before running."""
        self.inputs = SimulationInputs(
            demographics=self.demographics,
            economics=self.economics,
            weather=self.weather,
        )
        self.p = self.rule.hyperparameters
        if not isinstance(self.p, dict):
            raise HTTPException(422, "Simulation hyperparameters must be an object")
        if (
            not isinstance(self.p.get("decades"), int)
            or isinstance(self.p["decades"], bool)
            or not 1 <= self.p["decades"] <= 10
        ):
            raise HTTPException(422, "Simulation horizon must be between 1 and 10 decades")

        probability = self.p.get(
            "weather_disaster_probability",
            DEFAULT_WEATHER_DISASTER_PROBABILITY,
        )
        if (
            not isinstance(probability, (int, float))
            or isinstance(probability, bool)
            or not math.isfinite(probability)
            or not 0 <= probability <= 1
        ):
            raise HTTPException(422, "Weather disaster probability must be between 0 and 1")
        self.weather_disaster_probability = float(probability)

        if (
            not math.isfinite(self.economics.recession_severity)
            or not 0 <= self.economics.recession_severity <= 100
            or not math.isfinite(self.demographics.growth_per_decade)
            or not -0.2 <= self.demographics.growth_per_decade <= 0.3
            or not math.isfinite(self.demographics.people_per_home)
            or not 0 < self.demographics.people_per_home <= 100
        ):
            status_code = 503 if has_selected_inputs else 422
            raise HTTPException(status_code, "Simulation data is outside supported bounds")

        self.weather_profile = resolve_weather_profile(
            self.weather_profiles,
            self.weather.weather_type,
            self.weather.severity,
        )
        resilience_cap = self.p.get("weather_resilience_cap")
        if (
            not isinstance(resilience_cap, (int, float))
            or isinstance(resilience_cap, bool)
            or not math.isfinite(resilience_cap)
            or not 0 <= resilience_cap <= 1
        ):
            raise HTTPException(422, "Weather resilience cap is outside supported bounds")
        self.weather_resilience_cap = float(resilience_cap)

        unrest_year = self.p.get("unrest_year")
        if (
            not isinstance(unrest_year, int)
            or isinstance(unrest_year, bool)
            or not 1 <= unrest_year <= self.p["decades"] * 10
            or unrest_year % 10
        ):
            raise HTTPException(
                422,
                "Unrest year is outside the simulation horizon",
            )
        for key in ("unrest_threshold", "unrest_loss"):
            value = self.p.get(key)
            if (
                not isinstance(value, (int, float))
                or isinstance(value, bool)
                or not math.isfinite(value)
                or not 0 <= value <= 100
            ):
                raise HTTPException(
                    422,
                    f"{key.replace('_', ' ').capitalize()} is outside supported bounds",
                )
        lesson_scale = self.p.get("lesson_impact_scale")
        if (
            not isinstance(lesson_scale, (int, float))
            or isinstance(lesson_scale, bool)
            or not math.isfinite(lesson_scale)
            or lesson_scale < 0
        ):
            raise HTTPException(422, "Lesson impact scale must be finite and non-negative")
        pollution_normalizer = self.p.get("pollution_normalizer")
        if (
            not isinstance(pollution_normalizer, (int, float))
            or isinstance(pollution_normalizer, bool)
            or not math.isfinite(pollution_normalizer)
            or pollution_normalizer <= 0
        ):
            raise HTTPException(422, "Pollution normalizer must be finite and greater than 0")

    def _configure_city_layout(
        self,
        db: Session,
        city: CityInput,
        grid: CityMapGrid | None,
    ) -> None:
        """Load building and lesson data, then validate the submitted layout."""
        self.buildings = {building.key: building for building in db.scalars(select(Building))}
        self.lessons = {
            lesson.key: lesson
            for lesson in db.scalars(select(Lesson).where(
                Lesson.language_code == "en",
                Lesson.status == "published",
            ))
        }
        self.river = grid.river if grid else RIVER
        width, height = (grid.width, grid.height) if grid else (GRID_WIDTH, GRID_HEIGHT)
        protected = {(area.x, area.y) for area in grid.natural_areas} if grid else set()
        if len(city.placements) > width * height:
            raise HTTPException(422, "Too many placements for this map")

        occupied: set[tuple[int, int]] = set()
        for placement in city.placements:
            if placement.type not in self.buildings:
                raise HTTPException(422, f"Unknown building: {placement.type}")
            point = (placement.x, placement.y)
            if (
                placement.x >= width
                or placement.y >= height
                or point in occupied
                or not valid_placement_terrain(
                    placement.x, placement.y, placement.type, self.river, protected
                )
            ):
                raise HTTPException(422, "Duplicate placement or invalid terrain")
            occupied.add(point)

        if any(
            key not in self.lessons or score < 0 or score > 6
            for key, score in city.mastery.items()
        ):
            raise HTTPException(422, "Invalid lesson mastery")

        self.counts = Counter(placement.type for placement in city.placements)
        self.lesson_by_order = {
            lesson.sort_order: lesson.key for lesson in self.lessons.values()
        }
        self.unlocked_categories = (
            category_scores(city.lesson_path, city.mastery, self.lessons)
            if city.lesson_path
            else None
        )
        self._validate_building_unlocks(city)
        self.metrics_calculator = CityMetricsCalculator(
            city=city,
            buildings=self.buildings,
            lessons=self.lessons,
            demographics=self.demographics,
            parameters=self.p,
            base_population=(
                self.base_demographics.base_population if self.base_demographics else None
            ),
            base_housing_units=(
                self.base_demographics.base_housing_units if self.base_demographics else 0
            ),
            average_household_size=(
                self.base_demographics.base_average_household_size
                if self.base_demographics
                else self.demographics.people_per_home
            ),
            housing_thresholds=self.housing_thresholds,
            river=self.river,
            counts=self.counts,
            lesson_by_order=self.lesson_by_order,
            unlocked_categories=self.unlocked_categories,
        )

    def _validate_building_unlocks(self, city: CityInput) -> None:
        """Reject placed buildings whose lesson category or unlock score is missing."""
        for placement in city.placements:
            building = self.buildings[placement.type]
            unlock = building.metadata_json["unlockLesson"]
            if unlock < 0:
                continue
            if self.unlocked_categories is not None:
                category = building.metadata_json.get("category")
                if category not in self.unlocked_categories:
                    raise HTTPException(422, f"Building is locked: {placement.type}")
                continue
            lesson_key = self.lesson_by_order.get(unlock)
            if lesson_key is None or city.mastery.get(lesson_key, 0) < 3:
                raise HTTPException(422, f"Building is locked: {placement.type}")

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
        """Validate prerequisites and return the simulation's initial population."""
        if not self.metrics_calculator.has_residential_building:
            raise HTTPException(422, "A residential building is required to run the simulation")
        if self.baseline_economics is None:
            raise HTTPException(503, "Economic baseline scenario is unavailable")
        for profile in (self.economics, self.baseline_economics):
            try:
                EconomicsSeed.model_validate({
                    "name": profile.name,
                    "recession_severity": profile.recession_severity,
                    "metadata_json": profile.metadata_json,
                })
            except ValidationError as error:
                raise HTTPException(
                    503, f"Economic scenario {profile.name} does not match the v3 catalog schema"
                ) from error

        initial_population = self.metrics_calculator.initial_population
        if not math.isfinite(initial_population) or initial_population <= 0:
            raise HTTPException(503, "Initial demographic population is invalid")
        return initial_population

    def _infrastructure_indices(self, initial_population: float) -> tuple[float, float]:
        """Calculate starting infrastructure and education indices from placements."""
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

        infrastructure_index = min(100, 50 + infrastructure_capacity / initial_population * 50)
        education_access_index = min(100, education_capacity / initial_population * 100)
        return infrastructure_index, education_access_index

    def _plan_scenarios(
        self, horizon: int,
    ) -> list[tuple[int, DemographicsData, EconomicsData]]:
        """Delegate demographic and economic planning to the planner object."""
        return self._scenario_planner().plan_scenarios(horizon)

    def _plan_weather(
        self, horizon: int,
    ) -> tuple[dict[int, WeatherData], dict[int, WeatherData]]:
        """Delegate weather planning and expose the plan on the engine."""
        plan = self._scenario_planner().plan_weather(horizon)
        self.weather_years = list(plan.years)
        self.weather_plan = list(plan.scheduled)
        self.weather_event_years = list(plan.event_years)
        self.weather_event_plan = list(plan.events)
        self.weather = self.weather_plan[0][1]
        self.weather_profiles = [
            profile for profile in self.weather_catalog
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
        """Resolve selected scenarios and an optional forecast."""
        _, demographic, economic = self.scenario_plan[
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
            forecast_horizon = math.ceil(year / 10)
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
            year = (
                (current_year - 1) // SIMULATION_STEP_YEARS + 1
            ) * SIMULATION_STEP_YEARS
            stage_start = year - SIMULATION_STEP_YEARS + 1
            if current_year == stage_start:
                self._prepare_timeline_stage(state, year)
            if current_year == year:
                self._activate_timeline_stage(state)

            annual_state, economy_state, population_scale = (
                self._advance_timeline_year(state, current_year)
            )
            (
                metrics,
                weather_events,
                weather_effect,
            ) = self._process_weather_year(
                state, current_year, year, economy_state, population_scale
            )
            annual_state["housing"] = metrics["housing"]
            annual_state["weather_events"] = weather_events
            annual_state["weatherEffect"] = (
                weather_effect if state.weather_occurred else None
            )
            self.annual_history.append({"year": current_year, **annual_state})
            if current_year != year:
                continue

            self._record_timeline_stage(
                state,
                year,
                annual_state,
                metrics,
                weather_effect,
            )
            if state.collapse_year:
                break

        logger.info(
            "Completed city simulation rule_id=%s steps=%d collapsed=%s",
            self.rule.id,
            len(state.results),
            bool(state.collapse_year),
        )
        return state.results

    def _initialize_timeline_state(
        self, initial_population: float
    ) -> _TimelineState:
        """Prepare simulation plans and annual state before stepping."""
        horizon = self.p["decades"] * 10
        (
            infrastructure_index,
            education_access_index,
        ) = self._infrastructure_indices(
            initial_population
        )
        self.scenario_plan = self._plan_scenarios(horizon)
        historical_engine = HistoricalSimulationEngine(
            demographics=self.demographics,
            economics=self.economics,
            baseline_economics=self.baseline_economics,
            annual_rates=(
                self.city_annual_rates.model_dump()
                if self.city_annual_rates
                else None
            ),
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
        self.historical_events = historical_engine.historical_events
        self.annual_history = []
        (
            scheduled_weather,
            scheduled_weather_events,
        ) = self._plan_weather(horizon)
        self.forecasts = []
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
    ) -> tuple[dict[str, Any], dict[str, Any], float]:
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
        return annual_state, economy_state, population_scale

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

        matching_profiles = [
            profile for profile in self.weather_catalog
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
        current_year: int,
        stage_year: int,
        economy_state: dict[str, Any],
        population_scale: float,
    ) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, float]]:
        """Apply scheduled weather events and lingering annual effects."""
        metrics, weather_effect = self._scheduled_weather_effect(
            state,
            current_year,
            stage_year,
            population_scale,
        )
        weather_events = []
        if weather_effect is not None:
            weather_events.append(
                self._record_weather_event(state, current_year, weather_effect)
            )

        current_weather_effect = {
            indicator: 0.0
            for indicator in ("wellbeing", "wealth", "happiness")
        }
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

        if weather_events:
            if metrics is None:
                raise RuntimeError("Weather event metrics are unavailable")
            weather_impacts = weather_events[0]["weather"]["effective_impacts"]
            base_scores = {
                "wellbeing": metrics["wb"]
                + rounded(economy_state["wellbeing_score_delta"]),
                "wealth": metrics["we"]
                + rounded(economy_state["wealth_score_delta"]),
                "happiness": metrics["ha"]
                + rounded(economy_state["happiness_score_delta"]),
            }
            for indicator, current_effect in current_weather_effect.items():
                weather_impact = weather_impacts[indicator]
                base_score = (
                    base_scores[indicator] + rounded(current_effect)
                )
                if weather_impact < 0 and base_score < 50:
                    state.pending_weather_penalty += 10
                    break
        if metrics is None:
            metrics = self.metrics(population_scale)
        return metrics, weather_events, current_weather_effect

    def _create_timeline_stage_outcome(
        self,
        state: _TimelineState,
        year: int,
        annual_state: dict[str, Any],
        metrics: dict[str, Any],
        current_weather_effect: dict[str, float],
    ) -> _TimelineStageOutcome:
        """Gather metric changes, penalties, and events for a report."""
        economy_state = annual_state["economy"]
        outcome = _TimelineStageOutcome(
            wellbeing=metrics["wb"]
            + rounded(economy_state["wellbeing_score_delta"]),
            wealth=metrics["we"] + rounded(
                economy_state["wealth_score_delta"]
            ),
            happiness=metrics["ha"]
            + rounded(economy_state["happiness_score_delta"]),
            events=state.pending_weather_events,
            historical_events=annual_state["historicalEvents"],
            penalty=state.pending_weather_penalty,
        )
        state.pending_weather_events = []
        state.pending_weather_penalty = 0

        self._apply_economic_event_penalty(state, year, outcome)
        self._apply_weather_stage_effects(
            state, year, current_weather_effect, outcome
        )
        self._append_unrest_and_historical_events(year, outcome)
        return outcome

    def _apply_economic_event_penalty(
        self,
        state: _TimelineState,
        year: int,
        outcome: _TimelineStageOutcome,
    ) -> None:
        """Apply the low-wealth penalty when an economic event starts."""
        economic_event_started = any(
            event.start_year == year
            and event.event_id.startswith("economic:")
            for event in state.historical_engine.events.events
        )
        if economic_event_started and outcome.wealth < 50:
            outcome.penalty += 5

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
                outcome.penalty += 10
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
        year: int,
        annual_state: dict[str, Any],
        metrics: dict[str, Any],
        current_weather_effect: dict[str, float],
    ) -> None:
        """Apply five-year scoring rules and append the stage report."""
        if state.stage_forecast is not None:
            self.forecasts.append({"year": year, **state.stage_forecast})
        outcome = self._create_timeline_stage_outcome(
            state,
            year,
            annual_state,
            metrics,
            current_weather_effect,
        )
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
            "pop": metrics["pop"],
            "housing": metrics["housing"],
            "eventType": event_type,
            "eventOutcome": event_outcome,
            "events": outcome.events,
            "demographics": annual_state["demographics"],
            "economy": annual_state["economy"],
            "historicalEvents": outcome.historical_events,
            "weatherEffect": (
                current_weather_effect if state.weather_occurred else None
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
        outcome.wellbeing = max(0, min(100, outcome.wellbeing))
        outcome.wealth = max(0, min(100, outcome.wealth))
        outcome.happiness = max(0, min(100, outcome.happiness))
        minimum_score = min(
            outcome.wellbeing,
            outcome.wealth,
            outcome.happiness,
        )
        resilience_change = (
            6
            if minimum_score >= 70
            else -4
            if minimum_score >= 50
            else -15
            if minimum_score >= 35
            else -30
        )
        state.resilience = min(
            100,
            state.resilience + resilience_change - outcome.penalty,
        )
        weakest = min(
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
            event for event in events
            if event["type"] in (
                "recession",
                "weather",
                "weather_recovery",
                "unrest",
                "historical",
            )
        ]
        if len(reportable_events) == 1:
            event = reportable_events[0]
            return event["type"], event["outcome"]
        if reportable_events:
            return "multiple", None
        return None, None

    def summary(self, timeline: list[dict[str, Any]]) -> dict[str, int | str]:
        """Summarize the final simulation outcome and score."""
        if not timeline:
            raise ValueError("Simulation timeline cannot be empty")
        last = timeline[-1]
        mastery = list(self.city.mastery.values())
        average = sum(mastery) / (6 * len(mastery)) if mastery else 0
        score = rounded(((last["wb"] + last["we"] + last["ha"]) / 3 * 0.5
                         + last["R"] * 0.3 + average * 20)
                        * (last["dead"] / 100 if last["dead"] else 1))
        outcome = (
            "collapsed" if last["dead"]
            else "flourishing"
            if min(last["wb"], last["we"], last["ha"]) >= CITY_SCORE_TARGET
            and last["R"] >= RESILIENCE_TARGET
            else "fragile"
        )
        return {"score": score, "outcome": outcome}
