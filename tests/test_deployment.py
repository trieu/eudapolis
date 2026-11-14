"""Verify Docker deployment configuration and launcher behavior."""

import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest


ROOT = Path(__file__).resolve().parents[1]


def test_production_launcher_uses_explicit_config_and_prebuilt_image(tmp_path):
    env_file = tmp_path / "production.env"
    env_file.write_text("", encoding="utf-8")
    docker = tmp_path / "docker"
    docker.write_text(
        '#!/bin/sh\nprintf "%s\\n" "$*" >> "$FAKE_DOCKER_LOG"\n',
        encoding="utf-8",
    )
    docker.chmod(0o755)
    log = tmp_path / "docker.log"
    result = subprocess.run(
        [str(ROOT / "build_docker.sh"), "--no-build"],
        cwd=tmp_path,
        env={
            **os.environ,
            "PATH": f"{tmp_path}:{os.environ['PATH']}",
            "EUDAPOLIS_ENV_FILE": "production.env",
            "FAKE_DOCKER_LOG": str(log),
        },
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stderr
    calls = log.read_text(encoding="utf-8").splitlines()
    assert calls == [
        "compose version",
        f"compose --env-file {env_file} -f {ROOT / 'compose.yaml'} up --no-build --detach --wait --wait-timeout 180",
    ]


def test_production_launcher_rejects_unexpected_arguments():
    result = subprocess.run(
        [str(ROOT / "build_docker.sh"), "--unexpected"],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 2
    assert "Usage:" in result.stderr


@pytest.mark.skipif(shutil.which("docker") is None, reason="Docker Compose is not installed")
def test_compose_production_config_is_private_and_configurable(tmp_path):
    env_file = tmp_path / "production.env"
    env_file.write_text(
        "POSTGRES_PASSWORD=example-db-password\n"
        "REDIS_PASSWORD=example-redis-password\n"
        "DATABASE_URL=postgresql+psycopg://eudapolis:example-db-password@postgres:5432/eudapolis\n"
        "REDIS_URL=redis://:example-redis-password@redis:6379/0\n"
        "DOMAIN=eudapolis.example.com\n"
        "API_PORT=31234\n"
        "EUDAPOLIS_IMAGE=eudapolis:test\n",
        encoding="utf-8",
    )
    environment = {
        key: value for key, value in os.environ.items()
        if key not in {
            "POSTGRES_DB", "POSTGRES_USER", "POSTGRES_PASSWORD", "REDIS_PASSWORD",
            "DATABASE_URL", "REDIS_URL", "API_PORT", "API_BIND_HOST", "EUDAPOLIS_IMAGE",
            "COMPOSE_FILE", "COMPOSE_PROJECT_NAME", "COOKIE_SECURE", "LOG_TO_STDERR",
            "DOMAIN", "GEMINI_API_KEY", "IMAGE_GENERATION_MODEL",
            "IMAGE_GENERATION_SIZE", "IMAGE_GENERATION_ASPECT_RATIO",
            "IMAGE_GENERATION_QUALITY", "IMAGE_GENERATION_TIMEOUT",
        }
    }
    result = subprocess.run(
        ["docker", "compose", "--env-file", str(env_file), "-f", str(ROOT / "compose.yaml"), "config", "--format", "json"],
        cwd=ROOT, env=environment, capture_output=True, text=True, check=True,
    )
    services = json.loads(result.stdout)["services"]
    assert set(services) == {"postgres", "redis", "eudapolis_api"}
    assert "ports" not in services["postgres"]
    assert "ports" not in services["redis"]
    api = services["eudapolis_api"]
    assert api["image"] == "eudapolis:test"
    assert api["ports"][0]["host_ip"] == "127.0.0.1"
    assert str(api["ports"][0]["published"]) == "31234"
    assert api["environment"]["LOG_TO_STDERR"] == "true"
    assert api["environment"]["DOMAIN"] == "eudapolis.example.com"
    assert api["environment"]["IMAGE_GENERATION_MODEL"] == "gemini/gemini-3.1-flash-lite-image"
    assert any(
        volume["target"] == "/app/public/media-assets"
        for volume in api["volumes"]
    )
    assert api["read_only"] is True
    assert api["depends_on"]["postgres"]["condition"] == "service_healthy"
    assert api["depends_on"]["redis"]["condition"] == "service_healthy"


@pytest.mark.skipif(shutil.which("docker") is None, reason="Docker Compose is not installed")
def test_development_compose_config_does_not_include_api():
    environment = {key: value for key, value in os.environ.items()
                   if key not in {"COMPOSE_FILE", "COMPOSE_PROJECT_NAME"}}
    result = subprocess.run(
        ["docker", "compose", "-f", str(ROOT / "compose-dev.yaml"), "config", "--services"],
        cwd=ROOT, env=environment, capture_output=True, text=True, check=True,
    )
    assert set(result.stdout.splitlines()) == {"postgres", "redis"}


def test_media_mount_serves_assets_from_public_media_directory():
    from starlette.testclient import TestClient

    from backend.main import app

    asset = ROOT / "public" / "media" / "eudapolis.jpeg"
    response = TestClient(app).get("/media/eudapolis.jpeg")

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"
    assert response.content == asset.read_bytes()


def test_default_music_is_served_with_range_support():
    from starlette.testclient import TestClient

    from backend.main import app

    asset = ROOT / "public" / "media" / "default-map.mp3"
    response = TestClient(app).get(
        "/media/default-map.mp3", headers={"Range": "bytes=0-31"}
    )
    assert response.status_code == 206
    assert response.headers["content-type"] == "audio/mpeg"
    assert response.content == asset.read_bytes()[:32]
