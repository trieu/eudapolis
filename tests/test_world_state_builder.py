from uuid import uuid4

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.models import (
    causal_relationship,
    environment_data,
    governance_data,
    infrastructure_data,
    simulation_event,
    world_state,
)
from backend.models.building import Building
from backend.models.city_map import CityMap
from backend.models.demographics_data import DemographicsData
from backend.models.economics_data import EconomicsData
from backend.models.simulation_rule import SimulationRule
from backend.models.simulation_run import SimulationRun
from backend.models.user_profile import UserProfile
from backend.models.weather_data import WeatherData
from backend.models.base import Base
from backend.services.world_state_builder import WorldStateBuilder
from backend.services.world_baseline import baseline_from_map
from backend.simulation.simulation import CityInput
from backend.simulation.world_model import (
    CausalRelationshipValidator,
    WorldModelContext,
    load_world_model_context,
)
from backend.simulation.world_model_transition import WorldModelTransition


def test_persist_simulation_run_builds_owned_world_states_and_observed_events():
    engine = create_engine("sqlite://")

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    with Session(engine) as db:
        profile = UserProfile(game_state_revision=0)
        city_map = CityMap(name="World Model test map")
        weather = WeatherData(name="Clear", weather_type="clear")
        economics = EconomicsData(name="Baseline", recession_severity=0)
        demographics = DemographicsData(
            name="Baseline", growth_per_decade=0, people_per_home=4
        )
        db.add_all((profile, city_map, weather, economics, demographics))
        db.flush()

        rule = SimulationRule(
            name="Test rule",
            version=1,
            active=True,
            engine_type="deterministic",
            weather_data_id=weather.id,
            economics_data_id=economics.id,
            demographics_data_id=demographics.id,
            hyperparameters={},
            metadata_json={},
            agent_config={},
        )
        db.add(rule)
        db.flush()
        run = SimulationRun(
            id=str(uuid4()),
            profile_id=profile.id,
            city_map_id=city_map.id,
            rule_id=rule.id,
            rule_version=rule.version,
            city_input={},
            result={},
        )
        db.add(run)
        db.flush()

        city = CityInput(
            city_map_id=city_map.id,
            placements=[{"x": 1, "y": 2, "type": "home"}],
        )
        fake_building = Building(
            key="home",
            name="Home",
            purpose="Housing",
            creator_type="system",
            impact_scores={},
            metadata_json={"category": "residential"},
            language_json={},
        )
        fake_engine = type(
            "FakeSimulation",
            (),
            {
                "weather": weather,
                "economics": economics,
                "demographics": demographics,
                "rule": rule,
                "buildings": {"home": fake_building},
                "world_baseline": baseline_from_map(city_map),
            },
        )()
        with pytest.raises(ValueError, match="final year"):
            WorldStateBuilder(db).persist_simulation_run(
                city_map=city_map,
                profile_id=profile.id,
                simulation_run_id=run.id,
                city=city,
                engine=fake_engine,
                initial_metrics={},
                timeline=[{}],
                annual_history=[{"year": 0}],
                simulation_inputs={},
                simulation_context={},
            )
        result = WorldStateBuilder(db).persist_simulation_run(
            city_map=city_map,
            profile_id=profile.id,
            simulation_run_id=run.id,
            city=city,
            engine=fake_engine,
            initial_metrics={
                "pop": 100,
                "wb": 50,
                "we": 45,
                "ha": 55,
                "housing": {"units": 10},
                "infrastructure": {"recommendations": []},
            },
            timeline=[
                {
                    "yr": 10,
                    "wb": 60,
                    "we": 50,
                    "ha": 65,
                    "pop": 120,
                    "R": 70,
                    "housing": {"units": 12},
                    "infrastructure": {"recommendations": []},
                    "events": [
                        {
                            "type": "weather",
                            "event_year": 5,
                            "outcome": "weather_occurrence",
                        }
                    ],
                }
            ],
            annual_history=[{
                "year": 10,
                "demographics": {"population": 120},
                "economy": {"investment_index": 95},
            }],
            simulation_inputs={"scenario_plan": []},
            simulation_context={"buildings": {"home": {"impact_scores": {}}}},
        )
        db.commit()

        input_state = db.get(world_state.WorldState, result["input_world_state_id"])
        output_state = db.get(world_state.WorldState, result["output_world_state_id"])
        assert input_state is not None
        assert output_state is not None
        assert input_state.profile_id == output_state.profile_id == profile.id
        assert input_state.simulation_year == city_map.base_year
        assert output_state.simulation_year == city_map.base_year + 10
        assert len(input_state.source_hash) == 64
        assert set(output_state.joint_state["domains"]) == {
            "weather",
            "economics",
            "demographics",
            "infrastructure",
            "environment",
            "governance",
        }
        assert output_state.joint_state["indicators"]["population"] == 120
        assert output_state.joint_state["domains"]["demographics"]["state"] == {
            "population": 120
        }
        assert output_state.joint_state["domains"]["economics"]["state"] == {
            "investment_index": 95
        }

        infrastructure_rows = db.scalars(
            select(infrastructure_data.InfrastructureData).where(
                infrastructure_data.InfrastructureData.map_id == city_map.id
            )
        ).all()
        environment_rows = db.scalars(
            select(environment_data.EnvironmentData).where(
                environment_data.EnvironmentData.map_id == city_map.id
            )
        ).all()
        governance_rows = db.scalars(
            select(governance_data.GovernanceData).where(
                governance_data.GovernanceData.map_id == city_map.id
            )
        ).all()
        assert len(infrastructure_rows) == len(environment_rows) == len(governance_rows) == 2
        assert infrastructure_rows[0].building_states[0]["building_key"] == "home"
        assert len(db.scalars(select(causal_relationship.CausalRelationship)).all()) == 0

        events = db.scalars(
            select(simulation_event.SimulationEvent).where(
                simulation_event.SimulationEvent.simulation_run_id == run.id
            )
        ).all()
        assert len(events) == result["event_count"] == 1
        assert events[0].start_year == city_map.base_year + 5
        assert events[0].event_payload["occurrence"]["type"] == "weather"

        other_map = CityMap(name="Other World Model test map")
        db.add(other_map)
        db.commit()
        db.add(
            world_state.WorldState(
                map_id=other_map.id,
                profile_id=profile.id,
                simulation_year=output_state.simulation_year,
                weather_data_id=weather.id,
                economics_data_id=economics.id,
                demographics_data_id=demographics.id,
                infrastructure_data_id=output_state.infrastructure_data_id,
                environment_data_id=output_state.environment_data_id,
                governance_data_id=output_state.governance_data_id,
                joint_state={},
            )
        )
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()


def test_load_world_model_context_resolves_active_relationship_and_event():
    engine = create_engine("sqlite://")

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    with Session(engine) as db:
        profile = UserProfile(game_state_revision=0)
        city_map = CityMap(name="World Model context map")
        db.add_all((profile, city_map))
        db.flush()

        relationship = causal_relationship.CausalRelationship(
            map_id=city_map.id,
            relationship_key="population-housing-demand",
            cause_domain="demographics",
            cause_variable="population",
            effect_domain="infrastructure",
            effect_variable="housing_demand",
            expected_direction="positive",
            mechanism="Population growth increases housing demand.",
            conditions={
                "implementation": "linear_delta",
                "coefficient": 0.01,
                "scale": "per_unit",
            },
            source_domains=["demographics", "infrastructure"],
            source_refs=[],
            evidence={"status": "calibrated"},
            is_active=True,
            version=1,
            metadata_json={"implementation": "supported"},
        )
        scheduled_event = simulation_event.SimulationEvent(
            map_id=city_map.id,
            event_key="metro-line-opening",
            event_type="infrastructure_project",
            category="infrastructure",
            title="Metro line opening",
            start_year=city_map.base_year + 5,
            status="scheduled",
            source_type="scenario",
            event_payload={
                "schema_version": "1.0",
                "parameters": {},
                "effects": [
                    {
                        "domain": "infrastructure",
                        "variable": "road_congestion",
                        "operation": "decrease",
                        "magnitude": 8,
                        "unit": "points",
                    }
                ],
            },
        )
        inactive_relationship = causal_relationship.CausalRelationship(
            map_id=city_map.id,
            relationship_key="inactive-rule",
            cause_domain="economics",
            cause_variable="investment_index",
            effect_domain="demographics",
            effect_variable="population",
            expected_direction="unknown",
            mechanism="Illustrative inactive mechanism.",
            conditions={},
            source_domains=["economics", "demographics"],
            source_refs=[],
            evidence={"status": "illustrative_hypothesis"},
            is_active=False,
            version=1,
        )
        db.add_all((relationship, scheduled_event, inactive_relationship))
        db.commit()

        context = load_world_model_context(
            db,
            map_id=city_map.id,
            profile_id=profile.id,
        )

        assert context.world_state is None
        assert context.active_relationships == (relationship,)
        assert len(context.scheduled_events) == 1
        assert context.scheduled_events[0].id == scheduled_event.id
        assert CausalRelationshipValidator().is_calibrated(relationship)


def test_world_model_transition_applies_only_calibrated_effects():
    calibrated_relationship = causal_relationship.CausalRelationship(
        id=1,
        relationship_key="population-environment",
        cause_domain="demographics",
        cause_variable="population",
        effect_domain="environment",
        effect_variable="air_quality_index",
        expected_direction="positive",
        mechanism="Calibrated population effect for transition testing.",
        lag_period="1 year",
        conditions={
            "implementation": "linear_delta",
            "coefficient": 0.01,
            "scale": "per_unit",
        },
        source_domains=["demographics", "environment"],
        source_refs=[],
        evidence={"status": "calibrated"},
        is_active=True,
        version=1,
    )
    illustrative_relationship = causal_relationship.CausalRelationship(
        id=2,
        relationship_key="illustrative-environment",
        cause_domain="demographics",
        cause_variable="population",
        effect_domain="environment",
        effect_variable="air_quality_index",
        expected_direction="positive",
        mechanism="Uncalibrated illustrative effect.",
        conditions={
            "implementation": "linear_delta",
            "coefficient": 50,
        },
        source_domains=["demographics", "environment"],
        source_refs=[],
        evidence={"status": "illustrative_hypothesis"},
        is_active=True,
        version=1,
    )
    event = simulation_event.SimulationEvent(
        id=str(uuid4()),
        map_id=str(uuid4()),
        event_key="air-quality-event",
        event_type="air_quality_policy",
        category="environment",
        title="Air quality intervention",
        start_year=2031,
        status="scheduled",
        source_type="scenario",
        event_payload={
            "schema_version": "1.0",
            "parameters": {},
            "effects": [
                {
                    "domain": "environment",
                    "variable": "air_quality_index",
                    "operation": "decrease",
                    "magnitude": 5,
                    "unit": "points",
                },
                {
                    "domain": "economics",
                    "variable": "wealth",
                    "operation": "increase",
                    "magnitude": 4,
                    "unit": "points",
                },
            ],
        },
        affected_domains=["environment", "economics"],
        trigger_condition={},
        causal_context={},
    )
    transition = WorldModelTransition(
        WorldModelContext(
            world_state=None,
            joint_state={
                "domains": {
                    "environment": {
                        "environment_state": {"air_quality_index": 50}
                    }
                },
                "indicators": {},
            },
            active_relationships=(
                calibrated_relationship,
                illustrative_relationship,
            ),
            scheduled_events=(event,),
        )
    )
    annual_state = {
        "demographics": {"population": 100},
        "economy": {"investment_index": 100},
    }
    annual_inputs = {"growth": 0.1, "recession": 0.2}

    transition.process_year(
        current_year=1,
        base_year=2030,
        annual_state=annual_state,
        active_annual_inputs=annual_inputs,
    )
    stage_effects = transition.consume_stage_effects()

    environment = transition.domain_state["environment"]["environment_state"]
    assert environment["air_quality_index"] == 46
    assert stage_effects.modifiers["wealth"] == 4
    assert transition.applied_relationship_ids == {1}
    assert transition.applied_event_ids == {event.id}
    assert transition.evaluated_relationship_ids == {1, 2}


def test_world_model_transition_compiles_relationships_once(monkeypatch):
    relationship = causal_relationship.CausalRelationship(
        id=10,
        relationship_key="calibrated-once",
        cause_domain="demographics",
        cause_variable="population",
        effect_domain="environment",
        effect_variable="air_quality_index",
        expected_direction="positive",
        mechanism="Compiled once before the annual timeline.",
        conditions={
            "implementation": "linear_delta",
            "coefficient": 0.1,
            "scale": "constant",
        },
        source_domains=["demographics", "environment"],
        source_refs=[],
        evidence={"status": "calibrated"},
        is_active=True,
        version=1,
    )
    validation_calls = []
    original_validation = CausalRelationshipValidator.is_calibrated

    def tracked_validation(self, row):
        validation_calls.append(row.id)
        return original_validation(self, row)

    monkeypatch.setattr(
        CausalRelationshipValidator,
        "is_calibrated",
        tracked_validation,
    )
    transition = WorldModelTransition(
        WorldModelContext(
            world_state=None,
            joint_state={
                "domains": {
                    "environment": {
                        "environment_state": {"air_quality_index": 50}
                    }
                },
                "indicators": {},
            },
            active_relationships=(relationship,),
            scheduled_events=(),
        )
    )

    for year in range(1, 6):
        transition.process_year(
            current_year=year,
            base_year=2030,
            annual_state={
                "demographics": {"population": 100},
                "economy": {"investment_index": 100},
            },
            active_annual_inputs={"growth": 0.1, "recession": 0.2},
        )

    assert validation_calls == [10]
