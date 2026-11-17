"""Tests for the sample city map seeder and its shell entry point."""

import csv
import os
from collections import Counter
from pathlib import Path
import subprocess
from uuid import NAMESPACE_URL, uuid5

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.models.city_map import CityMap
from backend.models.environment_data import EnvironmentData
from backend.models.governance_data import GovernanceData
from backend.models.infrastructure_data import InfrastructureData
from backend.scripts.seed_city_maps import (
    SAMPLE_MAPS,
    TERRAIN_TYPES,
    WORLD_MAPS,
    create_world_grid,
    initial_resilience_for_geography,
    seed_world_baselines,
    upsert_sample_city_maps,
)
from backend.services.city_maps import CITY_MAP_INITIAL_RESILIENCE_KEY
from backend.services.city_maps import CityMapGrid


ROOT = Path(__file__).resolve().parents[1]


def test_seed_world_baselines_preserves_existing_domain_data():
    engine = create_engine("sqlite://")
    CityMap.metadata.create_all(engine)
    with Session(engine) as db:
        city_map = CityMap(
            name="Baseline test",
            country_name="Test country",
            base_housing_units=12,
            base_pollution_level=23,
            base_governance_quality=67,
        )
        db.add(city_map)
        db.flush()
        seed_world_baselines(db)
        infrastructure = db.scalar(select(InfrastructureData))
        environment = db.scalar(select(EnvironmentData))
        governance = db.scalar(select(GovernanceData))
        assert infrastructure.infrastructure_state["base_housing_units"] == 12
        assert environment.environment_state["pollution_level"] == 23
        assert governance.governance_state["governance_quality"] == 67
        environment.environment_state = {"pollution_level": 30}
        db.flush()
        seed_world_baselines(db)
        assert db.scalar(select(EnvironmentData)).environment_state["pollution_level"] == 30
        for model in (InfrastructureData, EnvironmentData, GovernanceData):
            assert len(db.scalars(select(model)).all()) == 1
    engine.dispose()


def test_seed_inserts_nature_maps_without_changing_existing_maps():
    engine = create_engine("sqlite://")
    try:
        CityMap.metadata.create_all(engine, tables=[CityMap.metadata.tables[CityMap.__tablename__]])
        with Session(engine) as db:
            legacy_id = str(uuid5(NAMESPACE_URL, "eudapolis:sample-city-map:riverbend"))
            db.add(CityMap(id=legacy_id, name="Legacy map", metadata_json={"legacy": True}))
            db.commit()
            upsert_sample_city_maps(db)
            db.commit()
            maps = list(db.scalars(select(CityMap).where(CityMap.id != legacy_id).order_by(CityMap.name)))
            assert len(maps) == 35
            assert {item.name for item in maps} == {
                "Ho Chi Minh City", "Hanoi", "Da Nang", "Hai Phong", "Can Tho", "Hue",
                "Tokyo", "Seoul", "Beijing", "Shanghai", "Singapore", "Bangkok",
                "London", "Paris", "Berlin", "Rome", "Amsterdam", "Moscow",
                "New York City", "Los Angeles", "Chicago", "Toronto", "Vancouver",
                "Mexico City", "São Paulo", "Rio de Janeiro", "Buenos Aires",
                "Santiago", "Bogotá", "Cairo", "Lagos", "Nairobi", "Cape Town",
                "Sydney", "Melbourne",
            }
            assert {item.name for item in maps} == {
                "Ho Chi Minh City", "Hanoi", "Da Nang", "Hai Phong", "Can Tho", "Hue",
                "Tokyo", "Seoul", "Beijing", "Shanghai", "Singapore", "Bangkok",
                "London", "Paris", "Berlin", "Rome", "Amsterdam", "Moscow",
                "New York City", "Los Angeles", "Chicago", "Toronto", "Vancouver",
                "Mexico City", "São Paulo", "Rio de Janeiro", "Buenos Aires",
                "Santiago", "Bogotá", "Cairo", "Lagos", "Nairobi", "Cape Town",
                "Sydney", "Melbourne",
            }
            assert len({item.name for item in maps}) == 35
            assert len({tuple(item.metadata_json["grid"]["river"]) for item in maps}) == 35
            resilience_scores = []
            with (ROOT / "data/seed/edp_weather_data.csv").open(
                encoding="utf-8", newline=""
            ) as source:
                weather_names = {row["name"] for row in csv.DictReader(source)}
            large_maps = [
                item for item in maps
                if item.metadata_json["grid"]["width"] == 30
                and item.metadata_json["grid"]["height"] == 30
            ]
            assert len(large_maps) == 1
            for item in maps:
                grid = CityMapGrid.model_validate(item.metadata_json["grid"])
                assert len(item.country_code) == 3
                assert item.country_name
                assert item.region
                assert -90 <= item.latitude <= 90
                assert -180 <= item.longitude <= 180
                assert item.area_km2 > 0
                assert -500 <= item.elevation_m <= 9_000
                resilience = item.metadata_json[CITY_MAP_INITIAL_RESILIENCE_KEY]
                assert type(resilience) is int and 1 <= resilience <= 30
                assert resilience == initial_resilience_for_geography(
                    item.latitude, item.longitude
                )
                resilience_scores.append(resilience)
                assert item.popular_weather_conditions
                assert set(item.popular_weather_conditions.values()) <= weather_names
                assert item.base_population_growth_rate == pytest.approx(
                    item.base_birth_rate - item.base_death_rate
                    + item.base_immigration_rate - item.base_emigration_rate
                )
                assert item.base_housing_units == round(
                    item.base_population / item.base_average_household_size / 0.95
                )
                assert set(item.metadata_json["names"]) == {"vi"}
                assert item.metadata_json["names"]["vi"].strip()
                assert {area.type for area in grid.natural_areas} == {
                    "forest", "mountain", "water", "wetland", "desert", "grassland"
                }
                assert all(area.y not in (2, 5, 8, 10) and area.x not in (2, 6, 10, 13)
                           for area in grid.natural_areas)
            assert len(set(resilience_scores)) > 1
            original = {item.id: (item.name, item.metadata_json) for item in maps}
            edited_id, deleted_id = maps[0].id, maps[1].id
            maps[0].name = "Edited sample"
            maps[0].metadata_json = {"grid": {}}
            db.delete(maps[1])
            custom = CityMap(name=original[maps[2].id][0], metadata_json={"custom": True})
            db.add(custom)
            db.commit()
            custom_id = custom.id

            upsert_sample_city_maps(db)
            db.commit()
            db.expire_all()
            all_maps = list(db.scalars(select(CityMap)))
            assert len(all_maps) == 37
            assert {
                item.id: (item.name, item.metadata_json)
                for item in all_maps if item.id not in (custom_id, legacy_id, edited_id)
            } == {key: value for key, value in original.items() if key != edited_id}
            edited = db.get(CityMap, edited_id)
            assert edited is not None
            assert edited.name == "Edited sample"
            assert edited.metadata_json[CITY_MAP_INITIAL_RESILIENCE_KEY] == (
                original[edited_id][1][CITY_MAP_INITIAL_RESILIENCE_KEY]
            )
            assert db.get(CityMap, deleted_id) is not None
            legacy = db.get(CityMap, legacy_id)
            assert legacy is not None
            assert legacy.metadata_json == {"legacy": True}
            custom = db.get(CityMap, custom_id)
            assert custom is not None
            assert custom.metadata_json == {"custom": True}
    finally:
        engine.dispose()


def test_seed_assigns_coherent_baselines_and_preserves_custom_values():
    engine = create_engine("sqlite://")
    try:
        CityMap.metadata.create_all(engine, tables=[CityMap.metadata.tables[CityMap.__tablename__]])
        with Session(engine) as db:
            upsert_sample_city_maps(db)
            standard = db.scalar(select(CityMap).where(CityMap.name == "Hanoi"))
            grand_city = db.scalar(select(CityMap).where(CityMap.name == "São Paulo"))
            assert standard is not None and grand_city is not None
            assert standard.base_population == 65_000
            assert standard.base_housing_units == 20_124
            assert standard.base_average_household_size == 3.4
            assert standard.base_population_growth_rate == pytest.approx(
                standard.base_birth_rate - standard.base_death_rate
                + standard.base_immigration_rate - standard.base_emigration_rate
            )
            assert grand_city.base_population == 100_000
            assert grand_city.base_housing_units == 37_594
            assert grand_city.base_environmental_quality < standard.base_environmental_quality
            standard.base_population = 100
            db.commit()

            upsert_sample_city_maps(db)
            db.commit()
            db.refresh(standard)
            assert standard.base_population == 100

            standard.base_population = 45_000
            standard.metadata_json = {**standard.metadata_json, "initial_resilience": 17}
            db.commit()

            upsert_sample_city_maps(db)
            db.commit()
            db.refresh(standard)
            assert standard.base_population == 45_000
            assert standard.metadata_json["initial_resilience"] == 17
    finally:
        engine.dispose()


def test_city_map_command_seeds_a_fresh_database_twice(tmp_path):
    database_path = tmp_path / "maps.sqlite"
    environment = {
        **os.environ,
        "DATABASE_URL": f"sqlite:///{database_path}",
        "OPENAI_API_KEY": "",
        "OPEN_AI_KEY": "",
    }
    for _ in range(2):
        result = subprocess.run(
            [str(ROOT / "seed_data.sh"), "city-map"],
            cwd=ROOT, env=environment, capture_output=True, text=True, check=False,
        )
        assert result.returncode == 0, result.stderr
        assert "Seeded 35 sample city maps; existing maps were preserved." in result.stdout

    engine = create_engine(f"sqlite:///{database_path}")
    try:
        with Session(engine) as db:
            assert len(list(db.scalars(select(CityMap)))) == 35
    finally:
        engine.dispose()


def test_city_map_command_rejects_extra_arguments(tmp_path):
    result = subprocess.run(
        [str(ROOT / "seed_data.sh"), "city-map", "--unexpected"],
        cwd=ROOT,
        env={**os.environ, "DATABASE_URL": f"sqlite:///{tmp_path / 'unused.sqlite'}"},
        capture_output=True, text=True, check=False,
    )
    assert result.returncode != 0
    assert "Usage: ./seed_data.sh city-map" in result.stderr
    assert not (tmp_path / "unused.sqlite").exists()


def test_new_sample_map_ids_do_not_replace_legacy_map_progress():
    from backend.models.base import Base
    from backend.models.city_map_progress import CityMapProgress
    from backend.models.user_profile import UserProfile

    engine = create_engine("sqlite://")
    try:
        Base.metadata.create_all(engine)
        with Session(engine) as db:
            legacy_id = str(uuid5(NAMESPACE_URL, "eudapolis:sample-city-map:riverbend"))
            profile = UserProfile(display_name="Player")
            db.add_all([profile, CityMap(id=legacy_id, name="Legacy map", metadata_json={"legacy": True})])
            db.flush()
            db.add(CityMapProgress(profile_id=profile.id, city_map_id=legacy_id,
                                   revision=3, state={"placements": [{"x": 0, "y": 0, "type": "home"}]}))
            db.commit()
            upsert_sample_city_maps(db)
            db.commit()
            progress = db.get(CityMapProgress, (profile.id, legacy_id))
            assert progress is not None and progress.state is not None
            assert progress.revision == 3
            assert progress.state["placements"] == [{"x": 0, "y": 0, "type": "home"}]
            legacy = db.get(CityMap, legacy_id)
            assert legacy is not None
            assert legacy.metadata_json == {"legacy": True}
            assert len(list(db.scalars(select(CityMap)))) == 36
    finally:
        engine.dispose()


def test_reseeding_preserves_generated_world_and_its_progress():
    from backend.models.base import Base
    from backend.models.city_map_progress import CityMapProgress
    from backend.models.user_profile import UserProfile

    engine = create_engine("sqlite://")
    try:
        Base.metadata.create_all(engine)
        with Session(engine) as db:
            upsert_sample_city_maps(db)
            profile = UserProfile(display_name="Player")
            db.add(profile)
            db.flush()
            map_id = str(uuid5(NAMESPACE_URL, "eudapolis:sample-city-map:world-v1:emerald-canopy"))
            world = db.get(CityMap, map_id)
            assert world is not None
            original_grid = world.metadata_json
            grid = CityMapGrid.model_validate(original_grid["grid"])
            protected = {(area.x, area.y) for area in grid.natural_areas}
            point = next((x, y) for y in range(grid.height) for x in range(grid.width)
                         if x != grid.river[y] and (x, y) not in protected
                         and x not in (2, 6, 10, 13) and y not in (2, 5, 8, 10))
            placements = [{"x": point[0], "y": point[1], "type": "home"}]
            world.name = "Player's world"
            db.add(CityMapProgress(profile_id=profile.id, city_map_id=map_id, revision=2,
                                   state={"placements": placements}))
            db.commit()
            upsert_sample_city_maps(db)
            db.commit()
            db.expire_all()
            world = db.get(CityMap, map_id)
            progress = db.get(CityMapProgress, (profile.id, map_id))
            assert world is not None and world.name == "Player's world" and world.metadata_json == original_grid
            assert progress is not None and progress.revision == 2 and progress.state is not None
            assert progress.state["placements"] == placements
    finally:
        engine.dispose()


def test_generated_worlds_are_diverse_reproducible_and_playable():
    assert len(SAMPLE_MAPS) == 5
    assert len(WORLD_MAPS) == 30
    assert len({key for key, _, _ in WORLD_MAPS}) == len(WORLD_MAPS)
    assert len({name for _, name, _ in WORLD_MAPS}) == len(WORLD_MAPS)
    assert Counter(kind for _, _, kind in WORLD_MAPS) == {
        "forest": 8, "mountain": 3, "water": 5, "wetland": 3, "desert": 3, "grassland": 8,
    }
    sizes = set()
    rivers = set()
    large_worlds = []
    for key, _, dominant in WORLD_MAPS:
        grid = create_world_grid(key, dominant)
        assert grid == create_world_grid(key, dominant)
        assert 15 <= grid.width <= 30 and 12 <= grid.height <= 30
        if (grid.width, grid.height) == (30, 30):
            large_worlds.append(key)
        sizes.add((grid.width, grid.height))
        rivers.add(tuple(grid.river))
        assert len(grid.river) == grid.height
        assert all(3 <= x <= grid.width - 4 for x in grid.river)
        assert all(abs(a - b) <= 1 for a, b in zip(grid.river, grid.river[1:]))
        areas = Counter(area.type for area in grid.natural_areas)
        assert set(areas) == set(TERRAIN_TYPES)
        assert all(count >= 2 for count in areas.values())
        assert areas[dominant] > max(areas[kind] for kind in TERRAIN_TYPES if kind != dominant)
        protected = {(area.x, area.y) for area in grid.natural_areas}
        assert len(protected) == len(grid.natural_areas)
        assert len(protected) <= grid.width * grid.height * .19
        assert all(area.x != grid.river[area.y] for area in grid.natural_areas)
        assert all(area.x not in (2, 6, 10, 13) and area.y not in (2, 5, 8, 10)
                   for area in grid.natural_areas)
        buildable = [(x, y) for y in range(grid.height) for x in range(grid.width)
                     if x != grid.river[y] and (x, y) not in protected
                     and x not in (2, 6, 10, 13) and y not in (2, 5, 8, 10)]
        assert len(buildable) >= 60
        assert sum(x < grid.river[y] for x, y in buildable) >= 12
        assert sum(x > grid.river[y] for x, y in buildable) >= 12
    assert len(sizes) >= 20
    assert len({width for width, _ in sizes}) >= 8
    assert len({height for _, height in sizes}) >= 8
    assert len(rivers) == 30
    assert large_worlds == ["grand-city"]


@pytest.mark.parametrize(("key", "kind"), [("", "forest"), ("invalid", "volcano")])
def test_world_generator_rejects_invalid_inputs(key, kind):
    with pytest.raises(ValueError, match="world key and supported dominant terrain"):
        create_world_grid(key, kind)
