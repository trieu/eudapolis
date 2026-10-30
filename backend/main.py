import hashlib
import json
import os
import re
import secrets
import threading
import time
from collections import OrderedDict
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.staticfiles import StaticFiles
from google.auth.exceptions import GoogleAuthError
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token
from pydantic import BaseModel, Field
from sqlalchemy import Integer, cast, delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.database import engine, get_db
from backend.accounts import check_password, hasher, normalize_email, verify_password
from backend.game_state import GameStateUpdate
from backend.models.base import Base
from backend.models.building import Building
from backend.models.game_state_archive import GameStateArchive
from backend.models.lesson import Lesson
from backend.models.simulation_run import SimulationRun
from backend.models.user_profile import UserProfile
from backend.models.user_session import UserSession
from backend.simulation import (
    CONTENT_UNAVAILABLE_DETAIL,
    RIVER,
    CityInput,
    CitySimulation,
)

ROOT = Path(__file__).resolve().parent.parent
LOCALES = ROOT / "data" / "locales"
COOKIE_NAME = "eudapolis_session"
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")
_auth_attempts = OrderedDict()
_auth_lock = threading.Lock()


def throttle_auth(request: Request):
    client = request.client.host if request.client else "unknown"
    key = digest(client)
    now = time.monotonic()
    with _auth_lock:
        for item, attempts in list(_auth_attempts.items()):
            if not attempts or now - attempts[-1] >= 300:
                del _auth_attempts[item]
        attempts = [stamp for stamp in _auth_attempts.get(key, []) if now - stamp < 300]
        if len(attempts) >= 20:
            raise HTTPException(429, "Too many authentication attempts; try again later",
                                headers={"Retry-After": "300"})
        attempts.append(now)
        _auth_attempts[key] = attempts
        _auth_attempts.move_to_end(key)
        if len(_auth_attempts) > 10000:
            _auth_attempts.popitem(last=False)


def is_registered(user: UserProfile):
    return bool(user.google_sub or user.login_email)


def profile_data(user: UserProfile):
    return {"id": user.id, "authenticated": is_registered(user), "name": user.display_name,
            "email": user.email, "local_email": user.login_email, "google_linked": bool(user.google_sub),
            "local_linked": bool(user.login_email), "created_at": utc_timestamp(user.created_at)}


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="Eudapolis API", lifespan=lifespan)


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def utc_timestamp(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def current_session(request: Request, db: Session, *, for_update: bool = False):
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        return None
    query = select(UserSession).where(
        UserSession.token_hash == digest(token), UserSession.expires_at > datetime.now(timezone.utc)
    )
    return db.scalar(query.with_for_update() if for_update else query)


def create_session(response: Response, db: Session, profile: UserProfile):
    token = secrets.token_urlsafe(32)
    session = UserSession(token_hash=digest(token), profile_id=profile.id,
                          expires_at=datetime.now(timezone.utc) + timedelta(days=7),
                          game_state=profile.game_state,
                          game_state_revision=profile.game_state_revision or 0)
    db.add(session)
    response.set_cookie(COOKIE_NAME, token, max_age=604800, httponly=True, secure=COOKIE_SECURE, samesite="lax")
    return session


def ensure_session(request: Request, response: Response, db: Session):
    session = current_session(request, db, for_update=True)
    if session:
        return session
    profile = UserProfile()
    db.add(profile)
    db.flush()
    return create_session(response, db, profile)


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
    lesson_query = select(Lesson).where(
        Lesson.language_code == language,
        Lesson.status == "published",
    )
    if language != "en":
        english_keys = select(Lesson.key).where(
            Lesson.language_code == "en",
            Lesson.status == "published",
        )
        lesson_query = lesson_query.where(Lesson.key.in_(english_keys))
    lessons = list(db.scalars(lesson_query.order_by(Lesson.sort_order)))
    if not buildings or not lessons:
        raise HTTPException(503, CONTENT_UNAVAILABLE_DETAIL)
    lesson_indexes = {lesson.sort_order: index for index, lesson in enumerate(lessons)}
    return {**locale, "buildings": {
                b.key: {**b.metadata_json, "name": b.name,
                        "unlockLesson": (lesson_indexes.get(b.metadata_json["unlockLesson"], -2)
                                         if b.metadata_json["unlockLesson"] >= 0 else -1)}
                for b in buildings},
            "lessons": [{**lesson.content_json, "id": lesson.key, "title": lesson.title,
                         "difficulty": lesson.difficulty} for lesson in lessons]}


class LessonAnswer(BaseModel):
    language_code: str = Field(min_length=2, max_length=16)
    question_id: str = Field(min_length=1, max_length=120)
    option_id: str = Field(min_length=1, max_length=10)


@app.post("/api/lessons/{lesson_key}/answer")
def answer_lesson_question(
    lesson_key: str,
    body: LessonAnswer,
    db: Session = Depends(get_db),
):
    if not re.fullmatch(r"[a-z]{2}(?:-[A-Z]{2})?", body.language_code):
        raise HTTPException(400, "Invalid language code")
    lesson = db.scalar(select(Lesson).where(
        Lesson.key == lesson_key,
        Lesson.language_code == body.language_code,
        Lesson.status == "published",
    ))
    if lesson is None:
        raise HTTPException(404, "Lesson not found")

    content_questions = lesson.content_json.get("questions")
    answer_questions = lesson.answer_key_json.get("questions")
    if not isinstance(content_questions, list) or not isinstance(answer_questions, list):
        raise HTTPException(500, "Lesson question data is invalid")

    question = next(
        (item for item in content_questions
         if isinstance(item, dict) and item.get("id") == body.question_id),
        None,
    )
    answer = next(
        (item for item in answer_questions
         if isinstance(item, dict) and item.get("id") == body.question_id),
        None,
    )
    if question is None or answer is None:
        raise HTTPException(422, "Question does not belong to this lesson")

    options = question.get("options")
    correct_option_id = answer.get("correct_option_id")
    feedback = answer.get("option_feedback")
    points = answer.get("correct_answer_score")
    if (
        not isinstance(options, list)
        or not isinstance(correct_option_id, str)
        or not isinstance(feedback, dict)
        or not isinstance(points, int)
        or isinstance(points, bool)
        or points < 0
    ):
        raise HTTPException(500, "Lesson answer data is invalid")
    option_ids = {
        option.get("id")
        for option in options
        if isinstance(option, dict) and isinstance(option.get("id"), str)
    }
    if correct_option_id not in option_ids or body.option_id not in option_ids:
        raise HTTPException(422, "Option does not belong to this question")
    option_feedback = feedback.get(body.option_id)
    if not isinstance(option_feedback, str):
        raise HTTPException(500, "Lesson feedback data is invalid")

    is_correct = body.option_id == correct_option_id
    return {
        "is_correct": is_correct,
        "points": points if is_correct else 0,
        "correct_option_id": correct_option_id,
        "feedback": option_feedback,
    }


@app.post("/api/simulation/metrics")
def metrics(city: CityInput, db: Session = Depends(get_db)):
    return CitySimulation(db, city).metrics()


@app.post("/api/simulation/run")
def simulation(city: CityInput, request: Request, response: Response, db: Session = Depends(get_db)):
    engine = CitySimulation(db, city)
    timeline = engine.timeline()
    result = {"rule_id": engine.rule.id, "rule_version": engine.rule.version,
              "initial_metrics": engine.metrics(), "timeline": timeline, "summary": engine.summary(timeline),
              "forecast": {"model_id": engine.forecaster.model_id, "sha256": engine.forecaster.sha256,
                           "data_kind": "synthetic", "steps": engine.forecasts} if engine.forecaster else None}
    session = ensure_session(request, response, db)
    run = SimulationRun(profile_id=session.profile_id, rule_id=engine.rule.id,
                        rule_version=engine.rule.version, city_input=city.model_dump(), result=result)
    db.add(run)
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return {"run_id": run.id, "created_at": utc_timestamp(run.created_at), **result}


def require_session(request: Request, db: Session):
    session = current_session(request, db)
    if session is None:
        raise HTTPException(401, "A valid profile session is required")
    return session


@app.get("/api/game-state")
def read_game_state(request: Request, response: Response, db: Session = Depends(get_db)):
    session = require_session(request, db)
    user = db.get(UserProfile, session.profile_id)
    if user is None:
        raise HTTPException(500, "Session profile is missing")
    response.headers["Cache-Control"] = "no-store"
    return {"profile_id": user.id, "revision": user.game_state_revision, "state": user.game_state}


@app.put("/api/game-state")
def save_game_state(body: GameStateUpdate, request: Request, response: Response, db: Session = Depends(get_db)):
    session = current_session(request, db, for_update=True)
    if session is None:
        raise HTTPException(401, "A valid profile session is required")
    user = db.get(UserProfile, session.profile_id, with_for_update=True)
    if user is None:
        raise HTTPException(500, "Session profile is missing")
    if user.game_state_revision != body.revision:
        raise HTTPException(409, "Game progress changed in another session")
    data = body.state.model_dump()
    buildings = {item.key: item for item in db.scalars(select(Building).where(Building.language_code == "en"))}
    lesson_ids = set(data["mastery"]) | set(data["drafts"]) | {note["lessonId"] for note in data["notes"]}
    if data["currentLesson"]:
        lesson_ids.add(data["currentLesson"])
    if data["quiz"]:
        lesson_ids.add(data["quiz"]["lessonId"])
    if data["quizResult"]:
        lesson_ids.add(data["quizResult"]["lessonId"])
    used_buildings = {item["type"] for item in data["placements"]}
    if data["selectedBuilding"] != "erase":
        used_buildings.add(data["selectedBuilding"])
    if not used_buildings.issubset(buildings):
        raise HTTPException(422, "Game state references an unknown building")
    unlock_orders = {buildings[key].metadata_json["unlockLesson"] for key in used_buildings}
    lessons = {item.key: item for item in db.scalars(select(Lesson).where(
        Lesson.language_code == "en",
        Lesson.status == "published",
        or_(Lesson.key.in_(lesson_ids), Lesson.sort_order.in_(unlock_orders))
    ))}
    if not lesson_ids.issubset(lessons):
        raise HTTPException(422, "Game state references an unknown lesson")
    if data["selectedBuilding"] != "erase" and data["selectedBuilding"] not in buildings:
        raise HTTPException(422, "Game state references an unknown building")
    lessons_by_order = {item.sort_order: item.key for item in lessons.values()}

    def building_unlocked(key):
        lesson_order = buildings[key].metadata_json["unlockLesson"]
        if lesson_order < 0:
            return True
        lesson_key = lessons_by_order.get(lesson_order)
        return lesson_key is not None and data["mastery"].get(lesson_key, -1) >= 3

    if data["selectedBuilding"] != "erase" and not building_unlocked(data["selectedBuilding"]):
        raise HTTPException(422, "Selected building is locked")
    occupied = set()
    for item in data["placements"]:
        point = (item["x"], item["y"])
        if (point in occupied or item["type"] not in buildings or
                ((item["x"] == RIVER[item["y"]]) != (item["type"] == "bridge"))):
            raise HTTPException(422, "Invalid building placement in game state")
        if not building_unlocked(item["type"]):
            raise HTTPException(422, "Game state contains a locked building")
        occupied.add(point)
    if data["quiz"]:
        quiz = data["quiz"]
        questions = lessons[quiz["lessonId"]].content_json["questions"]
        if quiz["question"] >= len(questions) or (quiz["locked"] and (
            quiz["selectedOption"] is None or quiz["selectedOption"] >= len(questions[quiz["question"]]["options"])
        )):
            raise HTTPException(422, "Invalid quiz state")
    if data["quizResult"] and any(key not in buildings for key in data["quizResult"]["unlockedBuildings"]):
        raise HTTPException(422, "Invalid unlocked building")
    if data["lastRunId"] and not db.scalar(select(SimulationRun.id).where(
        SimulationRun.id == data["lastRunId"], SimulationRun.profile_id == user.id
    )):
        raise HTTPException(422, "Simulation run does not belong to this profile")
    user.game_state = data
    user.game_state_revision += 1
    session.game_state = data
    session.game_state_revision = user.game_state_revision
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return {"profile_id": user.id, "revision": user.game_state_revision}


@app.get("/api/game-state/archives")
def game_state_archives(request: Request, response: Response, db: Session = Depends(get_db)):
    session = require_session(request, db)
    archives = db.scalars(select(GameStateArchive).where(GameStateArchive.profile_id == session.profile_id)
                          .order_by(GameStateArchive.created_at.desc(), GameStateArchive.id.desc()).limit(100)).all()
    response.headers["Cache-Control"] = "no-store"
    return {"items": [{"id": item.id, "source": item.source, "state": item.state,
                       "created_at": utc_timestamp(item.created_at)} for item in archives]}


@app.get("/api/simulation/runs")
def simulation_runs(request: Request, response: Response, page: int = Query(default=1, ge=1, le=1000000),
                    db: Session = Depends(get_db)):
    session = require_session(request, db)
    page_size = 10
    total = db.scalar(select(func.count()).select_from(SimulationRun).where(
        SimulationRun.profile_id == session.profile_id
    ))
    runs = db.scalars(select(SimulationRun).where(SimulationRun.profile_id == session.profile_id)
                      .order_by(SimulationRun.created_at.desc(), SimulationRun.id.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    response.headers["Cache-Control"] = "no-store"
    return {"page": page, "page_size": page_size, "total": total,
            "items": [{"id": run.id, "created_at": utc_timestamp(run.created_at), "rule_id": run.rule_id,
                       "rule_version": run.rule_version, "summary": run.result["summary"],
                       "final": run.result["timeline"][-1]} for run in runs]}


@app.get("/api/simulation/runs/{run_id}")
def simulation_run_detail(run_id: str, request: Request, response: Response, db: Session = Depends(get_db)):
    session = require_session(request, db)
    run = db.scalar(select(SimulationRun).where(SimulationRun.id == run_id,
                                                SimulationRun.profile_id == session.profile_id))
    if run is None:
        raise HTTPException(404, "Simulation run not found")
    response.headers["Cache-Control"] = "no-store"
    return {"id": run.id, "created_at": utc_timestamp(run.created_at), "city_input": run.city_input, **run.result}


@app.get("/api/auth/config")
def auth_config():
    return {"googleClientId": GOOGLE_CLIENT_ID, "googleAuthEndpoint": "/api/auth/google"}


@app.get("/api/profile")
def profile(request: Request, response: Response, db: Session = Depends(get_db)):
    session = ensure_session(request, response, db)
    user = db.get(UserProfile, session.profile_id)
    if user is None:
        raise HTTPException(500, "Session profile is missing")
    run_count, best = db.execute(select(
        func.count(SimulationRun.id),
        func.max(cast(SimulationRun.result["summary"]["score"].as_integer(), Integer))
    ).where(SimulationRun.profile_id == user.id)).one()
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return {**profile_data(user), "run_count": run_count, "best_score": best}


@app.get("/api/auth/csrf")
@app.get("/api/auth/google/csrf")
def csrf(request: Request, response: Response, db: Session = Depends(get_db)):
    session = ensure_session(request, response, db)
    token = secrets.token_urlsafe(32)
    session.csrf_hash = digest(token)
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return {"csrfToken": token}


def consume_csrf(request: Request, db: Session, token: str):
    session = current_session(request, db, for_update=True)
    if not session or not session.csrf_hash or not secrets.compare_digest(session.csrf_hash, digest(token)):
        raise HTTPException(403, "Invalid sign-in security token")
    session.csrf_hash = None
    db.commit()
    return session


def rotate_session(db: Session, response: Response, session: UserSession, user: UserProfile):
    session = db.get(UserSession, session.token_hash, with_for_update=True)
    if session is None:
        raise HTTPException(409, "Session changed; please sign in again")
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
    db.delete(session)
    db.flush()
    create_session(response, db, target)


class LocalLogin(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=256)
    csrfToken: str = Field(min_length=1, max_length=256)


class Registration(LocalLogin):
    name: str = Field(min_length=1, max_length=200)


@app.post("/api/auth/register")
def register(body: Registration, request: Request, response: Response, db: Session = Depends(get_db)):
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
    try:
        rotate_session(db, response, session, user)
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(409, "An account already uses this email") from error
    response.headers["Cache-Control"] = "no-store"
    return profile_data(user)


@app.post("/api/auth/login")
def local_login(body: LocalLogin, request: Request, response: Response, db: Session = Depends(get_db)):
    throttle_auth(request)
    session = consume_csrf(request, db, body.csrfToken)
    normalized = normalize_email(body.email)
    user = db.scalar(select(UserProfile).where(UserProfile.login_email == normalized))
    if not verify_password(body.password, user.password_hash if user else None) or user is None:
        raise HTTPException(401, "Invalid email or password")
    if user.password_hash and hasher.check_needs_rehash(user.password_hash):
        user.password_hash = hasher.hash(body.password)
    rotate_session(db, response, session, user)
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return profile_data(user)


@app.get("/api/leaderboard")
def leaderboard(request: Request, response: Response, page: int = Query(default=1, ge=1, le=1000000),
                db: Session = Depends(get_db)):
    session = require_session(request, db)
    user = db.get(UserProfile, session.profile_id)
    if user is None or not is_registered(user):
        raise HTTPException(403, "Sign in to view the leaderboard")
    score = cast(SimulationRun.result["summary"]["score"].as_integer(), Integer)
    rows = db.execute(select(UserProfile.id, UserProfile.display_name, func.max(score).label("best_score"))
                      .join(SimulationRun, SimulationRun.profile_id == UserProfile.id)
                      .where(or_(UserProfile.google_sub.is_not(None), UserProfile.login_email.is_not(None)))
                      .group_by(UserProfile.id, UserProfile.display_name)
                      .order_by(func.max(score).desc(), UserProfile.id)
                      .offset((page - 1) * 10).limit(10)).all()
    total = db.scalar(select(func.count()).select_from(UserProfile).where(
        or_(UserProfile.google_sub.is_not(None), UserProfile.login_email.is_not(None))))
    ranked = db.scalar(select(func.count(func.distinct(SimulationRun.profile_id))).select_from(SimulationRun)
                       .join(UserProfile, SimulationRun.profile_id == UserProfile.id)
                       .where(or_(UserProfile.google_sub.is_not(None), UserProfile.login_email.is_not(None))))
    response.headers["Cache-Control"] = "no-store"
    return {"total_profiles": total, "total_ranked": ranked, "page": page, "page_size": 10,
            "players": [{"name": name or "Player", "score": best, "is_you": profile_id == user.id}
                        for profile_id, name, best in rows]}


class GoogleLogin(BaseModel):
    credential: str = Field(min_length=1, max_length=10000)
    csrfToken: str = Field(min_length=1, max_length=256)


def verify_google(credential: str):
    if not GOOGLE_CLIENT_ID:
        raise HTTPException(503, "Google sign-in is not configured")
    try:
        payload = id_token.verify_oauth2_token(credential, google_requests.Request(), GOOGLE_CLIENT_ID)
    except (ValueError, GoogleAuthError) as error:
        raise HTTPException(401, "Google sign-in could not be verified") from error
    if payload.get("iss") not in ("accounts.google.com", "https://accounts.google.com") or not payload.get("sub"):
        raise HTTPException(401, "Google account could not be verified")
    return payload


@app.post("/api/auth/google")
def google_login(body: GoogleLogin, request: Request, response: Response, db: Session = Depends(get_db)):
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
    db.flush()
    rotate_session(db, response, session, user)
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return {"authenticated": True, "user": {"id": user.id, "name": user.display_name, "email": user.email}}


class GoogleLink(GoogleLogin):
    confirmMerge: bool = False


class LocalLink(LocalLogin):
    confirmMerge: bool = False


def merge_google_profile(db: Session, local: UserProfile, google: UserProfile):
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
        db.execute(update(GameStateArchive).where(GameStateArchive.profile_id == google.id).values(profile_id=local.id))
        google.google_sub = None
        db.flush()
        db.execute(update(SimulationRun).where(SimulationRun.profile_id == google.id).values(profile_id=local.id))
        db.execute(delete(UserSession).where(UserSession.profile_id == google.id))
        db.delete(google)
        db.flush()
    local.google_sub = subject


@app.post("/api/auth/link/google")
def link_google(body: GoogleLink, request: Request, response: Response, db: Session = Depends(get_db)):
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
    try:
        rotate_session(db, response, session, local)
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(409, "Google account was linked concurrently") from error
    response.headers["Cache-Control"] = "no-store"
    return profile_data(local)


@app.post("/api/auth/link/local")
def link_local(body: LocalLink, request: Request, response: Response, db: Session = Depends(get_db)):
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


class CsrfBody(BaseModel):
    csrfToken: str = Field(min_length=1, max_length=256)


@app.post("/api/auth/logout")
def logout(body: CsrfBody, request: Request, response: Response, db: Session = Depends(get_db)):
    session = consume_csrf(request, db, body.csrfToken)
    db.delete(session)
    db.commit()
    response.delete_cookie(COOKIE_NAME, httponly=True, secure=COOKIE_SECURE, samesite="lax")
    return {"ok": True}


app.mount("/", StaticFiles(directory=ROOT / "public", html=True), name="frontend")
