#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

python_has() {
  .venv/bin/python -c "$1" 2>/dev/null
}

require_dependencies() {
  if ! python_has "$1"; then
    echo "Python dependencies are missing. Run: .venv/bin/python -m pip install -r requirements.txt" >&2
    exit 1
  fi
}

if [[ ! -x .venv/bin/python ]]; then
  echo "Missing .venv. Create it and install dependencies with:" >&2
  echo "  python3 -m venv .venv && .venv/bin/python -m pip install -r requirements.txt" >&2
  exit 1
fi

if [[ ! -f .env && !( ( "${1:-}" == "city-map" || "${1:-}" == "simulation-inputs" || "${1:-}" == "lesson-images" ) && -n "${DATABASE_URL:-}" ) ]]; then
  if [[ "${1:-}" == "city-map" || "${1:-}" == "simulation-inputs" || "${1:-}" == "lesson-images" ]]; then
    echo "Missing .env. Set DATABASE_URL in the environment or .env before seeding." >&2
  else
    echo "Missing .env. Set OPENAI_API_KEY and DATABASE_URL in .env before seeding." >&2
  fi
  exit 1
fi

if [[ "$#" -eq 0 ]]; then
  require_dependencies 'import dotenv, pydantic, sqlalchemy'
  require_dependencies 'import dotenv, litellm, sqlalchemy, jinja2'
  echo "==> Seeding simulation inputs"
  .venv/bin/python -m backend.scripts.seed_simulation_inputs
  echo "==> Seeding city maps"
  .venv/bin/python -m backend.scripts.seed_city_maps
  echo "==> Seeding published lessons"
  export EUDAPOLIS_SEED_WRAPPER=1
  exec .venv/bin/python -m backend.scripts.seed_lessons \
    --workers 5 --publish --force --skip-catalog-check
fi

if [[ "${1:-}" == "simulation-inputs" ]]; then
  if [[ "$#" -ne 1 ]]; then
    echo "Usage: ./seed_data.sh simulation-inputs" >&2
    exit 1
  fi
  require_dependencies 'import dotenv, pydantic, sqlalchemy'
  exec .venv/bin/python -m backend.scripts.seed_simulation_inputs
fi

if [[ "${1:-}" == "city-map" ]]; then
  if [[ "$#" -ne 1 ]]; then
    echo "Usage: ./seed_data.sh city-map" >&2
    exit 1
  fi
  require_dependencies 'import dotenv, sqlalchemy'
  exec .venv/bin/python -m backend.scripts.seed_city_maps
fi

if [[ "${1:-}" == "lesson-images" ]]; then
  if [[ "$#" -ne 1 ]]; then
    echo "Usage: ./seed_data.sh lesson-images" >&2
    exit 1
  fi
  require_dependencies 'import dotenv, fastapi, litellm, sqlalchemy'
  exec .venv/bin/python -m backend.scripts.seed_lesson_images
fi

require_dependencies 'import dotenv, openai, sqlalchemy'

if [[ "${1:-}" == "admin" ]]; then
  if [[ "$#" -ne 1 ]]; then
    echo "Usage: ./seed_data.sh admin" >&2
    exit 1
  fi
  exec .venv/bin/python -m backend.admin.seed
fi

require_dependencies 'import jinja2, litellm'

export EUDAPOLIS_SEED_WRAPPER=1
exec .venv/bin/python -m backend.scripts.seed_lessons "$@"