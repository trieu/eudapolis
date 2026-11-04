"""Tests for localized Markdown game guide delivery."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api_routers import content


app = FastAPI()
app.include_router(content.router)


def test_game_rules_serves_each_locale_without_caching():
    client = TestClient(app)
    rules_dir = Path(__file__).resolve().parents[1] / "data" / "game_rules"
    for language in ("en", "vi"):
        response = client.get("/api/game-rules", params={"language": language})
        assert response.status_code == 200
        assert response.text == (rules_dir / f"{language}.md").read_text(encoding="utf-8")
        assert ("ports and ferry terminals must be placed" in response.text.lower()
                if language == "en" else "cảng và bến phà phải được xây" in response.text.lower())
        assert (
            "how the current simulation works" in response.text.lower()
            if language == "en"
            else "cách mô phỏng hiện tại vận hành" in response.text.lower()
        )
        assert (
            "not local weather probabilities" in response.text.lower()
            if language == "en"
            else "không phải xác suất thời tiết tại địa phương" in response.text.lower()
        )
        assert response.headers["content-type"].startswith("text/markdown")
        assert response.headers["cache-control"] == "no-store"
        assert response.headers["x-content-type-options"] == "nosniff"


def test_game_rules_rejects_invalid_or_missing_languages(monkeypatch, tmp_path):
    client = TestClient(app)
    assert client.get("/api/game-rules", params={"language": "../en"}).status_code == 400
    assert client.get("/api/game-rules", params={"language": "zz"}).status_code == 404
    monkeypatch.setattr(content, "GAME_RULES", tmp_path)
    assert client.get("/api/game-rules", params={"language": "en"}).status_code == 404
