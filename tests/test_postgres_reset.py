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

        shutil.copy(root / "dev_start.sh", tmp_path / "dev_start.sh")
        for directory in ("backend", "data", "public", ".venv"):
            (tmp_path / directory).symlink_to(root / directory, target_is_directory=True)
        (tmp_path / ".env").write_text("", encoding="utf-8")
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        docker = bin_dir / "docker"
        docker.write_text(
            "#!/bin/sh\n"
            "if [ \"$4\" = exec ]; then\n"
            f"  if [ \"$8\" = POSTGRES_DB ]; then echo '{name}'; else echo '{url.username}'; fi\n"
            "fi\n"
            "exit 0\n", encoding="utf-8"
        )
        docker.chmod(0o755)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        env = os.environ.copy()
        env.update({
            "PATH": f"{bin_dir}:{env['PATH']}",
            "DATABASE_URL": test_url.render_as_string(hide_password=False),
            "PORT": str(port),
            "REDIS_URL": "",
        })
        process = subprocess.Popen(
            [str(tmp_path / "dev_start.sh"), "reset", "-y"], cwd=tmp_path, env=env,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
        deadline = time.monotonic() + 40
        response = None
        while time.monotonic() < deadline and process.poll() is None:
            try:
                response = httpx.get(f"http://127.0.0.1:{port}/api/content?language=en", timeout=1)
                break
            except httpx.ConnectError:
                time.sleep(0.25)
        if response is None:
            process.terminate()
            output, _ = process.communicate(timeout=10)
            pytest.fail(f"Reset startup failed: {output}")
        assert response.status_code == 503
        assert response.json()["detail"] == "Game content is not available for this language"
        test_engine = create_engine(test_url)
        with test_engine.connect() as connection:
            assert connection.execute(text("SELECT to_regclass('public.reset_verification_marker')")).scalar_one() is None
        test_engine.dispose()
    finally:
        if process and process.poll() is None:
            process.terminate()
            process.wait(timeout=10)
        with admin.connect() as connection:
            connection.exec_driver_sql(f"DROP DATABASE IF EXISTS {quoted_name} WITH (FORCE)")
        admin.dispose()
