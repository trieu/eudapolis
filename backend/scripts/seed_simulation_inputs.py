"""Seed illustrative simulation inputs without replacing existing records."""

import csv
import json
import math
import os
from pathlib import Path
from typing import Literal, TypeVar

from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError, model_validator
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from backend.models.demographics_data import DemographicsData
from backend.models.economics_data import EconomicsData
from backend.models.weather_data import WeatherData
from backend.services.economics_catalog import CANONICAL_NAMES, EconomicsSeed

SEED_DIR = Path(__file__).resolve().parents[2] / "data" / "seed"


class SeedMetadata(BaseModel):
    """Validated, backward-compatible historical scenario parameters."""

    model_config = ConfigDict(extra="forbid")

    data_kind: Literal["synthetic", "historically_informed_synthetic"]
    source: str | None = Field(default=None, min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=500)
    scenario_type: str | None = Field(default=None, min_length=1, max_length=80)
    historical_reference: str | None = Field(default=None, max_length=200)
    period: str | None = Field(default=None, max_length=100)
    drivers: list[str] | None = None
    event_shock_pct: float | None = Field(default=None, ge=-1, le=1, allow_inf_nan=False)
    recovery_years: int | None = Field(default=None, ge=0, le=500, strict=True)
    affected_groups: list[str] | None = None
    affected_sectors: list[str] | None = None
    risk_factors: list[str] | None = None
    gdp_growth_pct: float | None = Field(default=None, ge=-100, le=100, allow_inf_nan=False)
    inflation_pct: float | None = Field(default=None, ge=-100, le=1000, allow_inf_nan=False)
    unemployment_pct: float | None = Field(default=None, ge=0, le=100, allow_inf_nan=False)
    wage_growth_pct: float | None = Field(default=None, ge=-100, le=500, allow_inf_nan=False)
    business_closure_pct: float | None = Field(default=None, ge=0, le=100, allow_inf_nan=False)
    investment_change_pct: float | None = Field(default=None, ge=-100, le=200, allow_inf_nan=False)
    recession_duration_years: int | None = Field(default=None, ge=0, le=100, strict=True)
    event_duration_years: int | None = Field(default=None, ge=0, le=100, strict=True)
    event_start_year: int | None = Field(default=None, ge=1, le=1000, strict=True)
    geographic_scope: str | None = Field(default=None, max_length=100)
    event_dependencies: list[str] | None = None
    interaction_rules: list[str] | None = None
    direct_demographic_impacts: dict[str, float] | None = None
    direct_economic_impacts: dict[str, float] | None = None
    indirect_impacts: dict[str, float] | None = None
    age_cohort_shares: dict[str, float] | None = None
    age_specific_fertility_per_1000: dict[str, float] | None = None
    age_specific_mortality_per_1000: dict[str, float] | None = None

    @model_validator(mode="after")
    def validate_structured_metadata(self):
        """Reject empty identifiers and non-finite numeric maps."""
        for field in (
            "drivers",
            "affected_groups",
            "affected_sectors",
            "risk_factors",
            "event_dependencies",
            "interaction_rules",
        ):
            values = getattr(self, field)
            if values is not None and any(not value.strip() for value in values):
                raise ValueError(f"{field} entries must be non-empty strings")

        for field in (
            "direct_demographic_impacts",
            "direct_economic_impacts",
            "indirect_impacts",
            "age_cohort_shares",
            "age_specific_fertility_per_1000",
            "age_specific_mortality_per_1000",
        ):
            values = getattr(self, field)
            if values is not None and any(
                not key.strip() or not math.isfinite(value) or value < 0 and field in (
                    "age_cohort_shares",
                    "age_specific_fertility_per_1000",
                    "age_specific_mortality_per_1000",
                )
                for key, value in values.items()
            ):
                raise ValueError(f"{field} contains invalid values")
        if self.age_cohort_shares is not None:
            total_share = sum(self.age_cohort_shares.values())
            if not math.isclose(total_share, 1.0, rel_tol=0, abs_tol=0.01):
                raise ValueError("age_cohort_shares must sum to 1")
        return self


class SeedRecord(BaseModel):
    """Common simulation input fields."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100, pattern=r"^[a-z0-9]+(?:_[a-z0-9]+)*$")
    metadata_json: SeedMetadata


class WeatherMetadata(BaseModel):
    """Validated provenance and mechanisms for a weather profile."""

    model_config = ConfigDict(extra="forbid")

    data_kind: Literal["synthetic_reference", "synthetic_game_scenario"]
    source: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=500)
    impact_scale: str = Field(min_length=1, max_length=100)
    impact_note: str = Field(min_length=1, max_length=1000)
    hazard_family: str = Field(min_length=1, max_length=100)
    severity_tier: str = Field(min_length=1, max_length=50)
    affected_systems: list[str]
    evidence_sources: list[str]
    mitigation_categories: list[str]
    mechanisms: str | None = Field(default=None, max_length=1000)


class WeatherSeed(SeedRecord):
    """A reusable weather scenario profile and its city-score effects."""

    id: int = Field(gt=0, strict=True)
    weather_type: str = Field(min_length=1, max_length=50, pattern=r"^[a-z0-9]+(?:_[a-z0-9]+)*$")
    severity: float = Field(ge=0, le=100, strict=True, allow_inf_nan=False)
    wellbeing_impact: float = Field(ge=-100, le=100, strict=True, allow_inf_nan=False)
    wealth_impact: float = Field(ge=-100, le=100, strict=True, allow_inf_nan=False)
    happiness_impact: float = Field(ge=-100, le=100, strict=True, allow_inf_nan=False)
    duration_hours: float = Field(gt=0, strict=True, allow_inf_nan=False)
    recovery_days: float = Field(ge=0, strict=True, allow_inf_nan=False)
    metadata_json: WeatherMetadata


class DemographicsSeed(SeedRecord):
    """Legacy population trend and realistic average household occupancy."""

    growth_per_decade: float = Field(ge=-0.2, le=0.3, strict=True, allow_inf_nan=False)
    people_per_home: float = Field(gt=0, le=100, strict=True, allow_inf_nan=False)


SeedType = TypeVar("SeedType", bound=SeedRecord)


def _load_seed_records(path: Path, adapter: TypeAdapter[list[SeedType]]) -> list[SeedType]:
    try:
        records = adapter.validate_python(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError, ValidationError) as error:
        raise ValueError(f"Invalid simulation seed file {path}: {error}") from error
    names = [record.name for record in records]
    baseline_names = {"baseline", "baseline_historical"}
    if len(records) < 20 or len(set(names)) != len(names) or not baseline_names.intersection(names):
        raise ValueError(
            f"Simulation seed file {path} must have at least 20 unique records including a baseline"
        )
    return records


def _load_economics_records(path: Path) -> list[EconomicsSeed]:
    """Load exactly the versioned canonical economic scenario definitions."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, list):
            raise ValueError("expected an array")
        records = []
        for index, row in enumerate(raw):
            try:
                records.append(EconomicsSeed.model_validate(row))
            except ValidationError as error:
                name = row.get("name", index) if isinstance(row, dict) else index
                raise ValueError(f"scenario {name}: {error}") from error
        names = [record.name for record in records]
        if len(names) != 60 or len(set(names)) != 60 or set(names) != CANONICAL_NAMES:
            raise ValueError("expected exactly the 60 unique canonical scenario names")
        return records
    except (OSError, json.JSONDecodeError, ValueError) as error:
        raise ValueError(f"Invalid simulation seed file {path}: {error}") from error


def _load_weather_records(path: Path) -> list[WeatherSeed]:
    """Load and validate weather profiles from the authoritative CSV catalog."""
    columns = (
        "id", "name", "weather_type", "severity", "wellbeing_impact",
        "wealth_impact", "happiness_impact", "duration_hours", "recovery_days",
        "metadata",
    )
    try:
        with path.open(newline="", encoding="utf-8-sig") as file:
            reader = csv.DictReader(file)
            if reader.fieldnames != list(columns):
                raise ValueError("CSV header does not match the weather profile contract")
            rows = []
            for line, row in enumerate(reader, start=2):
                if None in row:
                    raise ValueError(f"CSV line {line}: more values than header columns")
                try:
                    rows.append({
                        "id": int(row["id"]),
                        "name": row["name"],
                        "weather_type": row["weather_type"],
                        "severity": float(row["severity"]),
                        "wellbeing_impact": float(row["wellbeing_impact"]),
                        "wealth_impact": float(row["wealth_impact"]),
                        "happiness_impact": float(row["happiness_impact"]),
                        "duration_hours": float(row["duration_hours"]),
                        "recovery_days": float(row["recovery_days"]),
                        "metadata_json": json.loads(row["metadata"]),
                    })
                except (TypeError, ValueError, json.JSONDecodeError) as error:
                    raise ValueError(f"CSV line {line}: invalid weather profile value") from error
        records = TypeAdapter(list[WeatherSeed]).validate_python(rows)
    except (OSError, UnicodeDecodeError, csv.Error, ValidationError, ValueError) as error:
        raise ValueError(f"Invalid weather profile seed file {path}: {error}") from error

    names = [record.name for record in records]
    identifiers = [record.id for record in records]
    if (
        not records
        or len(set(names)) != len(names)
        or len(set(identifiers)) != len(identifiers)
        or "baseline" not in names
        or len({record.weather_type for record in records}) < 2
    ):
        raise ValueError(
            f"Invalid weather profile seed file {path}: expected unique profiles, a baseline, and multiple weather types"
        )
    return records


def seed_simulation_inputs(db: Session, seed_dir: Path = SEED_DIR) -> None:
    """Insert validated input scenarios by name, leaving existing rows unchanged."""
    datasets = (
        (WeatherData, _load_weather_records(seed_dir / "edp_weather_data.csv")),
        (EconomicsData, _load_economics_records(seed_dir / "economics.json")),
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
    existing_economics = db.scalars(select(EconomicsData)).all()
    if any(
        not isinstance(row.metadata_json, dict)
        or row.metadata_json.get("metadata_version") != "3.0"
        for row in existing_economics
    ):
        raise ValueError(
            "Existing economics rows are not catalog v3.0; recreate the development database "
            "or explicitly replace its old economics catalog before seeding"
        )
    for model, records in datasets:
        table = model.metadata.tables[model.__tablename__]
        rows = []
        for record in records:
            row = record.model_dump(exclude={"metadata_json"})
            row["metadata"] = record.metadata_json.model_dump(
                exclude_none=model is not EconomicsData,
                exclude_unset=True,
            )
            rows.append(row)
        statement = insert(table).values(rows)
        db.execute(statement.on_conflict_do_nothing(index_elements=[table.c.name]))
        if model is WeatherData and dialect == "postgresql":
            maximum_id = db.scalar(select(func.max(table.c.id)))
            if maximum_id is not None:
                db.execute(
                    text(
                        "SELECT setval(pg_get_serial_sequence(:table_name, 'id'), :last_id, true)"
                    ),
                    {"table_name": table.name, "last_id": maximum_id},
                )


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
