import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import time
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import create_engine, text

from backend.scripts.seed_lessons import DIFFICULTIES, SCENARIOS_PER_CATEGORY
from backend.utils.database import engine


@pytest.mark.skipif(os.getenv("EUDAPOLIS_TEST_POSTGRES") != "1", reason="requires local PostgreSQL 18")
def test_reset_script_rebuilds_isolated_database(tmp_path):
    root = Path(__file__).resolve().parent.parent
    url = engine.url
    assert url.host in ("127.0.0.1", "localhost") and url.port == 5601
    name = f"edp_catalog_test_{uuid4().hex}"
    test_url = url.set(database=name)
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    quoted_name = admin.dialect.identifier_preparer.quote(name)
    with admin.connect() as connection:
        assert not connection.execute(text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": name}).first()
        connection.exec_driver_sql(f"CREATE DATABASE {quoted_name}")
    process = None
    try:
        test_engine = create_engine(test_url)
        with test_engine.begin() as connection:
            connection.execute(text("CREATE TABLE reset_verification_marker (id integer)"))
        test_engine.dispose()

        for script in ("dev_start.sh", "seed_data.sh"):
            shutil.copy2(root / script, tmp_path / script)
        shutil.copytree(
            root / "backend", tmp_path / "backend",
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
        shutil.copytree(root / "data", tmp_path / "data")
        for directory in ("public", ".venv"):
            (tmp_path / directory).symlink_to(root / directory, target_is_directory=True)
        (tmp_path / ".env").write_text(
            "OPENAI_API_KEY=dotenv-test-key\n",
            encoding="utf-8",
        )
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        docker = bin_dir / "docker"
        docker.write_text(
            "#!/bin/sh\n"
            "if [ \"$4\" = exec ]; then\n"
            "  if [ \"$8\" = POSTGRES_DB ]; then echo \"$POSTGRES_DB\"; "
            "else echo \"$POSTGRES_USER\"; fi\n"
            "fi\n"
            "exit 0\n", encoding="utf-8"
        )
        docker.chmod(0o755)
        assert url.username is not None
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        env = {
            "PATH": f"{bin_dir}{os.pathsep}{os.defpath}",
            "DATABASE_URL": test_url.render_as_string(hide_password=False),
            "POSTGRES_DB": name,
            "POSTGRES_USER": url.username,
            "HOST": "127.0.0.1",
            "PORT": str(port),
            "REDIS_URL": "",
            "OPENAI_API_KEY": "environment-test-key",
            "OPEN_AI_KEY": "environment-test-key",
            "OPENAI_BASE_URL": "http://127.0.0.1:9/v1",
            "OPENAI_RETRIES": "0",
            "OPENAI_TIMEOUT": "2",
            "NO_PROXY": "127.0.0.1,localhost",
            "DEV_ACCOUNT_EMAIL": "developer-test@example.com",
            "DEV_ACCOUNT_PASSWORD": "development-test-password",
            "DEV_ACCOUNT_NAME": "Test Developer",
        }
        catalog = json.loads(
            (tmp_path / "data" / "seed" / "catalog.json").read_text(encoding="utf-8")
        )
        lesson_count = len(catalog["categories"]) * len(DIFFICULTIES) * SCENARIOS_PER_CATEGORY
        log_path = tmp_path / "startup.log"
        with log_path.open("w+", encoding="utf-8") as output, httpx.Client(timeout=10) as client:
            process = subprocess.Popen(
                [str(tmp_path / "dev_start.sh"), "reset", "-y"], cwd=tmp_path, env=env,
                stdout=output, stderr=subprocess.STDOUT, text=True,
            )
            deadline = time.monotonic() + 180
            response = None
            while time.monotonic() < deadline and process.poll() is None:
                try:
                    response = client.get(
                        f"http://127.0.0.1:{port}/api/content",
                        params={"language": "en", "page": 1, "page_size": 500},
                    )
                    if response.status_code == 200:
                        break
                    response = None
                    time.sleep(0.25)
                except httpx.ConnectError:
                    time.sleep(0.25)
            if response is None:
                if process.poll() is None:
                    process.terminate()
                    process.wait(timeout=10)
                output.flush()
                output.seek(0)
                pytest.fail(f"Reset startup failed: {output.read()[-10000:]}")

            def load_content(language, first_page=None):
                first_content = None
                lessons = []
                total = 0
                for difficulty in ("easy", "medium", "hard"):
                    response = first_page if difficulty == "easy" and first_page is not None else client.get(
                        f"http://127.0.0.1:{port}/api/content",
                        params={
                            "language": language, "difficulty": difficulty,
                            "page": 1, "page_size": 500,
                        },
                    )
                    assert response.status_code == 200, response.text
                    content = response.json()
                    if first_content is None:
                        first_content = content
                    difficulty_total = content["total"]
                    total += difficulty_total
                    lessons.extend(content["lessons"])
                    for page in range(2, (difficulty_total + 499) // 500 + 1):
                        response = client.get(
                            f"http://127.0.0.1:{port}/api/content",
                            params={
                                "language": language, "difficulty": difficulty,
                                "page": page, "page_size": 500,
                            },
                        )
                        assert response.status_code == 200, response.text
                        lessons.extend(response.json()["lessons"])
                assert first_content is not None
                assert len(lessons) == total
                lessons.sort(key=lambda lesson: lesson["lessonIndex"])
                return {**first_content, "total": total, "lessons": lessons}

            english_content = load_content("en", response)
            assert len(english_content["buildings"]) == len(catalog["buildings"])
            assert len(english_content["lessons"]) == lesson_count
            vietnamese = load_content("vi")
            assert len(vietnamese["lessons"]) == lesson_count

            test_engine = create_engine(test_url)
            try:
                with test_engine.connect() as connection:
                    assert connection.execute(
                        text("SELECT to_regclass('public.reset_verification_marker')")
                    ).scalar_one() is None
                    for table, expected in (
                        ("edp_weather_data", 50),
                        ("edp_economics_data", 60),
                        ("edp_demographics_data", 25),
                        ("edp_city_maps", 30),
                    ):
                        assert connection.execute(text(f"SELECT count(*) FROM {table}")).scalar_one() == expected
                    lessons = connection.execute(text(
                        "SELECT language_code, count(*) FROM edp_lessons "
                        "WHERE status = 'published' GROUP BY language_code"
                    )).all()
                    assert dict(lessons) == {"en": lesson_count, "vi": lesson_count}
                    profile = connection.execute(
                        text("SELECT id, game_state FROM edp_user_profiles WHERE login_email = :email"),
                        {"email": env["DEV_ACCOUNT_EMAIL"]},
                    ).one()
                    assert profile.game_state["energy"] == 10_000
                    assert set(profile.game_state["mastery"]) == {
                        lesson["id"] for lesson in english_content["lessons"]
                    }
                    assert set(profile.game_state["mastery"].values()) == {6}
                    assert connection.execute(
                        text("SELECT count(*) FROM edp_city_map_progress WHERE profile_id = :profile_id"),
                        {"profile_id": profile.id},
                    ).scalar_one() == 30
            finally:
                test_engine.dispose()
    finally:
        if process and process.poll() is None:
            process.terminate()
            process.wait(timeout=10)
        with admin.connect() as connection:
            connection.exec_driver_sql(f"DROP DATABASE IF EXISTS {quoted_name} WITH (FORCE)")
        admin.dispose()
