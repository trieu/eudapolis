import os
from pathlib import Path

from backend.config import load_backend_environment
from backend.utils.database import resolve_database_url


def test_database_url_takes_precedence_over_postgres_components(tmp_path: Path):
    dotenv_path = tmp_path / ".env"
    dotenv_path.write_text(
        "DATABASE_URL=sqlite:///primary.db\n"
        "POSTGRES_DB=eudapolis\n"
        "POSTGRES_USER=eudapolis\n"
        "POSTGRES_PASSWORD=eudapolis-dev-only\n",
        encoding="utf-8",
    )

    result = resolve_database_url(
        {"DATABASE_URL": "sqlite:///from-process.db"},
        dotenv_path,
    )

    assert result == "sqlite:///from-process.db"


def test_postgres_component_values_build_local_database_url(tmp_path: Path):
    dotenv_path = tmp_path / ".env"
    dotenv_path.write_text(
        "POSTGRES_DB=eudapolis\n"
        "POSTGRES_USER=eudapolis\n"
        "POSTGRES_PASSWORD=eudapolis-dev-only\n",
        encoding="utf-8",
    )

    result = resolve_database_url({}, dotenv_path)

    assert result == (
        "postgresql+psycopg://eudapolis:eudapolis-dev-only"
        "@127.0.0.1:5601/eudapolis"
    )


def test_backend_loads_dotenv_as_environment(monkeypatch, tmp_path: Path):
    dotenv_path = tmp_path / ".env"
    dotenv_path.write_text(
        "DATABASE_URL=postgresql+psycopg://postgres:password@localhost:5433/eudapolis\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("DATABASE_URL", raising=False)

    assert load_backend_environment(dotenv_path) is True
    assert os.getenv("DATABASE_URL") == (
        "postgresql+psycopg://postgres:password@localhost:5433/eudapolis"
    )
