"""Deterministic World Model causal and event state transitions."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
import math
from typing import Any, Mapping

from backend.models.simulation_event import SimulationEvent
from backend.simulation.world_model import (
    CausalRelationshipValidator,
    WorldModelContext,
    find_world_variable,
)


METRIC_VARIABLES = frozenset({"wellbeing", "wealth", "happiness"})
POPULATION_VARIABLES = frozenset({"population", "population_growth_rate"})
ECONOMIC_VARIABLES = frozenset({
    "recession_severity",
    "investment_index",
})
SCORE_VARIABLES = METRIC_VARIABLES | {"resilience"}
DOMAIN_CONTAINER_KEYS = {
    "environment": (
        "environment_state",
        "resource_state",
        "hazard_state",
    ),
    "governance": (
        "political_state",
        "governance_state",
        "public_finance_state",
    ),
    "infrastructure": ("infrastructure_state",),
}


@dataclass(frozen=True, slots=True)
class WorldModelStageEffects:
    """Accumulated effects exposed to stage scoring."""

    modifiers: dict[str, float]
    events: list[dict[str, Any]]


@dataclass(frozen=True, slots=True)
class CompiledCausalRelationship:
    """Immutable executable projection of a calibrated database relationship."""

    relationship_id: int
    cause_domain: str
    cause_variable: str
    effect_domain: str
    effect_variable: str
    lag_years: int
    coefficient: float
    scale: str
    bounds: tuple[float, float] | None


@dataclass(slots=True)
class WorldModelTransition:
    """Apply persisted causal definitions and events to one timeline."""

    context: WorldModelContext
    input_domain_state: dict[str, dict[str, Any]] = field(init=False)
    domain_state: dict[str, dict[str, Any]] = field(init=False)
    applied_event_ids: set[str] = field(default_factory=set)
    evaluated_relationship_ids: set[int] = field(default_factory=set)
    applied_relationship_ids: set[int] = field(default_factory=set)
    pending_modifiers: dict[str, float] = field(default_factory=dict)
    pending_events: list[dict[str, Any]] = field(default_factory=list)
    compiled_relationships: tuple[CompiledCausalRelationship, ...] = field(
        init=False
    )
    events_by_start_year: dict[int, tuple[SimulationEvent, ...]] = field(
        init=False
    )
    active_events: tuple[SimulationEvent, ...] = field(init=False)

    def __post_init__(self) -> None:
        """Copy the input world domain state before any transition."""
        domains = self.context.joint_state.get("domains")
        self.input_domain_state = domains if isinstance(domains, dict) else {}
        self.domain_state = deepcopy(self.input_domain_state)
        self.compiled_relationships = self._compile_relationships()
        self.evaluated_relationship_ids.update(
            relationship.id
            for relationship in self.context.active_relationships
        )
        self.events_by_start_year, self.active_events = self._index_events()

    def _compile_relationships(
        self,
    ) -> tuple[CompiledCausalRelationship, ...]:
        validator = CausalRelationshipValidator()
        compiled = []
        for relationship in self.context.active_relationships:
            if not validator.is_calibrated(relationship):
                continue
            lag_years = validator.parse_lag_years(relationship.lag_period)
            if lag_years is None:
                continue
            conditions = relationship.conditions
            bounds = conditions.get("bounds")
            compiled.append(CompiledCausalRelationship(
                relationship_id=relationship.id,
                cause_domain=relationship.cause_domain,
                cause_variable=relationship.cause_variable,
                effect_domain=relationship.effect_domain,
                effect_variable=relationship.effect_variable,
                lag_years=lag_years,
                coefficient=float(conditions["coefficient"]),
                scale=conditions["scale"],
                bounds=(
                    (float(bounds[0]), float(bounds[1]))
                    if isinstance(bounds, list)
                    else None
                ),
            ))
        return tuple(compiled)

    def _index_events(
        self,
    ) -> tuple[dict[int, tuple[SimulationEvent, ...]], tuple[SimulationEvent, ...]]:
        events_by_start_year: dict[int, list[SimulationEvent]] = {}
        active_events = []
        for event in self.context.scheduled_events:
            if event.status == "active":
                active_events.append(event)
            else:
                events_by_start_year.setdefault(event.start_year, []).append(event)
        return (
            {
                start_year: tuple(events)
                for start_year, events in events_by_start_year.items()
            },
            tuple(active_events),
        )

    def read_indicator(
        self,
        name: str,
        default: int | float,
    ) -> int | float:
        """Return a finite numeric indicator or the supplied default.

        Args:
            name: Stable indicator name.
            default: Value used when the indicator is unavailable.

        Returns:
            The finite World State indicator or ``default``.
        """
        indicators = self.context.joint_state.get("indicators")
        if not isinstance(indicators, dict):
            return default
        value = indicators.get(name)
        return (
            value
            if isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(float(value))
            else default
        )

    def process_year(
        self,
        *,
        current_year: int,
        base_year: int,
        annual_state: dict[str, Any],
        active_annual_inputs: dict[str, float],
    ) -> None:
        """Apply eligible relationships and events for one calendar year.

        Args:
            current_year: One-based offset from the simulation base year.
            base_year: Calendar year represented by the input World State.
            annual_state: Mutable demographic and economic transition state.
            active_annual_inputs: Mutable economic and demographic inputs.
        """
        self._apply_relationships(
            current_year=current_year,
            annual_state=annual_state,
            active_annual_inputs=active_annual_inputs,
        )
        self._apply_events(
            absolute_year=base_year + current_year,
            annual_state=annual_state,
            active_annual_inputs=active_annual_inputs,
        )

    def consume_stage_effects(self) -> WorldModelStageEffects:
        """Return and clear effects waiting for one stage checkpoint.

        Returns:
            A stable copy of pending modifiers and events.
        """
        effects = WorldModelStageEffects(
            modifiers=dict(self.pending_modifiers),
            events=list(self.pending_events),
        )
        self.pending_modifiers.clear()
        self.pending_events.clear()
        return effects

    def _apply_relationships(
        self,
        *,
        current_year: int,
        annual_state: dict[str, Any],
        active_annual_inputs: dict[str, float],
    ) -> None:
        for relationship in self.compiled_relationships:
            if current_year < relationship.lag_years:
                continue

            magnitude = self._relationship_magnitude(
                relationship,
                annual_state,
            )
            if magnitude == 0:
                continue
            applied = self._apply_effect(
                domain=relationship.effect_domain,
                variable=relationship.effect_variable,
                operation="increase" if magnitude > 0 else "decrease",
                magnitude=abs(magnitude),
                annual_state=annual_state,
                active_annual_inputs=active_annual_inputs,
            )
            if applied:
                self.applied_relationship_ids.add(
                    relationship.relationship_id
                )

    def _relationship_magnitude(
        self,
        relationship: CompiledCausalRelationship,
        annual_state: dict[str, Any],
    ) -> float:
        cause_value = find_world_variable(
            self.context.joint_state,
            relationship.cause_domain,
            relationship.cause_variable,
            annual_state,
        )
        if cause_value is None:
            return 0.0

        coefficient = relationship.coefficient
        magnitude = (
            float(cause_value) * coefficient
            if relationship.scale == "per_unit"
            else coefficient
        )
        return self._bound_magnitude(relationship.bounds, magnitude)

    @staticmethod
    def _bound_magnitude(
        bounds: tuple[float, float] | None,
        magnitude: float,
    ) -> float:
        if bounds is not None:
            minimum, maximum = bounds
            return max(minimum, min(maximum, magnitude))
        return magnitude

    def _apply_events(
        self,
        *,
        absolute_year: int,
        annual_state: dict[str, Any],
        active_annual_inputs: dict[str, float],
    ) -> None:
        candidates = (
            *self.events_by_start_year.get(absolute_year, ()),
            *self.active_events,
        )
        for event in candidates:
            if not self._event_is_eligible(event, absolute_year):
                continue
            self._apply_event(
                event,
                absolute_year=absolute_year,
                annual_state=annual_state,
                active_annual_inputs=active_annual_inputs,
            )

    def _event_is_eligible(
        self,
        event: SimulationEvent,
        absolute_year: int,
    ) -> bool:
        if str(event.id) in self.applied_event_ids:
            return False
        if event.status == "scheduled" and event.start_year != absolute_year:
            return False
        if event.status == "active" and (
            absolute_year < event.start_year
            or (
                event.end_year is not None
                and absolute_year > event.end_year
            )
        ):
            return False
        return (
            event.status in {"scheduled", "active"}
            and self._trigger_matches(event.trigger_condition, absolute_year)
        )

    def _apply_event(
        self,
        event: SimulationEvent,
        *,
        absolute_year: int,
        annual_state: dict[str, Any],
        active_annual_inputs: dict[str, float],
    ) -> None:
        if not all(
            self._can_apply_effect(
                effect["domain"],
                effect["variable"],
                effect["operation"],
                annual_state,
            )
            for effect in event.event_payload["effects"]
        ):
            return
        for effect in event.event_payload["effects"]:
            self._apply_effect(
                domain=effect["domain"],
                variable=effect["variable"],
                operation=effect["operation"],
                magnitude=float(effect["magnitude"]),
                annual_state=annual_state,
                active_annual_inputs=active_annual_inputs,
            )

        event_id = str(event.id)
        self.applied_event_ids.add(event_id)
        self.pending_events.append({
            "type": event.event_type,
            "outcome": "world_model_event_applied",
            "event_year": absolute_year,
            "world_model_event_id": event_id,
            "world_model_event_key": event.event_key,
            "title": event.title,
            "affected_domains": list(event.affected_domains),
        })

    def _can_apply_effect(
        self,
        domain: str,
        variable: str,
        operation: str,
        annual_state: dict[str, Any],
    ) -> bool:
        if variable in SCORE_VARIABLES:
            return operation in {"increase", "decrease"}
        if variable in POPULATION_VARIABLES:
            if variable == "population_growth_rate":
                return True
            return self._is_number(
                annual_state.get("demographics", {}).get("population")
            )
        if variable in ECONOMIC_VARIABLES:
            if variable == "recession_severity":
                return True
            return self._is_number(
                annual_state.get("economy", {}).get("investment_index")
            )

        domain_state = self.domain_state.get(domain, {})
        if not isinstance(domain_state, dict):
            return False
        target = self._find_domain_container(
            domain_state,
            domain,
            variable,
        )
        return self._is_number(target.get(variable)) or operation == "set"

    @staticmethod
    def _trigger_matches(
        trigger_condition: Mapping[str, Any],
        absolute_year: int,
    ) -> bool:
        target_year = trigger_condition.get("year")
        simulation_year = trigger_condition.get("simulation_year")
        if isinstance(target_year, int) and target_year != absolute_year:
            return False
        if (
            isinstance(simulation_year, int)
            and simulation_year != absolute_year
        ):
            return False
        minimum_year = trigger_condition.get("min_year")
        maximum_year = trigger_condition.get("max_year")
        return not (
            isinstance(minimum_year, int) and absolute_year < minimum_year
            or isinstance(maximum_year, int) and absolute_year > maximum_year
        )

    def _apply_effect(
        self,
        *,
        domain: str,
        variable: str,
        operation: str,
        magnitude: float,
        annual_state: dict[str, Any],
        active_annual_inputs: dict[str, float],
    ) -> bool:
        if variable in SCORE_VARIABLES:
            return self._apply_modifier(variable, operation, magnitude)
        if (
            variable in POPULATION_VARIABLES
            and annual_state is not None
        ):
            return self._apply_population_effect(
                variable,
                operation,
                magnitude,
                annual_state,
                active_annual_inputs,
            )
        if (
            variable in ECONOMIC_VARIABLES
            and annual_state is not None
        ):
            return self._apply_economic_effect(
                variable,
                operation,
                magnitude,
                annual_state,
                active_annual_inputs,
            )
        return self._apply_domain_effect(
            domain,
            variable,
            operation,
            magnitude,
        )

    def _apply_modifier(
        self,
        variable: str,
        operation: str,
        magnitude: float,
    ) -> bool:
        current = self.pending_modifiers.get(variable, 0.0)
        self.pending_modifiers[variable] = self._calculate_value(
            current,
            operation,
            magnitude,
        )
        return True

    def _apply_population_effect(
        self,
        variable: str,
        operation: str,
        magnitude: float,
        annual_state: dict[str, Any],
        active_annual_inputs: dict[str, float],
    ) -> bool:
        if variable == "population_growth_rate":
            active_annual_inputs["growth"] = self._calculate_value(
                active_annual_inputs["growth"],
                operation,
                magnitude,
            )
            return True

        demographics = annual_state.setdefault("demographics", {})
        population = demographics.get("population")
        if not self._is_number(population):
            return False
        demographics["population"] = self._calculate_value(
            float(population),
            operation,
            magnitude,
        )
        return True

    def _apply_economic_effect(
        self,
        variable: str,
        operation: str,
        magnitude: float,
        annual_state: dict[str, Any],
        active_annual_inputs: dict[str, float],
    ) -> bool:
        if variable == "recession_severity":
            active_annual_inputs["recession"] = self._calculate_value(
                active_annual_inputs["recession"],
                operation,
                magnitude,
            )
            return True

        economy = annual_state.setdefault("economy", {})
        investment_index = economy.get("investment_index")
        if not self._is_number(investment_index):
            return False
        economy["investment_index"] = self._calculate_value(
            float(investment_index),
            operation,
            magnitude,
        )
        return True

    def _apply_domain_effect(
        self,
        domain: str,
        variable: str,
        operation: str,
        magnitude: float,
    ) -> bool:
        domain_state = self.domain_state.setdefault(domain, {})
        if not isinstance(domain_state, dict):
            return False
        target = self._find_domain_container(domain_state, domain, variable)
        existing = target.get(variable)
        if self._is_number(existing):
            target[variable] = self._calculate_value(
                float(existing),
                operation,
                magnitude,
            )
            return True
        if operation == "set":
            target[variable] = magnitude
            return True
        return False

    @staticmethod
    def _find_domain_container(
        domain_state: dict[str, Any],
        domain: str,
        variable: str,
    ) -> dict[str, Any]:
        container_names = DOMAIN_CONTAINER_KEYS.get(domain, ())
        for name in container_names:
            container = domain_state.get(name)
            if isinstance(container, dict) and variable in container:
                return container
        return domain_state

    @staticmethod
    def _calculate_value(
        base: float,
        operation: str,
        magnitude: float,
    ) -> float:
        if operation == "set":
            return magnitude
        if operation == "decrease":
            return base - magnitude
        return base + magnitude

    @staticmethod
    def _is_number(value: Any) -> bool:
        return isinstance(value, (int, float)) and not isinstance(value, bool)
