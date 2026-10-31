"""Account validation, password hashing, and development seeding helpers."""

import os

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError, VerificationError
from email_validator import EmailNotValidError, validate_email
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models.user_profile import PROFILE_STATUS_ACTIVE, UserProfile

hasher = PasswordHasher()
_dummy_hash = hasher.hash("not-a-real-user-password")


def normalize_email(email: str) -> str:
    """Normalize and validate an email address."""
    try:
        return validate_email(email.strip(), check_deliverability=False).normalized.casefold()
    except EmailNotValidError as error:
        raise HTTPException(422, "Invalid email address") from error


def check_password(password: str):
    """Validate the configured password length."""
    if not 12 <= len(password) <= 256:
        raise HTTPException(422, "Password must contain 12 to 256 characters")


def verify_password(password: str, stored_hash: str | None) -> bool:
    """Verify a password without exposing hash errors."""
    try:
        valid = hasher.verify(stored_hash or _dummy_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False
    return bool(stored_hash and valid)


def seed_dev_account(db: Session, database_url):
    """Create the optional local development account once."""
    email = os.getenv("DEV_ACCOUNT_EMAIL", "")
    password = os.getenv("DEV_ACCOUNT_PASSWORD", "")
    if not email and not password:
        return
    if not email or not password:
        raise RuntimeError("Both DEV_ACCOUNT_EMAIL and DEV_ACCOUNT_PASSWORD must be set")
    if database_url.host not in ("127.0.0.1", "localhost") or os.getenv("COOKIE_SECURE", "false").lower() == "true":
        raise RuntimeError("Development account requires a local database and COOKIE_SECURE=false")
    normalized = normalize_email(email)
    check_password(password)
    if db.scalar(select(UserProfile.id).where(UserProfile.login_email == normalized)):
        return
    db.add(UserProfile(display_name=os.getenv("DEV_ACCOUNT_NAME", "Development player"),
                       email=normalized, login_email=normalized,
                       password_hash=hasher.hash(password),
                       profile_status=PROFILE_STATUS_ACTIVE))
    db.commit()
