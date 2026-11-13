import pytest
from fastapi import HTTPException

from backend.game_agents.simulation import CityInput, CitySimulation
from backend.services.city_maps import CityMapGrid, valid_placement_footprint
from backend.services.game_state import _validate_placements
from backend.utils.building_footprints import building_footprint, building_footprint_cells


def grid(*, river=None, natural_areas=None):
    return CityMapGrid(
        width=15,
        height=12,
        cell_size=1.18,
        river=river or [5] * 12,
        natural_areas=natural_areas or [],
    )


def test_stadium_footprint_is_two_by_two():
    assert building_footprint("stadium") == (2, 2)
    assert building_footprint("home") == (1, 1)
    assert building_footprint_cells("stadium", 3, 4) == (
        (3, 4), (4, 4), (3, 5), (4, 5)
    )


def test_port_footprint_spans_two_bank_cells_and_two_river_cells():
    river = [8] * 12
    assert building_footprint("port") == (2, 2)
    assert building_footprint_cells("port", 7, 3, river) == (
        (7, 3), (7, 4), (8, 3), (8, 4)
    )


@pytest.mark.parametrize(
    ("stadium", "other"),
    [
        ({"x": 3, "y": 0, "type": "stadium"}, {"x": 4, "y": 1, "type": "home"}),
        ({"x": 14, "y": 0, "type": "stadium"}, None),
        ({"x": 4, "y": 0, "type": "stadium"}, None),
        ({"x": 3, "y": 1, "type": "stadium"}, None),
    ],
)
def test_simulation_rejects_stadium_overlap_or_invalid_footprint(stadium, other):
    sim = object.__new__(CitySimulation)
    sim.buildings = {"stadium": object(), "home": object()}
    sim.lessons = {}
    sim.river = grid().river
    placements = [stadium] + ([other] if other else [])
    city = CityInput(placements=placements)
    with pytest.raises(HTTPException):
        sim._validate_placements_and_mastery(city, grid())


def test_simulation_accepts_open_stadium_footprint():
    sim = object.__new__(CitySimulation)
    sim.buildings = {"stadium": object()}
    sim.lessons = {}
    sim.river = grid().river
    sim._validate_placements_and_mastery(
        CityInput(placements=[{"x": 3, "y": 0, "type": "stadium"}]),
        grid(),
    )


def test_simulation_accepts_port_with_two_shore_and_two_river_cells():
    sim = object.__new__(CitySimulation)
    sim.buildings = {"port": object()}
    sim.lessons = {}
    sim.river = [8] * 12
    sim._validate_placements_and_mastery(
        CityInput(placements=[{"x": 7, "y": 3, "type": "port"}]),
        grid(river=sim.river),
    )


@pytest.mark.parametrize("port_first", [True, False])
def test_simulation_rejects_bridge_on_port_water_cell(port_first):
    sim = object.__new__(CitySimulation)
    sim.buildings = {"port": object(), "bridge": object()}
    sim.lessons = {}
    sim.river = [8] * 12
    placements = [
        {"x": 7, "y": 3, "type": "port"},
        {"x": 8, "y": 4, "type": "bridge"},
    ]
    if not port_first:
        placements.reverse()
    with pytest.raises(HTTPException):
        sim._validate_placements_and_mastery(CityInput(placements=placements), grid(river=sim.river))


def test_empty_footprint_is_invalid():
    assert not valid_placement_footprint((), "port", 15, 12, [8] * 12, set(), set())


def test_saved_state_validator_reserves_all_stadium_cells(monkeypatch):
    monkeypatch.setattr("backend.services.game_state._building_is_unlocked", lambda *args: True)
    buildings = {"stadium": object(), "home": object()}
    lessons = {}

    with pytest.raises(HTTPException, match="Invalid building placement"):
        _validate_placements(
            {"lessonPath": [], "mastery": {}, "placements": [
                {"x": 3, "y": 0, "type": "stadium"},
                {"x": 4, "y": 1, "type": "home"},
            ]},
            buildings, lessons, None, grid(),
        )
    _validate_placements(
        {"lessonPath": [], "mastery": {}, "placements": [
            {"x": 3, "y": 0, "type": "stadium"},
        ]},
        buildings, lessons, None, grid(),
    )


def test_saved_state_validator_reserves_port_water_cells(monkeypatch):
    monkeypatch.setattr("backend.services.game_state._building_is_unlocked", lambda *args: True)
    buildings = {"port": object(), "home": object()}
    lessons = {}
    water_map = grid(river=[8] * 12)

    _validate_placements(
        {"lessonPath": [], "mastery": {}, "placements": [
            {"x": 7, "y": 3, "type": "port"},
        ]},
        buildings, lessons, None, water_map,
    )
    with pytest.raises(HTTPException, match="Invalid building placement"):
        _validate_placements(
            {"lessonPath": [], "mastery": {}, "placements": [
                {"x": 7, "y": 3, "type": "port"},
                {"x": 7, "y": 4, "type": "home"},
            ]},
            buildings, lessons, None, water_map,
        )
