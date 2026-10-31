import hashlib
import os
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PUBLIC = ROOT / "public"
LOCALES = ROOT / "data" / "locales"
COOKIE_NAME = "eudapolis_session"
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"
DEV_MODE = os.getenv("EUDAPOLIS_DEV", "").lower() in {"1", "true", "yes"}
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")


def digest(value: str) -> str:
    """Hash values used for tokens and identifiers."""
    return hashlib.sha256(value.encode()).hexdigest()


def utc_timestamp(value: datetime) -> datetime:
    """Normalize datetimes returned by the API."""
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
