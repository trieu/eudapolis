#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

if [[ $# -ne 0 ]]; then
  echo "Usage: ./stop.sh" >&2
  exit 2
fi
if [[ ! -x .venv/bin/python ]]; then
  echo "Missing .venv/bin/python; cannot inspect or stop the API." >&2
  exit 1
fi

.venv/bin/python - <<'PY'
import os
from pathlib import Path
import signal
import sys
import time

from dotenv import dotenv_values

port = os.environ.get("PORT", dotenv_values(".env").get("PORT") or "8686")
if not port.isascii() or not port.isdecimal() or not 1 <= int(port) <= 65535:
    sys.exit("PORT must be an integer from 1 to 65535.")

root = Path.cwd()
process_ids = []
for entry in Path("/proc").iterdir():
    if not entry.name.isdecimal():
        continue
    try:
        if entry.stat().st_uid != os.getuid() or (entry / "cwd").resolve() != root:
            continue
        arguments = (entry / "cmdline").read_bytes().split(b"\0")
    except (FileNotFoundError, ProcessLookupError, PermissionError):
        continue
    if arguments[1:4] != [b"-m", b"uvicorn", b"backend.main:app"]:
        continue
    try:
        process_port = arguments[arguments.index(b"--port") + 1].decode()
    except (ValueError, IndexError):
        continue
    if process_port == port:
        process_ids.append(int(entry.name))

if not process_ids:
    print(f"API is not running on port {port}.")
    sys.exit(0)

print("Stopping API process(es): " + ", ".join(map(str, process_ids)))
for process_id in process_ids:
    try:
        os.kill(process_id, signal.SIGTERM)
    except ProcessLookupError:
        continue
    except PermissionError as error:
        sys.exit(f"Cannot stop API process {process_id}: {error}")

deadline = time.monotonic() + 15
while time.monotonic() < deadline:
    running = []
    for process_id in process_ids:
        try:
            state = Path(f"/proc/{process_id}/stat").read_text().rsplit(")", 1)[1].split()[0]
            if state != "Z":
                running.append(process_id)
        except (FileNotFoundError, ProcessLookupError):
            continue
    if not running:
        print("API stopped.")
        break
    time.sleep(0.1)
else:
    sys.exit("API process(es) did not stop within 15 seconds: " + ", ".join(map(str, running)))
PY
