"""Tests for persisted city map metadata."""

from uuid import UUID

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.models.base import Base
from backend.models.city_map import CityMap
from backend.services.city_maps import (
    CityMapGrid,
    city_map_data,
    is_adjacent_to_river,
    valid_placement_terrain,
    validate_city_map_names,
)


def test_city_map_metadata_round_trip():
    engine = create_engine("sqlite://")
    try:
        Base.metadata.create_all(engine)
        with Session(engine) as db:
            city_map = CityMap(name="School", metadata_json={"region": "north"})
            db.add(city_map)
            db.commit()
            map_id = city_map.id
            assert str(UUID(map_id)) == map_id
        with Session(engine) as db:
            city_map = db.scalar(select(CityMap).where(CityMap.id == map_id))
            assert city_map is not None
            assert city_map.name == "School"
            assert city_map.metadata_json == {"region": "north"}
            assert city_map.created_at is not None
            assert city_map.updated_at is not None
    finally:
        engine.dispose()


@pytest.mark.parametrize("areas", [
    [{"x": -1, "y": 0, "type": "forest"}],
    [{"x": 15, "y": 0, "type": "forest"}],
    [{"x": 0, "y": 12, "type": "forest"}],
    [{"x": 5, "y": 0, "type": "forest"}],
    [{"x": 0, "y": 0, "type": "forest"}, {"x": 0, "y": 0, "type": "water"}],
    [{"x": 0, "y": 0, "type": "unknown"}],
    [{"x": True, "y": 0, "type": "forest"}],
])
def test_invalid_protected_terrain_is_rejected(areas):
    with pytest.raises(ValidationError):
        CityMapGrid.model_validate({"width": 15, "height": 12, "cell_size": 1.18,
                                    "river": [5] * 12, "natural_areas": areas})


def test_legacy_grid_keeps_empty_natural_areas():
    grid = CityMapGrid.model_validate({"width": 15, "height": 12, "cell_size": 1.18, "river": [5] * 12})
    assert grid.natural_areas == []


def test_ports_and_ferry_terminals_require_open_land_adjacent_to_the_river():
    river = [5, 5, 6, 6, 5, 4, 4, 5, 5, 5, 5, 5]
    assert is_adjacent_to_river(4, 0, river)
    assert is_adjacent_to_river(5, 2, river)
    assert not is_adjacent_to_river(2, 0, river)
    assert not is_adjacent_to_river(4, -1, river)

    for building_type in ("port", "ferry_terminal"):
        assert valid_placement_terrain(4, 0, building_type, river, set())
        assert valid_placement_terrain(5, 2, building_type, river, set())
        assert not valid_placement_terrain(5, 0, building_type, river, set())
        assert not valid_placement_terrain(2, 0, building_type, river, set())
        assert not valid_placement_terrain(4, 0, building_type, river, {(4, 0)})
    assert valid_placement_terrain(5, 0, "bridge", river, set())
    assert not valid_placement_terrain(4, 0, "bridge", river, set())
    assert valid_placement_terrain(4, 0, "airport", river, set())


def test_city_map_names_use_english_column_with_vietnamese_metadata():
    city_map = CityMap(
        name="Riverbend Nature",
        metadata_json={"grid": {}, "names": {"vi": "Thiên nhiên Khúc Sông"}},
    )
    assert city_map_data(city_map) == {
        "id": None,
        "name": "Riverbend Nature",
        "metadata": city_map.metadata_json,
    }
    assert city_map_data(city_map, language="vi")["name"] == "Thiên nhiên Khúc Sông"
    assert city_map_data(city_map, language="fr")["name"] == "Riverbend Nature"


def test_city_map_names_only_support_vietnamese_translation():
    assert validate_city_map_names({"vi": "  Thành phố xanh  "}) == {"vi": "Thành phố xanh"}
    with pytest.raises(ValueError):
        validate_city_map_names({"en": "Green city"})
