import json
import os
from pathlib import Path
import re
import shlex
import shutil
import socket
import subprocess
import sys
from urllib.request import ProxyHandler, build_opener

import pytest


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def local_app(tmp_path):
    project = tmp_path / "project with spaces"
    project.mkdir()
    for filename in ("start.sh", "stop.sh"):
        shutil.copy2(ROOT / filename, project / filename)
    (project / ".env").touch()
    python = project / ".venv" / "bin" / "python"
    python.parent.mkdir(parents=True)
    python.write_text(
        f'#!/usr/bin/env bash\nexec {shlex.quote(sys.executable)} "$@"\n',
        encoding="utf-8",
    )
    python.chmod(0o755)
    backend = project / "backend"
    backend.mkdir()
    (backend / "__init__.py").touch()
    (backend / "main.py").write_text(
        """import os
from fastapi import FastAPI

app = FastAPI()

@app.get("/process")
def process():
    return {"pid": os.getpid()}
""",
        encoding="utf-8",
    )
    with socket.socket() as available_port:
        available_port.bind(("127.0.0.1", 0))
        port = available_port.getsockname()[1]
    environment = {
        **os.environ,
        "HOST": "127.0.0.1",
        "PORT": str(port),
        "LOG_DIRECTORY": str(project / "logs"),
    }

    def run(script):
        return subprocess.run(
            [str(project / script)],
            cwd=tmp_path,
            env=environment,
            capture_output=True,
            text=True,
            timeout=50,
            check=False,
        )

    yield project, port, run
    result = run("stop.sh")
    assert result.returncode == 0, result.stderr


def test_start_detaches_restarts_and_stops_app(local_app):
    project, port, run = local_app
    opener = build_opener(ProxyHandler({}))
    result = run("start.sh")
    assert result.returncode == 0, result.stderr
    assert "Press Ctrl+C" not in result.stdout
    process_id = int(re.search(r"PID (\d+)", result.stdout).group(1))
    assert os.getsid(process_id) == process_id
    with opener.open(f"http://127.0.0.1:{port}/process", timeout=2) as response:
        first_worker = json.load(response)["pid"]

    restarted = run("start.sh")
    assert restarted.returncode == 0, restarted.stderr
    with opener.open(f"http://127.0.0.1:{port}/process", timeout=2) as response:
        assert json.load(response)["pid"] != first_worker

    logs = project / "logs"
    assert (logs / "uvicorn.log").stat().st_size > 0
    assert (logs / "access.log").stat().st_size > 0
    configuration = json.loads((logs / f"uvicorn-{port}.json").read_text())
    assert configuration["handlers"]["default"]["when"] == "midnight"
    stopped = run("stop.sh")
    assert stopped.returncode == 0, stopped.stderr
    assert "API stopped." in stopped.stdout
    with socket.socket() as connection:
        assert connection.connect_ex(("127.0.0.1", port)) != 0
    assert "not running" in run("stop.sh").stdout


def test_stop_leaves_other_checkout_running(local_app, tmp_path):
    _, port, run = local_app
    other_project = tmp_path / "other checkout"
    other_project.mkdir()
    (other_project / "uvicorn.py").write_text(
        "import time\ntime.sleep(60)\n", encoding="utf-8"
    )
    unrelated = subprocess.Popen(
        [
            sys.executable, "-m", "uvicorn", "backend.main:app",
            "--port", str(port),
        ],
        cwd=other_project,
    )
    try:
        result = run("stop.sh")
        assert result.returncode == 0, result.stderr
        assert unrelated.poll() is None
    finally:
        unrelated.terminate()
        unrelated.wait(timeout=5)


def test_start_reports_occupied_port_without_stopping_other_service(local_app):
    _, port, run = local_app
    with socket.create_server(("127.0.0.1", port)) as service:
        result = run("start.sh")
        assert result.returncode != 0
        assert "Cannot start API" in result.stderr
        assert service.fileno() != -1


def test_failed_start_reports_logs_and_stops_reloader(local_app):
    project, _, run = local_app
    (project / "backend" / "main.py").write_text(
        'raise RuntimeError("intentional startup failure")\n', encoding="utf-8"
    )
    result = run("start.sh")
    assert result.returncode != 0
    assert "did not become ready" in result.stderr
    assert "startup-" in result.stderr
    assert "not running" in run("stop.sh").stdout
