import json
import os
import re
from pathlib import Path
from uuid import UUID

from dotenv import dotenv_values
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from jinja2 import Environment, FileSystemLoader, TemplateError

router = APIRouter()
TEMPLATE_DIRECTORY = Path(__file__).resolve().parents[1] / "templates" / "script_tags"
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DOTENV_PATH = PROJECT_ROOT / ".env"
ENVIRONMENT_SETTING_NAMES = (
    "GOOGLE_ANALYTICS_MEASUREMENT_ID",
    "LEO_CDP_ENABLED",
    "LEO_DATA_SOURCE_ID",
    "LEO_OBSERVER_LOG_DOMAIN",
)
TEMPLATE_ENVIRONMENT = Environment(
    loader=FileSystemLoader(TEMPLATE_DIRECTORY),
    autoescape=False,
)


def _environment_settings() -> dict[str, str]:
    """Read relevant settings from process environment, falling back to project .env."""
    dotenv_settings = dotenv_values(DOTENV_PATH)
    return {
        name: os.environ.get(name, dotenv_settings.get(name) or "").strip()
        for name in ENVIRONMENT_SETTING_NAMES
    }


def _render_javascript_template(
    template_name: str,
    error_message: str,
    **context: str | bool,
) -> Response:
    """Render a script template with consistent JavaScript headers and errors."""
    try:
        template = TEMPLATE_ENVIRONMENT.get_template(template_name)
        script = template.render(**context)
    except TemplateError as error:
        raise HTTPException(status_code=500, detail=error_message) from error
    return Response(
        content=script,
        media_type="application/javascript",
        headers={"Cache-Control": "no-store"},
    )


def _unavailable_response(message: str) -> Response:
    """Return executable, non-fatal JavaScript when optional LEO config is missing."""
    return Response(
        content=(
            f"console.log({json.dumps(message)});\n"
            "if (typeof window.leoObserverProxyUnavailable === 'function') {\n"
            "  window.leoObserverProxyUnavailable();\n"
            "}\n"
        ),
        media_type="application/javascript",
        headers={"Cache-Control": "no-store"},
    )


@router.get("/script_tags/leocdp.js")
def get_leocdp_script_tag() -> Response:
    """Render the consent-gated LEO Observer SDK loader as executable JavaScript."""
    settings = _environment_settings()
    data_source_id = settings["LEO_DATA_SOURCE_ID"]
    log_domain = settings["LEO_OBSERVER_LOG_DOMAIN"]
    try:
        UUID(data_source_id)
    except ValueError:
        return _unavailable_response(
            "LEO CDP is unavailable because its data source ID is not configured"
        )
    domain_labels = log_domain.split(".")
    if len(log_domain) > 253 or any(
        not re.fullmatch(
            r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?",
            label,
        )
        for label in domain_labels
    ):
        return _unavailable_response(
            "LEO CDP is unavailable because its log domain is not configured"
        )

    return _render_javascript_template(
        "leocdp.j2",
        "Unable to render the LEO CDP SDK loader.",
        leo_data_source_id=data_source_id,
        leo_observer_log_domain=log_domain,
    )


@router.get("/script_tags/analytics_config.js")
def get_analytics_config_script() -> Response:
    """Render public analytics settings from the environment as executable JavaScript."""
    settings = _environment_settings()
    return _render_javascript_template(
        "analytics_config.j2",
        "Unable to render the analytics configuration.",
        google_measurement_id=settings["GOOGLE_ANALYTICS_MEASUREMENT_ID"],
        leo_cdp_enabled=settings["LEO_CDP_ENABLED"].lower() in {"1", "true", "yes"},
    )