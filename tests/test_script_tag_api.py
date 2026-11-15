from fastapi.testclient import TestClient

from backend.main import app
from backend.api_routers import script_tag_api


client = TestClient(app)


def test_leocdp_script_tag_returns_rendered_javascript_after_configuration(
    monkeypatch,
):
    monkeypatch.setenv("LEO_DATA_SOURCE_ID", "3724274e-290e-456a-a87c-519c48ffbb5a")
    monkeypatch.setenv("LEO_OBSERVER_LOG_DOMAIN", "beta.leocdp.com")

    response = client.get("/script_tags/leocdp.js")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/javascript")
    assert response.headers["cache-control"] == "no-store"
    assert 'window.leoC360DataSourceId = "3724274e-290e-456a-a87c-519c48ffbb5a"' in response.text
    assert 'window.leoObserverLogDomain = logDomain' in response.text
    assert "recordEventPageView" not in response.text


def test_leocdp_script_tag_logs_when_data_source_is_not_configured(
    monkeypatch, tmp_path
):
    monkeypatch.setattr(script_tag_api, "DOTENV_PATH", tmp_path / ".env")
    monkeypatch.delenv("LEO_DATA_SOURCE_ID", raising=False)
    monkeypatch.setenv("LEO_OBSERVER_LOG_DOMAIN", "beta.leocdp.com")

    response = client.get("/script_tags/leocdp.js")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/javascript")
    assert response.text.startswith(
        'console.log("LEO CDP is unavailable because its data source ID is not configured");'
    )
    assert "window.leoObserverProxyUnavailable();" in response.text


def test_leocdp_script_tag_logs_when_log_domain_is_invalid(monkeypatch):
    monkeypatch.setenv("LEO_DATA_SOURCE_ID", "3724274e-290e-456a-a87c-519c48ffbb5a")
    monkeypatch.setenv("LEO_OBSERVER_LOG_DOMAIN", "https://attacker.example")

    response = client.get("/script_tags/leocdp.js")

    assert response.status_code == 200
    assert response.text.startswith(
        'console.log("LEO CDP is unavailable because its log domain is not configured");'
    )

    monkeypatch.setenv("LEO_OBSERVER_LOG_DOMAIN", "beta..leocdp.com")
    response = client.get("/script_tags/leocdp.js")

    assert response.status_code == 200

def test_analytics_config_script_reads_dotenv(monkeypatch, tmp_path):
    dotenv_path = tmp_path / ".env"
    dotenv_path.write_text(
        "GOOGLE_ANALYTICS_MEASUREMENT_ID=G-TEST123\n"
        "LEO_CDP_ENABLED=true\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(script_tag_api, "DOTENV_PATH", dotenv_path)
    for name in (
        "GOOGLE_ANALYTICS_MEASUREMENT_ID",
        "LEO_CDP_ENABLED",
        "LEO_DATA_SOURCE_ID",
        "LEO_OBSERVER_LOG_DOMAIN",
    ):
        monkeypatch.delenv(name, raising=False)

    response = client.get("/script_tags/analytics_config.js")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/javascript")
    assert response.headers["cache-control"] == "no-store"
    assert 'googleMeasurementId: "G-TEST123"' in response.text
    assert "leoCdpEnabled: true" in response.text

    monkeypatch.setenv("GOOGLE_ANALYTICS_MEASUREMENT_ID", "G-OVERRIDE")
    response = client.get("/script_tags/analytics_config.js")

    assert 'googleMeasurementId: "G-OVERRIDE"' in response.text


def test_analytics_config_disables_unconfigured_providers(monkeypatch, tmp_path):
    monkeypatch.setattr(script_tag_api, "DOTENV_PATH", tmp_path / ".env")
    for name in (
        "GOOGLE_ANALYTICS_MEASUREMENT_ID",
        "LEO_CDP_ENABLED",
        "LEO_DATA_SOURCE_ID",
        "LEO_OBSERVER_LOG_DOMAIN",
    ):
        monkeypatch.delenv(name, raising=False)

    response = client.get("/script_tags/analytics_config.js")

    assert response.status_code == 200
    assert 'googleMeasurementId: ""' in response.text
    assert "leoCdpEnabled: false" in response.text
