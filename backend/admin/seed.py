"""Seed the configured game administrator account."""

import os

from dotenv import load_dotenv
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.admin.profile_dao import ProfileDAO
from backend.models.base import Base
from backend.models.user_profile import PROFILE_ROLE_ADMIN
from backend.utils.accounts import check_password, hasher, normalize_email


def seed_admin_account() -> None:
    """Create or update the administrator profile from environment settings."""
    email = os.getenv("ADMIN_ACCOUNT_EMAIL", "")
    password = os.getenv("ADMIN_ACCOUNT_PASSWORD", "")
    if not email or not password:
        raise RuntimeError(
            "Both ADMIN_ACCOUNT_EMAIL and ADMIN_ACCOUNT_PASSWORD must be set"
        )

    try:
        normalized_email = normalize_email(email)
        check_password(password)
    except HTTPException as error:
        raise RuntimeError(str(error.detail)) from error

    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise RuntimeError("DATABASE_URL must be set")

    engine = create_engine(database_url, pool_pre_ping=True)
    try:
        Base.metadata.create_all(engine)
        with Session(engine) as db:
            profile = ProfileDAO(db).upsert_by_login_email(
                normalized_email,
                display_name=os.getenv("ADMIN_ACCOUNT_NAME", "Administrator"),
                email=normalized_email,
                password_hash=hasher.hash(password),
                profile_role=PROFILE_ROLE_ADMIN,
            )
            print(f"Admin profile seeded: {profile.login_email}")
    finally:
        engine.dispose()


if __name__ == "__main__":
    load_dotenv()
    seed_admin_account()
