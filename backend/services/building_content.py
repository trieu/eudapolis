"""Validation and localization for optional building educational content."""

import re
from typing import Any


def validate_activities(value: dict[str, Any]) -> dict[str, Any]:
    """Validate a locale-to-activity-list mapping."""
    if not isinstance(value, dict):
        raise ValueError("Activities must be an object")
    for locale, activities in value.items():
        if not re.fullmatch(r"[a-z]{2}(?:-[A-Z]{2})?", locale):
            raise ValueError("Invalid activity locale")
        if not isinstance(activities, list) or any(
            not isinstance(activity, str) or not activity.strip() or len(activity) > 500
            for activity in activities
        ):
            raise ValueError("Activities must be non-empty strings of at most 500 characters")
    return value


def validate_history(value: dict[str, Any]) -> dict[str, Any]:
    """Validate an author-ordered, sourced historical timeline."""
    if not isinstance(value, dict):
        raise ValueError("History must be an object")
    if not value:
        return value
    if set(value) != {"events"} or not isinstance(value["events"], list):
        raise ValueError("History must contain an events array")
    for event in value["events"]:
        if not isinstance(event, dict) or set(event) != {"date", "description", "source"}:
            raise ValueError("Each historical event needs a date, description and source")
        for field in ("date", "source"):
            text = event[field]
            if not isinstance(text, str) or not text.strip() or len(text) > 1000:
                raise ValueError(f"History {field} must be a non-empty string of at most 1000 characters")
        descriptions = event["description"]
        if not isinstance(descriptions, dict) or not descriptions:
            raise ValueError("History descriptions must be localized")
        for locale, text in descriptions.items():
            if not isinstance(locale, str) or not re.fullmatch(r"[a-z]{2}(?:-[A-Z]{2})?", locale):
                raise ValueError("Invalid history locale")
            if not isinstance(text, str) or not text.strip() or len(text) > 2000:
                raise ValueError("History descriptions must be non-empty strings of at most 2000 characters")
    return value


def localize_building_content(
    activities: dict[str, Any], history: dict[str, Any], language: str
) -> tuple[list[str], list[dict[str, str]]]:
    """Return activities and sourced timeline events available in the requested language."""
    validate_activities(activities)
    validate_history(history)
    return activities.get(language, []), [
        {"date": event["date"], "description": event["description"][language], "source": event["source"]}
        for event in history.get("events", [])
        if language in event["description"]
    ]
