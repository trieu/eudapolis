#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

RESET=false
if [[ $# -ne 0 ]]; then
  if [[ $# -eq 2 && $1 == reset && $2 == -y ]]; then
    RESET=true
  else
    echo "Usage: ./dev_start.sh [reset -y]" >&2
    echo "reset -y destroys and recreates the local Compose development database." >&2
    exit 2
  fi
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
if ! command -v docker >/dev/null 2>&1 || ! docker compose version >/dev/null 2>&1; then
  echo "Docker and the Docker Compose plugin are required." >&2
  exit 1
fi
if ! .venv/bin/python -c 'import dotenv, uvicorn, fastapi, sqlalchemy, psycopg, redis, google.auth.transport.requests, argon2, email_validator, jinja2' 2>/dev/null; then
  echo "Python dependencies are missing. Run: .venv/bin/python -m pip install -r requirements.txt" >&2
  exit 1
fi

PORT="$(
  .venv/bin/python -c '
import os
import sys
from dotenv import dotenv_values

port = os.environ.get("PORT", dotenv_values(".env").get("PORT") or "3000")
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

docker compose -f compose-dev.yaml up -d --wait postgres redis
if [[ $RESET == true ]]; then
  database="$(docker compose -f compose-dev.yaml exec -T postgres printenv POSTGRES_DB)"
  user="$(docker compose -f compose-dev.yaml exec -T postgres printenv POSTGRES_USER)"
  .venv/bin/python -m backend.scripts.reset_dev_database --database "$database" --user "$user"
  echo "Seeding the reset development database"
  "$ROOT/seed_data.sh"
fi
echo "Preparing local developer account and game progress"
EUDAPOLIS_DEV=1 EUDAPOLIS_DEV_START=1 .venv/bin/python -m backend.scripts.seed_dev_users
echo "PostgreSQL and Redis are healthy. Starting the API at http://${HOST}:${PORT}"
echo "Press Ctrl+C to stop the API; PostgreSQL and Redis remain running."
EUDAPOLIS_DEV=1 exec .venv/bin/python -m uvicorn backend.main:app \
  --env-file .env \
  --host "$HOST" --port "$PORT" --reload --reload-dir backend
