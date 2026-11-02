"""Tests for persisted city map metadata."""

from uuid import UUID

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.models.base import Base
from backend.models.city_map import CityMap
from backend.services.city_maps import CityMapGrid, city_map_data, validate_city_map_names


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
