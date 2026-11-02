"""City simulation inputs, validation, and forecasting."""

import math
from collections import Counter
from collections.abc import Callable

from fastapi import HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.config import config
from backend.game_agents.forecast import DefaultForecaster
from backend.models.building import Building
from backend.models.demographics_data import DemographicsData
from backend.models.economics_data import EconomicsData
from backend.models.lesson import Lesson
from backend.models.simulation_rule import SimulationRule
from backend.models.weather_data import WeatherData
from backend.services.city_maps import CityMapGrid
from backend.services.lesson_progression import category_scores
from backend.services.simulation_inputs import SimulationInputs

GRID_WIDTH = config.grid_width
GRID_HEIGHT = config.grid_height
GRID_CELL_SIZE = 1.18
GRID_CAPACITY = GRID_WIDTH * GRID_HEIGHT
_BASE_RIVER = [5, 5, 6, 6, 5, 4, 4, 5, 5, 5, 5, 5]
RIVER = _BASE_RIVER + [_BASE_RIVER[-1]] * (GRID_HEIGHT - len(_BASE_RIVER))
CONTENT_UNAVAILABLE_DETAIL = "Game content is not available for this language"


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
    def validate_default_grid(self):
        """Retain the configured bounds for requests without a map."""
        if self.city_map_id is None and (
            len(self.placements) > GRID_CAPACITY
            or any(item.x >= GRID_WIDTH or item.y >= GRID_HEIGHT for item in self.placements)
        ):
            raise ValueError("Placement is outside the configured grid")
        return self


def rounded(value):
    """Round a simulation value using half-up behavior."""
    return math.floor(value + 0.5)


class CitySimulation:
    """Run deterministic or hybrid city simulations."""

    def __init__(self, db: Session, city: CityInput, grid: CityMapGrid | None = None,
                 input_provider: Callable[[Session], SimulationInputs] | None = None):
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
        self.economics = economics
        self.demographics = demographics
        self.inputs = SimulationInputs(demographics=demographics, economics=economics, weather=weather)
        self.p = self.rule.hyperparameters
        if not isinstance(self.p.get("decades"), int) or not 1 <= self.p["decades"] <= 10:
            raise HTTPException(422, "Simulation horizon must be between 1 and 10 decades")
        if (not 0 <= self.weather.flood_severity <= 100
                or not 0 <= self.economics.recession_severity <= 100
                or not -0.1 <= self.demographics.growth_per_decade <= 0.2
                or self.demographics.people_per_home <= 0):
            raise HTTPException(503 if inputs else 422, "Simulation data is outside supported bounds")
        self.buildings = {b.key: b for b in db.scalars(select(Building).where(Building.language_code == "en"))}
        self.lessons = {lesson.key: lesson for lesson in db.scalars(select(Lesson).where(
            Lesson.language_code == "en",
            Lesson.status == "published",
        ))}
        self.city = city
        self.river = grid.river if grid else RIVER
        width, height = (grid.width, grid.height) if grid else (GRID_WIDTH, GRID_HEIGHT)
        if len(city.placements) > width * height:
            raise HTTPException(422, "Too many placements for this map")
        occupied = set()
        for item in city.placements:
            if item.type not in self.buildings:
                raise HTTPException(422, f"Unknown building: {item.type}")
            if (item.x >= width or item.y >= height or (item.x, item.y) in occupied
                    or ((item.x == self.river[item.y]) != (item.type == "bridge"))):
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

    def mastery(self, building):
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

    def impact(self, building, metric):
        """Return a building's configured impact for one metric."""
        return self.buildings[building].impact_scores[metric]

    def residents_multiplier(self, building):
        """Return the population multiplier for a building."""
        return self.buildings[building].metadata_json.get("residentMultiplier", 1 if building == "home" else 0)

    def metrics(self, growth: float = 1):
        """Calculate city population and wellbeing metrics."""
        housing_units = sum(count * self.residents_multiplier(key) for key, count in self.counts.items())
        pop = rounded(self.demographics.people_per_home * housing_units * growth)
        if not pop:
            return {"pop": 0, "wb": 0, "we": 0, "ha": 0}

        def coverage(kind, capacity=None):
            """Calculate service coverage for one building category."""
            if not self.counts[kind]:
                return 0
            capacity = capacity if capacity is not None else self.buildings[kind].metadata_json["capacity"]
            return min(1, self.counts[kind] * capacity * self.mastery(kind) / pop)
        homes = [item for item in self.city.placements if self.residents_multiplier(item.type) > 0]
        pollution = green = 0
        for home in homes:
            near_green = False
            for other in self.city.placements:
                distance = max(abs(other.x - home.x), abs(other.y - home.y))
                if other.type == "factory" and distance < 3:
                    pollution += self.residents_multiplier(home.type) / max(distance, 1)
                if other.type in ("park", "market") and distance < 3:
                    near_green = True
            green += near_green * self.residents_multiplier(home.type)
        pollution_ratio = min(1, pollution / (housing_units * self.p["pollution_normalizer"]))
        green_ratio = green / housing_units
        employment = min(1, sum(self.counts[k] * self.buildings[k].metadata_json["capacity"] * self.mastery(k)
                                for k in ("factory", "market") if self.counts[k]) / pop)
        left = any(item.type != "bridge" and item.x < self.river[item.y] for item in self.city.placements)
        right = any(item.type != "bridge" and item.x > self.river[item.y] for item in self.city.placements)
        isolation = self.impact("bridge", "happiness") if left and right and not self.counts["bridge"] else 0
        market_coverage = coverage("market", self.p["market_service_capacity"])
        values = {
            "wellbeing": self.impact("clinic", "wellbeing") * coverage("clinic")
                + self.impact("park", "wellbeing") * green_ratio
                - self.impact("factory", "wellbeing") * (1 - pollution_ratio),
            "wealth": self.impact("factory", "wealth") * employment
                + self.impact("school", "wealth") * coverage("school")
                + self.impact("market", "wealth") * market_coverage,
            "happiness": self.impact("park", "happiness") * green_ratio
                + self.impact("hall", "happiness") * coverage("hall")
                - self.impact("factory", "happiness") * (1 - pollution_ratio)
                + self.impact("market", "happiness") * market_coverage - isolation,
        }
        lesson_effects = {metric: 0.0 for metric in values}
        for key, score in self.city.mastery.items():
            for metric in values:
                lesson_effects[metric] += self.lessons[key].impact_scores[metric] * score / 6 * self.p["lesson_impact_scale"]
        for metric in values:
            values[metric] += max(-10, min(10, lesson_effects[metric]))
        core = {"home", "factory", "market", "bridge", "park", "clinic", "hall", "school"}
        for key in self.counts.keys() - core:
            for metric in values:
                values[metric] += (self.counts[key] * self.demographics.people_per_home / pop
                                   * self.mastery(key) * self.impact(key, metric))
        clamp = lambda value: max(0, min(100, rounded(value)))
        return {"pop": pop, "wb": clamp(values["wellbeing"]), "we": clamp(values["wealth"]), "ha": clamp(values["happiness"])}

    def timeline(self):
        """Simulate each decade and record shocks and resilience."""
        if not any(self.residents_multiplier(key) > 0 for key in self.counts):
            raise HTTPException(422, "A residential building is required to run the simulation")
        result, resilience, collapse, growth_factor = [], 100, 0, 1
        self.forecasts = []
        diversity = sum(self.counts[k] > 0 for k in ("factory", "market", "school")) / 3
        for decade in range(1, self.p["decades"] + 1):
            year = decade * 10
            growth = self.demographics.growth_per_decade
            flood = self.weather.flood_severity
            recession = self.economics.recession_severity
            if self.forecaster:
                prediction = self.forecaster.predict(flood, recession, growth, decade)
                self.forecasts.append({"year": year, **prediction})
                growth = prediction["growth_per_decade"]["p50"]
                flood = prediction["flood_severity"]["p50"]
                recession = prediction["recession_severity"]["p50"]
            growth_factor *= 1 + growth
            metrics = self.metrics(growth_factor)
            wb, we, ha = metrics["wb"], metrics["we"], metrics["ha"]
            event, outcome, penalty = None, None, 0
            if year == self.p["recession_year"]:
                loss = rounded(recession * (1 - diversity))
                we -= loss
                event, outcome = "recession", "income_loss_from_low_economic_diversity" if loss else "diversified_economy_absorbed_shock"
                if we < 50:
                    penalty += 5
            if year == self.p["flood_year"]:
                protection = (min(1, ((self.counts["clinic"] * self.buildings["clinic"].metadata_json["capacity"] * self.mastery("clinic") if self.counts["clinic"] else 0)
                                      + self.counts["park"] * self.p["flood_park_capacity"]) / metrics["pop"])
                              if metrics["pop"] else 0)
                loss = rounded(flood * (1 - protection))
                wb -= loss
                event, outcome = "flood", "insufficient_clinics_and_green_buffers" if loss > 12 else "protective_infrastructure_reduced_damage"
                if wb < 50:
                    penalty += 10
            if year == self.p["unrest_year"]:
                event = "unrest"
                if ha < self.p["unrest_threshold"]:
                    ha -= self.p["unrest_loss"]
                    penalty += 10
                    outcome = "unrest_after_low_happiness"
                else:
                    outcome = "city_remained_calm"
            wb, we, ha = max(0, wb), max(0, we), max(0, ha)
            minimum = min(wb, we, ha)
            resilience = min(100, resilience + (6 if minimum >= 70 else -4 if minimum >= 50 else -15 if minimum >= 35 else -30) - penalty)
            weakest = min([["wellbeing", wb], ["wealth", we], ["happiness", ha]], key=lambda pair: pair[1])
            if resilience <= 0:
                resilience, collapse = 0, year
            result.append({"yr": year, "wb": wb, "we": we, "ha": ha, "R": resilience, "pop": metrics["pop"],
                           "eventType": event, "eventOutcome": outcome, "w": weakest, "dead": collapse})
            if collapse:
                break
        return result

    def summary(self, timeline):
        """Summarize the final simulation outcome and score."""
        last = timeline[-1]
        mastery = list(self.city.mastery.values())
        average = sum(mastery) / (6 * len(mastery)) if mastery else 0
        score = rounded(((last["wb"] + last["we"] + last["ha"]) / 3 * 0.5
                         + last["R"] * 0.3 + average * 20)
                        * (last["dead"] / 100 if last["dead"] else 1))
        outcome = ("collapsed" if last["dead"] else
                   "flourishing" if min(last["wb"], last["we"], last["ha"], last["R"]) >= 70 else "fragile")
        return {"score": score, "outcome": outcome}
