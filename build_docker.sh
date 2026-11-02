#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="${EUDAPOLIS_ENV_FILE:-$ROOT/.env.production}"

case "${1:-}" in
  "") build_option=--build ;;
  --no-build) build_option=--no-build ;;
  *) echo "Usage: ./build_docker.sh [--no-build]" >&2; exit 2 ;;
esac
if [[ $# -gt 1 ]]; then
  echo "Usage: ./build_docker.sh [--no-build]" >&2
  exit 2
fi

if [[ "$ENV_FILE" != /* ]]; then
  ENV_FILE="$PWD/$ENV_FILE"
fi

if [[ ! -f "$ENV_FILE" ]]; then
  echo "Missing $ENV_FILE. Copy .env.production.example and configure production secrets." >&2
  exit 1
fi
if ! command -v docker >/dev/null 2>&1 || ! docker compose version >/dev/null 2>&1; then
  echo "Docker and the Docker Compose plugin are required." >&2
  exit 1
fi

cd "$ROOT"
docker compose --env-file "$ENV_FILE" -f "$ROOT/compose.yaml" up "$build_option" --detach --wait --wait-timeout 180
echo "Production services started and passed their health checks."