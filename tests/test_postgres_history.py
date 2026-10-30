import os
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

import backend.main as main
from backend.database import engine, get_db


@pytest.mark.skipif(os.getenv("EUDAPOLIS_TEST_POSTGRES") != "1", reason="requires local PostgreSQL 18")
def test_history_on_existing_postgresql_database(monkeypatch):
    url = engine.url
    assert url.host in ("127.0.0.1", "localhost") and url.port == 5601
    name = f"edp_history_test_{uuid4().hex}"
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    quoted = admin.dialect.identifier_preparer.quote(name)
    with admin.connect() as connection:
        connection.exec_driver_sql(f"CREATE DATABASE {quoted}")
    test_engine = create_engine(url.set(database=name))
    try:
        with test_engine.begin() as connection:
            connection.execute(text("CREATE TABLE history_migration_marker (id integer)"))
        factory = sessionmaker(bind=test_engine, expire_on_commit=False)
        monkeypatch.setattr(main, "engine", test_engine)
        monkeypatch.setattr(main, "SessionLocal", factory)

        def db_override():
            with factory() as db:
                yield db

        main.app.dependency_overrides[get_db] = db_override
        try:
            with TestClient(main.app) as client:
                payload = {"placements": [{"x": 1, "y": 0, "type": "home"}]}
                created = client.post("/api/simulation/run", json=payload)
                assert created.status_code == 200
                run_id = created.json()["run_id"]
                profile_id = client.get("/api/profile").json()["id"]
                assert client.get("/api/simulation/runs").json()["total"] == 1
                assert client.get(f"/api/simulation/runs/{run_id}").json()["timeline"] == created.json()["timeline"]
                client.cookies.clear()
                client.get("/api/profile")
                assert client.get(f"/api/simulation/runs/{run_id}").status_code == 404
            with test_engine.connect() as connection:
                assert connection.execute(text("SELECT to_regclass('history_migration_marker')")).scalar_one()
                assert connection.execute(text("SELECT count(*) FROM edp_simulation_runs")).scalar_one() == 1
            with test_engine.begin() as connection:
                connection.execute(text("DELETE FROM edp_user_profiles WHERE id = :id"), {"id": profile_id})
                assert connection.execute(text("SELECT count(*) FROM edp_simulation_runs")).scalar_one() == 0
        finally:
            main.app.dependency_overrides.pop(get_db, None)
    finally:
        test_engine.dispose()
        with admin.connect() as connection:
            connection.exec_driver_sql(f"DROP DATABASE IF EXISTS {quoted} WITH (FORCE)")
        admin.dispose()
