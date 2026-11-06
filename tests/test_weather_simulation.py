from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.game_agents.forecast import MODEL_DIR, DefaultForecaster
from backend.game_agents.simulation import Placement
from backend.models.base import Base
from backend.models.building import Building
from backend.models.weather_data import WeatherData
from backend.scripts.seed import seed_database
from backend.services.simulation_inputs import _random_weather_profile
from backend.services.weather_simulation import (
    ResolvedWeatherProfile,
    calculate_weather_effect,
    resolve_weather_profile,
    weather_effect_at_year,
)


def profile(
    *,
    identifier: int,
    name: str,
    weather_type: str,
    severity: float,
    wellbeing: float,
    wealth: float,
    happiness: float,
    duration: float = 24,
    recovery: float = 0,
) -> WeatherData:
    return WeatherData(
        id=identifier,
        name=name,
        weather_type=weather_type,
        severity=severity,
        wellbeing_impact=wellbeing,
        wealth_impact=wealth,
        happiness_impact=happiness,
        duration_hours=duration,
        recovery_days=recovery,
        metadata_json={"mitigation_categories": ["healthcare"]},
    )


def test_weather_profile_interpolation_is_limited_to_its_type():
    low = profile(
        identifier=1, name="heatwave_mild", weather_type="heatwave", severity=25,
        wellbeing=-5, wealth=-3, happiness=-4, duration=72, recovery=1,
    )
    high = profile(
        identifier=2, name="heatwave_severe", weather_type="heatwave", severity=85,
        wellbeing=-25, wealth=-15, happiness=-20, duration=240, recovery=7,
    )
    unrelated = profile(
        identifier=3, name="cold_wave_moderate", weather_type="cold_wave", severity=55,
        wellbeing=-9, wealth=-7, happiness=-6,
    )

    resolved = resolve_weather_profile([low, high, unrelated], "heatwave", 55)

    assert resolved.name == "heatwave_severity_55"
    assert resolved.weather_type == "heatwave"
    assert resolved.impacts == {"wellbeing": -15, "wealth": -9, "happiness": -12}
    assert resolved.duration_hours == 156
    assert resolved.recovery_days == 4
    with pytest.raises(HTTPException, match="No weather profiles"):
        resolve_weather_profile([unrelated], "heatwave", 55)


def test_weather_selection_balances_types_before_profiles(monkeypatch):
    engine = create_engine("sqlite://")
    WeatherData.__table__.create(engine)
    with Session(engine) as db:
        db.add_all([
            profile(
                identifier=1, name="baseline", weather_type="baseline", severity=0,
                wellbeing=0, wealth=0, happiness=0,
            ),
            profile(
                identifier=2, name="heatwave_mild", weather_type="heatwave", severity=25,
                wellbeing=-5, wealth=-3, happiness=-4,
            ),
            profile(
                identifier=3, name="heatwave_moderate", weather_type="heatwave", severity=55,
                wellbeing=-14, wealth=-10, happiness=-12,
            ),
            profile(
                identifier=4, name="heatwave_severe", weather_type="heatwave", severity=85,
                wellbeing=-28, wealth=-24, happiness=-22,
            ),
        ])
        db.commit()
        draws = iter([1, 1])
        bounds = []

        def draw(bound):
            bounds.append(bound)
            return next(draws)

        monkeypatch.setattr("backend.services.simulation_inputs.secrets.randbelow", draw)
        selected = _random_weather_profile(db)

    engine.dispose()
    assert selected.name == "heatwave_moderate"
    assert bounds == [2, 3]


def test_weather_effect_uses_relevant_city_capacity_and_keeps_positive_benefits():
    heatwave = ResolvedWeatherProfile(
        profile_id=1,
        name="heatwave_moderate",
        weather_type="heatwave",
        severity=55,
        duration_hours=120,
        recovery_days=3,
        impacts={"wellbeing": -14, "wealth": -10, "happiness": -12},
        metadata={"mitigation_categories": ["healthcare"]},
    )
    buildings = {
        "clinic": SimpleNamespace(
            metadata_json={"category": "healthcare", "capacity": 50},
        ),
    }

    effect = calculate_weather_effect(
        heatwave,
        placements=[Placement(x=0, y=0, type="clinic")],
        buildings=buildings,
        mastery=lambda _building: 1.0,
        population=100,
        resilience_cap=0.75,
    )

    assert effect["exposure_factors"] == {"wellbeing": 1, "wealth": 1, "happiness": 1}
    assert effect["resilience_factors"] == {"wellbeing": 0.5, "wealth": 0, "happiness": 0.5}
    assert effect["effective_impacts"] == {"wellbeing": -7, "wealth": -10, "happiness": -6}
    assert effect["duration_factor"] == 1


def test_zero_capacity_building_does_not_create_weather_resilience():
    heatwave = ResolvedWeatherProfile(
        profile_id=1,
        name="heatwave_mild",
        weather_type="heatwave",
        severity=25,
        duration_hours=72,
        recovery_days=1,
        impacts={"wellbeing": -5, "wealth": -3, "happiness": -4},
        metadata={"mitigation_categories": ["healthcare"]},
    )
    buildings = {
        "clinic": SimpleNamespace(
            metadata_json={"category": "healthcare", "capacity": 0},
        ),
    }

    effect = calculate_weather_effect(
        heatwave,
        placements=[Placement(x=0, y=0, type="clinic")],
        buildings=buildings,
        mastery=lambda _building: 1.0,
        population=100,
        resilience_cap=0.75,
    )

    assert effect["resilience_factors"] == {"wellbeing": 0, "wealth": 0, "happiness": 0}
    assert effect["effective_impacts"] == {"wellbeing": -5, "wealth": -3, "happiness": -4}


def test_green_space_reduces_heatwave_wellbeing_effect():
    heatwave = ResolvedWeatherProfile(
        profile_id=1,
        name="heatwave_mild",
        weather_type="heatwave",
        severity=25,
        duration_hours=72,
        recovery_days=1,
        impacts={"wellbeing": -5, "wealth": -3, "happiness": -4},
        metadata={"mitigation_categories": ["green_space"]},
    )
    buildings = {
        "park": SimpleNamespace(
            metadata_json={"category": "green_space", "capacity": 50},
        ),
    }

    effect = calculate_weather_effect(
        heatwave,
        placements=[Placement(x=0, y=0, type="park")],
        buildings=buildings,
        mastery=lambda _building: 1.0,
        population=100,
        resilience_cap=0.75,
    )

    assert effect["resilience_factors"]["wellbeing"] == 0.5
    assert effect["effective_impacts"]["wellbeing"] == -2.5


@pytest.mark.parametrize(("building_key", "capacity"), [
    ("recycling_center", 20),
    ("waste_facility", 30),
])
def test_seeded_sanitation_capacity_mitigates_flood(building_key, capacity):
    database = create_engine("sqlite://")
    Base.metadata.create_all(database)
    with Session(database) as db:
        seed_database(db)
        building = db.scalars(select(Building).where(
            Building.key == building_key, Building.language_code == "en",
        )).one()
        weather = db.scalars(select(WeatherData).where(WeatherData.name == "moderate_flood")).one()
        resolved = resolve_weather_profile([weather], weather.weather_type, weather.severity)
        kwargs = {
            "buildings": {building_key: building},
            "mastery": lambda _building: 1.0,
            "population": 100,
            "resilience_cap": 0.75,
        }
        unprotected = calculate_weather_effect(resolved, placements=[], **kwargs)
        protected = calculate_weather_effect(
            resolved, placements=[Placement(x=0, y=0, type=building_key)], **kwargs
        )
        assert building.metadata_json["capacity"] == capacity
        assert protected["resilience_factors"]["wellbeing"] == pytest.approx(capacity / 100 / 5)
        assert protected["effective_impacts"]["wellbeing"] > unprotected["effective_impacts"]["wellbeing"]
    database.dispose()


def test_weather_recovery_decays_once_and_does_not_repeat_the_event():
    effect = {
        "duration_hours": 24,
        "recovery_days": 10_000,
        "effective_impacts": {"wellbeing": -10, "wealth": -5, "happiness": 0},
    }

    at_event = weather_effect_at_year(effect, event_year=10, current_year=10)
    after_one_decade = weather_effect_at_year(effect, event_year=10, current_year=20)

    assert at_event == {"wellbeing": -10, "wealth": -5, "happiness": 0}
    assert after_one_decade["wellbeing"] == pytest.approx(-10 * (1 - 3649 / 10_000))
    assert weather_effect_at_year(effect, event_year=10, current_year=9) == {
        "wellbeing": 0,
        "wealth": 0,
        "happiness": 0,
    }


def test_profile_forecaster_is_bound_to_the_weather_catalog(monkeypatch, tmp_path):
    import hashlib
    import json

    from backend.game_agents import forecast

    artifact_path = MODEL_DIR / "weather_forecaster_v1.json"
    artifact_bytes = artifact_path.read_bytes()
    artifact = json.loads(artifact_bytes)
    assert artifact["training"]["dataset_sha256"] == hashlib.sha256(
        (MODEL_DIR / "weather_forecast_training_v1.csv").read_bytes()
    ).hexdigest()

    config = {
        "model_id": artifact["model_id"],
        "model_file": artifact_path.name,
        "sha256": hashlib.sha256(artifact_bytes).hexdigest(),
    }
    forecaster = DefaultForecaster(config)
    prediction = forecaster.predict(55, 40, 0.03, 1)
    assert set(prediction) == set(forecast.TARGETS)
    assert all(
        values["p10"] <= values["p50"] <= values["p90"]
        for values in prediction.values()
    )

    invalid_catalog = tmp_path / "edp_weather_data.csv"
    invalid_catalog.write_text("changed catalog", encoding="utf-8")
    monkeypatch.setattr(forecast, "WEATHER_CATALOG", invalid_catalog)
    with pytest.raises(HTTPException, match="catalog checksum"):
        DefaultForecaster(config)
