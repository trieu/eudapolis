import hashlib
import json
import os
import re
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.staticfiles import StaticFiles
from google.auth.exceptions import GoogleAuthError
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.database import SessionLocal, engine, get_db
from backend.models import Base, Building, Lesson, UserProfile, UserSession
from backend.seed import seed_database
from backend.simulation import CityInput, CitySimulation

ROOT = Path(__file__).resolve().parent.parent
LOCALES = ROOT / "data" / "locales"
COOKIE_NAME = "eudapolis_session"
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        seed_database(db)
    yield


app = FastAPI(title="Eudapolis API", lifespan=lifespan)


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def current_session(request: Request, db: Session):
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        return None
    return db.scalar(select(UserSession).where(
        UserSession.token_hash == digest(token), UserSession.expires_at > datetime.now(timezone.utc)
    ))


def create_session(response: Response, db: Session, profile: UserProfile):
    token = secrets.token_urlsafe(32)
    db.add(UserSession(token_hash=digest(token), profile_id=profile.id,
                       expires_at=datetime.now(timezone.utc) + timedelta(days=7)))
    response.set_cookie(COOKIE_NAME, token, max_age=604800, httponly=True, secure=COOKIE_SECURE, samesite="lax")


def ensure_session(request: Request, response: Response, db: Session):
    session = current_session(request, db)
    if session:
        return session
    profile = UserProfile()
    db.add(profile)
    db.flush()
    create_session(response, db, profile)
    db.flush()
    return db.scalar(select(UserSession).where(UserSession.profile_id == profile.id))


@app.get("/api/languages")
def languages():
    result = []
    for path in sorted(LOCALES.glob("*.json")):
        if re.fullmatch(r"[a-z]{2}(?:-[A-Z]{2})?", path.stem):
            locale = json.loads(path.read_text(encoding="utf-8"))
            if locale["language"]["code"] != path.stem:
                raise HTTPException(500, "Language metadata does not match its filename")
            result.append(locale["language"])
    return result


@app.get("/api/content")
def content(language: str, db: Session = Depends(get_db)):
    if not re.fullmatch(r"[a-z]{2}(?:-[A-Z]{2})?", language):
        raise HTTPException(400, "Invalid language code")
    path = LOCALES / f"{language}.json"
    if not path.is_file():
        raise HTTPException(404, "Language not found")
    locale = json.loads(path.read_text(encoding="utf-8"))
    buildings = list(db.scalars(select(Building).where(Building.language_code == language).order_by(Building.id)))
    lessons = list(db.scalars(select(Lesson).where(Lesson.language_code == language).order_by(Lesson.sort_order)))
    if not buildings or not lessons:
        raise HTTPException(503, "Game content is not available for this language")
    return {**locale, "buildings": {b.key: {**b.metadata_json, "name": b.name} for b in buildings},
            "lessons": [{**lesson.metadata_json, "id": lesson.key, "title": lesson.title,
                         "difficulty": lesson.difficulty} for lesson in lessons]}


@app.post("/api/simulation/metrics")
def metrics(city: CityInput, db: Session = Depends(get_db)):
    return CitySimulation(db, city).metrics()


@app.post("/api/simulation/run")
def simulation(city: CityInput, db: Session = Depends(get_db)):
    engine = CitySimulation(db, city)
    timeline = engine.timeline()
    return {"rule_id": engine.rule.id, "rule_version": engine.rule.version,
            "timeline": timeline, "summary": engine.summary(timeline),
            "forecast": {"model_id": engine.forecaster.model_id, "sha256": engine.forecaster.sha256,
                         "data_kind": "synthetic", "steps": engine.forecasts} if engine.forecaster else None}


@app.get("/api/auth/config")
def auth_config():
    return {"googleClientId": GOOGLE_CLIENT_ID, "googleAuthEndpoint": "/api/auth/google"}


@app.get("/api/profile")
def profile(request: Request, response: Response, db: Session = Depends(get_db)):
    session = ensure_session(request, response, db)
    user = db.get(UserProfile, session.profile_id)
    db.commit()
    return {"id": user.id, "authenticated": bool(user.google_sub), "name": user.display_name}


@app.get("/api/auth/google/csrf")
def csrf(request: Request, response: Response, db: Session = Depends(get_db)):
    session = ensure_session(request, response, db)
    token = secrets.token_urlsafe(32)
    session.csrf_hash = digest(token)
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return {"csrfToken": token}


class GoogleLogin(BaseModel):
    credential: str = Field(min_length=1, max_length=10000)
    csrfToken: str = Field(min_length=1, max_length=256)


@app.post("/api/auth/google")
def google_login(body: GoogleLogin, request: Request, response: Response, db: Session = Depends(get_db)):
    session = current_session(request, db)
    if not session or not session.csrf_hash or not secrets.compare_digest(session.csrf_hash, digest(body.csrfToken)):
        raise HTTPException(403, "Invalid sign-in security token")
    session.csrf_hash = None
    db.commit()
    if not GOOGLE_CLIENT_ID:
        raise HTTPException(503, "Google sign-in is not configured")
    try:
        payload = id_token.verify_oauth2_token(body.credential, google_requests.Request(), GOOGLE_CLIENT_ID)
    except (ValueError, GoogleAuthError):
        raise HTTPException(401, "Google sign-in could not be verified")
    if payload.get("iss") not in ("accounts.google.com", "https://accounts.google.com") or not payload.get("sub"):
        raise HTTPException(401, "Google account could not be verified")
    user = db.scalar(select(UserProfile).where(UserProfile.google_sub == payload["sub"]))
    if user is None:
        user = db.get(UserProfile, session.profile_id)
        if user.google_sub:
            user = UserProfile()
            db.add(user)
        user.google_sub = payload["sub"]
    user.display_name = payload.get("name") or "Google user"
    user.email = payload.get("email") if payload.get("email_verified") else None
    db.flush()
    db.delete(session)
    create_session(response, db, user)
    db.commit()
    return {"authenticated": True, "user": {"id": user.id, "name": user.display_name, "email": user.email}}


@app.post("/api/auth/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    session = current_session(request, db)
    if session:
        db.delete(session)
        db.commit()
    response.delete_cookie(COOKIE_NAME, httponly=True, secure=COOKIE_SECURE, samesite="lax")
    return {"ok": True}


app.mount("/", StaticFiles(directory=ROOT / "public", html=True), name="frontend")
