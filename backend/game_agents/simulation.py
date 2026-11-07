"""City simulation inputs, validation, and forecasting."""

import math
import random
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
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
    """A building placement on the city grid."""

    x: int = Field(ge=0, lt=30)
    y: int = Field(ge=0, lt=30)
    type: str = Field(min_length=1, max_length=80)


class CityInput(BaseModel):
    """Validated input for a city simulation."""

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
    if not grouped:
        raise HTTPException(503, "No weather scenario profiles are available")
    available = sorted(grouped)
    if len(available) > 1 and previous_type in grouped:
        available.remove(previous_type)
    generator = random.SystemRandom()
    selected_type = generator.choice(available)
    return generator.choice(grouped[selected_type])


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
    if not grouped:
        raise HTTPException(503, "No popular city weather profiles are available")
    available = sorted(grouped)
    if len(available) > 1 and previous_type in grouped:
        available.remove(previous_type)
    generator = random.SystemRandom()
    selected_type = generator.choice(available)
    return generator.choice(grouped[selected_type])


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
    if not grouped:
        raise HTTPException(503, "No disaster weather profiles are available")
    available = sorted(grouped)
    if len(available) > 1 and previous_type in grouped:
        available.remove(previous_type)
    generator = random.SystemRandom()
    selected_type = generator.choice(available)
    return generator.choice(grouped[selected_type])


@dataclass(frozen=True, slots=True)
class _StaticCityMetrics:
    """City metrics that do not change as population grows between decades."""

    pollution_ratio: float
    green_ratio: float
    employment_capacity: float
    service_capacities: Mapping[str, float]
    lesson_effects: Mapping[str, float]
    isolation: float
    custom_buildings: tuple[str, ...]


class CityMetricsCalculator:
    """Calculate city metrics while caching values fixed by the city layout."""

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
        self._housing_units = base_housing_units + sum(
            count * self.residents_multiplier(key)
            for key, count in counts.items()
        )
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

    def metrics(self, growth: float = 1) -> dict[str, Any]:
        """Calculate city population and wellbeing metrics."""
        if not math.isfinite(growth) or growth < 0:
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
        ) if self._placed_housing_units else 0
        green_ratio = green / self._placed_housing_units if self._placed_housing_units else 0
        employment_capacity = sum(
            self.counts[key]
            * self.buildings[key].metadata_json["capacity"]
            * self.mastery(key)
            for key in ("factory",)
            if self.counts[key]
        )
        service_capacities = {}
        for kind in ("clinic", "market", "school", "hall"):
            if not self.counts[kind]:
                service_capacities[kind] = 0
                continue
            capacity = self.buildings[kind].metadata_json["capacity"]
            service_capacities[kind] = (
                self.counts[kind] * capacity * self.mastery(kind)
            )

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

        self._static_metrics = _StaticCityMetrics(
            pollution_ratio=pollution_ratio,
            green_ratio=green_ratio,
            employment_capacity=employment_capacity,
            service_capacities=service_capacities,
            lesson_effects=lesson_effects,
            isolation=isolation,
            custom_buildings=tuple(self.counts.keys() - CORE_BUILDINGS),
        )
        return self._static_metrics


class CitySimulation:
    """Run deterministic or hybrid city simulations."""

    def __init__(
        self,
        db: Session,
        city: CityInput,
        grid: CityMapGrid | None = None,
        input_provider: Callable[[Session], SimulationInputs] | None = None,
    ) -> None:
        """Load and validate simulation inputs for a city."""
        query = select(SimulationRule)
        if city.rule_id is None:
            query = query.where(SimulationRule.active.is_(True)).order_by(SimulationRule.id.desc())
        else:
            query = query.where(SimulationRule.id == city.rule_id)
        rule = db.scalars(query).first()
        if rule is None:
            raise HTTPException(404, "Simulation rule not found")
        self.rule = rule
        if self.rule.engine_type not in ("deterministic", "hybrid"):
            raise HTTPException(422, "Simulation engine type is not supported")
        self.forecaster = DefaultForecaster(self.rule.agent_config.get("model", {})) if self.rule.engine_type == "hybrid" else None
        inputs = input_provider(db) if input_provider else None
        weather = inputs.weather if inputs else db.get(WeatherData, self.rule.weather_data_id)
        economics = inputs.economics if inputs else db.get(EconomicsData, self.rule.economics_data_id)
        demographics = inputs.demographics if inputs else db.get(DemographicsData, self.rule.demographics_data_id)
        if weather is None or economics is None or demographics is None:
            raise HTTPException(500, "Simulation rule references missing input data")
        self.weather = weather
        self.weather_catalog = list(db.scalars(
            select(WeatherData)
            .order_by(WeatherData.weather_type, WeatherData.severity, WeatherData.id)
        ))
        self.weather_profiles = [
            profile for profile in self.weather_catalog if profile.weather_type == weather.weather_type
        ]
        self.economics = economics
        self.economic_catalog = list(db.scalars(select(EconomicsData).order_by(EconomicsData.id)))
        self.baseline_economics = db.scalars(
            select(EconomicsData).where(EconomicsData.name == "baseline")
        ).first()
        self.demographics = demographics
        self.demographic_catalog = list(db.scalars(select(DemographicsData).order_by(DemographicsData.id)))
        self.city_map = db.get(CityMap, city.city_map_id) if city.city_map_id else None
        if city.city_map_id and self.city_map is None:
            raise HTTPException(404, "City map not found")
        if self.city_map is not None:
            self.base_demographics, self.city_annual_rates, self.housing_thresholds = (
                validate_city_map_configuration(self.city_map)
            )
            self.geography = validate_city_map_geography(self.city_map)
            popular_weather_conditions = self.city_map.popular_weather_conditions
            if popular_weather_conditions is None:
                popular_weather_conditions = {}
            if not isinstance(popular_weather_conditions, dict) or any(
                not isinstance(label, str)
                or not label.strip()
                or not isinstance(profile_name, str)
                or not profile_name.strip()
                for label, profile_name in popular_weather_conditions.items()
            ):
                raise HTTPException(503, "City map popular weather conditions are invalid")
            known_weather_names = {profile.name for profile in self.weather_catalog}
            unknown_weather_names = (
                set(popular_weather_conditions.values()) - known_weather_names
            )
            if unknown_weather_names:
                raise HTTPException(
                    503,
                    "City map references unknown WeatherData names: "
                    + ", ".join(sorted(unknown_weather_names)),
                )
            has_disaster_profile = False
            for profile in self.weather_catalog:
                if profile.name not in popular_weather_conditions.values():
                    continue
                if not isinstance(profile.metadata_json, dict):
                    raise HTTPException(503, f"Weather metadata is invalid: {profile.name}")
                family = profile.metadata_json.get("hazard_family")
                if not isinstance(family, str) or not family:
                    raise HTTPException(503, f"Weather hazard family is invalid: {profile.name}")
                if family not in {"reference", "benign_weather"}:
                    has_disaster_profile = True
            if popular_weather_conditions and not has_disaster_profile:
                raise HTTPException(
                    503,
                    "City map popular weather conditions do not include a hazard profile",
                )
            self.popular_weather_conditions = dict(popular_weather_conditions)
        else:
            self.base_demographics = None
            self.city_annual_rates = None
            self.housing_thresholds = HousingThresholds()
            self.geography = None
            self.popular_weather_conditions = {}
        self.inputs = SimulationInputs(demographics=demographics, economics=economics, weather=weather)
        self.p = self.rule.hyperparameters
        if (
            not isinstance(self.p.get("decades"), int)
            or isinstance(self.p["decades"], bool)
            or not 1 <= self.p["decades"] <= 10
        ):
            raise HTTPException(422, "Simulation horizon must be between 1 and 10 decades")
        weather_disaster_probability = self.p.get(
            "weather_disaster_probability",
            DEFAULT_WEATHER_DISASTER_PROBABILITY,
        )
        if (
            not isinstance(weather_disaster_probability, (int, float))
            or isinstance(weather_disaster_probability, bool)
            or not math.isfinite(weather_disaster_probability)
            or not 0 <= weather_disaster_probability <= 1
        ):
            raise HTTPException(422, "Weather disaster probability must be between 0 and 1")
        self.weather_disaster_probability = float(weather_disaster_probability)
        if (
            not math.isfinite(self.economics.recession_severity)
            or not 0 <= self.economics.recession_severity <= 100
            or not math.isfinite(self.demographics.growth_per_decade)
            or not -0.2 <= self.demographics.growth_per_decade <= 0.3
            or not math.isfinite(self.demographics.people_per_home)
            or not 0 < self.demographics.people_per_home <= 100
        ):
            raise HTTPException(503 if inputs else 422, "Simulation data is outside supported bounds")
        self.weather_profile = resolve_weather_profile(
            self.weather_profiles,
            self.weather.weather_type,
            self.weather.severity,
        )
        weather_resilience_cap = self.p.get("weather_resilience_cap")
        if (
            not isinstance(weather_resilience_cap, (int, float))
            or isinstance(weather_resilience_cap, bool)
            or not math.isfinite(weather_resilience_cap)
            or not 0 <= weather_resilience_cap <= 1
        ):
            raise HTTPException(422, "Weather resilience cap is outside supported bounds")
        self.weather_resilience_cap = float(weather_resilience_cap)
        for key in ("unrest_year",):
            event_year = self.p.get(key)
            if (
                not isinstance(event_year, int)
                or isinstance(event_year, bool)
                or not 1 <= event_year <= self.p["decades"] * 10
                or event_year % 10
            ):
                raise HTTPException(422, f"{key.replace('_', ' ').capitalize()} is outside the simulation horizon")
        for key in ("unrest_threshold", "unrest_loss"):
            value = self.p.get(key)
            if (
                not isinstance(value, (int, float))
                or isinstance(value, bool)
                or not math.isfinite(value)
                or not 0 <= value <= 100
            ):
                raise HTTPException(422, f"{key.replace('_', ' ').capitalize()} is outside supported bounds")
        self.buildings = {b.key: b for b in db.scalars(select(Building))}
        self.lessons = {lesson.key: lesson for lesson in db.scalars(select(Lesson).where(
            Lesson.language_code == "en",
            Lesson.status == "published",
        ))}
        self.city = city
        self.river = grid.river if grid else RIVER
        width, height = (grid.width, grid.height) if grid else (GRID_WIDTH, GRID_HEIGHT)
        protected = {(area.x, area.y) for area in grid.natural_areas} if grid else set()
        if len(city.placements) > width * height:
            raise HTTPException(422, "Too many placements for this map")
        occupied = set()
        for item in city.placements:
            if item.type not in self.buildings:
                raise HTTPException(422, f"Unknown building: {item.type}")
            if (item.x >= width or item.y >= height or (item.x, item.y) in occupied
                    or not valid_placement_terrain(item.x, item.y, item.type, self.river, protected)):
                raise HTTPException(422, "Duplicate placement or invalid terrain")
            occupied.add((item.x, item.y))
        if any(key not in self.lessons or score < 0 or score > 6 for key, score in city.mastery.items()):
            raise HTTPException(422, "Invalid lesson mastery")
        self.counts = Counter(item.type for item in city.placements)
        self.lesson_by_order = {lesson.sort_order: lesson.key for lesson in self.lessons.values()}
        self.unlocked_categories = category_scores(city.lesson_path, city.mastery, self.lessons) if city.lesson_path else None
        for item in city.placements:
            unlock = self.buildings[item.type].metadata_json["unlockLesson"]
            if unlock >= 0:
                if self.unlocked_categories is not None:
                    if self.buildings[item.type].metadata_json.get("category") not in self.unlocked_categories:
                        raise HTTPException(422, f"Building is locked: {item.type}")
                    continue
                lesson_key = self.lesson_by_order.get(unlock)
                if lesson_key is None:
                    raise HTTPException(422, f"Building is locked: {item.type}")
                if city.mastery.get(lesson_key, 0) < 3:
                    raise HTTPException(422, f"Building is locked: {item.type}")
        self.metrics_calculator = CityMetricsCalculator(
            city=self.city,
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
        self.forecasts: list[dict[str, Any]] = []
        logger.info(
            "Initialized city simulation rule_id=%s engine=%s placements=%d",
            self.rule.id,
            self.rule.engine_type,
            len(city.placements),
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

    def timeline(self) -> list[dict[str, Any]]:
        """Run annual transitions and report five-year stages."""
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
        logger.info(
            "Running city simulation rule_id=%s horizon=%d",
            self.rule.id,
            self.p["decades"],
        )
        initial_population = self.metrics_calculator.initial_population
        if not math.isfinite(initial_population) or initial_population <= 0:
            raise HTTPException(503, "Initial demographic population is invalid")

        infrastructure_capacity = 0.0
        school_capacity = 0.0
        for key, count in self.counts.items():
            if not count:
                continue
            building = self.buildings[key]
            category = building.metadata_json.get("category")
            capacity = building.metadata_json.get("capacity", 0)
            if (
                not isinstance(capacity, (int, float))
                or isinstance(capacity, bool)
                or not math.isfinite(capacity)
                or capacity < 0
            ):
                raise HTTPException(503, f"Building capacity is invalid: {key}")
            effective_capacity = count * capacity * self.mastery(key)
            if category in INFRASTRUCTURE_CATEGORIES:
                infrastructure_capacity += effective_capacity
            if category == "education":
                school_capacity += effective_capacity
        infrastructure_index = min(100, 50 + infrastructure_capacity / initial_population * 50)
        education_access_index = min(100, school_capacity / initial_population * 100)

        horizon = self.p["decades"] * 10
        self.scenario_plan: list[tuple[int, DemographicsData, EconomicsData]] = []
        for event_year in range(SIMULATION_STEP_YEARS, horizon + 1, SIMULATION_STEP_YEARS):
            demographic = _choose_demographic_event(self.demographic_catalog)
            economic = _choose_economic_event(self.economic_catalog)
            if (
                not math.isfinite(demographic.growth_per_decade)
                or not -0.2 <= demographic.growth_per_decade <= 0.3
                or not math.isfinite(demographic.people_per_home)
                or not 0 < demographic.people_per_home <= 100
            ):
                raise HTTPException(503, f"Demographic scenario {demographic.name} is outside supported bounds")
            try:
                EconomicsSeed.model_validate({
                    "name": economic.name, "recession_severity": economic.recession_severity,
                    "metadata_json": economic.metadata_json,
                })
            except ValidationError as error:
                raise HTTPException(503, f"Economic scenario {economic.name} does not match the v3 catalog schema") from error
            self.scenario_plan.append((event_year, demographic, economic))
        historical_engine = HistoricalSimulationEngine(
            demographics=self.demographics,
            economics=self.economics,
            baseline_economics=self.baseline_economics,
            annual_rates=(
                self.city_annual_rates.model_dump() if self.city_annual_rates else None
            ),
            housing_responses=self.housing_thresholds.model_dump(),
            initial_population=initial_population,
            housing_capacity=self.metrics_calculator.housing_capacity,
            infrastructure_index=infrastructure_index,
            education_access_index=education_access_index,
            demographic_event_year=SIMULATION_STEP_YEARS,
            recession_year=SIMULATION_STEP_YEARS,
            horizon_years=self.p["decades"] * 10,
            city_map_id=self.city.city_map_id,
            scenario_plan=self.scenario_plan,
        )
        self.historical_events = historical_engine.historical_events
        self.annual_history = []
        self.weather_years = _weather_event_years(self.p["decades"] * 10)
        self.weather_plan: list[tuple[int, WeatherData]] = []
        previous_weather_type: str | None = None
        for event_year in self.weather_years:
            if self.popular_weather_conditions:
                profile = _choose_city_weather_profile(
                    self.weather_catalog,
                    previous_weather_type,
                    self.popular_weather_conditions,
                )
            else:
                profile = _choose_weather_profile(self.weather_catalog, previous_weather_type)
            self.weather_plan.append((event_year, profile))
            previous_weather_type = profile.weather_type
        scheduled_weather = dict(self.weather_plan)
        self.weather_event_plan: list[tuple[int, WeatherData]] = []
        previous_disaster_type: str | None = None
        self.weather_event_years = _sample_weather_disaster_years(
            self.weather_years,
            self.weather_disaster_probability,
        )
        for event_year in self.weather_event_years:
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
            self.weather_event_plan.append((event_year, disaster_profile))
            previous_disaster_type = disaster_profile.weather_type
        scheduled_weather_events = dict(self.weather_event_plan)
        self.weather = self.weather_plan[0][1]
        self.weather_profiles = [
            profile for profile in self.weather_catalog if profile.weather_type == self.weather.weather_type
        ]
        self.weather_profile = resolve_weather_profile(
            self.weather_profiles, self.weather.weather_type, self.weather.severity,
        )
        self.inputs = SimulationInputs(
            demographics=self.demographics, economics=self.economics, weather=self.weather,
        )
        result, resilience, collapse = [], 100, 0
        self.forecasts = []
        active_weather: list[tuple[int, dict[str, Any]]] = []
        pending_weather_events: list[dict[str, Any]] = []
        pending_weather_penalty = 0
        weather_occurred = False
        annual_state: dict[str, Any] | None = None
        stage_inputs: dict[str, float] = {}
        stage_forecast: dict[str, dict[str, float]] | None = None
        active_annual_inputs = {
            "growth": self.demographics.growth_per_decade,
            "recession": self.economics.recession_severity,
        }
        active_household_size = self.metrics_calculator.average_household_size
        for current_year in range(1, self.p["decades"] * 10 + 1):
            year = ((current_year - 1) // SIMULATION_STEP_YEARS + 1) * SIMULATION_STEP_YEARS
            stage_start = year - SIMULATION_STEP_YEARS + 1
            if current_year == stage_start:
                demographic_scenario, economic_scenario = self.scenario_plan[
                    year // SIMULATION_STEP_YEARS - 1
                ][1:]
                weather_scenario = scheduled_weather[year]
                stage_inputs = {
                    "growth": demographic_scenario.growth_per_decade,
                    "weather": weather_scenario.severity,
                    "recession": economic_scenario.recession_severity,
                }
                stage_forecast = None
                if self.forecaster:
                    forecast_horizon_decade = math.ceil(year / 10)
                    prediction = self.forecaster.predict(
                        stage_inputs["weather"],
                        stage_inputs["recession"],
                        stage_inputs["growth"],
                        forecast_horizon_decade,
                    )
                    stage_forecast = prediction
                    stage_inputs = {
                        "growth": prediction["growth_per_decade"]["p50"],
                        "weather": prediction["weather_severity"]["p50"],
                        "recession": prediction["recession_severity"]["p50"],
                    }
            if current_year == year:
                active_annual_inputs = {
                    "growth": stage_inputs["growth"],
                    "recession": stage_inputs["recession"],
                }
                active_household_size = demographic_scenario.people_per_home
                self.metrics_calculator.set_market_conditions(
                    active_household_size,
                    self.metrics_calculator.investment_index,
                )
            annual_state = historical_engine.advance_year(
                year=current_year,
                growth_per_decade=active_annual_inputs["growth"],
                recession_severity=active_annual_inputs["recession"],
                housing_capacity=self.metrics_calculator.housing_units * active_household_size,
            )
            demographics_state = annual_state["demographics"]
            economy_state = annual_state["economy"]
            population_scale = demographics_state["population"] / initial_population
            self.metrics_calculator.set_market_conditions(
                active_household_size,
                economy_state["investment_index"],
            )
            metrics: dict[str, Any] | None = None
            weather_events: list[dict[str, Any]] = []
            if current_year in scheduled_weather_events:
                selected_weather = scheduled_weather_events[current_year]
                matching_profiles = [
                    profile for profile in self.weather_catalog
                    if profile.weather_type == selected_weather.weather_type
                ]
                forecast_matches_event_type = (
                    stage_forecast is not None
                    and scheduled_weather[year].weather_type == selected_weather.weather_type
                )
                weather_forecast = (
                    stage_forecast["weather_severity"]
                    if forecast_matches_event_type
                    else None
                )
                weather_severity = (
                    weather_forecast["p50"] if weather_forecast else selected_weather.severity
                )
                weather_profile = resolve_weather_profile(
                    matching_profiles, selected_weather.weather_type, weather_severity
                )
                if weather_profile.metadata.get("hazard_family") != "reference":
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
                    weather_occurred = True
                    active_weather.append((current_year, weather_effect))
                    effects = weather_effect["effective_impacts"]
                    outcome = (
                        "beneficial_conditions" if any(value > 0 for value in effects.values())
                        else "protective_infrastructure_reduced_impact"
                        if any(value < 0 for value in effects.values())
                        and any(value > 0 for value in weather_effect["resilience_factors"].values())
                        else "citywide_weather_scenario"
                    )
                    event = {
                        "type": "weather",
                        "outcome": outcome,
                        "event_year": current_year,
                        "weather": weather_effect,
                    }
                    weather_events.append(event)
                    pending_weather_events.append(event)

            current_weather_effect = {indicator: 0.0 for indicator in ("wellbeing", "wealth", "happiness")}
            remaining_weather = []
            for event_year, effect in active_weather:
                remaining = weather_effect_at_year(
                    effect, event_year=event_year, current_year=current_year
                )
                if any(remaining.values()):
                    remaining_weather.append((event_year, effect))
                    for indicator, value in remaining.items():
                        current_weather_effect[indicator] += value
            active_weather = remaining_weather
            if weather_events:
                if metrics is None:
                    raise RuntimeError("Weather event metrics are unavailable")
                base_scores = {
                    "wellbeing": metrics["wb"] + rounded(economy_state["wellbeing_score_delta"]),
                    "wealth": metrics["we"] + rounded(economy_state["wealth_score_delta"]),
                    "happiness": metrics["ha"] + rounded(economy_state["happiness_score_delta"]),
                }
                if any(
                    weather_events[0]["weather"]["effective_impacts"][indicator] < 0
                    and base_scores[indicator] + rounded(current_weather_effect[indicator]) < 50
                    for indicator in current_weather_effect
                ):
                    pending_weather_penalty += 10
            if metrics is None:
                metrics = self.metrics(population_scale)
            annual_state["housing"] = metrics["housing"]
            annual_state["weather_events"] = weather_events
            annual_state["weatherEffect"] = current_weather_effect if weather_occurred else None
            self.annual_history.append({"year": current_year, **annual_state})
            if current_year != year:
                continue

            if stage_forecast is not None:
                self.forecasts.append({"year": year, **stage_forecast})
            wb, we, ha = metrics["wb"], metrics["we"], metrics["ha"]
            wb += rounded(economy_state["wellbeing_score_delta"])
            we += rounded(economy_state["wealth_score_delta"])
            ha += rounded(economy_state["happiness_score_delta"])
            events, penalty = pending_weather_events, pending_weather_penalty
            pending_weather_events, pending_weather_penalty = [], 0
            if (
                any(event.start_year == year and event.event_id.startswith("economic:")
                    for event in historical_engine.events.events)
                and we < 50
            ):
                penalty += 5
            if weather_occurred:
                wb += rounded(current_weather_effect["wellbeing"])
                we += rounded(current_weather_effect["wealth"])
                ha += rounded(current_weather_effect["happiness"])
                for event_year, effect in active_weather:
                    if event_year == year:
                        continue
                    events.append({
                        "type": "weather_recovery",
                        "outcome": "weather_effect_recovering",
                        "event_year": event_year,
                        "weather": effect,
                    })
            if year == self.p["unrest_year"]:
                if ha < self.p["unrest_threshold"]:
                    ha -= self.p["unrest_loss"]
                    penalty += 10
                    unrest_outcome = "unrest_after_low_happiness"
                else:
                    unrest_outcome = "city_remained_calm"
                events.append({"type": "unrest", "outcome": unrest_outcome})
            historical_events = annual_state["historicalEvents"]
            events.extend(
                {
                    "type": "historical",
                    "outcome": "historical_event_active"
                    if historical_event["status"] == "active"
                    else "historical_event_recovering",
                    "historical_event": historical_event,
                }
                for historical_event in historical_events
            )
            wb, we, ha = (
                max(0, min(100, wb)),
                max(0, min(100, we)),
                max(0, min(100, ha)),
            )
            minimum = min(wb, we, ha)
            resilience = min(100, resilience + (6 if minimum >= 70 else -4 if minimum >= 50 else -15 if minimum >= 35 else -30) - penalty)
            weakest = min([["wellbeing", wb], ["wealth", we], ["happiness", ha]], key=lambda pair: pair[1])
            if resilience <= 0:
                resilience, collapse = 0, year
            reportable_events = [
                event for event in events
                if event["type"] in ("recession", "weather", "weather_recovery", "unrest", "historical")
            ]
            event = (
                reportable_events[0]["type"]
                if len(reportable_events) == 1
                else "multiple"
                if reportable_events
                else None
            )
            outcome = reportable_events[0]["outcome"] if len(reportable_events) == 1 else None
            result.append({"yr": year, "wb": wb, "we": we, "ha": ha, "R": resilience, "pop": metrics["pop"],
                           "housing": metrics["housing"],
                           "eventType": event, "eventOutcome": outcome, "events": events,
                           "demographics": demographics_state, "economy": economy_state,
                           "historicalEvents": historical_events,
                           "weatherEffect": current_weather_effect if weather_occurred else None,
                           "w": weakest, "dead": collapse})
            if collapse:
                break
        logger.info(
            "Completed city simulation rule_id=%s steps=%d collapsed=%s",
            self.rule.id,
            len(result),
            bool(collapse),
        )
        return result

    def summary(self, timeline: list[dict[str, Any]]) -> dict[str, int | str]:
        """Summarize the final simulation outcome and score."""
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
