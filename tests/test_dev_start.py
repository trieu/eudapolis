import os
from pathlib import Path
import shutil
import subprocess

import pytest


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def dev_start_project(tmp_path):
    project = tmp_path / "project with spaces"
    project.mkdir()
    shutil.copy2(ROOT / "dev_start.sh", project / "dev_start.sh")
    (project / ".env").touch()

    python = project / ".venv" / "bin" / "python"
    python.parent.mkdir(parents=True)
    python.write_text(
        """#!/usr/bin/env bash
set -eu
if [[ "${MISSING_JINJA2:-}" == 1 && "$2" == *"jinja2"* ]]; then
  exit 1
fi
case "$1" in
  -c)
    if [[ "$2" == *"port = os.environ.get"* ]]; then
      echo 8686
    elif [[ "$2" == *"host = os.environ.get"* ]]; then
      echo 127.0.0.1
    fi
    ;;
  -m)
    case "$2" in
      backend.scripts.reset_dev_database)
        echo "reset:${*:3}" >> "$EVENT_LOG"
        if [[ "${FAIL_STAGE:-}" == reset ]]; then
          echo "Reset failed" >&2
          exit 41
        fi
        ;;
      backend.scripts.seed_dev_users)
        echo "developer:${EUDAPOLIS_DEV:-}:${EUDAPOLIS_DEV_START:-}" >> "$EVENT_LOG"
        ;;
      uvicorn)
        echo "api:${EUDAPOLIS_DEV:-}" >> "$EVENT_LOG"
        ;;
      *)
        echo "Unexpected Python module: $2" >&2
        exit 1
        ;;
    esac
    ;;
  *)
    echo "Unexpected Python arguments: $*" >&2
    exit 1
    ;;
esac
""",
        encoding="utf-8",
    )
    python.chmod(0o755)

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    docker = bin_dir / "docker"
    docker.write_text(
        """#!/usr/bin/env bash
set -eu
case "$*" in
  "compose version") ;;
  "compose -f compose-dev.yaml up -d --wait postgres redis")
    echo compose-up >> "$EVENT_LOG"
    ;;
  "compose -f compose-dev.yaml exec -T postgres printenv POSTGRES_DB")
    echo dev_database
    ;;
  "compose -f compose-dev.yaml exec -T postgres printenv POSTGRES_USER")
    echo dev_user
    ;;
  *)
    echo "Unexpected Docker arguments: $*" >&2
    exit 1
    ;;
esac
""",
        encoding="utf-8",
    )
    docker.chmod(0o755)

    seed_data = project / "seed_data.sh"
    seed_data.write_text(
        """#!/usr/bin/env bash
set -eu
echo "seed:$#:$PWD" >> "$EVENT_LOG"
if [[ "${FAIL_STAGE:-}" == seed ]]; then
  echo "Seeding failed" >&2
  exit 42
fi
""",
        encoding="utf-8",
    )
    seed_data.chmod(0o755)

    events = tmp_path / "events"
    events.touch()
    environment = {
        "PATH": f"{bin_dir}{os.pathsep}{os.defpath}",
        "EVENT_LOG": str(events),
    }
    return project, events, environment


def run_dev_start(project, events, environment, *arguments):
    result = subprocess.run(
        [str(project / "dev_start.sh"), *arguments],
        cwd=project.parent,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    return result, events.read_text(encoding="utf-8").splitlines()


def test_reset_seeds_before_developer_progress_and_api(dev_start_project):
    project, events, environment = dev_start_project
    result, actions = run_dev_start(project, events, environment, "reset", "-y")

    assert result.returncode == 0, result.stderr
    assert actions == [
        "compose-up",
        "reset:--database dev_database --user dev_user",
        f"seed:0:{project}",
        "developer:1:1",
        "api:1",
    ]


def test_normal_start_does_not_reset_or_seed_data(dev_start_project):
    project, events, environment = dev_start_project
    result, actions = run_dev_start(project, events, environment)

    assert result.returncode == 0, result.stderr
    assert actions == ["compose-up", "developer:1:1", "api:1"]


def test_missing_lesson_dependency_stops_before_reset(dev_start_project):
    project, events, environment = dev_start_project
    environment["MISSING_JINJA2"] = "1"

    result, actions = run_dev_start(project, events, environment, "reset", "-y")

    assert result.returncode == 1
    assert "Python dependencies are missing" in result.stderr
    assert actions == []


@pytest.mark.parametrize(
    ("failed_stage", "exit_code", "message"),
    [("reset", 41, "Reset failed"), ("seed", 42, "Seeding failed")],
)
def test_failed_reset_or_seeding_stops_startup(
    dev_start_project, failed_stage, exit_code, message
):
    project, events, environment = dev_start_project
    environment["FAIL_STAGE"] = failed_stage
    result, actions = run_dev_start(project, events, environment, "reset", "-y")

    assert result.returncode == exit_code
    assert message in result.stderr
    assert actions[:2] == [
        "compose-up",
        "reset:--database dev_database --user dev_user",
    ]
    assert actions[2:] == ([f"seed:0:{project}"] if failed_stage == "seed" else [])
