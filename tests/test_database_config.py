import os
from pathlib import Path

import pytest
from sqlalchemy.engine import make_url

from backend.config import load_backend_environment
from backend.utils.database import resolve_database_url


def test_process_database_url_overrides_dotenv_database_url(tmp_path: Path):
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


def test_postgres_component_values_do_not_override_database_url_default(tmp_path: Path):
    dotenv_path = tmp_path / ".env"
    dotenv_path.write_text(
        "POSTGRES_DB=other_database\n"
        "POSTGRES_USER=other_user\n"
        "POSTGRES_PASSWORD=other-password\n",
        encoding="utf-8",
    )

    result = resolve_database_url({}, dotenv_path)

    assert result == (
        "postgresql+psycopg://eudapolis:eudapolis-dev-only"
        "@127.0.0.1:5601/eudapolis"
    )


@pytest.mark.parametrize(
    ("raw_url", "drivername"),
    [
        ("postgresql://eudapolis:password@127.0.0.1:5601/eudapolis", "postgresql+psycopg"),
        ("postgresql+psycopg2://eudapolis:password@127.0.0.1:5601/eudapolis", "postgresql+psycopg"),
    ],
)
def test_legacy_postgres_urls_use_psycopg3(tmp_path: Path, raw_url: str, drivername: str):
    dotenv_path = tmp_path / ".env"
    dotenv_path.write_text(f"DATABASE_URL={raw_url}\n", encoding="utf-8")

    result = resolve_database_url({}, dotenv_path)

    assert make_url(result).drivername == drivername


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


def test_environment_templates_have_the_same_config_keys():
    project = Path(__file__).resolve().parents[1]

    def configured_keys(filename: str) -> set[str]:
        keys = set()
        for line in (project / filename).read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                keys.add(line.split("=", 1)[0])
        return keys

    assert configured_keys(".env.example") == configured_keys(".env.production.example")
