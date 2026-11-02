#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

if [[ ! -x .venv/bin/python ]]; then
  echo "Missing .venv. Create it and install dependencies with:" >&2
  echo "  python3 -m venv .venv && .venv/bin/python -m pip install -r requirements.txt" >&2
  exit 1
fi

if [[ ! -f .env && !( ( "${1:-}" == "city-map" || "${1:-}" == "simulation-inputs" ) && -n "${DATABASE_URL:-}" ) ]]; then
  if [[ "${1:-}" == "city-map" || "${1:-}" == "simulation-inputs" ]]; then
    echo "Missing .env. Set DATABASE_URL in the environment or .env before seeding." >&2
  else
    echo "Missing .env. Set OPENAI_API_KEY and DATABASE_URL in .env before seeding." >&2
  fi
  exit 1
fi

if [[ "${1:-}" == "simulation-inputs" ]]; then
  if [[ "$#" -ne 1 ]]; then
    echo "Usage: ./seed_data.sh simulation-inputs" >&2
    exit 1
  fi
  if ! .venv/bin/python -c 'import dotenv, pydantic, sqlalchemy' 2>/dev/null; then
    echo "Python dependencies are missing. Run: .venv/bin/python -m pip install -r requirements.txt" >&2
    exit 1
  fi
  exec .venv/bin/python -m backend.scripts.seed_simulation_inputs
fi

if [[ "${1:-}" == "city-map" ]]; then
  if [[ "$#" -ne 1 ]]; then
    echo "Usage: ./seed_data.sh city-map" >&2
    exit 1
  fi
  if ! .venv/bin/python -c 'import dotenv, sqlalchemy' 2>/dev/null; then
    echo "Python dependencies are missing. Run: .venv/bin/python -m pip install -r requirements.txt" >&2
    exit 1
  fi
  exec .venv/bin/python -m backend.scripts.seed_city_maps
fi

if ! .venv/bin/python -c 'import dotenv, openai, sqlalchemy' 2>/dev/null; then
  echo "Python dependencies are missing. Run: .venv/bin/python -m pip install -r requirements.txt" >&2
  exit 1
fi

if [[ "${1:-}" == "admin" ]]; then
  if [[ "$#" -ne 1 ]]; then
    echo "Usage: ./seed_data.sh admin" >&2
    exit 1
  fi
  exec .venv/bin/python -m backend.admin.seed
fi

export EUDAPOLIS_SEED_WRAPPER=1
exec .venv/bin/python -m backend.scripts.seed_lessons "$@"