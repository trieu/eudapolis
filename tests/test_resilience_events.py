"""Verify resilience penalties for qualifying event onsets."""

from types import SimpleNamespace

import pytest

from backend.game_agents.simulation import CitySimulation, _AnnualStepContext
from backend.models.demographics_data import DemographicsData
from backend.models.economics_data import EconomicsData


@pytest.mark.parametrize(
    ("severity", "impact", "score", "expected"),
    [
        (50, -3, 49, 10),
        (100, -3, 49, 10),
        (49, -3, 49, 5),
        (10, -3, 49, 5),
        (70, 3, 20, 0),
        (70, 0, 20, 0),
        (10, -3, 50, 0),
    ],
)
def test_weather_penalties_use_severity_harm_and_affected_score(severity, impact, score, expected):
    state = SimpleNamespace(pending_weather_penalty=0, pending_resilience_impacts=[])
    metrics = {"wb": score, "we": 80, "ha": 80}
    economy = {
        "wellbeing_score_delta": 0,
        "wealth_score_delta": 0,
        "happiness_score_delta": 0,
    }
    weather = {
        "weather_type": "unlisted_database_type",
        "severity": severity,
        "effective_impacts": {"wellbeing": impact, "wealth": 0, "happiness": 0},
    }
    CitySimulation._apply_weather_safety_penalty(
        state, metrics, economy, weather,
        {"wellbeing": 0, "wealth": 0, "happiness": 0},
        5,
    )
    assert state.pending_weather_penalty == expected


@pytest.mark.parametrize(
    ("kind", "severity", "shock", "growth", "score", "housing", "expected"),
    [
        ("economic", 70, 0, 0, 34, "adequate", 10),
        ("economic", 70, 0, 0, 35, "adequate", 5),
        ("economic", 30, 0, 0, 49, "adequate", 5),
        ("economic", 30, 0, 0, 50, "adequate", 0),
        ("economic", 0, 0, 0, 20, "adequate", 0),
        ("demographic", 0, -0.4, -0.15, 34, "adequate", 10),
        ("demographic", 0, 0, -0.05, 35, "adequate", 5),
        ("demographic", 0, 0.1, 0.12, 34, "shortage", 10),
        ("demographic", 0, 0.1, 0.2, 34, "adequate", 0),
        ("demographic", 0, 0.1, 0.2, 34, "shortage", 10),
        ("demographic", 0, 0.1, 0.2, 49, "shortage", 5),
        ("demographic", 0, 0.02, 0.06, 49, "adequate", 0),
        ("demographic", 0, 0.02, 0.06, 49, "shortage", 0),
        ("demographic", 0, -0.005, 0.02, 20, "adequate", 0),
    ],
)
def test_historical_event_penalty_applies_only_at_onset(
    kind, severity, shock, growth, score, housing, expected,
):
    name = "new_database_profile"
    event = SimpleNamespace(
        event_id=f"{kind}:{name}:5",
        name=name,
        start_year=5,
        direct_demographic_impacts={"event_shock_fraction": shock},
    )
    profile = (
        EconomicsData(
            name=name, recession_severity=severity,
            metadata_json={
                "impact_effects": {"economic": {"income": -1}},
                "gdp_growth_pct": 2, "wage_growth_pct": 2,
                "investment_change_pct": 2, "unemployment_pct": 5,
                "business_closure_pct": 1, "inflation_pct": 2,
            },
        )
        if kind == "economic"
        else DemographicsData(name=name, growth_per_decade=growth, people_per_home=4)
    )
    state = SimpleNamespace(
        pending_historical_penalty=0,
        pending_resilience_impacts=[],
        historical_engine=SimpleNamespace(
            events=SimpleNamespace(events=[event], event_profiles={event.event_id: profile})
        ),
    )
    metrics = {"wb": score, "we": score, "ha": score, "housing": {"status": housing}}
    economy = {
        "wellbeing_score_delta": 0,
        "wealth_score_delta": 0,
        "happiness_score_delta": 0,
    }
    weather = {"wellbeing": 0, "wealth": 0, "happiness": 0}
    simulation = object.__new__(CitySimulation)
    simulation.baseline_economics = EconomicsData(metadata_json={
        "gdp_growth_pct": 2, "wage_growth_pct": 2,
        "investment_change_pct": 2, "unemployment_pct": 5,
        "business_closure_pct": 1, "inflation_pct": 2,
    })
    simulation._apply_historical_event_penalties(state, 5, metrics, economy, weather)
    assert state.pending_historical_penalty == expected
    assert len(state.pending_resilience_impacts) == (1 if expected else 0)
    simulation._apply_historical_event_penalties(state, 6, metrics, economy, weather)
    assert state.pending_historical_penalty == expected


def test_stage_consumes_weather_and_historical_penalties_only_once():
    simulation = object.__new__(CitySimulation)
    simulation.p = {"unrest_year": 10}
    state = SimpleNamespace(
        pending_weather_events=[],
        pending_weather_penalty=10,
        pending_historical_penalty=15,
        pending_resilience_impacts=[],
        weather_occurred=False,
    )
    step = _AnnualStepContext(
        current_year=5,
        stage_year=5,
        annual_state={
            "economy": {
                "wellbeing_score_delta": 0,
                "wealth_score_delta": 0,
                "happiness_score_delta": 0,
            },
            "historicalEvents": [],
        },
        population_scale=1,
        metrics={"wb": 60, "we": 60, "ha": 60},
        weather_effect={"wellbeing": 0, "wealth": 0, "happiness": 0},
    )
    outcome = simulation._create_timeline_stage_outcome(state, step)
    assert outcome.penalty == 25
    assert state.pending_weather_penalty == 0
    assert state.pending_historical_penalty == 0
    assert simulation._create_timeline_stage_outcome(state, step).penalty == 0


def test_negative_unemployment_uses_database_baseline_even_when_aggregate_effects_are_positive():
    baseline_values = {
        "gdp_growth_pct": 2, "wage_growth_pct": 2,
        "investment_change_pct": 2, "unemployment_pct": 5,
        "business_closure_pct": 1, "inflation_pct": 2,
    }
    simulation = object.__new__(CitySimulation)
    simulation.baseline_economics = EconomicsData(metadata_json=baseline_values)
    event = SimpleNamespace(event_id="economic:new_profile:5", name="new_profile", start_year=5)
    profile = EconomicsData(
        name="new_profile", recession_severity=45,
        metadata_json={
            **baseline_values,
            "unemployment_pct": 9,
            "impact_effects": {"economic": {"income": 1}},
        },
    )
    state = SimpleNamespace(
        pending_historical_penalty=0,
        pending_resilience_impacts=[],
        historical_engine=SimpleNamespace(
            events=SimpleNamespace(events=[event], event_profiles={event.event_id: profile})
        ),
    )
    metrics = {"wb": 50, "we": 40, "ha": 50, "housing": {"status": "adequate"}}
    economy = {"wellbeing_score_delta": 0, "wealth_score_delta": 0, "happiness_score_delta": 0}
    weather = {"wellbeing": 0, "wealth": 0, "happiness": 0}

    simulation._apply_historical_event_penalties(state, 5, metrics, economy, weather)

    assert state.pending_historical_penalty == 5
    assert state.pending_resilience_impacts == [{
        "type": "economic", "name": "new_profile", "year": 5, "penalty": 5,
    }]
