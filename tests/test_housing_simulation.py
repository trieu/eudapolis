"""Housing demand and market regression scenarios."""

import pytest

from backend.services.housing import HousingThresholds, calculate_housing_metrics


@pytest.mark.parametrize(
    ("housing_units", "expected_status"),
    [(31_620, "healthy"), (50_000, "oversupply"), (25_000, "shortage")],
)
def test_housing_supply_scenarios_use_households_as_demand(
    housing_units: int,
    expected_status: str,
):
    housing = calculate_housing_metrics(
        population=100_000,
        housing_units=housing_units,
        average_household_size=3.33,
        residential_buildings=0,
    )

    assert housing["households"] == 30_030
    assert housing["housing_units"] == housing_units
    assert housing["status"] == expected_status
    assert housing["housing_occupancy_rate"] == pytest.approx(
        housing["occupied_housing_units"] / housing_units
    )
    assert housing["housing_supply_demand_ratio"] == pytest.approx(
        housing_units / housing["households"]
    )
    assert housing["average_people_per_occupied_home"] == pytest.approx(
        100_000 / housing["occupied_housing_units"]
    )


def test_oversupply_increases_vacancy_and_discourages_investment():
    housing = calculate_housing_metrics(
        population=100_000,
        housing_units=50_000,
        average_household_size=3.33,
        residential_buildings=400,
    )

    assert housing["occupied_housing_units"] == 30_030
    assert housing["vacant_housing_units"] == 19_970
    assert housing["housing_occupancy_rate"] == pytest.approx(0.6006)
    assert housing["residential_investment_attractiveness"] == 0
    assert housing["construction_incentive"] == 0


def test_shortage_reports_overcrowding_and_construction_incentive():
    housing = calculate_housing_metrics(
        population=100_000,
        housing_units=25_000,
        average_household_size=3.33,
        residential_buildings=250,
    )

    assert housing["occupied_housing_units"] == 25_000
    assert housing["vacant_housing_units"] == 0
    assert housing["housing_shortage_units"] == 5_030
    assert housing["average_people_per_occupied_home"] == 4
    assert housing["construction_incentive"] > 0


def test_recession_reduces_housing_investment_attractiveness():
    baseline = calculate_housing_metrics(
        population=100_000,
        housing_units=31_620,
        average_household_size=3.33,
        residential_buildings=100,
        investment_index=100,
    )
    recession = calculate_housing_metrics(
        population=100_000,
        housing_units=31_620,
        average_household_size=3.33,
        residential_buildings=100,
        investment_index=50,
    )

    assert recession["residential_investment_attractiveness"] == pytest.approx(
        baseline["residential_investment_attractiveness"] / 2
    )


def test_housing_thresholds_are_configurable_and_ordered():
    thresholds = HousingThresholds(
        healthy_supply_demand_min=1.1,
        healthy_supply_demand_max=1.2,
        oversupply_ratio=1.4,
    )
    housing = calculate_housing_metrics(
        population=100_000,
        housing_units=31_620,
        average_household_size=3.33,
        residential_buildings=10,
        thresholds=thresholds,
    )

    assert housing["status"] == "adequate"
    with pytest.raises(ValueError, match="threshold ranges"):
        HousingThresholds(
            healthy_supply_demand_min=1.2,
            healthy_supply_demand_max=1.1,
        )
