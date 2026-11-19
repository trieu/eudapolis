"""Verify environment configuration and its public grid representation."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.api_routers.content_api import router
from backend.config import EudapolisConfig, config
from backend.simulation.simulation import GRID_CAPACITY, GRID_CELL_SIZE, GRID_HEIGHT, GRID_WIDTH, RIVER
from backend.models.game_state import CameraState


ROOT = Path(__file__).resolve().parents[1]


def test_camera_state_accepts_close_building_zoom():
    state = CameraState(
        zoom=0.9,
        yaw=0,
        pitch=.86,
        targetX=0,
        targetZ=0,
        mode="pan",
    )
    assert state.zoom == 0.9
    with pytest.raises(ValidationError):
        CameraState(zoom=0.89, yaw=0, pitch=.86, targetX=0, targetZ=0, mode="pan")


def test_default_config_and_supported_languages(monkeypatch):
    for key in (
        "GRID_WIDTH", "GRID_HEIGHT", "DEFAULT_LANGUAGE", "CACHE_STATIC_ASSETS",
        "QUERY_CACHE_TTL", "LOG_DIRECTORY", "LOG_TO_STDERR", "LOG_LEVEL",
    ):
        monkeypatch.delenv(key, raising=False)
    assert EudapolisConfig.from_environment().model_dump() == {
        "grid_width": 15,
        "grid_height": 12,
        "default_language": "vi",
        "cache_static_assets": False,
        "query_cache_ttl": 60,
        "log_directory": Path("./logs"),
        "log_to_stderr": False,
        "log_level": "info",
    }
    monkeypatch.setenv("LOG_DIRECTORY", str(Path("/var/tmp/eudapolis-logs")))
    assert EudapolisConfig.from_environment().log_directory == Path("/var/tmp/eudapolis-logs")
    monkeypatch.setenv("DEFAULT_LANGUAGE", "vi")
    assert EudapolisConfig.from_environment().default_language == "vi"
    monkeypatch.setenv("DEFAULT_LANGUAGE", "en")
    assert EudapolisConfig.from_environment().default_language == "en"
    monkeypatch.setenv("GRID_WIDTH", "30")
    monkeypatch.setenv("GRID_HEIGHT", "30")
    maximum = EudapolisConfig.from_environment()
    assert (maximum.grid_width, maximum.grid_height) == (30, 30)
    monkeypatch.setenv("CACHE_STATIC_ASSETS", "true")
    assert EudapolisConfig.from_environment().cache_static_assets is True
    monkeypatch.setenv("CACHE_STATIC_ASSETS", "false")
    assert EudapolisConfig.from_environment().cache_static_assets is False


def test_logger_uses_configured_log_directory(tmp_path):
    code = """
from backend.utils.logging_utils import LOG_FILE, get_logger
get_logger('backend.tests').info('configured log directory')
print(LOG_FILE)
"""
    environment = {**os.environ, "LOG_DIRECTORY": str(tmp_path), "LOG_TO_STDERR": "false"}
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=ROOT,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
    )
    log_file = Path(result.stdout.strip())
    assert log_file == tmp_path / "backend.log"
    assert log_file.is_file()
    assert log_file.stat().st_size > 0


def test_logger_can_write_to_stderr_without_creating_log_files(tmp_path):
    code = """
from backend.utils.logging_utils import get_logger
get_logger('backend.tests').info('container log message')
get_logger('backend.tests').info('second message')
"""
    environment = {**os.environ, "LOG_DIRECTORY": str(tmp_path / "logs"), "LOG_TO_STDERR": "true"}
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=ROOT, env=environment,
        check=True, capture_output=True, text=True,
    )
    assert result.stderr.count("container log message") == 1
    assert result.stderr.count("second message") == 1
    assert not (tmp_path / "logs").exists()


def test_logger_honors_configured_info_level(tmp_path):
    code = """
from backend.utils.logging_utils import get_logger
logger = get_logger('backend.tests')
logger.debug('debug-hidden')
logger.info('info-visible')
logger.warning('warning-visible')
logger.error('error-visible')
"""
    environment = {
        **os.environ,
        "LOG_DIRECTORY": str(tmp_path / "logs"),
        "LOG_TO_STDERR": "true",
        "LOG_LEVEL": "info",
    }
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=ROOT, env=environment,
        check=True, capture_output=True, text=True,
    )
    assert "debug-hidden" not in result.stderr
    assert "info-visible" in result.stderr
    assert "warning-visible" in result.stderr
    assert "error-visible" in result.stderr


@pytest.mark.parametrize("name,value", [
    ("GRID_WIDTH", "14"), ("GRID_WIDTH", "31"), ("GRID_WIDTH", "invalid"),
    ("GRID_HEIGHT", "11"), ("GRID_HEIGHT", "31"),
    ("DEFAULT_LANGUAGE", "fr"), ("DEFAULT_LANGUAGE", "vn"),
    ("DEFAULT_LANGUAGE", "../vi"), ("DEFAULT_LANGUAGE", "VI"),
    ("CACHE_STATIC_ASSETS", "invalid"),
    ("LOG_TO_STDERR", "invalid"),
    ("LOG_LEVEL", "trace"),
])
def test_invalid_config_is_rejected(monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    with pytest.raises(ValidationError):
        EudapolisConfig.from_environment()


def test_language_requires_matching_locale_and_guide(monkeypatch, tmp_path):
    monkeypatch.setattr("backend.config.DATA_DIR", tmp_path)
    locales = tmp_path / "locales"
    guides = tmp_path / "game_rules"
    locales.mkdir()
    guides.mkdir()
    (locales / "fr.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ValidationError, match="Game rules file not found"):
        EudapolisConfig(default_language="fr")
    (guides / "fr.md").write_text("# Guide", encoding="utf-8")
    assert EudapolisConfig(default_language="fr").default_language == "fr"
    (locales / "fr.json").unlink()
    with pytest.raises(ValidationError, match="Locale file not found"):
        EudapolisConfig(default_language="fr")
    with pytest.raises(ValidationError, match="Locale file not found"):
        EudapolisConfig()


def test_public_config_and_localized_grid_templates():
    app = FastAPI()
    app.include_router(router)
    response = TestClient(app).get("/api/config")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {
        "grid": {"width": GRID_WIDTH, "height": GRID_HEIGHT, "cell_size": GRID_CELL_SIZE, "river": RIVER},
        "default_language": config.default_language,
    }
    assert len(RIVER) == GRID_HEIGHT
    assert RIVER[:12] == [5, 5, 6, 6, 5, 4, 4, 5, 5, 5, 5, 5]
    assert RIVER[12:] == [5] * (GRID_HEIGHT - 12)
    assert GRID_CAPACITY == GRID_WIDTH * GRID_HEIGHT
    for language in ("en", "vi"):
        locale = json.loads((ROOT / "data" / "locales" / f"{language}.json").read_text(encoding="utf-8"))
        assert "{width}" in locale["ui"]["grid"]
        assert "{height}" in locale["ui"]["grid"]


def test_custom_environment_controls_api_and_state_validation():
    code = """
import json
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError
from backend.api_routers.content_api import router
from backend.simulation.simulation import CityInput, GRID_CAPACITY, RIVER
from backend.models.game_state import GameState

app = FastAPI()
app.include_router(router)
public = TestClient(app).get('/api/config').json()
placements = [{'x': x, 'y': y, 'type': 'bridge' if x == RIVER[y] else 'home'}
              for y in range(14) for x in range(19)]
assert GRID_CAPACITY == 266
assert len(CityInput(placements=placements).placements) == 266
state = GameState(catalogVersion='scenarios-v1', placements=placements, energy=0,
                  selectedBuilding='home',
                  camera={'zoom': 10, 'yaw': 0, 'pitch': .86,
                          'targetX': 19 * 1.18 / 2, 'targetZ': 14 * 1.18 / 2, 'mode': 'pan'})
assert len(state.placements) == 266
for bad in (placements + [placements[0]], [{'x': 19, 'y': 13, 'type': 'home'}],
            [{'x': 18, 'y': 14, 'type': 'home'}]):
    try:
        CityInput(placements=bad)
    except ValidationError:
        pass
    else:
        raise AssertionError('Invalid placement accepted')
print(json.dumps(public))
"""
    environment = {**os.environ, "GRID_WIDTH": "19", "GRID_HEIGHT": "14", "DEFAULT_LANGUAGE": "vi"}
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=ROOT, env=environment,
        check=True, capture_output=True, text=True,
    )
    public = json.loads(result.stdout)
    assert public["grid"] == {
        "width": 19, "height": 14, "cell_size": 1.18,
        "river": [5, 5, 6, 6, 5, 4, 4, 5, 5, 5, 5, 5, 5, 5],
    }
    assert public["default_language"] == "vi"
