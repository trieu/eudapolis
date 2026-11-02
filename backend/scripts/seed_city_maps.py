"""Upsert five sample city maps without changing user-created maps."""

import os
from uuid import NAMESPACE_URL, uuid5

from dotenv import load_dotenv
from sqlalchemy import create_engine, func
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from backend.models.city_map import CityMap
from backend.services.city_maps import CityMapGrid


SAMPLE_MAPS = (
    ("riverbend", "Riverbend", [5, 5, 6, 6, 5, 4, 4, 5, 5, 5, 5, 5]),
    ("west-bank", "West Bank", [3, 3, 4, 4, 5, 5, 4, 4, 3, 3, 4, 4]),
    ("east-bank", "East Bank", [10, 10, 9, 9, 8, 8, 9, 9, 10, 10, 9, 9]),
    ("central-crossing", "Central Crossing", [7, 7, 7, 6, 6, 7, 7, 8, 8, 7, 7, 7]),
    ("meandering-river", "Meandering River", [4, 4, 5, 5, 6, 6, 7, 7, 6, 6, 5, 5]),
)


def upsert_sample_city_maps(db: Session) -> None:
    """Atomically insert or refresh the five maps identified by stable UUIDs."""
    dialect = db.get_bind().dialect.name
    if dialect == "postgresql":
        insert = postgres_insert
    elif dialect == "sqlite":
        insert = sqlite_insert
    else:
        raise ValueError(f"Unsupported database dialect for city map seeding: {dialect}")

    records = []
    for key, name, river in SAMPLE_MAPS:
        grid = CityMapGrid(width=15, height=12, cell_size=1.18, river=river)
        records.append({
            "id": str(uuid5(NAMESPACE_URL, f"eudapolis:sample-city-map:{key}")),
            "name": name,
            "metadata_json": {"grid": grid.model_dump()},
        })

    statement = insert(CityMap).values(records)
    db.execute(statement.on_conflict_do_update(
        index_elements=[CityMap.id],
        set_={
            CityMap.name: statement.excluded.name,
            CityMap.metadata_json: statement.excluded.metadata,
            CityMap.updated_at: func.now(),
        },
    ))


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
        print(f"Upserted {len(SAMPLE_MAPS)} sample city maps.")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
