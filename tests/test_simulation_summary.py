"""Verify simulation scoring and target-gap planning priorities."""

import pytest

from backend.game_agents.simulation import CityInput, CitySimulation


@pytest.fixture
def simulation():
    engine = CitySimulation.__new__(CitySimulation)
    engine.city = CityInput(placements=[])
    return engine


@pytest.mark.parametrize(
    ("final", "suggestion"),
    [
        ({"wb": 70, "we": 75, "ha": 78, "R": 20, "dead": 0},
         "resilience"),
        ({"wb": 60, "we": 75, "ha": 78, "R": 70, "dead": 0},
         "wellbeing"),
        ({"wb": 90, "we": 65, "ha": 70, "R": 75, "dead": 0},
         "wealth"),
        ({"wb": 80, "we": 80, "ha": 80, "R": 75, "dead": 0},
         "resilience"),
        ({"wb": 70, "we": 70, "ha": 80, "R": 66, "dead": 0},
         "wellbeing"),
        ({"wb": 80, "we": 80, "ha": 80, "R": 0, "dead": 20},
         "resilience"),
        ({"wb": 80, "we": 80, "ha": 80, "R": 76, "dead": 0},
         None),
    ],
)
def test_suggestion_uses_largest_absolute_target_gap(
    simulation, final, suggestion
):
    assert simulation.summary([final])["planning_suggestion"] == suggestion


def test_summary_preserves_existing_score_formula(simulation):
    simulation.city.mastery = {"test": 3}
    final = {"wb": 60, "we": 60, "ha": 60, "R": 0, "dead": 20}

    assert simulation.summary([final]) == {
        "score": 8,
        "outcome": "collapsed",
        "planning_suggestion": "resilience",
        "resilience_impacts": [],
        "essential_infrastructure": None,
    }


def test_summary_reports_only_recorded_resilience_impacts(simulation):
    impact = {"type": "weather", "name": "heatwave", "year": 5, "penalty": 5}
    timeline = [
        {"resilience_impacts": [impact]},
        {"wb": 60, "we": 60, "ha": 60, "R": 0, "dead": 10, "resilience_impacts": []},
    ]

    assert simulation.summary(timeline)["resilience_impacts"] == [impact]


def test_missing_survival_services_prevent_flourishing(simulation):
    final = {
        "wb": 90, "we": 90, "ha": 90, "R": 90, "dead": 0,
        "infrastructure": {
            "survival_services_sufficient": False,
            "recommendations": [{"building_id": "water_plant", "priority": "CRITICAL"}],
        },
    }

    summary = simulation.summary([final])
    assert summary["outcome"] == "fragile"
    assert summary["essential_infrastructure"]["recommendations"] == [
        {"building_id": "water_plant", "priority": "CRITICAL"}
    ]


def test_summary_uses_recommendations_from_latest_checkpoint(simulation):
    early = {"building_id": "water_plant", "priority": "CRITICAL"}
    latest = {"building_id": "clinic", "priority": "HIGH"}
    timeline = [
        {
            "wb": 60, "we": 60, "ha": 60, "R": 40, "dead": 0,
            "infrastructure": {
                "survival_services_sufficient": False,
                "recommendations": [early],
            },
        },
        {
            "wb": 70, "we": 70, "ha": 70, "R": 50, "dead": 0,
            "infrastructure": {
                "survival_services_sufficient": False,
                "recommendations": [latest],
            },
        },
    ]

    assert simulation.summary(timeline)["essential_infrastructure"] == {
        "survival_services_sufficient": False,
        "recommendations": [latest],
    }


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("wb", -1),
        ("we", 101),
        ("ha", float("nan")),
        ("R", float("inf")),
        ("R", True),
        ("dead", -1),
        ("dead", 101),
        ("dead", 1.5),
        ("dead", True),
    ],
)
def test_summary_rejects_invalid_final_checkpoint(simulation, field, value):
    final = {"wb": 80, "we": 80, "ha": 80, "R": 76, "dead": 0}
    final[field] = value

    with pytest.raises(ValueError, match=field):
        simulation.summary([final])


def test_summary_rejects_missing_checkpoint_fields(simulation):
    with pytest.raises(ValueError, match="we"):
        simulation.summary([{"wb": 80, "ha": 80, "R": 76, "dead": 0}])
