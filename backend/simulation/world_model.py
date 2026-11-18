"""Repositories and validators for persisted World Model inputs."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any, Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models.causal_relationship import CausalRelationship
from backend.models.simulation_event import SimulationEvent
from backend.models.world_state import WorldState
from backend.utils.logging_utils import get_logger


SUPPORTED_DOMAINS = frozenset({
    "weather",
    "economics",
    "demographics",
    "infrastructure",
    "environment",
    "governance",
})
DOMAIN_STATE_KEYS = {
    "infrastructure": ("infrastructure_state",),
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
}
ANNUAL_DOMAIN_KEYS = {
    "economics": "economy",
}
SUPPORTED_DIRECTIONS = frozenset({
    "positive",
    "negative",
    "mixed",
    "context_dependent",
    "unknown",
})
SUPPORTED_EFFECT_OPERATIONS = frozenset({"increase", "decrease", "set"})
SUPPORTED_EVENT_STATUSES = frozenset({
    "draft",
    "scheduled",
    "active",
    "completed",
    "cancelled",
})
CALIBRATED_IMPLEMENTATION_KEY = "implementation"
CALIBRATED_EVIDENCE_STATUS = "calibrated"

logger = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class WorldModelContext:
    """Read-only World Model inputs loaded for one simulation run."""

    world_state: WorldState | None
    joint_state: dict[str, Any]
    active_relationships: tuple[CausalRelationship, ...]
    scheduled_events: tuple[SimulationEvent, ...]

    @property
    def has_state(self) -> bool:
        """Return whether the context contains an authoritative state."""
        return self.world_state is not None


class WorldModelRepository:
    """Load and validate World Model database records."""

    def __init__(self, db: Session) -> None:
        """Create a repository for the supplied database session."""
        self.db = db

    def load_context(
        self,
        *,
        map_id: str | None,
        profile_id: str | None = None,
    ) -> WorldModelContext:
        """Load one profile-owned state plus map relationships and events.

        Args:
            map_id: City map identifier, or ``None`` for an unmapped run.
            profile_id: Owning profile used to isolate world-state revisions.

        Returns:
            A validated, read-only World Model context.
        """
        if map_id is None:
            return WorldModelContext(None, {}, (), ())

        world_state = self._load_latest_world_state(map_id, profile_id)
        joint_state = self._load_joint_state(world_state)
        relationships = self._load_relationships(map_id)
        events = self._load_events(map_id)
        return WorldModelContext(
            world_state=world_state,
            joint_state=joint_state,
            active_relationships=relationships,
            scheduled_events=events,
        )

    def _load_latest_world_state(
        self,
        map_id: str,
        profile_id: str | None,
    ) -> WorldState | None:
        query = select(WorldState).where(WorldState.map_id == map_id)
        if profile_id is not None:
            query = query.where(WorldState.profile_id == profile_id)
        return self.db.scalars(
            query.order_by(
                WorldState.simulation_year.desc(),
                WorldState.revision.desc(),
                WorldState.created_at.desc(),
            )
            .limit(1)
            .with_for_update()
        ).first()

    @staticmethod
    def _load_joint_state(world_state: WorldState | None) -> dict[str, Any]:
        if world_state is None:
            return {}
        if not isinstance(world_state.joint_state, dict):
            raise ValueError("World State joint_state must be an object")
        return dict(world_state.joint_state)

    def _load_relationships(
        self,
        map_id: str,
    ) -> tuple[CausalRelationship, ...]:
        rows = self.db.scalars(
            select(CausalRelationship)
            .where(
                CausalRelationship.is_active.is_(True),
                (CausalRelationship.map_id.is_(None))
                | (CausalRelationship.map_id == map_id),
            )
            .order_by(
                CausalRelationship.relationship_key.asc().nulls_first(),
                CausalRelationship.version.desc(),
                CausalRelationship.id.desc(),
            )
        ).all()
        resolver = CausalRelationshipResolver()
        return resolver.resolve_latest(rows)

    def _load_events(self, map_id: str) -> tuple[SimulationEvent, ...]:
        rows = self.db.scalars(
            select(SimulationEvent)
            .where(
                SimulationEvent.map_id == map_id,
                SimulationEvent.status.in_(("scheduled", "active")),
            )
            .order_by(
                SimulationEvent.start_year.asc(),
                SimulationEvent.event_key.asc(),
            )
        ).all()

        validator = SimulationEventValidator()
        eligible_events = []
        for event in rows:
            if validator.is_valid(event):
                eligible_events.append(event)
            else:
                logger.warning(
                    "Ignoring invalid World Model event id=%s key=%s",
                    event.id,
                    event.event_key,
                )
        return tuple(eligible_events)


class CausalRelationshipResolver:
    """Resolve global and map-specific causal relationship versions."""

    def resolve_latest(
        self,
        rows: Iterable[CausalRelationship],
    ) -> tuple[CausalRelationship, ...]:
        """Return the latest map-specific or global definition.

        Args:
            rows: Candidate relationship rows.

        Returns:
            Active definitions after version and map override resolution.
        """
        resolved: dict[tuple[str, ...], CausalRelationship] = {}
        for row in rows:
            key = self._logical_key(row)
            current = resolved.get(key)
            if self._takes_precedence(row, current):
                resolved[key] = row
        return tuple(resolved.values())

    @staticmethod
    def _logical_key(
        row: CausalRelationship,
    ) -> tuple[str, ...]:
        if row.relationship_key:
            return (row.relationship_key,)
        return (
            row.cause_domain,
            row.cause_variable,
            row.effect_domain,
            row.effect_variable,
        )

    @staticmethod
    def _takes_precedence(
        candidate: CausalRelationship,
        current: CausalRelationship | None,
    ) -> bool:
        if current is None:
            return True
        if (candidate.map_id is not None) != (current.map_id is not None):
            return candidate.map_id is not None
        if candidate.version != current.version:
            return candidate.version > current.version
        return candidate.id > current.id


class CausalRelationshipValidator:
    """Validate that a causal definition is safe for deterministic use."""

    def is_calibrated(self, row: CausalRelationship) -> bool:
        """Return whether a row has an explicit supported implementation.

        Args:
            row: Relationship definition to validate.

        Returns:
            ``True`` when the definition is safe for deterministic evaluation.
        """
        return (
            row.is_active
            and row.expected_direction in SUPPORTED_DIRECTIONS
            and row.cause_domain in SUPPORTED_DOMAINS
            and row.effect_domain in SUPPORTED_DOMAINS
            and self.is_identifier(row.cause_variable)
            and self.is_identifier(row.effect_variable)
            and self._has_conditions(row)
            and self._has_calibration(row)
        )

    def _has_conditions(self, row: CausalRelationship) -> bool:
        conditions = row.conditions
        return (
            isinstance(conditions, dict)
            and conditions.get(CALIBRATED_IMPLEMENTATION_KEY) == "linear_delta"
            and conditions.get("scale") in {"constant", "per_unit"}
            and self._has_valid_lag(row.lag_period)
            and self._has_valid_bounds(conditions.get("bounds"))
        )

    def _has_calibration(self, row: CausalRelationship) -> bool:
        conditions = row.conditions
        coefficient = conditions.get("coefficient")
        evidence = row.evidence
        return (
            isinstance(coefficient, (int, float))
            and not isinstance(coefficient, bool)
            and math.isfinite(float(coefficient))
            and isinstance(evidence, dict)
            and evidence.get("status") == CALIBRATED_EVIDENCE_STATUS
        )

    @staticmethod
    def _has_valid_bounds(bounds: Any) -> bool:
        if bounds is None:
            return True
        return (
            isinstance(bounds, list)
            and len(bounds) == 2
            and isinstance(bounds[0], (int, float))
            and isinstance(bounds[1], (int, float))
            and bounds[0] <= bounds[1]
        )

    @staticmethod
    def _has_valid_lag(lag_period: str | None) -> bool:
        if lag_period is None:
            return True
        return (
            CausalRelationshipValidator.parse_lag_years(lag_period)
            is not None
        )

    @staticmethod
    def parse_lag_years(lag_period: str | None) -> int | None:
        """Parse an explicit non-negative year lag.

        Args:
            lag_period: Integer or year-suffixed lag text.

        Returns:
            The lag length, or ``None`` when the format is unsupported.
        """
        if lag_period is None:
            return 0
        normalized = lag_period.strip().lower()
        pieces = normalized.split()
        if len(pieces) == 1 and pieces[0].isdigit():
            return int(pieces[0])
        if (
            len(pieces) == 2
            and pieces[0].isdigit()
            and pieces[1] in {"year", "years"}
        ):
            return int(pieces[0])
        return None

    @staticmethod
    def is_identifier(value: Any) -> bool:
        """Return whether a value is a valid World Model identifier."""
        return (
            isinstance(value, str)
            and re.fullmatch(r"[a-z][a-z0-9_]*", value) is not None
        )


class SimulationEventValidator:
    """Validate deterministic event envelopes and typed effects."""

    def is_valid(self, event: SimulationEvent) -> bool:
        """Return whether an event can be evaluated safely.

        Args:
            event: Persisted event candidate.

        Returns:
            ``True`` when the envelope and effects match the event contract.
        """
        return (
            event.status in SUPPORTED_EVENT_STATUSES
            and self._has_valid_type(event)
            and isinstance(event.trigger_condition, dict)
            and isinstance(event.causal_context, dict)
            and self._has_valid_payload(event.event_payload)
        )

    @staticmethod
    def _has_valid_type(event: SimulationEvent) -> bool:
        return (
            isinstance(event.event_type, str)
            and event.event_type.strip() == event.event_type
            and bool(event.event_type)
            and event.category in SUPPORTED_DOMAINS
        )

    def _has_valid_payload(self, payload: Any) -> bool:
        if not isinstance(payload, dict):
            return False
        if payload.get("schema_version") != "1.0":
            return False
        effects = payload.get("effects")
        return (
            isinstance(effects, list)
            and bool(effects)
            and all(self._is_valid_effect(effect) for effect in effects)
        )

    @staticmethod
    def _is_valid_effect(effect: Any) -> bool:
        if not isinstance(effect, dict):
            return False
        magnitude = effect.get("magnitude")
        return (
            effect.get("domain") in SUPPORTED_DOMAINS
            and CausalRelationshipValidator.is_identifier(
                effect.get("variable")
            )
            and effect.get("operation") in SUPPORTED_EFFECT_OPERATIONS
            and isinstance(magnitude, (int, float))
            and not isinstance(magnitude, bool)
            and math.isfinite(float(magnitude))
        )


def load_world_model_context(
    db: Session,
    *,
    map_id: str | None,
    profile_id: str | None = None,
) -> WorldModelContext:
    """Load World Model inputs through the repository.

    Args:
        db: Active database session.
        map_id: City map identifier, or ``None`` for an unmapped run.
        profile_id: Owning profile identifier.

    Returns:
        A validated World Model context.
    """
    return WorldModelRepository(db).load_context(
        map_id=map_id,
        profile_id=profile_id,
    )


def find_world_variable(
    joint_state: dict[str, Any],
    domain: str,
    variable: str,
    annual_state: dict[str, Any] | None = None,
) -> int | float | None:
    """Resolve a numeric variable from annual or canonical state.

    Args:
        joint_state: Canonical World State JSON representation.
        domain: Stable domain identifier.
        variable: Stable variable identifier.
        annual_state: Optional in-progress annual transition.

    Returns:
        The numeric value, or ``None`` when the variable is unavailable.
    """
    annual_value = _find_nested_number(annual_state, domain, variable)
    if annual_value is not None:
        return annual_value

    domains = joint_state.get("domains")
    domain_state = domains.get(domain) if isinstance(domains, dict) else None
    if not isinstance(domain_state, dict):
        return None
    for key in ("state", None):
        candidate = domain_state.get(key) if key else domain_state
        value = _numeric_value(candidate, variable)
        if value is not None:
            return value
    for container_name in DOMAIN_STATE_KEYS.get(domain, ()):
        value = _numeric_value(domain_state.get(container_name), variable)
        if value is not None:
            return value

    indicators = joint_state.get("indicators")
    return _numeric_value(indicators, variable)


def _find_nested_number(
    annual_state: dict[str, Any] | None,
    domain: str,
    variable: str,
) -> int | float | None:
    if annual_state is None:
        return None
    annual_domain = ANNUAL_DOMAIN_KEYS.get(domain, domain)
    domain_value = annual_state.get(annual_domain)
    nested_value = _numeric_value(domain_value, variable)
    if nested_value is not None:
        return nested_value
    return _numeric_value(annual_state, variable)


def _numeric_value(
    value: Any,
    key: str,
) -> int | float | None:
    if not isinstance(value, dict):
        return None
    nested = value.get(key)
    if isinstance(nested, (int, float)) and not isinstance(nested, bool):
        return nested
    return None
