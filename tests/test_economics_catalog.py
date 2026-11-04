"""V3 catalog validation and scenario timing regression tests."""

import copy
import json
from pathlib import Path

import pytest

from backend.models.economics_data import EconomicsData
from backend.scripts.seed_simulation_inputs import SEED_DIR, _load_economics_records
from backend.services.economics_catalog import CANONICAL_NAMES
from backend.services.historical_simulation import (
    HistoricalEventEngine, HistoricalSimulationEngine, _annual_closure_rate,
)
from backend.models.demographics_data import DemographicsData

def test_canonical_economics_catalog_is_valid():
    records = _load_economics_records(SEED_DIR / "economics.json")
    assert len(records) == 60
    assert {record.name for record in records} == CANONICAL_NAMES


@pytest.mark.parametrize("mutate", [
    lambda row: row["metadata_json"].update(duration_years=2.0),
    lambda row: row["metadata_json"].update(duration_months=True),
    lambda row: row["metadata_json"].update(metadata_version="2.0"),
    lambda row: row["metadata_json"].update(sector_groups=["all", "manufacturing"]),
    lambda row: row["metadata_json"]["impact_effects"]["economic"].pop("productivity_change_pct"),
    lambda row: row["metadata_json"]["impact_effects"]["asset_stock"].update(capital_stock_change_pct=True),
    lambda row: row.update(recession_severity="50"),
    lambda row: row["metadata_json"].update(scenario_family="unknown"),
])
def test_invalid_catalog_points_to_scenario(tmp_path: Path, mutate):
    rows = json.loads((SEED_DIR / "economics.json").read_text())
    mutate(rows[0])
    path = tmp_path / "economics.json"
    path.write_text(json.dumps(rows))
    with pytest.raises(ValueError, match=rows[0]["name"]):
        _load_economics_records(path)


def test_duplicate_or_unknown_catalog_name_rejected(tmp_path: Path):
    rows = json.loads((SEED_DIR / "economics.json").read_text())
    rows[0] = copy.deepcopy(rows[1])
    path = tmp_path / "economics.json"
    path.write_text(json.dumps(rows))
    with pytest.raises(ValueError, match="canonical scenario names"):
        _load_economics_records(path)


def test_month_duration_controls_annual_event_fraction():
    rows = json.loads((SEED_DIR / "economics.json").read_text())
    row = next(item for item in rows if item["metadata_json"]["duration_months"] == 3)
    economic = EconomicsData(**row)
    demographic = DemographicsData(
        name="baseline", growth_per_decade=0, people_per_home=2,
        metadata_json={"scenario_type": "baseline"},
    )
    events = HistoricalEventEngine(
        demographic, economic, demographic_start_year=1, economic_start_year=5,
        horizon_years=100, city_map_id="city-id",
    )
    event = events.events[0]
    assert event.duration_months == 3
    assert event.active_fraction_at(5) == pytest.approx(0.25)
    assert event.active_fraction_at(6) == 0
    assert event.target_geography == "city-id"
    assert event.factor_at(4) == 0
    assert 0 < event.factor_at(5) <= 1


def test_cumulative_closure_is_not_reapplied_each_year():
    annual_rate = _annual_closure_rate(20, 48, 12, 1)
    assert (1 - annual_rate / 100) ** 4 == pytest.approx(0.8)
    short_rate = _annual_closure_rate(20, 3, 3, 0)
    assert short_rate == pytest.approx(20)
    assert _annual_closure_rate(20, 3, 0, 1) == pytest.approx(1)


def test_all_catalog_scenarios_execute_with_finite_economic_results():
    rows = json.loads((SEED_DIR / "economics.json").read_text())
    base = EconomicsData(**next(row for row in rows if row["name"] == "baseline"))
    for row in rows:
        demographic = DemographicsData(
            name="baseline", growth_per_decade=0.06, people_per_home=2.8,
            metadata_json={"scenario_type": "baseline"},
        )
        engine = HistoricalSimulationEngine(
            demographics=demographic, economics=EconomicsData(**row),
            baseline_economics=base, initial_population=1000, housing_capacity=1000,
            infrastructure_index=50, education_access_index=50,
            demographic_event_year=1, recession_year=1, horizon_years=100,
            city_map_id="city-id",
        )
        for year in range(1, 21):
            output = engine.advance_year(
                year=year, growth_per_decade=0.06,
                recession_severity=row["recession_severity"],
            )
            economy = output["economy"]
            assert 0 <= economy["unemployment_pct"] <= 100, row["name"]
            assert 0 <= economy["business_closure_pct"] <= 100, row["name"]
            assert economy["productive_capital_index"] > 0, row["name"]
            assert economy["property_value_index"] > 0, row["name"]
