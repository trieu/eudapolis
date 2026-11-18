"""Build immutable World Model snapshots for completed simulation runs."""

from __future__ import annotations

import hashlib
import json
from typing import TYPE_CHECKING, Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.models.city_map import CityMap
from backend.models.environment_data import EnvironmentData
from backend.models.governance_data import GovernanceData
from backend.models.infrastructure_data import InfrastructureData
from backend.models.simulation_event import SimulationEvent
from backend.models.world_state import WorldState

if TYPE_CHECKING:
    from backend.simulation.simulation import CityInput, CitySimulation


class WorldStateBuilder:
    """Persist the input and output domain snapshots for one mapped simulation."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def persist_simulation_run(
        self,
        *,
        city_map: CityMap,
        profile_id: str,
        simulation_run_id: str,
        city: CityInput,
        engine: CitySimulation,
        initial_metrics: dict[str, Any],
        timeline: list[dict[str, Any]],
        annual_history: list[dict[str, Any]],
        simulation_inputs: dict[str, Any],
        simulation_context: dict[str, Any],
    ) -> dict[str, Any]:
        """Store map-domain snapshots, aggregate states, and observed run events."""
        if not timeline or not annual_history:
            raise ValueError("World Model snapshots require a completed simulation")

        self.db.execute(
            select(CityMap.id)
            .where(CityMap.id == city_map.id)
            .with_for_update()
        )
        input_year = getattr(engine, "simulation_base_year", city_map.base_year)
        final_offset = annual_history[-1].get("year")
        if type(final_offset) is not int or final_offset <= 0:
            raise ValueError("Simulation final year is invalid for World Model")
        output_year = input_year + final_offset

        building_states = self._building_states(city, engine)
        input_infrastructure = self._infrastructure_state(
            building_states, initial_metrics
        )
        output_infrastructure = self._infrastructure_state(
            building_states, timeline[-1]
        )
        baseline = engine.world_baseline
        if baseline is None:
            raise ValueError("Mapped simulation requires a World Model baseline")
        input_infrastructure = {**baseline.infrastructure, **input_infrastructure}
        output_infrastructure = {**baseline.infrastructure, **output_infrastructure}

        current_versions = {
            InfrastructureData: self._latest_version(InfrastructureData, city_map.id),
            EnvironmentData: self._latest_version(EnvironmentData, city_map.id),
            GovernanceData: self._latest_version(GovernanceData, city_map.id),
        }
        world_model_domain_state = getattr(
            engine,
            "world_model_domain_state",
            None,
        )
        if not isinstance(world_model_domain_state, dict):
            world_model_domain_state = {}
        input_domain_state = getattr(
            engine,
            "world_model_input_domain_state",
            {},
        )
        if not isinstance(input_domain_state, dict):
            input_domain_state = {}
        source_snapshots: dict[str, list[Any]] = {}
        for model, extra in (
            (
                InfrastructureData,
                {
                    "building_states": building_states,
                    "infrastructure_state": input_infrastructure,
                },
            ),
            (
                EnvironmentData,
                {
                    "environment_state": baseline.environment,
                    "resource_state": baseline.resources,
                    "hazard_state": baseline.hazards,
                },
            ),
            (
                GovernanceData,
                {
                    "country_name": baseline.country_name,
                    "political_state": baseline.political,
                    "governance_state": baseline.governance,
                    "public_finance_state": baseline.public_finance,
                },
            ),
        ):
            if model is InfrastructureData and isinstance(
                input_domain_state.get("infrastructure"), dict
            ):
                current_state = input_domain_state["infrastructure"].get(
                    "infrastructure_state"
                )
                if isinstance(current_state, dict):
                    extra = {
                        **extra,
                        "infrastructure_state": {
                            **extra["infrastructure_state"],
                            **current_state,
                            **input_infrastructure,
                        },
                    }
            elif model is EnvironmentData and isinstance(
                input_domain_state.get("environment"), dict
            ):
                current_state = input_domain_state["environment"]
                extra = {
                    key: (
                        dict(current_state[key])
                        if isinstance(current_state.get(key), dict)
                        else extra[key]
                    )
                    for key in (
                        "environment_state",
                        "resource_state",
                        "hazard_state",
                    )
                }
            elif model is GovernanceData and isinstance(
                input_domain_state.get("governance"), dict
            ):
                current_state = input_domain_state["governance"]
                extra = {
                    key: (
                        value
                        if isinstance(value, expected_type)
                        else extra[key]
                    )
                    for key, value, expected_type in (
                        (
                            "country_name",
                            current_state.get("country_name"),
                            str,
                        ),
                        (
                            "political_state",
                            current_state.get("political_state"),
                            dict,
                        ),
                        (
                            "governance_state",
                            current_state.get("governance_state"),
                            dict,
                        ),
                        (
                            "public_finance_state",
                            current_state.get("public_finance_state"),
                            dict,
                        ),
                    )
                }
            initial_row = model(
                map_id=city_map.id,
                state_version=current_versions[model] + 1,
                simulation_year=input_year,
                **extra,
            )
            final_extra = dict(extra)
            if model is InfrastructureData:
                transitioned = world_model_domain_state.get("infrastructure")
                transitioned_state = (
                    transitioned.get("infrastructure_state")
                    if isinstance(transitioned, dict)
                    else None
                )
                final_extra["infrastructure_state"] = {
                    **(
                        dict(transitioned_state)
                        if isinstance(transitioned_state, dict)
                        else {}
                    ),
                    **output_infrastructure,
                }
            elif model is EnvironmentData:
                transitioned = world_model_domain_state.get("environment")
                if isinstance(transitioned, dict):
                    if isinstance(transitioned.get("environment_state"), dict):
                        final_extra["environment_state"] = dict(
                            transitioned["environment_state"]
                        )
                    if isinstance(transitioned.get("resource_state"), dict):
                        final_extra["resource_state"] = dict(
                            transitioned["resource_state"]
                        )
                    if isinstance(transitioned.get("hazard_state"), dict):
                        final_extra["hazard_state"] = dict(
                            transitioned["hazard_state"]
                        )
            elif model is GovernanceData:
                transitioned = world_model_domain_state.get("governance")
                if isinstance(transitioned, dict):
                    if isinstance(transitioned.get("country_name"), str):
                        final_extra["country_name"] = transitioned["country_name"]
                    if isinstance(transitioned.get("political_state"), dict):
                        final_extra["political_state"] = dict(
                            transitioned["political_state"]
                        )
                    if isinstance(transitioned.get("governance_state"), dict):
                        final_extra["governance_state"] = dict(
                            transitioned["governance_state"]
                        )
                    if isinstance(transitioned.get("public_finance_state"), dict):
                        final_extra["public_finance_state"] = dict(
                            transitioned["public_finance_state"]
                        )
            final_row = model(
                map_id=city_map.id,
                state_version=current_versions[model] + 2,
                simulation_year=output_year,
                **final_extra,
            )
            self.db.add_all((initial_row, final_row))
            source_snapshots[model.__tablename__] = [initial_row, final_row]
        self.db.flush()

        profile_inputs = self._input_profiles(engine)
        input_indicators = self._indicators(initial_metrics)
        output_indicators = self._indicators(timeline[-1])
        input_state = self._world_state(
            city_map=city_map,
            profile_id=profile_id,
            simulation_run_id=simulation_run_id,
            snapshot_kind="input",
            simulation_year=input_year,
            city=city,
            engine=engine,
            profile_inputs=profile_inputs,
            simulation_inputs=simulation_inputs,
            simulation_context=simulation_context,
            indicators=input_indicators,
            source_rows=source_snapshots,
            row_index=0,
        )
        output_state = self._world_state(
            city_map=city_map,
            profile_id=profile_id,
            simulation_run_id=simulation_run_id,
            snapshot_kind="output",
            simulation_year=output_year,
            city=city,
            engine=engine,
            profile_inputs=profile_inputs,
            simulation_inputs=simulation_inputs,
            simulation_context=simulation_context,
            indicators=output_indicators,
            simulated_domains={
                "demographics": annual_history[-1]["demographics"],
                "economics": annual_history[-1]["economy"],
            },
            source_rows=source_snapshots,
            row_index=1,
        )
        self.db.add_all((input_state, output_state))
        self.db.flush()

        event_count = self._persist_observed_events(
            city_map=city_map,
            simulation_run_id=simulation_run_id,
            timeline=timeline,
        )
        world_model_event_count = self._persist_world_model_events(
            city_map=city_map,
            simulation_run_id=simulation_run_id,
            engine=engine,
        )
        return {
            "input_world_state_id": input_state.id,
            "input_year": input_state.simulation_year,
            "input_revision": input_state.revision,
            "output_world_state_id": output_state.id,
            "output_year": output_state.simulation_year,
            "output_revision": output_state.revision,
            "event_count": event_count + world_model_event_count,
        }

    def _latest_version(
        self,
        model: type[InfrastructureData] | type[EnvironmentData] | type[GovernanceData],
        map_id: str,
    ) -> int:
        value = self.db.scalar(
            select(func.max(model.state_version)).where(model.map_id == map_id)
        )
        return int(value or 0)

    def _next_revision(self, map_id: str, simulation_year: int) -> int:
        value = self.db.scalar(
            select(func.max(WorldState.revision)).where(
                WorldState.map_id == map_id,
                WorldState.simulation_year == simulation_year,
            )
        )
        return int(value or 0) + 1

    @staticmethod
    def _building_states(
        city: CityInput, engine: CitySimulation
    ) -> list[dict[str, Any]]:
        states = []
        for placement in city.placements:
            building = engine.buildings[placement.type]
            state = {
                "instance_id": f"{city.city_map_id}:{placement.x}:{placement.y}",
                "building_key": placement.type,
                "name": building.name,
                "location": {"grid_x": placement.x, "grid_y": placement.y},
            }
            category = building.metadata_json.get("category")
            if isinstance(category, str):
                state["category"] = category
            states.append(state)
        return states

    @staticmethod
    def _infrastructure_state(
        building_states: list[dict[str, Any]],
        metrics: dict[str, Any],
    ) -> dict[str, Any]:
        building_counts: dict[str, int] = {}
        for building in building_states:
            key = building["building_key"]
            building_counts[key] = building_counts.get(key, 0) + 1
        return {
            "building_count": len(building_states),
            "building_counts": dict(sorted(building_counts.items())),
            "housing": metrics.get("housing"),
            "infrastructure": metrics.get("infrastructure"),
        }

    @staticmethod
    def _input_profiles(engine: CitySimulation) -> dict[str, dict[str, Any]]:
        return {
            "weather": {
                "id": engine.weather.id,
                "name": engine.weather.name,
                "weather_type": engine.weather.weather_type,
                "severity": engine.weather.severity,
                "duration_hours": engine.weather.duration_hours,
                "recovery_days": engine.weather.recovery_days,
                "impacts": {
                    "wellbeing": engine.weather.wellbeing_impact,
                    "wealth": engine.weather.wealth_impact,
                    "happiness": engine.weather.happiness_impact,
                },
                "metadata": engine.weather.metadata_json,
            },
            "economics": {
                "id": engine.economics.id,
                "name": engine.economics.name,
                "recession_severity": engine.economics.recession_severity,
                "metadata": engine.economics.metadata_json,
            },
            "demographics": {
                "id": engine.demographics.id,
                "name": engine.demographics.name,
                "growth_per_decade": engine.demographics.growth_per_decade,
                "people_per_home": engine.demographics.people_per_home,
                "metadata": engine.demographics.metadata_json,
            },
        }

    @staticmethod
    def _indicators(values: dict[str, Any]) -> dict[str, Any]:
        names = {
            "wb": "wellbeing",
            "we": "wealth",
            "ha": "happiness",
            "pop": "population",
            "R": "resilience",
        }
        return {
            target: values[source]
            for source, target in names.items()
            if source in values
        }

    def _world_state(
        self,
        *,
        city_map: CityMap,
        profile_id: str,
        simulation_run_id: str,
        snapshot_kind: str,
        simulation_year: int,
        city: CityInput,
        engine: CitySimulation,
        profile_inputs: dict[str, dict[str, Any]],
        simulation_inputs: dict[str, Any],
        simulation_context: dict[str, Any],
        indicators: dict[str, Any],
        source_rows: dict[str, list[Any]],
        row_index: int,
        simulated_domains: dict[str, Any] | None = None,
    ) -> WorldState:
        infrastructure = source_rows[InfrastructureData.__tablename__][row_index]
        environment = source_rows[EnvironmentData.__tablename__][row_index]
        governance = source_rows[GovernanceData.__tablename__][row_index]
        if any(
            row.map_id != city_map.id
            for row in (infrastructure, environment, governance)
        ):
            raise ValueError("World Model source snapshots do not match the map")

        domain_states = {
            "infrastructure": {
                "building_states": infrastructure.building_states,
                "infrastructure_state": infrastructure.infrastructure_state,
            },
            "environment": {
                "environment_state": environment.environment_state,
                "resource_state": environment.resource_state,
                "hazard_state": environment.hazard_state,
            },
            "governance": {
                "country_name": governance.country_name,
                "political_state": governance.political_state,
                "governance_state": governance.governance_state,
                "public_finance_state": governance.public_finance_state,
            },
        }
        domains = {
            **profile_inputs,
            **{
                name: {**state, "snapshot_id": snapshot.id}
                for name, state, snapshot in (
                    ("infrastructure", domain_states["infrastructure"], infrastructure),
                    ("environment", domain_states["environment"], environment),
                    ("governance", domain_states["governance"], governance),
                )
            },
        }
        if simulated_domains is not None:
            for name, state in simulated_domains.items():
                if not isinstance(state, dict):
                    raise ValueError(f"Simulated {name} state must be an object")
                domains[name] = {**domains[name], "state": state}
        joint_state = {
            "schema_version": "1.0",
            "map_id": city_map.id,
            "simulation_year": simulation_year,
            "domains": domains,
            "indicators": indicators,
        }
        source_material = {
            "map_id": city_map.id,
            "simulation_year": simulation_year,
            "city_input": city.model_dump(mode="json"),
            "rule": {
                "id": engine.rule.id,
                "version": engine.rule.version,
                "engine_type": engine.rule.engine_type,
                "hyperparameters": engine.rule.hyperparameters,
                "agent_config": engine.rule.agent_config,
            },
            "profiles": {
                name: domains[name] for name in ("weather", "economics", "demographics")
            },
            "simulation_inputs": simulation_inputs,
            "simulation_context": simulation_context,
            "domains": domain_states,
            "indicators": indicators,
        }
        source_hash = hashlib.sha256(
            self._canonical_json(source_material).encode("utf-8")
        ).hexdigest()
        world_model_context = getattr(engine, "world_model_context", None)
        source_world_state = (
            world_model_context.world_state
            if world_model_context is not None
            else None
        )
        return WorldState(
            map_id=city_map.id,
            profile_id=profile_id,
            simulation_year=simulation_year,
            revision=self._next_revision(city_map.id, simulation_year),
            weather_data_id=engine.weather.id,
            economics_data_id=engine.economics.id,
            demographics_data_id=engine.demographics.id,
            infrastructure_data_id=infrastructure.id,
            environment_data_id=environment.id,
            governance_data_id=governance.id,
            joint_state=joint_state,
            source_hash=source_hash,
            metadata_json={
                "simulation_run_id": simulation_run_id,
                "snapshot_kind": snapshot_kind,
                "rule_id": engine.rule.id,
                "rule_version": engine.rule.version,
                "source_world_state_id": (
                    source_world_state.id
                    if source_world_state is not None
                    else None
                ),
                "evaluated_relationship_ids": sorted(
                    getattr(
                        engine,
                        "evaluated_world_model_relationship_ids",
                        (),
                    )
                ),
            },
        )

    @staticmethod
    def _canonical_json(value: Any) -> str:
        try:
            return json.dumps(
                value,
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=False,
                allow_nan=False,
            )
        except (TypeError, ValueError) as error:
            raise ValueError("World Model state must be finite JSON data") from error

    def _persist_observed_events(
        self,
        *,
        city_map: CityMap,
        simulation_run_id: str,
        timeline: list[dict[str, Any]],
    ) -> int:
        rows: list[SimulationEvent] = []
        for checkpoint_index, checkpoint in enumerate(timeline):
            events = checkpoint.get("events", [])
            if not isinstance(events, list):
                raise ValueError("Simulation checkpoint events must be a list")
            checkpoint_offset = self._year_offset(checkpoint.get("yr"), 0)
            for event_index, occurrence in enumerate(events):
                if not isinstance(occurrence, dict):
                    raise ValueError("Simulation event occurrence must be an object")
                if occurrence.get("world_model_event_id"):
                    continue
                event_type = occurrence.get("type")
                if (
                    not isinstance(event_type, str)
                    or not event_type.strip()
                    or len(event_type) > 50
                ):
                    raise ValueError("Simulation event type is invalid")
                offset = self._year_offset(
                    occurrence.get("event_year", occurrence.get("year")),
                    checkpoint_offset,
                )
                title = self._event_title(event_type, occurrence)
                affected_domains = self._affected_domains(event_type, occurrence)
                payload = {"schema_version": "1.0", "occurrence": occurrence}
                self._canonical_json(payload)
                rows.append(
                    SimulationEvent(
                        map_id=city_map.id,
                        simulation_run_id=simulation_run_id,
                        event_key=(
                            f"{simulation_run_id}:{checkpoint_index}:{event_index}"
                        ),
                        event_type=event_type,
                        category=event_type,
                        title=title,
                        description=(
                            occurrence.get("outcome")
                            if isinstance(occurrence.get("outcome"), str)
                            else None
                        ),
                        start_year=city_map.base_year + offset,
                        status="completed",
                        source_type=(
                            "historical" if event_type == "historical" else "system"
                        ),
                        source_ref={"simulation_run_id": simulation_run_id},
                        event_payload=payload,
                        affected_domains=affected_domains,
                        affected_entities=self._affected_entities(occurrence),
                        metadata_json={"checkpoint_year": checkpoint_offset},
                    )
                )
        self.db.add_all(rows)
        self.db.flush()
        return len(rows)

    def _persist_world_model_events(
        self,
        *,
        city_map: CityMap,
        simulation_run_id: str,
        engine: CitySimulation,
    ) -> int:
        """Link applied scheduled events to the run and close each occurrence."""
        event_ids = getattr(engine, "applied_world_model_event_ids", ())
        if not isinstance(event_ids, (set, list, tuple)):
            return 0

        relationship_ids = getattr(
            engine,
            "applied_world_model_relationship_ids",
            (),
        )
        evaluated_relationship_ids = getattr(
            engine,
            "evaluated_world_model_relationship_ids",
            (),
        )
        relationship_refs = (
            sorted(relationship_ids)
            if isinstance(relationship_ids, (set, list, tuple))
            else []
        )
        event_id_values = sorted(str(value) for value in event_ids)
        events = {
            str(event.id): event
            for event in self.db.scalars(
                select(SimulationEvent).where(
                    SimulationEvent.id.in_(event_id_values)
                )
            ).all()
        }
        if set(events) != set(event_id_values):
            raise ValueError("Applied World Model event no longer exists")

        count = 0
        for event_id in event_id_values:
            event = events[event_id]
            if event.map_id != city_map.id:
                raise ValueError("Applied World Model event belongs to another map")
            event.simulation_run_id = simulation_run_id
            event.status = "completed"
            event.causal_context = {
                "schema_version": "1.0",
                "relationship_ids": relationship_refs,
                "evaluated_relationship_ids": sorted(evaluated_relationship_ids),
            }
            event.metadata_json = {
                **dict(event.metadata_json),
                "processed_simulation_run_id": simulation_run_id,
                "processing": "deterministic",
            }
            count += 1
        self.db.flush()
        return count

    @staticmethod
    def _year_offset(value: Any, fallback: int) -> int:
        if value is None:
            return fallback
        if type(value) is not int or value < 0:
            raise ValueError("Simulation event year must be a non-negative integer")
        return value

    @staticmethod
    def _event_title(event_type: str, occurrence: dict[str, Any]) -> str:
        for key in ("historical_event", "weather"):
            nested = occurrence.get(key)
            if isinstance(nested, dict) and isinstance(nested.get("name"), str):
                title = nested["name"]
                break
        else:
            title = event_type.replace("_", " ").title()
        if not title.strip() or len(title) > 200:
            raise ValueError("Simulation event title is invalid")
        return title

    @staticmethod
    def _affected_domains(
        event_type: str, occurrence: dict[str, Any]
    ) -> list[str]:
        domains = occurrence.get("affected_domains")
        if domains is not None:
            if not isinstance(domains, list) or any(
                not isinstance(domain, str) or not domain.strip()
                for domain in domains
            ):
                raise ValueError("Simulation event affected domains are invalid")
            return domains
        return {
            "weather": ["weather"],
            "weather_recovery": ["weather"],
            "recession": ["economics"],
            "unrest": ["governance"],
        }.get(event_type, [])

    @staticmethod
    def _affected_entities(occurrence: dict[str, Any]) -> list[Any]:
        entities = occurrence.get("affected_entities", [])
        if not isinstance(entities, list):
            raise ValueError("Simulation event affected entities must be a list")
        return entities
