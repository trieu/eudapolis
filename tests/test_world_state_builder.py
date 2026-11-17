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
