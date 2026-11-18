"""Database engine and request-scoped session helpers."""

import os
from pathlib import Path
from typing import Mapping

from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker
from dotenv import dotenv_values

from backend.config import DOTENV_PATH

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DOTENV_PATH = PROJECT_ROOT / ".env"
DEFAULT_DATABASE_URL = (
    "postgresql+psycopg://eudapolis:eudapolis-dev-only@127.0.0.1:5601/eudapolis"
)


def resolve_database_url(
    environ: Mapping[str, str] | None = None,
    dotenv_path: Path | None = None,
) -> str:
    """Resolve the database URL from process variables and a dotenv file."""
    environment = dict(os.environ if environ is None else environ)
    dotenv_environment = (
        dotenv_values(dotenv_path or DOTENV_PATH)
        if (dotenv_path or DOTENV_PATH).is_file()
        else {}
    )
    values = {**dotenv_environment, **environment}

    database_url = values.get("DATABASE_URL")
    if database_url:
        return str(database_url)

    pgsql_url = values.get("PGSQL_DB_URL")
    if pgsql_url:
        pgsql_url = str(pgsql_url)
        if pgsql_url.startswith("postgres://"):
            pgsql_url = "postgresql+psycopg://" + pgsql_url[len("postgres://"):]
        elif pgsql_url.startswith("postgresql://"):
            pgsql_url = "postgresql+psycopg://" + pgsql_url[len("postgresql://"):]
        return pgsql_url

    component_names = ("PGSQL_DB_HOST", "PGSQL_DB_PORT", "PGSQL_DB_NAME")
    if any(values.get(name) for name in component_names):
        port = values.get("PGSQL_DB_PORT")
        return URL.create(
            "postgresql+psycopg",
            username=values.get("PGSQL_DB_USER") or "postgres",
            password=values.get("PGSQL_DB_PASSWORD"),
            host=values.get("PGSQL_DB_HOST") or "localhost",
            port=int(port) if port else 5432,
            database=values.get("PGSQL_DB_NAME") or "postgres",
        ).render_as_string(hide_password=False)

    return DEFAULT_DATABASE_URL


DATABASE_URL = resolve_database_url()
engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def get_db():
    """Yield a database session and close it after the request."""
    with SessionLocal() as db:
        yield db
