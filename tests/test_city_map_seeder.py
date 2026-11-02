"""Tests for the sample city map seeder and its shell entry point."""

import os
from pathlib import Path
import subprocess

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.models.city_map import CityMap
from backend.scripts.seed_city_maps import upsert_sample_city_maps
from backend.services.city_maps import CityMapGrid


ROOT = Path(__file__).resolve().parents[1]


def test_seed_upserts_five_maps_without_changing_user_maps():
    engine = create_engine("sqlite://")
    try:
        CityMap.metadata.create_all(engine, tables=[CityMap.metadata.tables[CityMap.__tablename__]])
        with Session(engine) as db:
            upsert_sample_city_maps(db)
            db.commit()
            maps = list(db.scalars(select(CityMap).order_by(CityMap.name)))
            assert len(maps) == 5
            assert len({tuple(item.metadata_json["grid"]["river"]) for item in maps}) == 5
            for item in maps:
                CityMapGrid.model_validate(item.metadata_json["grid"])
            original = {item.id: (item.name, item.metadata_json) for item in maps}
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
            assert len(all_maps) == 6
            assert {
                item.id: (item.name, item.metadata_json)
                for item in all_maps if item.id != custom_id
            } == original
            custom = db.get(CityMap, custom_id)
            assert custom is not None
            assert custom.metadata_json == {"custom": True}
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
        assert "Upserted 5 sample city maps." in result.stdout

    engine = create_engine(f"sqlite:///{database_path}")
    try:
        with Session(engine) as db:
            assert len(list(db.scalars(select(CityMap)))) == 5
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
