import secrets
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from google.auth.exceptions import GoogleAuthError
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token
from pydantic import BaseModel, Field
from sqlalchemy import Integer, cast, delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from backend.utils.accounts import check_password, hasher, normalize_email, verify_password
from backend.api_routers.common import COOKIE_NAME, COOKIE_SECURE, digest
from backend.api_routers.dependencies import (
    create_session,
    current_session,
    ensure_session,
    is_registered,
    profile_data,
    require_session,
)
from backend.utils.database import get_db
from backend.models.game_state_archive import GameStateArchive
from backend.models.city_map_progress import CityMapProgress
from backend.models.leaderboard_sharing import LeaderboardSharing
from backend.models.simulation_run import SimulationRun
from backend.models.user_profile import (
    PROFILE_STATUS_ACTIVE,
    PROFILE_STATUS_BANNED,
    PROFILE_STATUS_INACTIVE,
    UserProfile,
)
from backend.models.user_session import UserSession
from backend.utils import redis_utils
from backend.utils.redis_utils import RedisError
from backend.services.city_maps import selected_city_map
from backend.services.leaderboard import latest_shared_result, set_sharing, sharing_enabled


router = APIRouter()


def mark_authenticated(user: UserProfile) -> None:
    """Record a successful authentication and activate a pending profile."""
    if user.profile_status in (PROFILE_STATUS_INACTIVE, PROFILE_STATUS_BANNED):
        raise HTTPException(403, "This account is not available for sign-in")
    user.profile_status = PROFILE_STATUS_ACTIVE
    user.last_login_at = datetime.now(timezone.utc)


def throttle_auth(request: Request):
    """Rate-limit authentication attempts by client."""
    client = request.client.host if request.client else "unknown"
    key = digest(client)
    try:
        attempts = redis_utils.increment_auth_attempt(key)
    except RedisError as error:
        raise HTTPException(503, "Authentication rate limiting is unavailable") from error
    if attempts > redis_utils.AUTH_RATE_LIMIT:
        raise HTTPException(429, "Too many authentication attempts; try again later",
                            headers={"Retry-After": str(redis_utils.AUTH_RATE_WINDOW_SECONDS)})


def consume_csrf(request: Request, db: Session, token: str):
    """Consume the one-time CSRF token for an auth request."""
    session = current_session(request, db, for_update=True)
    if not session or not session.csrf_hash or not secrets.compare_digest(session.csrf_hash, digest(token)):
        raise HTTPException(403, "Invalid sign-in security token")
    session.csrf_hash = None
    db.commit()
    return session


def rotate_session(db: Session, response: Response, session: UserSession, user: UserProfile):
    """Rotate the session while transferring profile state when needed."""
    refreshed_session = db.get(UserSession, session.token_hash, with_for_update=True)
    if refreshed_session is None:
        raise HTTPException(409, "Session changed; please sign in again")
    session = refreshed_session
    profiles = {item.id: item for item in db.scalars(
        select(UserProfile).where(UserProfile.id.in_({session.profile_id, user.id}))
        .order_by(UserProfile.id).with_for_update().execution_options(populate_existing=True)
    )}
    source, target = profiles.get(session.profile_id), profiles.get(user.id)
    if source is None or target is None:
        raise HTTPException(500, "Session profile is missing")
    if source.id != target.id and not is_registered(source) and target.game_state is None and source.game_state:
        state = dict(source.game_state)
        state["lastRunId"] = None
        state["previousSimulationScore"] = None
        state["simulationAttemptCount"] = 0
        target.game_state = state
        target.game_state_revision = (target.game_state_revision or 0) + 1
    if source.id != target.id and not is_registered(source):
        source_progress = db.scalars(select(CityMapProgress).where(CityMapProgress.profile_id == source.id)).all()
        for item in source_progress:
            if db.get(CityMapProgress, (target.id, item.city_map_id)) is None and item.state:
                state = dict(item.state)
                state.update(lastRunId=None, previousSimulationScore=None, simulationAttemptCount=0)
                db.add(CityMapProgress(profile_id=target.id, city_map_id=item.city_map_id,
                                       state=state, revision=1))
    db.delete(session)
    db.flush()
    create_session(response, db, target)


class LocalLogin(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=256)
    csrfToken: str = Field(min_length=1, max_length=256)


class Registration(LocalLogin):
    name: str = Field(min_length=1, max_length=200)


class GoogleLogin(BaseModel):
    credential: str = Field(min_length=1, max_length=10000)
    csrfToken: str = Field(min_length=1, max_length=256)


class GoogleLink(GoogleLogin):
    confirmMerge: bool = False


class LocalLink(LocalLogin):
    confirmMerge: bool = False


class CsrfBody(BaseModel):
    csrfToken: str = Field(min_length=1, max_length=256)


class LeaderboardSharingRequest(CsrfBody):
    enabled: bool


def configured_google_client_id():
    """Read the configured Google client ID without breaking test overrides."""
    from backend.main import GOOGLE_CLIENT_ID

    return GOOGLE_CLIENT_ID


def verify_google(credential: str):
    """Verify a Google credential and its issuer."""
    google_client_id = configured_google_client_id()
    if not google_client_id:
        raise HTTPException(503, "Google sign-in is not configured")
    try:
        payload = id_token.verify_oauth2_token(credential, google_requests.Request(), google_client_id)
    except (ValueError, GoogleAuthError) as error:
        raise HTTPException(401, "Google sign-in could not be verified") from error
    if payload.get("iss") not in ("accounts.google.com", "https://accounts.google.com") or not payload.get("sub"):
        raise HTTPException(401, "Google account could not be verified")
    return payload


def merge_google_profile(db: Session, local: UserProfile, google: UserProfile):
    """Merge a Google profile and its history into a local profile."""
    profiles = {item.id: item for item in db.scalars(
        select(UserProfile).where(UserProfile.id.in_({local.id, google.id}))
        .order_by(UserProfile.id).with_for_update().execution_options(populate_existing=True)
    )}
    if local.id not in profiles or google.id not in profiles:
        raise HTTPException(409, "Account changed while linking")
    local, google = profiles[local.id], profiles[google.id]
    subject = google.google_sub
    if not subject or not local.login_email or (local.google_sub and local.google_sub != subject):
        raise HTTPException(409, "Account is already linked to another identity")
    if google.login_email and google.id != local.id:
        raise HTTPException(409, "Google account is already linked to another email account")
    if google.id != local.id:
        if local.game_state is None and google.game_state:
            local.game_state = google.game_state
            local.game_state_revision = (local.game_state_revision or 0) + 1
        elif google.game_state and google.game_state != local.game_state:
            db.add(GameStateArchive(profile_id=local.id, source="google-link", state=google.game_state))
        for item in db.scalars(select(CityMapProgress).where(CityMapProgress.profile_id == google.id)).all():
            target = db.get(CityMapProgress, (local.id, item.city_map_id))
            if target is None:
                db.add(CityMapProgress(profile_id=local.id, city_map_id=item.city_map_id,
                                       state=item.state, revision=item.revision))
            elif target.state is None and item.state:
                target.state = item.state
                target.revision += 1
            elif item.state and item.state != target.state:
                db.add(GameStateArchive(profile_id=local.id, city_map_id=item.city_map_id,
                                        source="google-link", state=item.state))
        db.execute(delete(CityMapProgress).where(CityMapProgress.profile_id == google.id))
        db.execute(update(GameStateArchive).where(GameStateArchive.profile_id == google.id).values(profile_id=local.id))
        google.google_sub = None
        db.flush()
        db.execute(update(SimulationRun).where(SimulationRun.profile_id == google.id).values(profile_id=local.id))
        db.execute(delete(UserSession).where(UserSession.profile_id == google.id))
        db.delete(google)
        db.flush()
    local.google_sub = subject


@router.get("/api/auth/config")
def auth_config():
    """Return frontend authentication configuration."""
    return {"googleClientId": configured_google_client_id(), "googleAuthEndpoint": "/api/auth/google"}


@router.get("/api/profile")
def profile(request: Request, response: Response, db: Session = Depends(get_db)):
    """Return the current profile and simulation summary."""
    session = ensure_session(request, response, db)
    user = db.get(UserProfile, session.profile_id)
    if user is None:
        raise HTTPException(500, "Session profile is missing")
    city_map, _ = selected_city_map(request, db)
    run_count, best = db.execute(select(
        func.count(SimulationRun.id),
        func.max(cast(SimulationRun.result["summary"]["score"].as_integer(), Integer))
    ).where(SimulationRun.profile_id == user.id,
            SimulationRun.city_map_id == (city_map.id if city_map else None))).one()
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return {**profile_data(user), "run_count": run_count, "best_score": best}


@router.get("/api/auth/csrf")
@router.get("/api/auth/google/csrf")
def csrf(request: Request, response: Response, db: Session = Depends(get_db)):
    """Issue a CSRF token for authentication requests."""
    session = ensure_session(request, response, db)
    token = secrets.token_urlsafe(32)
    session.csrf_hash = digest(token)
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return {"csrfToken": token}


@router.post("/api/auth/register")
def register(body: Registration, request: Request, response: Response, db: Session = Depends(get_db)):
    """Register the current guest profile with local credentials."""
    throttle_auth(request)
    session = consume_csrf(request, db, body.csrfToken)
    normalized = normalize_email(body.email)
    check_password(body.password)
    name = body.name.strip()
    if not name:
        raise HTTPException(422, "Name must not be empty")
    user = db.get(UserProfile, session.profile_id)
    if user is None:
        raise HTTPException(500, "Session profile is missing")
    if is_registered(user):
        raise HTTPException(409, "Sign out before registering a new account")
    if db.scalar(select(UserProfile.id).where(UserProfile.login_email == normalized)):
        raise HTTPException(409, "An account already uses this email")
    user.login_email, user.email, user.display_name = normalized, normalized, name
    user.password_hash = hasher.hash(body.password)
    mark_authenticated(user)
    try:
        rotate_session(db, response, session, user)
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(409, "An account already uses this email") from error
    response.headers["Cache-Control"] = "no-store"
    return profile_data(user)


@router.post("/api/auth/login")
def local_login(body: LocalLogin, request: Request, response: Response, db: Session = Depends(get_db)):
    """Authenticate a local account and rotate its session."""
    throttle_auth(request)
    session = consume_csrf(request, db, body.csrfToken)
    normalized = normalize_email(body.email)
    user = db.scalar(select(UserProfile).where(UserProfile.login_email == normalized))
    if not verify_password(body.password, user.password_hash if user else None) or user is None:
        raise HTTPException(401, "Invalid email or password")
    mark_authenticated(user)
    if user.password_hash and hasher.check_needs_rehash(user.password_hash):
        user.password_hash = hasher.hash(body.password)
    rotate_session(db, response, session, user)
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return profile_data(user)


@router.get("/api/leaderboard")
def leaderboard(request: Request, response: Response, page: int = Query(default=1, ge=1, le=1000000),
                db: Session = Depends(get_db)):
    """Return ranked scores for registered profiles."""
    session = require_session(request, db)
    user = db.get(UserProfile, session.profile_id)
    if user is None or not is_registered(user):
        raise HTTPException(403, "Sign in to view the leaderboard")
    city_map, _ = selected_city_map(request, db)
    map_id = city_map.id if city_map else None
    score = cast(SimulationRun.result["summary"]["score"].as_integer(), Integer)
    rows = db.execute(select(UserProfile.id, UserProfile.display_name, func.max(score).label("best_score"))
                      .join(SimulationRun, SimulationRun.profile_id == UserProfile.id)
                      .where(or_(UserProfile.google_sub.is_not(None), UserProfile.login_email.is_not(None)),
                             SimulationRun.city_map_id == map_id)
                      .group_by(UserProfile.id, UserProfile.display_name)
                      .order_by(func.max(score).desc(), UserProfile.id)
                      .offset((page - 1) * 10).limit(10)).all()
    total = db.scalar(select(func.count()).select_from(UserProfile).where(
        or_(UserProfile.google_sub.is_not(None), UserProfile.login_email.is_not(None))))
    ranked = db.scalar(select(func.count(func.distinct(SimulationRun.profile_id))).select_from(SimulationRun)
                       .join(UserProfile, SimulationRun.profile_id == UserProfile.id)
                       .where(or_(UserProfile.google_sub.is_not(None), UserProfile.login_email.is_not(None)),
                              SimulationRun.city_map_id == map_id))
    shared_ids = set(db.scalars(select(LeaderboardSharing.profile_id).where(
        LeaderboardSharing.enabled.is_(True),
        LeaderboardSharing.profile_id.in_([row.id for row in rows]),
    )))
    shared_runs = {}
    if shared_ids:
        latest_id = (
            select(SimulationRun.id)
            .where(SimulationRun.profile_id == UserProfile.id, SimulationRun.city_map_id == map_id)
            .order_by(SimulationRun.created_at.desc(), SimulationRun.id.desc())
            .limit(1).correlate(UserProfile).scalar_subquery()
        )
        shared_runs = {
            profile_id: run_id
            for profile_id, run_id in db.execute(select(UserProfile.id, latest_id).where(
                UserProfile.id.in_(shared_ids), UserProfile.profile_status == PROFILE_STATUS_ACTIVE,
            ))
        }
    response.headers["Cache-Control"] = "no-store"
    return {"total_profiles": total, "total_ranked": ranked, "page": page, "page_size": 10,
            "sharing_enabled": sharing_enabled(db, user.id),
            "players": [{"name": name or "Player", "score": best, "is_you": profile_id == user.id,
                         "result_id": shared_runs.get(profile_id)}
                        for profile_id, name, best in rows]}


@router.post("/api/leaderboard/sharing")
def update_leaderboard_sharing(
    body: LeaderboardSharingRequest, request: Request, response: Response, db: Session = Depends(get_db),
):
    """Enable or withdraw the current registered player's result sharing."""
    session = require_session(request, db)
    user = db.get(UserProfile, session.profile_id)
    if user is None or not is_registered(user):
        raise HTTPException(403, "Sign in to share a result")
    consume_csrf(request, db, body.csrfToken)
    set_sharing(db, user.id, body.enabled)
    response.headers["Cache-Control"] = "no-store"
    return {"sharing_enabled": body.enabled}


@router.get("/api/leaderboard/results/{run_id}")
def shared_leaderboard_result(
    run_id: str, request: Request, response: Response, db: Session = Depends(get_db),
):
    """Return a consented, limited latest result for the selected map."""
    session = require_session(request, db)
    user = db.get(UserProfile, session.profile_id)
    if user is None or not is_registered(user):
        raise HTTPException(403, "Sign in to view the leaderboard")
    city_map, _ = selected_city_map(request, db)
    result = latest_shared_result(db, run_id, city_map.id if city_map else None)
    response.headers["Cache-Control"] = "no-store"
    return result


@router.post("/api/auth/google")
def google_login(body: GoogleLogin, request: Request, response: Response, db: Session = Depends(get_db)):
    """Authenticate a profile with a verified Google credential."""
    throttle_auth(request)
    session = consume_csrf(request, db, body.csrfToken)
    payload = verify_google(body.credential)
    user = db.scalar(select(UserProfile).where(UserProfile.google_sub == payload["sub"]))
    if user is None:
        user = db.get(UserProfile, session.profile_id)
        if user is None:
            raise HTTPException(500, "Session profile is missing")
        if is_registered(user):
            user = UserProfile()
            db.add(user)
        user.google_sub = payload["sub"]
    if not user.login_email:
        user.display_name = payload.get("name") or "Google user"
        user.email = payload.get("email") if payload.get("email_verified") else None
    mark_authenticated(user)
    db.flush()
    rotate_session(db, response, session, user)
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return {"authenticated": True, "user": {
        "id": user.id, "name": user.display_name, "email": user.email,
        "profile_role": user.profile_role, "profile_status": user.profile_status,
        "created_at": user.created_at, "updated_at": user.updated_at,
        "last_login_at": user.last_login_at,
    }}


@router.post("/api/auth/link/google")
def link_google(body: GoogleLink, request: Request, response: Response, db: Session = Depends(get_db)):
    """Link a Google identity to the current local profile."""
    throttle_auth(request)
    session = consume_csrf(request, db, body.csrfToken)
    session = db.get(UserSession, session.token_hash, with_for_update=True)
    if session is None:
        raise HTTPException(409, "Session changed; please sign in again")
    local = db.get(UserProfile, session.profile_id)
    if local is None or not local.login_email:
        raise HTTPException(403, "Sign in with email before linking Google")
    payload = verify_google(body.credential)
    google = db.scalar(select(UserProfile).where(UserProfile.google_sub == payload["sub"]))
    if google and google.id != local.id:
        if not body.confirmMerge:
            raise HTTPException(409, "Confirm merging the Google profile and its simulation history")
        merge_google_profile(db, local, google)
    elif local.google_sub and local.google_sub != payload["sub"]:
        raise HTTPException(409, "Account is already linked to another Google identity")
    else:
        local.google_sub = payload["sub"]
    mark_authenticated(local)
    try:
        rotate_session(db, response, session, local)
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(409, "Google account was linked concurrently") from error
    response.headers["Cache-Control"] = "no-store"
    return profile_data(local)


@router.post("/api/auth/link/local")
def link_local(body: LocalLink, request: Request, response: Response, db: Session = Depends(get_db)):
    """Link local credentials to the current Google profile."""
    throttle_auth(request)
    session = consume_csrf(request, db, body.csrfToken)
    session = db.get(UserSession, session.token_hash, with_for_update=True)
    if session is None:
        raise HTTPException(409, "Session changed; please sign in again")
    google = db.get(UserProfile, session.profile_id)
    if google is None or not google.google_sub:
        raise HTTPException(403, "Sign in with Google before linking an email account")
    normalized = normalize_email(body.email)
    local = db.scalar(select(UserProfile).where(UserProfile.login_email == normalized))
    if not verify_password(body.password, local.password_hash if local else None) or local is None:
        raise HTTPException(401, "Invalid email or password")
    if google.id != local.id and not body.confirmMerge:
        raise HTTPException(409, "Confirm merging the profiles and their simulation history")
    merge_google_profile(db, local, google)
    mark_authenticated(local)
    if google.id == local.id:
        rotate_session(db, response, session, local)
    else:
        create_session(response, db, local)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(409, "Account was linked concurrently") from error
    response.headers["Cache-Control"] = "no-store"
    return profile_data(local)


@router.post("/api/auth/logout")
def logout(body: CsrfBody, request: Request, response: Response, db: Session = Depends(get_db)):
    """End the current authenticated session."""
    session = consume_csrf(request, db, body.csrfToken)
    db.delete(session)
    db.commit()
    response.delete_cookie(COOKIE_NAME, httponly=True, secure=COOKIE_SECURE, samesite="lax")
    return {"ok": True}
