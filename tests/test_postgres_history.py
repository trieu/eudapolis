import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

import backend.main as main
from backend.utils.database import engine, get_db


@pytest.mark.skipif(os.getenv("EUDAPOLIS_TEST_POSTGRES") != "1", reason="requires local PostgreSQL 18")
def test_history_on_existing_postgresql_database(monkeypatch):
    main._auth_attempts.clear()
    monkeypatch.setenv("DEV_ACCOUNT_EMAIL", "developer@example.com")
    monkeypatch.setenv("DEV_ACCOUNT_PASSWORD", "public-dev-password-2026")
    monkeypatch.setenv("DEV_ACCOUNT_NAME", "Development Player")
    monkeypatch.setenv("COOKIE_SECURE", "false")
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
                token = client.get("/api/auth/csrf").json()["csrfToken"]
                dev_login = client.post("/api/auth/login", json={
                    "email": "developer@example.com", "password": "public-dev-password-2026", "csrfToken": token,
                })
                assert dev_login.status_code == 200
                assert dev_login.json()["name"] == "Development Player"
                token = client.get("/api/auth/csrf").json()["csrfToken"]
                assert client.post("/api/auth/logout", json={"csrfToken": token}).status_code == 200
                payload = {"placements": [{"x": 1, "y": 0, "type": "home"}]}
                client.get("/api/profile")
                game_state = {"catalogVersion": "scenarios-v1", "placements": payload["placements"],
                              "energy": 4, "selectedBuilding": "home"}
                assert client.put("/api/game-state", json={"revision": 0, "state": game_state}).status_code == 200
                created = client.post("/api/simulation/run", json=payload)
                assert created.status_code == 200
                run_id = created.json()["run_id"]
                profile_id = client.get("/api/profile").json()["id"]
                csrf = client.get("/api/auth/csrf").json()["csrfToken"]
                registration = client.post("/api/auth/register", json={
                    "name": "Postgres Test", "email": "postgres-test@example.com",
                    "password": "postgres-test-password", "csrfToken": csrf,
                })
                assert registration.status_code == 200
                assert registration.json()["id"] == profile_id
                assert client.put("/api/game-state", json={"revision": 0, "state": game_state}).status_code == 409
                assert client.get("/api/game-state").json()["state"]["energy"] == 4
                with test_engine.connect() as connection:
                    saved = connection.execute(text(
                        "SELECT game_state_revision, game_state ->> 'energy' FROM edp_user_profiles "
                        "WHERE id = :profile"
                    ), {"profile": profile_id}).one()
                    assert saved == (1, "4")
                barrier = Barrier(2)

                def concurrent_save(energy):
                    barrier.wait(timeout=10)
                    return client.put("/api/game-state", json={
                        "revision": 1, "state": {**game_state, "energy": energy}
                    }).status_code

                with ThreadPoolExecutor(max_workers=2) as pool:
                    statuses = list(pool.map(concurrent_save, (7, 8)))
                assert sorted(statuses) == [200, 409]
                assert client.get("/api/game-state").json()["revision"] == 2
                board = client.get("/api/leaderboard")
                assert board.status_code == 200
                assert board.json()["players"][0]["name"] == "Postgres Test"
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
