"""Verify five-year event schedules and persisted simulation inputs."""

from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.game_agents.simulation import (
    CityInput,
    CitySimulation,
    INITIAL_RESILIENCE,
    _sample_weather_disaster_years,
)
from backend.models.base import Base
from backend.models.city_map import CityMap
from backend.models.demographics_data import DemographicsData
from backend.models.economics_data import EconomicsData
from backend.models.simulation_rule import SimulationRule
from backend.models.weather_data import WeatherData
from backend.scripts.seed import seed_database
from backend.scripts.seed_city_maps import upsert_sample_city_maps
from backend.services.historical_simulation import HistoricalSimulationEngine
from backend.services.simulation_inputs import SimulationInputs, snapshot_inputs
from backend.services.city_maps import CityMapGrid


def test_weather_disaster_probability_is_independent_per_five_year_slot():
    draws = iter([0.049, 0.05, 0.9, 0.01])

    assert _sample_weather_disaster_years(
        [5, 10, 15, 20],
        0.05,
        generator=type("SequenceRandom", (), {"random": lambda self: next(draws)})(),
    ) == [5, 20]
    assert _sample_weather_disaster_years([5, 10], 0) == []


def test_seeded_map_initial_resilience_flows_into_timeline_checkpoints(monkeypatch):
    database = create_engine("sqlite://")
    Base.metadata.create_all(database)
    with Session(database, expire_on_commit=False) as db:
        seed_database(db)
        upsert_sample_city_maps(db)
        city_map = db.scalar(select(CityMap).where(CityMap.name == "Ho Chi Minh City"))
        assert city_map is not None
        rule = db.scalar(select(SimulationRule).where(SimulationRule.name == "baseline"))
        rule.hyperparameters = {
            **rule.hyperparameters,
            "decades": 1,
            "unrest_year": 10,
            "weather_disaster_probability": 0.0,
        }
        monkeypatch.setattr(
            "backend.game_agents.simulation._choose_demographic_event",
            lambda profiles: next(
                profile for profile in profiles if profile.name == "baseline_historical"
            ),
        )
        monkeypatch.setattr(
            "backend.game_agents.simulation._choose_economic_event",
            lambda profiles: next(
                profile for profile in profiles if profile.name == "baseline"
            ),
        )
        grid = CityMapGrid.model_validate(city_map.metadata_json["grid"])
        engine = CitySimulation(
            db,
            CityInput(
                rule_id=rule.id,
                city_map_id=city_map.id,
                placements=[{"x": 3, "y": 0, "type": "home"}],
            ),
            grid=grid,
        )

        state = engine._initialize_timeline_state(
            engine.metrics_calculator.initial_population
        )

        assert state.resilience == city_map.metadata_json["initial_resilience"]
        assert state.resilience != INITIAL_RESILIENCE

        engine.metrics = lambda _growth=1: {
            "pop": 100,
            "wb": 80,
            "we": 80,
            "ha": 80,
            "housing": {"status": "adequate"},
        }
        timeline = engine.timeline()
        assert timeline[0]["R"] == city_map.metadata_json["initial_resilience"] + 6
    database.dispose()


def test_city_map_rejects_invalid_initial_resilience_metadata():
    database = create_engine("sqlite://")
    Base.metadata.create_all(database)
    with Session(database, expire_on_commit=False) as db:
        seed_database(db)
        city_map = CityMap(
            name="Invalid resilience map",
            metadata_json={"grid": CityMapGrid(width=15, height=12, cell_size=1.18, river=[7] * 12).model_dump(),
                           "initial_resilience": True},
        )
        db.add(city_map)
        db.commit()
        rule = db.scalar(select(SimulationRule).where(SimulationRule.name == "baseline"))
        with pytest.raises(HTTPException, match="initial resilience is invalid"):
            CitySimulation(
                db,
                CityInput(rule_id=rule.id, city_map_id=city_map.id, placements=[]),
                grid=CityMapGrid.model_validate(city_map.metadata_json["grid"]),
            )
    database.dispose()


def test_weather_penalty_uses_database_profile_severity():
    database = create_engine("sqlite://")
    Base.metadata.create_all(database)
    with Session(database, expire_on_commit=False) as db:
        seed_database(db)
        profile = db.scalar(select(WeatherData).where(WeatherData.name == "minimal_flood"))
        assert profile is not None
        state = SimpleNamespace(pending_weather_penalty=0, pending_resilience_impacts=[])
        metrics = {"wb": 40, "we": 40, "ha": 40}
        economy = {"wellbeing_score_delta": 0, "wealth_score_delta": 0, "happiness_score_delta": 0}
        impact = {
            "wellbeing": profile.wellbeing_impact,
            "wealth": profile.wealth_impact,
            "happiness": profile.happiness_impact,
        }
        effect = {"severity": profile.severity, "effective_impacts": impact}
        effect["weather_type"] = profile.weather_type
        CitySimulation._apply_weather_safety_penalty(state, metrics, economy, effect, impact, 5)
        assert state.pending_weather_penalty == 5
        effect["severity"] = 50
        CitySimulation._apply_weather_safety_penalty(state, metrics, economy, effect, impact, 10)
        assert state.pending_weather_penalty == 15
    database.dispose()


def test_economic_and_demographic_shocks_reduce_checkpoint_resilience(monkeypatch):
    database = create_engine("sqlite://")
    Base.metadata.create_all(database)
    with Session(database, expire_on_commit=False) as db:
        seed_database(db)
        rule = db.scalar(select(SimulationRule).where(SimulationRule.name == "baseline"))
        rule.hyperparameters = {**rule.hyperparameters, "weather_disaster_probability": 0.0}
        db.commit()
        monkeypatch.setattr(
            "backend.game_agents.simulation._choose_demographic_event",
            lambda profiles: next(profile for profile in profiles if profile.name == "black_death_plague"),
        )
        monkeypatch.setattr(
            "backend.game_agents.simulation._choose_economic_event",
            lambda profiles: next(profile for profile in profiles if profile.name == "global_financial_crisis"),
        )
        monkeypatch.setattr(
            "backend.game_agents.simulation._choose_weather_profile",
            lambda profiles, _previous: next(profile for profile in profiles if profile.name == "baseline"),
        )

        def checkpoint(ignore_historical_penalties):
            engine = CitySimulation(
                db, CityInput(rule_id=rule.id, placements=[{"x": 1, "y": 0, "type": "home"}])
            )
            if ignore_historical_penalties:
                engine._apply_historical_event_penalties = lambda *_args: None
            state = engine._initialize_timeline_state(engine.metrics_calculator.initial_population)
            state.resilience = 100
            for year in range(1, 6):
                engine._step_timeline_year(state, year)
            return state.results[0]

        with_penalties = checkpoint(False)
        without_penalties = checkpoint(True)
        assert with_penalties["wb"] < 35
        assert with_penalties["we"] < 35
        assert with_penalties["R"] == without_penalties["R"] - 20
        assert {event["type"] for event in with_penalties["resilience_impacts"]} == {
            "economic", "demographic",
        }
    database.dispose()


def test_five_year_stages_schedule_fresh_events_and_preserve_history(monkeypatch):
    monkeypatch.setattr("backend.game_agents.simulation.INITIAL_RESILIENCE", 100)
    database = create_engine("sqlite://")
    Base.metadata.create_all(database)
    with Session(database, expire_on_commit=False) as db:
        seed_database(db)
        rule = db.scalar(select(SimulationRule).where(SimulationRule.name == "baseline"))
        rule.hyperparameters = {
            **rule.hyperparameters, "weather_disaster_probability": 1.0,
        }
        db.commit()
        demographics = {
            item.name: item for item in db.scalars(select(DemographicsData))
        }
        economics = {item.name: item for item in db.scalars(select(EconomicsData))}
        weather = db.scalar(select(WeatherData).where(WeatherData.name == "minimal_flood"))
        demographic_names = iter(["black_death_plague", "refugee_influx"] * 10)
        economic_names = iter(["great_depression", "economic_boom"] * 10)
        monkeypatch.setattr(
            "backend.game_agents.simulation._choose_demographic_event",
            lambda _profiles: demographics[next(demographic_names)],
        )
        monkeypatch.setattr(
            "backend.game_agents.simulation._choose_economic_event",
            lambda _profiles: economics[next(economic_names)],
        )
        monkeypatch.setattr(
            "backend.game_agents.simulation._choose_weather_profile",
            lambda _profiles, _previous: weather,
        )
        monkeypatch.setattr(
            "backend.game_agents.simulation._choose_disaster_weather_profile",
            lambda _profiles, _previous, _conditions: weather,
        )
        inputs = SimulationInputs(
            demographics=demographics["baseline_historical"],
            economics=economics["baseline"], weather=weather,
        )
        engine = CitySimulation(
            db, CityInput(rule_id=rule.id, placements=[{"x": 1, "y": 0, "type": "home"}]),
            input_provider=lambda _db: inputs,
        )
        timeline = engine.timeline()
        assert [step["yr"] for step in timeline[:2]] == [5, 10]
        assert engine.weather_years == list(range(5, 101, 5))
        assert [item[0] for item in engine.scenario_plan] == list(range(5, 101, 5))
        assert {
            event["historical_event"]["name"]
            for event in timeline[1]["events"] if event["type"] == "historical"
        } == {"black_death_plague", "great_depression", "refugee_influx", "economic_boom"}
        assert timeline[0]["events"][0]["event_year"] == 5
        snapshot = snapshot_inputs(
            engine.inputs, rule, baseline_economics=engine.baseline_economics,
            weather_profiles=engine.weather_profiles, weather_years=engine.weather_years,
            weather_plan=engine.weather_plan, weather_catalog=engine.weather_catalog,
            scenario_plan=engine.scenario_plan,
            weather_event_plan=engine.weather_event_plan,
            weather_disaster_probability=engine.weather_disaster_probability,
        )
        assert snapshot["demographic_plan"][0]["profile"]["name"] == "black_death_plague"
        assert snapshot["economic_plan"][1]["profile"]["name"] == "economic_boom"
        assert snapshot["weather_years"][:3] == [5, 10, 15]
        assert snapshot["weather_event_years"] == engine.weather_years
        assert snapshot["weather_disaster_probability"] == 1
    database.dispose()


def test_city_map_population_is_independent_of_residential_supply():
    database = create_engine("sqlite://")
    Base.metadata.create_all(database)
    with Session(database, expire_on_commit=False) as db:
        seed_database(db)
        rule = db.scalar(select(SimulationRule).where(SimulationRule.name == "baseline"))
        inputs = SimulationInputs(
            demographics=db.scalar(
                select(DemographicsData).where(DemographicsData.name == "baseline_historical")
            ),
            economics=db.scalar(select(EconomicsData).where(EconomicsData.name == "baseline")),
            weather=db.scalar(select(WeatherData).where(WeatherData.name == "baseline")),
        )
        grid = CityMapGrid(
            width=15,
            height=12,
            cell_size=1.18,
            river=[5] * 12,
        )
        results = []
        for units in (25_000, 30_000, 50_000):
            city_map = CityMap(
                name=f"Population test {units}",
                base_population=100_000,
                base_housing_units=units,
                base_average_household_size=3.33,
                metadata_json={"grid": grid.model_dump()},
            )
            db.add(city_map)
            db.commit()
            engine = CitySimulation(
                db,
                CityInput(rule_id=rule.id, city_map_id=city_map.id, placements=[]),
                grid=grid,
                input_provider=lambda _db: inputs,
            )
            results.append(engine.metrics())

        assert {result["pop"] for result in results} == {100_000}
        assert [result["housing"]["housing_units"] for result in results] == [
            25_000, 30_000, 50_000,
        ]
        assert results[0]["housing"]["status"] == "shortage"
        assert results[2]["housing"]["status"] == "oversupply"
    database.dispose()


def test_city_weather_plan_uses_only_named_weather_data_profiles():
    database = create_engine("sqlite://")
    Base.metadata.create_all(database)
    with Session(database, expire_on_commit=False) as db:
        seed_database(db)
        rule = db.scalar(select(SimulationRule).where(SimulationRule.name == "baseline"))
        rule.hyperparameters = {
            **rule.hyperparameters,
            "decades": 1,
            "unrest_year": 10,
            "weather_disaster_probability": 1.0,
        }
        db.commit()
        demographics = db.scalar(
            select(DemographicsData).where(DemographicsData.name == "baseline_historical")
        )
        economics = db.scalar(select(EconomicsData).where(EconomicsData.name == "baseline"))
        weather = db.scalar(select(WeatherData).where(WeatherData.name == "baseline"))
        grid = CityMapGrid(width=15, height=12, cell_size=1.18, river=[5] * 12)
        preferred_conditions = {
            "summer": "heatwave_mild",
            "wet_season": "heavy_rain_moderate",
        }
        city_map = CityMap(
            name="Weather profile scenario",
            base_population=100_000,
            base_housing_units=31_620,
            base_average_household_size=3.33,
            popular_weather_conditions=preferred_conditions,
            metadata_json={"grid": grid.model_dump()},
        )
        db.add(city_map)
        db.commit()
        inputs = SimulationInputs(
            demographics=demographics,
            economics=economics,
            weather=weather,
        )
        engine = CitySimulation(
            db,
            CityInput(
                rule_id=rule.id, city_map_id=city_map.id,
                placements=[{"x": 1, "y": 0, "type": "home"}],
            ),
            grid=grid,
            input_provider=lambda _db: inputs,
        )

        engine.timeline()

        assert len(engine.weather_plan) == 2
        assert {profile.name for _, profile in engine.weather_plan} <= set(
            preferred_conditions.values()
        )
        assert engine.weather_event_years == engine.weather_years
        assert {profile.name for _, profile in engine.weather_event_plan} <= set(
            preferred_conditions.values()
        )
    database.dispose()


def test_recession_reduces_housing_investment_without_an_instant_collapse(monkeypatch):
    database = create_engine("sqlite://")
    Base.metadata.create_all(database)
    with Session(database, expire_on_commit=False) as db:
        seed_database(db)
        rule = db.scalar(select(SimulationRule).where(SimulationRule.name == "baseline"))
        rule.hyperparameters = {
            **rule.hyperparameters,
            "decades": 1,
            "unrest_year": 10,
            "weather_disaster_probability": 0.0,
        }
        profiles = {
            item.name: item for item in db.scalars(select(EconomicsData))
        }
        demographics = db.scalar(
            select(DemographicsData).where(DemographicsData.name == "baseline_historical")
        )
        weather = db.scalar(select(WeatherData).where(WeatherData.name == "baseline"))
        grid = CityMapGrid(width=15, height=12, cell_size=1.18, river=[5] * 12)
        city_map = CityMap(
            name="Recession scenario",
            base_population=100_000,
            base_housing_units=31_620,
            base_average_household_size=3.33,
            metadata_json={"grid": grid.model_dump()},
        )
        db.add(city_map)
        db.commit()
        monkeypatch.setattr(
            "backend.game_agents.simulation._choose_demographic_event",
            lambda _profiles: demographics,
        )
        monkeypatch.setattr(
            "backend.game_agents.simulation._choose_economic_event",
            lambda _profiles: profiles["great_depression"],
        )
        monkeypatch.setattr(
            "backend.game_agents.simulation._choose_weather_profile",
            lambda _profiles, _previous: weather,
        )
        inputs = SimulationInputs(
            demographics=demographics,
            economics=profiles["baseline"],
            weather=weather,
        )
        engine = CitySimulation(
            db,
            CityInput(
                city_map_id=city_map.id,
                placements=[{"x": 1, "y": 0, "type": "home"}],
            ),
            grid=grid,
            input_provider=lambda _db: inputs,
        )

        timeline = engine.timeline()

        recession_investment = timeline[0]["housing"]["residential_investment_attractiveness"]
        assert 0 < recession_investment < 100
        assert 0 < engine.annual_history[4]["economy"]["investment_index"] < 100
    database.dispose()


def test_rapid_urbanization_is_demographic_and_exposes_housing_shortage(monkeypatch):
    database = create_engine("sqlite://")
    Base.metadata.create_all(database)
    with Session(database, expire_on_commit=False) as db:
        seed_database(db)
        rule = db.scalar(select(SimulationRule).where(SimulationRule.name == "baseline"))
        rule.hyperparameters = {
            **rule.hyperparameters,
            "decades": 1,
            "unrest_year": 10,
            "weather_disaster_probability": 0.0,
        }
        demographics = {
            item.name: item for item in db.scalars(select(DemographicsData))
        }
        economics = db.scalar(select(EconomicsData).where(EconomicsData.name == "baseline"))
        weather = db.scalar(select(WeatherData).where(WeatherData.name == "baseline"))
        grid = CityMapGrid(width=15, height=12, cell_size=1.18, river=[5] * 12)
        city_map = CityMap(
            name="Rapid urbanization scenario",
            base_population=100_000,
            base_housing_units=20_000,
            base_average_household_size=3.33,
            metadata_json={"grid": grid.model_dump()},
        )
        db.add(city_map)
        db.commit()
        monkeypatch.setattr(
            "backend.game_agents.simulation._choose_demographic_event",
            lambda _profiles: demographics["refugee_influx"],
        )
        monkeypatch.setattr(
            "backend.game_agents.simulation._choose_economic_event",
            lambda _profiles: economics,
        )
        monkeypatch.setattr(
            "backend.game_agents.simulation._choose_weather_profile",
            lambda _profiles, _previous: weather,
        )
        inputs = SimulationInputs(
            demographics=demographics["baseline_historical"],
            economics=economics,
            weather=weather,
        )
        engine = CitySimulation(
            db,
            CityInput(
                city_map_id=city_map.id,
                placements=[{"x": 1, "y": 0, "type": "home"}],
            ),
            grid=grid,
            input_provider=lambda _db: inputs,
        )

        timeline = engine.timeline()

        before_urbanization = engine.annual_history[3]["demographics"]["population"]
        after_urbanization = engine.annual_history[4]["demographics"]["population"]
        assert after_urbanization > before_urbanization
        assert timeline[0]["housing"]["status"] == "shortage"
        assert timeline[0]["housing"]["construction_incentive"] > 0
    database.dispose()


def test_stage_forecasts_apply_only_when_the_scenario_starts(monkeypatch):
    database = create_engine("sqlite://")
    Base.metadata.create_all(database)
    with Session(database, expire_on_commit=False) as db:
        seed_database(db)
        rule = db.scalar(select(SimulationRule).where(SimulationRule.engine_type == "hybrid"))
        rule.hyperparameters = {
            **rule.hyperparameters,
            "decades": 1,
            "unrest_year": 10,
            "weather_disaster_probability": 0.0,
        }
        demographics = {
            item.name: item for item in db.scalars(select(DemographicsData))
        }
        economics = {item.name: item for item in db.scalars(select(EconomicsData))}
        weather = db.scalar(select(WeatherData).where(WeatherData.name == "baseline"))
        monkeypatch.setattr(
            "backend.game_agents.simulation._choose_demographic_event",
            lambda profiles: next(profile for profile in profiles if profile.name == "refugee_influx"),
        )
        monkeypatch.setattr(
            "backend.game_agents.simulation._choose_economic_event",
            lambda profiles: next(profile for profile in profiles if profile.name == "great_depression"),
        )
        monkeypatch.setattr(
            "backend.game_agents.simulation._choose_weather_profile",
            lambda profiles, _previous: next(profile for profile in profiles if profile.name == "baseline"),
        )
        inputs = SimulationInputs(
            demographics=demographics["baseline_historical"],
            economics=economics["baseline"], weather=weather,
        )
        annual_inputs = []
        advance_year = HistoricalSimulationEngine.advance_year

        def capture_annual_inputs(self, **kwargs):
            annual_inputs.append({
                "year": kwargs["year"],
                "growth": kwargs["growth_per_decade"],
                "recession": kwargs["recession_severity"],
            })
            return advance_year(self, **kwargs)

        monkeypatch.setattr(HistoricalSimulationEngine, "advance_year", capture_annual_inputs)
        engine = CitySimulation(
            db, CityInput(rule_id=rule.id, placements=[{"x": 1, "y": 0, "type": "home"}]),
            input_provider=lambda _db: inputs,
        )
        engine.metrics = lambda _growth=1: {
            "pop": 10, "wb": 100, "we": 100, "ha": 100, "housing": {},
        }
        engine.timeline()

        initial_inputs = {
            "growth": demographics["baseline_historical"].growth_per_decade,
            "recession": economics["baseline"].recession_severity,
        }
        assert [item["year"] for item in annual_inputs[:5]] == [1, 2, 3, 4, 5]
        assert all(
            item["growth"] == initial_inputs["growth"]
            and item["recession"] == initial_inputs["recession"]
            for item in annual_inputs[:4]
        )
        first_demographic, first_economic = engine.scenario_plan[0][1:]
        first_weather = engine.weather_plan[0][1]
        expected = engine.forecaster.predict(
            first_weather.severity,
            first_economic.recession_severity,
            first_demographic.growth_per_decade,
            1,
        )
        assert annual_inputs[4]["growth"] == expected["growth_per_decade"]["p50"]
        assert annual_inputs[4]["recession"] == expected["recession_severity"]["p50"]
    database.dispose()


def test_five_year_plan_uses_non_baseline_scenarios(monkeypatch):
    database = create_engine("sqlite://")
    Base.metadata.create_all(database)
    with Session(database, expire_on_commit=False) as db:
        seed_database(db)
        rule = db.scalar(select(SimulationRule).where(SimulationRule.name == "baseline"))
        rule.hyperparameters = {
            **rule.hyperparameters, "weather_disaster_probability": 1.0,
        }
        db.commit()
        monkeypatch.setattr(
            "backend.game_agents.simulation._choose_weather_profile",
            lambda profiles, _previous: next(profile for profile in profiles if profile.name == "minimal_flood"),
        )
        monkeypatch.setattr(
            "backend.game_agents.simulation._choose_disaster_weather_profile",
            lambda profiles, _previous, _conditions: next(
                profile for profile in profiles if profile.name == "minimal_flood"
            ),
        )
        engine = CitySimulation(
            db, CityInput(rule_id=rule.id, placements=[{"x": 1, "y": 0, "type": "home"}]),
        )
        timeline = engine.timeline()
        assert timeline[0]["yr"] == 5
        assert len(engine.scenario_plan) == 20
        assert all(
            demographic.metadata_json["scenario_type"] != "baseline"
            and economic.metadata_json["scenario_type"] != "baseline"
            for _, demographic, economic in engine.scenario_plan
        )
        kinds = {event["type"] for event in timeline[0]["events"]}
        assert {"weather", "historical"} <= kinds
        historical = [event["historical_event"] for event in timeline[0]["events"] if event["type"] == "historical"]
        assert {event["event_id"].split(":")[0] for event in historical} == {"demographic", "economic"}
    database.dispose()


def test_resilience_updates_at_each_five_year_stage(monkeypatch):
    monkeypatch.setattr("backend.game_agents.simulation.INITIAL_RESILIENCE", 100)
    database = create_engine("sqlite://")
    Base.metadata.create_all(database)
    with Session(database, expire_on_commit=False) as db:
        seed_database(db)
        rule = db.scalar(select(SimulationRule).where(SimulationRule.name == "baseline"))
        rule.hyperparameters = {
            **rule.hyperparameters,
            "weather_disaster_probability": 0.0,
        }
        db.commit()
        monkeypatch.setattr(
            "backend.game_agents.simulation._choose_demographic_event",
            lambda profiles: next(profile for profile in profiles if profile.name == "baseline_historical"),
        )
        monkeypatch.setattr(
            "backend.game_agents.simulation._choose_economic_event",
            lambda profiles: next(profile for profile in profiles if profile.name == "baseline"),
        )
        monkeypatch.setattr(
            "backend.game_agents.simulation._choose_weather_profile",
            lambda profiles, _previous: next(profile for profile in profiles if profile.name == "baseline"),
        )
        engine = CitySimulation(
            db, CityInput(rule_id=rule.id, placements=[{"x": 1, "y": 0, "type": "home"}]),
        )
        timeline = engine.timeline()
        assert [step["yr"] for step in timeline] == [5, 10, 15, 20]
        assert [step["R"] for step in timeline] == [70, 40, 10, 0]
        assert timeline[-1]["dead"] == 20
    database.dispose()


def test_surviving_century_has_twenty_five_year_stages(monkeypatch):
    database = create_engine("sqlite://")
    Base.metadata.create_all(database)
    with Session(database, expire_on_commit=False) as db:
        seed_database(db)
        rule = db.scalar(select(SimulationRule).where(SimulationRule.name == "baseline"))
        monkeypatch.setattr(
            "backend.game_agents.simulation._choose_demographic_event",
            lambda profiles: next(profile for profile in profiles if profile.name == "baseline_historical"),
        )
        monkeypatch.setattr(
            "backend.game_agents.simulation._choose_economic_event",
            lambda profiles: next(profile for profile in profiles if profile.name == "baseline"),
        )
        monkeypatch.setattr(
            "backend.game_agents.simulation._choose_weather_profile",
            lambda profiles, _previous: next(profile for profile in profiles if profile.name == "baseline"),
        )
        engine = CitySimulation(
            db, CityInput(rule_id=rule.id, placements=[{"x": 1, "y": 0, "type": "home"}]),
        )
        monkeypatch.setattr(
            engine, "metrics", lambda _growth=1: {
                "pop": 10, "wb": 100, "we": 100, "ha": 100, "housing": {},
            },
        )
        timeline = engine.timeline()
        assert [step["yr"] for step in timeline] == list(range(5, 101, 5))
        assert timeline[-1]["dead"] == 0
    database.dispose()
