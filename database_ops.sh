#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="$ROOT/.env"
COMPOSE_FILE="$ROOT/compose-dev.yaml"
BACKUP_DIR="$ROOT/backups"
UPGRADE_SCHEMA_DIR="$ROOT/data/upgrade-schema"
COMPOSE=(docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE")
TEMP_FILE=""
OUTPUT_FILE=""
BACKUP_FILE=""

usage() {
  cat >&2 <<EOF
Usage: $0 --backup | --restore | --export-schema | --upgrade-schema
  --backup        Create and validate a custom-format PostgreSQL backup.
  --restore       Restore the newest eudapolis-*.dump backup.
  --export-schema Export the current PostgreSQL schema as plain SQL.
  --upgrade-schema Apply all SQL files in data/upgrade-schema in filename order.
EOF
}

cleanup() {
  if [[ -n "$TEMP_FILE" ]]; then
    rm -f -- "$TEMP_FILE"
  fi
}
trap cleanup EXIT

if [[ $# -ne 1 ]]; then
  usage
  exit 2
fi

MODE="$1"
case "$MODE" in
  --backup|--restore|--export-schema|--upgrade-schema) ;;
  -h|--help)
    usage
    exit 0
    ;;
  *)
    usage
    exit 2
    ;;
esac

if [[ ! -r "$ENV_FILE" ]]; then
  echo "Missing readable .env at $ENV_FILE" >&2
  exit 1
fi
if [[ "$MODE" != "--upgrade-schema" && ! -f "$COMPOSE_FILE" ]]; then
  echo "Missing Docker Compose file at $COMPOSE_FILE" >&2
  exit 1
fi
if [[ "$MODE" != "--upgrade-schema" ]] &&
  { ! command -v docker >/dev/null 2>&1 || ! docker compose version >/dev/null 2>&1; }; then
  echo "Docker and the Docker Compose plugin are required." >&2
  exit 1
fi
if [[ "$MODE" == "--upgrade-schema" && ! -x "$ROOT/.venv/bin/python" ]]; then
  echo "Missing .venv. Create it and install dependencies with:" >&2
  echo "  python3 -m venv .venv && .venv/bin/python -m pip install -r requirements.txt" >&2
  exit 1
fi

umask 077

start_postgres() {
  "${COMPOSE[@]}" up -d --wait postgres
}

prepare_output() {
  OUTPUT_FILE="$1"
  if [[ -e "$OUTPUT_FILE" ]]; then
    echo "Output file already exists: $OUTPUT_FILE" >&2
    return 1
  fi
  mkdir -p -- "$BACKUP_DIR"
  TEMP_FILE="$(mktemp "$BACKUP_DIR/.database-ops.XXXXXX")"
}

publish_output() {
  if [[ ! -s "$TEMP_FILE" ]]; then
    echo "The database command produced an empty file." >&2
    return 1
  fi
  mv -- "$TEMP_FILE" "$OUTPUT_FILE"
  TEMP_FILE=""
  chmod 600 "$OUTPUT_FILE"
  echo "Created: $OUTPUT_FILE"
}

validate_archive() {
  "${COMPOSE[@]}" exec -T postgres pg_restore --list < "$1" >/dev/null
}

backup_database() {
  local timestamp output_file
  timestamp="$(date -u '+%Y%m%dT%H%M%SZ')"
  output_file="$BACKUP_DIR/eudapolis-$timestamp-$$.dump"

  start_postgres
  prepare_output "$output_file"
  "${COMPOSE[@]}" exec -T postgres sh -c \
    'exec pg_dump --format=custom --no-owner --no-acl --username="$POSTGRES_USER" --dbname="$POSTGRES_DB"' \
    > "$TEMP_FILE"

  if ! validate_archive "$TEMP_FILE"; then
    echo "Backup archive validation failed; the incomplete file will be removed." >&2
    return 1
  fi
  publish_output
}

export_schema() {
  local timestamp output_file
  timestamp="$(date -u '+%Y%m%dT%H%M%SZ')"
  output_file="$BACKUP_DIR/eudapolis-schema-$timestamp-$$.sql"

  start_postgres
  prepare_output "$output_file"
  "${COMPOSE[@]}" exec -T postgres sh -c \
    'exec pg_dump --format=plain --schema-only --no-owner --no-acl --username="$POSTGRES_USER" --dbname="$POSTGRES_DB"' \
    > "$TEMP_FILE"
  publish_output
}

upgrade_schema() {
  local -a upgrade_files

  if [[ ! -d "$UPGRADE_SCHEMA_DIR" ]]; then
    echo "Upgrade schema directory not found: $UPGRADE_SCHEMA_DIR" >&2
    return 1
  fi

  mapfile -d '' -t upgrade_files < <(
    find "$UPGRADE_SCHEMA_DIR" -maxdepth 1 -type f -name '*.sql' -print0 |
      LC_ALL=C sort -z
  )
  if [[ ${#upgrade_files[@]} -eq 0 ]]; then
    echo "No SQL upgrade files found in $UPGRADE_SCHEMA_DIR" >&2
    return 1
  fi

  echo "Applying ${#upgrade_files[@]} schema upgrade file(s):" >&2
  printf '  %s\n' "${upgrade_files[@]##*/}" >&2

  "$ROOT/.venv/bin/python" - "$ENV_FILE" "${upgrade_files[@]}" <<'PY'
import sys
from pathlib import Path

from dotenv import dotenv_values
import psycopg

env_file = Path(sys.argv[1])
upgrade_files = [Path(value) for value in sys.argv[2:]]
database_url = dotenv_values(env_file).get("DATABASE_URL")
if not database_url:
    raise SystemExit(f"DATABASE_URL is missing from {env_file}")

database_url = str(database_url).strip()
if database_url.startswith("postgresql+psycopg://"):
    database_url = database_url.replace("postgresql+psycopg://", "postgresql://", 1)
elif database_url.startswith("postgresql+psycopg2://"):
    database_url = database_url.replace("postgresql+psycopg2://", "postgresql://", 1)
if not database_url.startswith("postgresql://"):
    raise SystemExit(f"DATABASE_URL in {env_file} must be a PostgreSQL URL")

with psycopg.connect(database_url) as connection:
    with connection.cursor() as cursor:
        for upgrade_file in upgrade_files:
            cursor.execute(upgrade_file.read_text(encoding="utf-8"))
PY

  echo "Schema upgrade completed from: $UPGRADE_SCHEMA_DIR"
}

find_latest_backup() {
  local candidate
  local -a candidates

  shopt -s nullglob
  candidates=("$BACKUP_DIR"/eudapolis-*.dump)
  shopt -u nullglob

  BACKUP_FILE=""
  for candidate in "${candidates[@]}"; do
    if [[ -f "$candidate" && ( -z "$BACKUP_FILE" || "$candidate" -nt "$BACKUP_FILE" ) ]]; then
      BACKUP_FILE="$candidate"
    fi
  done

  if [[ -z "$BACKUP_FILE" ]]; then
    echo "No eudapolis-*.dump backup found in $BACKUP_DIR" >&2
    return 1
  fi
  if [[ ! -s "$BACKUP_FILE" ]]; then
    echo "Selected backup is empty: $BACKUP_FILE" >&2
    return 1
  fi
}

restore_database() {
  local answer

  find_latest_backup
  echo "Selected backup: $BACKUP_FILE" >&2
  echo "Restore replaces database objects contained in this dump. Stop the API before continuing." >&2
  printf 'Type RESTORE to continue: ' >&2
  if ! IFS= read -r answer; then
    echo "No confirmation received; restore cancelled." >&2
    return 1
  fi
  if [[ "$answer" != RESTORE ]]; then
    echo "Restore cancelled." >&2
    return 1
  fi

  start_postgres
  if ! validate_archive "$BACKUP_FILE"; then
    echo "Backup archive validation failed; the database was not changed." >&2
    return 1
  fi
  "${COMPOSE[@]}" exec -T postgres sh -c \
    'exec pg_restore --exit-on-error --single-transaction --clean --if-exists --no-owner --no-acl --username="$POSTGRES_USER" --dbname="$POSTGRES_DB"' \
    < "$BACKUP_FILE"
  echo "Restore completed from: $BACKUP_FILE"
}

case "$MODE" in
  --backup) backup_database ;;
  --restore) restore_database ;;
  --export-schema) export_schema ;;
  --upgrade-schema) upgrade_schema ;;
esac
