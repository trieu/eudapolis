"""Tests for deterministic annual demographic and economic transitions."""

import math

import pytest
from fastapi import HTTPException

from backend.models.demographics_data import DemographicsData
from backend.models.economics_data import EconomicsData
from backend.services.historical_simulation import HistoricalSimulationEngine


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
