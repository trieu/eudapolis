"""Tests for deterministic annual demographic and economic transitions."""

import math
import json
from pathlib import Path

import pytest
from fastapi import HTTPException

from backend.models.demographics_data import DemographicsData
from backend.models.economics_data import EconomicsData
from backend.services.historical_simulation import HistoricalSimulationEngine, _economic_blend


BASELINE_ECONOMY = {
    "data_kind": "historically_informed_synthetic",
    "scenario_type": "baseline",
    "gdp_growth_pct": 2.0,
    "inflation_pct": 2.0,
    "unemployment_pct": 5.0,
    "wage_growth_pct": 2.5,
    "business_closure_pct": 1.0,
    "investment_change_pct": 2.0,
}


def build_engine(
    *,
    demographic_metadata=None,
    economic_metadata=None,
    housing_capacity=1000,
):
    demographics = DemographicsData(
        name="test_demographics",
        growth_per_decade=0.06,
        people_per_home=2.8,
        metadata_json=demographic_metadata or {
            "data_kind": "historically_informed_synthetic",
            "scenario_type": "baseline",
        },
    )
    economics = EconomicsData(
        name="test_economics",
        recession_severity=20,
        metadata_json=economic_metadata or BASELINE_ECONOMY,
    )
    baseline_economics = EconomicsData(
        name="baseline",
        recession_severity=20,
        metadata_json=BASELINE_ECONOMY,
    )
    return HistoricalSimulationEngine(
        demographics=demographics,
        economics=economics,
        baseline_economics=baseline_economics,
        initial_population=1000,
        housing_capacity=housing_capacity,
        infrastructure_index=60,
        education_access_index=65,
        demographic_event_year=10,
        recession_year=30,
        horizon_years=100,
        city_map_id="test-map",
    )


def test_annual_population_accounting_is_bounded_and_deterministic():
    def run():
        engine = build_engine()
        snapshots = []
        previous_population = engine.initial_population
        for year in range(1, 11):
            snapshot = engine.advance_year(
                year=year,
                growth_per_decade=0.06,
                recession_severity=20,
            )
            demographics = snapshot["demographics"]
            population_change = demographics["population"] - previous_population
            accounted_change = (
                demographics["births"]
                - demographics["deaths"]
                + demographics["domestic_migration"]
                + demographics["international_migration"]
            )
            assert math.isclose(population_change, accounted_change, abs_tol=1e-8)
            assert demographics["population"] >= 0
            assert all(value >= 0 for value in demographics["cohorts"].values())
            assert demographics["working_age_population"] >= 0
            assert 0 < demographics["life_expectancy_years"] <= 120
            assert 0 <= demographics["dependency_ratio"]
            assert 0 <= snapshot["economy"]["unemployment_pct"] <= 100
            assert 0 <= snapshot["economy"]["interest_rate_pct"] <= 100
            assert 0 <= snapshot["economy"]["business_survival_pct"] <= 100
            assert math.isfinite(snapshot["economy"]["gdp_index"])
            previous_population = demographics["population"]
            snapshots.append(snapshot)
        return snapshots

    assert run() == run()


def test_economic_crisis_changes_macro_rates_and_reduces_later_births():
    crisis = build_engine(
        economic_metadata={
            **BASELINE_ECONOMY,
            "scenario_type": "financial_collapse",
            "event_start_year": 1,
            "recession_duration_years": 3,
            "recovery_years": 2,
            "gdp_growth_pct": -20.0,
            "inflation_pct": 12.0,
            "unemployment_pct": 40.0,
            "wage_growth_pct": -8.0,
            "business_closure_pct": 20.0,
            "investment_change_pct": -30.0,
        },
    )
    baseline = build_engine()

    crisis_year_1 = crisis.advance_year(
        year=1, growth_per_decade=0.06, recession_severity=20
    )
    baseline_year_1 = baseline.advance_year(
        year=1, growth_per_decade=0.06, recession_severity=20
    )
    crisis_year_2 = crisis.advance_year(
        year=2, growth_per_decade=0.06, recession_severity=20
    )
    baseline_year_2 = baseline.advance_year(
        year=2, growth_per_decade=0.06, recession_severity=20
    )

    assert crisis_year_1["economy"]["gdp_growth_pct"] < baseline_year_1["economy"]["gdp_growth_pct"]
    assert crisis_year_1["economy"]["inflation_pct"] > baseline_year_1["economy"]["inflation_pct"]
    assert crisis_year_2["demographics"]["births"] < baseline_year_2["demographics"]["births"]


def test_fertility_uses_each_configured_fertile_age_cohort():
    engine = build_engine(
        demographic_metadata={
            "scenario_type": "fertility_boom",
            "event_shock_pct": 0.0,
            "age_specific_fertility_per_1000": {"15_24": 80},
        },
    )
    baseline = build_engine()

    with_configured_fertility = engine.advance_year(
        year=1, growth_per_decade=0.06, recession_severity=20
    )
    with_default_fertility = baseline.advance_year(
        year=1, growth_per_decade=0.06, recession_severity=20
    )

    assert (
        with_configured_fertility["demographics"]["births"]
        > with_default_fertility["demographics"]["births"]
    )


def test_migration_event_recovers_through_its_original_migration_channel():
    engine = build_engine(
        demographic_metadata={
            "data_kind": "historically_informed_synthetic",
            "scenario_type": "forced_migration",
            "event_start_year": 2,
            "event_duration_years": 1,
            "event_shock_pct": 0.1,
            "recovery_years": 2,
            "affected_groups": ["working_age"],
            "drivers": ["international_migration"],
        },
    )
    year_1 = engine.advance_year(
        year=1, growth_per_decade=0.06, recession_severity=20
    )
    year_2 = engine.advance_year(
        year=2, growth_per_decade=0.06, recession_severity=20
    )
    year_3 = engine.advance_year(
        year=3, growth_per_decade=0.06, recession_severity=20
    )

    assert year_2["demographics"]["population"] > year_1["demographics"]["population"]
    assert year_2["demographics"]["international_migration"] > 0
    assert year_3["demographics"]["international_migration"] < 0
    event = year_3["historicalEvents"][0]
    assert event["status"] == "recovering"
    assert event["current_factor"] == pytest.approx(0.5)


def test_invalid_age_cohort_shares_fail_explicitly():
    with pytest.raises(HTTPException, match="age cohort shares"):
        build_engine(
            demographic_metadata={
                "scenario_type": "baseline",
                "age_cohort_shares": {
                    "0_14": 0.5,
                    "15_24": 0.5,
                    "25_44": 0.5,
                    "45_64": 0.5,
                    "65_plus": 0.5,
                },
            },
        )


def test_historical_event_recovers_with_a_bounded_fractional_effect():
    engine = build_engine(
        demographic_metadata={
            "scenario_type": "pandemic",
            "event_start_year": 4,
            "event_duration_years": 2,
            "event_shock_pct": -0.1,
            "recovery_years": 4,
        },
    )
    event = engine.events.events[0]

    assert [event.factor_at(year) for year in range(3, 10)] == [
        0,
        1,
        1,
        0.75,
        0.5,
        0.25,
        0,
    ]


def test_five_year_scenarios_overlap_with_bounded_accounting():
    root = Path(__file__).resolve().parents[1] / "data" / "seed"
    demographics = {row["name"]: DemographicsData(**row)
                    for row in json.loads((root / "demographics.json").read_text())}
    economics = {row["name"]: EconomicsData(**row)
                 for row in json.loads((root / "economics.json").read_text())}
    engine = HistoricalSimulationEngine(
        demographics=demographics["baseline_historical"],
        economics=economics["baseline"], baseline_economics=economics["baseline"],
        initial_population=1000, housing_capacity=1000,
        infrastructure_index=50, education_access_index=50,
        demographic_event_year=5, recession_year=5, horizon_years=20, city_map_id=None,
        scenario_plan=[
            (5, demographics["black_death_plague"], economics["great_depression"]),
            (10, demographics["refugee_influx"], economics["economic_boom"]),
        ],
    )
    previous_population = 1000.0
    for year in range(1, 11):
        state = engine.advance_year(year=year, growth_per_decade=0.06, recession_severity=0)
        demo = state["demographics"]
        assert demo["population"] - previous_population == pytest.approx(
            demo["births"] - demo["deaths"]
            + demo["domestic_migration"] + demo["international_migration"]
        )
        assert all(value >= 0 and math.isfinite(value) for value in demo["cohorts"].values())
        assert 0 <= state["economy"]["financial_stress_index"] <= 100
        previous_population = demo["population"]
    events = state["historicalEvents"]
    assert {event["start_year"] for event in events} == {5, 10}
    assert len({event["event_id"] for event in events}) == 4
    assert {event["name"] for event in events} == {
        "black_death_plague", "great_depression", "refugee_influx", "economic_boom",
    }
    economic_events = [event for event in engine.events.events if event.event_id.startswith("economic:")]
    blend = _economic_blend(engine.economic_engine, economic_events, engine.events.event_profiles, 10)
    expected_values = [
        economics["baseline"].metadata_json["gdp_growth_pct"],
        economics["great_depression"].metadata_json["gdp_growth_pct"],
        economics["economic_boom"].metadata_json["gdp_growth_pct"],
    ]
    assert min(expected_values) <= blend.macro["gdp_growth_pct"] <= max(expected_values)
    assert 0 <= blend.stress <= 100


def test_twenty_overlapping_scenarios_remain_finite_for_a_century():
    root = Path(__file__).resolve().parents[1] / "data" / "seed"
    demographic_rows = json.loads((root / "demographics.json").read_text())
    economic_rows = json.loads((root / "economics.json").read_text())
    baseline_demo = DemographicsData(**next(row for row in demographic_rows if row["name"] == "baseline_historical"))
    baseline_economy = EconomicsData(**next(row for row in economic_rows if row["name"] == "baseline"))
    demographic_events = [DemographicsData(**row) for row in demographic_rows if row["name"] != "baseline_historical"]
    economic_events = [EconomicsData(**row) for row in economic_rows if row["name"] != "baseline"]
    plan = [
        (year, demographic_events[index % len(demographic_events)], economic_events[index % len(economic_events)])
        for index, year in enumerate(range(5, 101, 5))
    ]
    engine = HistoricalSimulationEngine(
        demographics=baseline_demo, economics=baseline_economy, baseline_economics=baseline_economy,
        initial_population=1000, housing_capacity=1000, infrastructure_index=50,
        education_access_index=50, demographic_event_year=5, recession_year=5,
        horizon_years=100, city_map_id=None, scenario_plan=plan,
    )
    previous_population = 1000.0
    for year in range(1, 101):
        state = engine.advance_year(year=year, growth_per_decade=0.06, recession_severity=0)
        demo = state["demographics"]
        assert demo["population"] - previous_population == pytest.approx(
            demo["births"] - demo["deaths"]
            + demo["domestic_migration"] + demo["international_migration"], abs=1e-8
        )
        assert all(math.isfinite(value) and value >= 0 for value in demo["cohorts"].values())
        assert all(math.isfinite(value) for value in state["economy"].values())
        assert 0 <= state["economy"]["unemployment_pct"] <= 100
        assert 0 <= state["economy"]["financial_stress_index"] <= 100
        previous_population = demo["population"]
    assert len(engine.historical_events) == 40
