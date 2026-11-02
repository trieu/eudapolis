"""Insert reproducible protected-landscape worlds without replacing existing maps."""

import hashlib
import os
import random
from uuid import NAMESPACE_URL, uuid5

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from backend.models.city_map import CityMap
from backend.services.city_maps import (
    CITY_MAP_NAMES_KEY,
    CityMapGrid,
    NaturalArea,
    NaturalAreaType,
    validate_city_map_names,
)


SAMPLE_MAPS = (
    ("riverbend", "Riverbend Nature", [5, 5, 6, 6, 5, 4, 4, 5, 5, 5, 5, 5]),
    ("west-bank", "West Bank Nature", [3, 3, 4, 4, 5, 5, 4, 4, 3, 3, 4, 4]),
    ("east-bank", "East Bank Nature", [10, 10, 9, 9, 8, 8, 9, 9, 10, 10, 9, 9]),
    ("central-crossing", "Central Crossing Nature", [7, 7, 7, 6, 6, 7, 7, 8, 8, 7, 7, 7]),
    ("meandering-river", "Meandering River Nature", [4, 4, 5, 5, 6, 6, 7, 7, 6, 6, 5, 5]),
)

SAMPLE_MAP_VI_NAMES = {
    "riverbend": "Thiên nhiên Khúc Sông",
    "west-bank": "Thiên nhiên Bờ Tây",
    "east-bank": "Thiên nhiên Bờ Đông",
    "central-crossing": "Thiên nhiên Giao Lộ Trung Tâm",
    "meandering-river": "Thiên nhiên Sông Uốn Khúc",
}

NATURAL_PATCHES: tuple[tuple[NaturalAreaType, int, int], ...] = (
    ("forest", 0, 0), ("mountain", 11, 0), ("water", 11, 3),
    ("wetland", 0, 6), ("desert", 11, 6), ("grassland", 0, 9),
)

WORLD_MAPS: tuple[tuple[str, str, NaturalAreaType], ...] = (
    ("emerald-canopy", "Emerald Canopy", "forest"),
    ("whispering-grove", "Whispering Grove", "forest"),
    ("jadewood-basin", "Jadewood Basin", "forest"),
    ("ancient-greenwild", "Ancient Greenwild", "forest"),
    ("skyspire-highlands", "Skyspire Highlands", "mountain"),
    ("silver-peak-valley", "Silver Peak Valley", "mountain"),
    ("cloudcrest-reaches", "Cloudcrest Reaches", "mountain"),
    ("stonecrown-basin", "Stonecrown Basin", "mountain"),
    ("sapphire-lake", "Sapphire Lake", "water"),
    ("azure-mere", "Azure Mere", "water"),
    ("moonwater-basin", "Moonwater Basin", "water"),
    ("blue-horizon", "Blue Horizon", "water"),
    ("mistmarsh", "Mistmarsh", "wetland"),
    ("reedwater-haven", "Reedwater Haven", "wetland"),
    ("twilight-marsh", "Twilight Marsh", "wetland"),
    ("heron-wetlands", "Heron Wetlands", "wetland"),
    ("golden-dunes", "Golden Dunes", "desert"),
    ("sunstone-expanse", "Sunstone Expanse", "desert"),
    ("amber-dune-valley", "Amber Dune Valley", "desert"),
    ("sunrise-sands", "Sunrise Sands", "desert"),
    ("verdant-meadow", "Verdant Meadow", "grassland"),
    ("windflower-plains", "Windflower Plains", "grassland"),
    ("green-horizon", "Green Horizon", "grassland"),
    ("dawnfield-prairie", "Dawnfield Prairie", "grassland"),
    ("grand-city", "Grand City", "grassland"),
)

WORLD_MAP_SIZE_OVERRIDES: dict[str, tuple[int, int]] = {"grand-city": (30, 30)}

WORLD_MAP_VI_NAMES = {
    "emerald-canopy": "Tán Ngọc Lục Bảo",
    "whispering-grove": "Lùm Cây Thì Thầm",
    "jadewood-basin": "Lòng Chảo Rừng Ngọc",
    "ancient-greenwild": "Miền Xanh Cổ Đại",
    "skyspire-highlands": "Cao Nguyên Đỉnh Trời",
    "silver-peak-valley": "Thung Lũng Đỉnh Bạc",
    "cloudcrest-reaches": "Miền Mây Đỉnh Núi",
    "stonecrown-basin": "Lòng Chảo Vương Miện Đá",
    "sapphire-lake": "Hồ Lam Ngọc",
    "azure-mere": "Hồ Xanh Biếc",
    "moonwater-basin": "Lòng Chảo Nước Trăng",
    "blue-horizon": "Chân Trời Xanh",
    "mistmarsh": "Đầm Sương",
    "reedwater-haven": "Đầm Lau Sậy",
    "twilight-marsh": "Đầm Hoàng Hôn",
    "heron-wetlands": "Vùng Đất Ngập Nước Cò",
    "golden-dunes": "Đồi Cát Vàng",
    "sunstone-expanse": "Miền Đá Mặt Trời",
    "amber-dune-valley": "Thung Lũng Cồn Cát Hổ Phách",
    "sunrise-sands": "Bãi Cát Bình Minh",
    "verdant-meadow": "Đồng Cỏ Xanh Tươi",
    "windflower-plains": "Đồng Bằng Hoa Gió",
    "green-horizon": "Chân Trời Xanh Lục",
    "dawnfield-prairie": "Thảo Nguyên Cánh Đồng Bình Minh",
    "grand-city": "Thành Phố Lớn",
}
TERRAIN_TYPES: tuple[NaturalAreaType, ...] = (
    "forest", "mountain", "water", "wetland", "desert", "grassland"
)


def create_world_grid(key: str, dominant: NaturalAreaType) -> CityMapGrid:
    """Generate a stable, varied grid for one named landscape."""
    if not isinstance(key, str) or not key.strip() or dominant not in TERRAIN_TYPES:
        raise ValueError("A world key and supported dominant terrain are required")
    seed = hashlib.sha256(f"eudapolis:world-grid:v1:{key}".encode("utf-8")).digest()
    rng = random.Random(int.from_bytes(seed, "big"))
    size = WORLD_MAP_SIZE_OVERRIDES.get(key)
    width, height = size if size is not None else (rng.randint(15, 30), rng.randint(12, 30))
    column = rng.randint(4, width - 5)
    river = []
    for row in range(height):
        if row and rng.random() < 0.55:
            column = max(3, min(width - 4, column + rng.choice((-1, 1))))
        river.append(column)

    candidates = [
        (x, y) for y in range(height) for x in range(width)
        if x != river[y] and y not in (2, 5, 8, 10) and x not in (2, 6, 10, 13)
    ]
    target = min(len(candidates) // 3, round(width * height * rng.uniform(.12, .18)))
    counts = {kind: 2 for kind in TERRAIN_TYPES}
    remaining = target - len(TERRAIN_TYPES) * 2
    counts[dominant] += remaining // 2
    others: list[NaturalAreaType] = [kind for kind in TERRAIN_TYPES if kind != dominant]
    rng.shuffle(others)
    for index in range(remaining - remaining // 2):
        counts[others[index % len(others)]] += 1
    areas = []
    ordered_types: list[NaturalAreaType] = [dominant, *others]
    for kind in ordered_types:
        center = rng.choice(candidates)
        rng.shuffle(candidates)
        nearest = sorted(candidates, key=lambda point: (
            abs(point[0] - center[0]) + abs(point[1] - center[1])
        ))[:counts[kind]]
        areas.extend(NaturalArea(x=x, y=y, type=kind) for x, y in nearest)
        used = set(nearest)
        candidates = [point for point in candidates if point not in used]
    return CityMapGrid(width=width, height=height, cell_size=1.18, river=river, natural_areas=areas)


def upsert_sample_city_maps(db: Session) -> None:
    """Insert the original samples and generated worlds, preserving existing records."""
    dialect = db.get_bind().dialect.name
    if dialect == "postgresql":
        insert = postgres_insert
    elif dialect == "sqlite":
        insert = sqlite_insert
    else:
        raise ValueError(f"Unsupported database dialect for city map seeding: {dialect}")

    records = []
    for key, name, river in SAMPLE_MAPS:
        areas = [
            NaturalArea(x=x, y=y, type=kind)
            for kind, left, top in NATURAL_PATCHES
            for y in range(top, min(top + 2, 12))
            for x in range(left, min(left + 2, 15))
            if x != river[y] and y not in (2, 5, 8, 10) and x not in (2, 6, 10, 13)
        ]
        grid = CityMapGrid(width=15, height=12, cell_size=1.18, river=river, natural_areas=areas)
        records.append({
            "id": str(uuid5(NAMESPACE_URL, f"eudapolis:sample-city-map:nature-v1:{key}")),
            "name": name,
            "metadata_json": {
                "grid": grid.model_dump(),
                CITY_MAP_NAMES_KEY: validate_city_map_names({"vi": SAMPLE_MAP_VI_NAMES[key]}),
            },
        })
    for key, name, dominant in WORLD_MAPS:
        grid = create_world_grid(key, dominant)
        records.append({
            "id": str(uuid5(NAMESPACE_URL, f"eudapolis:sample-city-map:world-v1:{key}")),
            "name": name,
            "metadata_json": {
                "grid": grid.model_dump(),
                CITY_MAP_NAMES_KEY: validate_city_map_names({"vi": WORLD_MAP_VI_NAMES[key]}),
            },
        })

    statement = insert(CityMap).values(records)
    db.execute(statement.on_conflict_do_nothing(index_elements=[CityMap.id]))
    for record in records:
        existing = db.get(CityMap, record["id"])
        if existing is None or not isinstance(existing.metadata_json, dict):
            continue
        existing_names = existing.metadata_json.get(CITY_MAP_NAMES_KEY)
        if isinstance(existing_names, dict) and "vi" in existing_names:
            continue
        existing.metadata_json = {
            **existing.metadata_json,
            CITY_MAP_NAMES_KEY: record["metadata_json"][CITY_MAP_NAMES_KEY],
        }


def main() -> None:
    """Load database configuration and seed the sample maps."""
    load_dotenv()
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise RuntimeError("DATABASE_URL must be set")

    engine = create_engine(database_url, pool_pre_ping=True)
    try:
        CityMap.metadata.create_all(
            engine, tables=[CityMap.metadata.tables[CityMap.__tablename__]]
        )
        with Session(engine) as db, db.begin():
            upsert_sample_city_maps(db)
        print(f"Seeded {len(SAMPLE_MAPS) + len(WORLD_MAPS)} sample city maps; existing maps were preserved.")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
