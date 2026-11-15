#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

if [[ $# -ne 0 ]]; then
  echo "Usage: ./start.sh" >&2
  exit 2
fi

if [[ ! -f .env ]]; then
  echo "Missing .env. Create it with: cp .env.example .env" >&2
  exit 1
fi
if [[ ! -x .venv/bin/python ]]; then
  echo "Missing .venv. Create it and install dependencies with:" >&2
  echo "  python3 -m venv .venv && .venv/bin/python -m pip install -r requirements.txt" >&2
  exit 1
fi
if ! .venv/bin/python -c 'import dotenv, uvicorn, fastapi, sqlalchemy, psycopg, redis, google.auth.transport.requests, argon2, email_validator, jinja2' 2>/dev/null; then
  echo "Python dependencies are missing. Run: .venv/bin/python -m pip install -r requirements.txt" >&2
  exit 1
fi

LOG_DIRECTORY="$(
  .venv/bin/python -c '
import os
from pathlib import Path
from dotenv import dotenv_values

directory = os.environ.get("LOG_DIRECTORY")
if directory is None:
    directory = dotenv_values(".env").get("LOG_DIRECTORY") or "./logs"
print(Path(directory).expanduser().resolve())
'
)"
mkdir -p "$LOG_DIRECTORY"

PORT="$(
  .venv/bin/python -c '
import os
import sys
from dotenv import dotenv_values

port = os.environ.get("PORT", dotenv_values(".env").get("PORT") or "8686")
if not port.isascii() or not port.isdecimal() or not 1 <= int(port) <= 65535:
    sys.exit("PORT must be an integer from 1 to 65535.")
print(port)
'
)"

HOST="$(
  .venv/bin/python -c '
import os
import sys
from dotenv import dotenv_values

host = os.environ.get("HOST", dotenv_values(".env").get("HOST") or "127.0.0.1")
if not host:
    sys.exit("HOST must be set.")
print(host)
'
)"

PORT="$PORT" "$ROOT/stop.sh"

LOG_CONFIG="$LOG_DIRECTORY/uvicorn-${PORT}.json"
.venv/bin/python - "$LOG_CONFIG" "$LOG_DIRECTORY" <<'PY'
import copy
import json
import sys
from pathlib import Path

from uvicorn.config import LOGGING_CONFIG

log_config = copy.deepcopy(LOGGING_CONFIG)
for handler_name, filename in (
    ("default", "uvicorn.log"),
    ("access", "access.log"),
):
    handler = log_config["handlers"][handler_name]
    handler.update(
        {
            "class": "logging.handlers.TimedRotatingFileHandler",
            "filename": str(Path(sys.argv[2]) / filename),
            "when": "midnight",
            "interval": 1,
            "backupCount": 5,
            "encoding": "utf-8",
            "utc": False,
        }
    )
    handler.pop("stream", None)

with open(sys.argv[1], "w", encoding="utf-8") as config_file:
    json.dump(log_config, config_file)
PY

echo "Writing Uvicorn logs to $LOG_DIRECTORY (daily rotation)"
echo "Starting the API at http://${HOST}:${PORT}"
EUDAPOLIS_DEV=1 .venv/bin/python - "$HOST" "$PORT" "$LOG_CONFIG" "$LOG_DIRECTORY" <<'PY'
from datetime import date
from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

host, port, log_config, log_directory = sys.argv[1:]
family = socket.AF_INET6 if ":" in host else socket.AF_INET
try:
    with socket.create_server((host, int(port)), family=family):
        pass
except OSError as error:
    sys.exit(f"Cannot start API at {host}:{port}: {error}")

startup_log = Path(log_directory) / f"startup-{date.today().isoformat()}.log"
with startup_log.open("a", encoding="utf-8") as output:
    process = subprocess.Popen(
        [
            sys.executable, "-m", "uvicorn", "backend.main:app",
            "--log-config", log_config, "--env-file", ".env",
            "--host", host, "--port", port, "--reload", "--reload-dir", "backend",
        ],
        stdin=subprocess.DEVNULL,
        stdout=output,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )

probe_host = {"0.0.0.0": "127.0.0.1", "::": "::1"}.get(host, host)
if ":" in probe_host:
    probe_host = f"[{probe_host}]"
opener = build_opener(ProxyHandler({}))
deadline = time.monotonic() + 30
while time.monotonic() < deadline:
    if process.poll() is not None:
        sys.exit(f"API exited with status {process.returncode}. Check {startup_log} and {log_directory}/uvicorn.log.")
    try:
        with opener.open(f"http://{probe_host}:{port}/docs", timeout=1) as response:
            ready = response.status == 200
    except (URLError, TimeoutError, ConnectionError):
        ready = False
    if ready and process.poll() is None:
        print(f"API started in background (PID {process.pid}). Use ./stop.sh to stop it.")
        break
    time.sleep(0.1)
else:
    process.terminate()
    try:
        process.wait(timeout=15)
    except subprocess.TimeoutExpired:
        sys.exit(f"API did not become ready and process {process.pid} did not stop. Use ./stop.sh; check {startup_log}.")
    sys.exit(f"API did not become ready within 30 seconds. Check {startup_log} and {log_directory}/uvicorn.log.")
PY
