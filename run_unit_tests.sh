
#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

PYTHON=".venv/bin/python"

# Configuration
WORKERS="${PYTEST_WORKERS:-auto}"
TEST_PATH="${PYTEST_PATH:-tests}"

# Validate virtual environment
if [[ ! -x "$PYTHON" ]]; then
    echo "ERROR: Missing .venv" >&2
    echo "Run: python3 -m venv .venv" >&2
    exit 1
fi

# Validate dependencies
if ! "$PYTHON" -c 'import pytest, xdist' 2>/dev/null; then
    echo "ERROR: pytest or pytest-xdist is missing." >&2
    echo "Run: $PYTHON -m pip install pytest pytest-xdist" >&2
    exit 1
fi

echo "======================================"
echo " Pytest Parallel Runner"
echo "======================================"
echo "Root:    $ROOT"
echo "Tests:   $TEST_PATH"
echo "Workers: $WORKERS"
echo "======================================"

# Execute tests
exec env PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}" \
    "$PYTHON" -m pytest \
    -q \
    -n "$WORKERS" \
    --dist=loadfile \
    --tb=short \
    "$TEST_PATH" \
    "$@"
