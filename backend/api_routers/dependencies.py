import secrets
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.api_routers.common import COOKIE_NAME, COOKIE_SECURE, digest, utc_timestamp
from backend.models.user_profile import (
    PROFILE_STATUS_ACTIVE,
    PROFILE_STATUS_BANNED,
    PROFILE_STATUS_INACTIVE,
    PROFILE_STATUS_PENDING,
    UserProfile,
)
from backend.models.user_session import UserSession


def is_registered(user: UserProfile):
    """Check whether a profile has a linked login provider."""
    return bool(user.google_sub or user.login_email)


def profile_data(user: UserProfile):
    """Build the public profile representation."""
    return {"id": user.id, "authenticated": is_registered(user) and user.profile_status == PROFILE_STATUS_ACTIVE, "name": user.display_name,
            "email": user.email, "local_email": user.login_email, "google_linked": bool(user.google_sub),
            "local_linked": bool(user.login_email), "profile_role": user.profile_role,
            "profile_status": user.profile_status,
            "created_at": utc_timestamp(user.created_at),
            "updated_at": utc_timestamp(user.updated_at),
            "last_login_at": utc_timestamp(user.last_login_at) if user.last_login_at else None}


def current_session(request: Request, db: Session, *, for_update: bool = False):
    """Find the active session from the request cookie."""
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        return None
    query = select(UserSession).where(
        UserSession.token_hash == digest(token), UserSession.expires_at > datetime.now(timezone.utc)
    )
    return db.scalar(query.with_for_update() if for_update else query)


def create_session(response: Response, db: Session, profile: UserProfile):
    """Create and persist a new profile session."""
    token = secrets.token_urlsafe(32)
    session = UserSession(token_hash=digest(token), profile_id=profile.id,
                          expires_at=datetime.now(timezone.utc) + timedelta(days=7),
                          game_state=profile.game_state,
                          game_state_revision=profile.game_state_revision or 0)
    db.add(session)
    response.set_cookie(COOKIE_NAME, token, max_age=604800, httponly=True, secure=COOKIE_SECURE, samesite="lax")
    return session


def ensure_session(request: Request, response: Response, db: Session):
    """Reuse or initialize the request's profile session."""
    session = current_session(request, db, for_update=True)
    if session:
        return session
    profile = UserProfile(profile_status=PROFILE_STATUS_PENDING)
    db.add(profile)
    db.flush()
    return create_session(response, db, profile)


def require_session(request: Request, db: Session):
    """Require an unexpired authenticated session."""
    session = current_session(request, db)
    if session is None:
        raise HTTPException(401, "A valid profile session is required")
    profile = db.get(UserProfile, session.profile_id)
    if profile is None:
        raise HTTPException(401, "Session profile is missing")
    if profile.profile_status in (PROFILE_STATUS_INACTIVE, PROFILE_STATUS_BANNED):
        raise HTTPException(403, "This account is not available")
    return session
