"""Seed illustrative simulation inputs without replacing existing records."""

import json
import os
from pathlib import Path
from typing import Literal, TypeVar

from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError
from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from backend.models.demographics_data import DemographicsData
from backend.models.economics_data import EconomicsData
from backend.models.weather_data import WeatherData

SEED_DIR = Path(__file__).resolve().parents[2] / "data" / "seed"


class SeedMetadata(BaseModel):
    """Provenance for an illustrative simulation input."""

    model_config = ConfigDict(extra="forbid")

    data_kind: Literal["synthetic"]
    source: str = Field(min_length=1, max_length=100)
    description: str = Field(min_length=1, max_length=500)


class SeedRecord(BaseModel):
    """Common simulation input fields."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100, pattern=r"^[a-z0-9]+(?:_[a-z0-9]+)*$")
    metadata_json: SeedMetadata


class WeatherSeed(SeedRecord):
    """Weather shock on the engine's unitless severity scale."""

    flood_severity: float = Field(ge=0, le=100, strict=True, allow_inf_nan=False)


class EconomicsSeed(SeedRecord):
    """Economic shock on the engine's unitless severity scale."""

    recession_severity: float = Field(ge=0, le=100, strict=True, allow_inf_nan=False)


class DemographicsSeed(SeedRecord):
    """Population growth per decade and population per home-equivalent."""

    growth_per_decade: float = Field(ge=-0.1, le=0.2, strict=True, allow_inf_nan=False)
    people_per_home: int = Field(gt=0, le=2147483647, strict=True)


SeedType = TypeVar("SeedType", bound=SeedRecord)


def _load_seed_records(path: Path, adapter: TypeAdapter[list[SeedType]]) -> list[SeedType]:
    try:
        records = adapter.validate_python(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError, ValidationError) as error:
        raise ValueError(f"Invalid simulation seed file {path}: {error}") from error
    names = [record.name for record in records]
    if not 6 <= len(records) <= 8 or len(set(names)) != len(names) or "baseline" not in names:
        raise ValueError(f"Simulation seed file {path} must have 6-8 unique records including baseline")
    return records


def seed_simulation_inputs(db: Session, seed_dir: Path = SEED_DIR) -> None:
    """Insert validated input scenarios by name, leaving existing rows unchanged."""
    datasets = (
        (WeatherData, _load_seed_records(seed_dir / "weather.json", TypeAdapter(list[WeatherSeed]))),
        (EconomicsData, _load_seed_records(seed_dir / "economics.json", TypeAdapter(list[EconomicsSeed]))),
        (DemographicsData, _load_seed_records(seed_dir / "demographics.json", TypeAdapter(list[DemographicsSeed]))),
    )
    dialect = db.get_bind().dialect.name
    if dialect == "postgresql":
        insert = postgres_insert
    elif dialect == "sqlite":
        insert = sqlite_insert
    else:
        raise ValueError(f"Unsupported database dialect for simulation input seeding: {dialect}")

    db.flush()
    for model, records in datasets:
        table = model.metadata.tables[model.__tablename__]
        rows = []
        for record in records:
            row = record.model_dump(exclude={"metadata_json"})
            row["metadata"] = record.metadata_json.model_dump()
            rows.append(row)
        statement = insert(table).values(rows)
        db.execute(statement.on_conflict_do_nothing(index_elements=[table.c.name]))


def main() -> None:
    """Load database configuration and seed the illustrative input records."""
    load_dotenv()
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise RuntimeError("DATABASE_URL must be set")
    engine = create_engine(database_url, pool_pre_ping=True)
    try:
        tables = [model.metadata.tables[model.__tablename__]
                  for model in (WeatherData, EconomicsData, DemographicsData)]
        WeatherData.metadata.create_all(engine, tables=tables)
        with Session(engine) as db, db.begin():
            seed_simulation_inputs(db)
        print("Seeded simulation inputs; existing records were preserved.")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
