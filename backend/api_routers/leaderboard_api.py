"""Leaderboard ranking and consent-based sharing endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy.orm import Session

from backend.api_routers.auth_api import CsrfBody, consume_csrf
from backend.api_routers.dependencies_api import is_registered, require_session
from backend.models.user_profile import UserProfile
from backend.services.leaderboard import leaderboard_page, set_sharing, shared_player_results
from backend.utils.database import get_db


router = APIRouter()


class LeaderboardSharingRequest(CsrfBody):
    """Request to change the current player's leaderboard sharing preference."""

    enabled: bool


@router.get("/api/leaderboard")
def leaderboard(request: Request, response: Response, page: int = Query(default=1, ge=1, le=1000000),
                db: Session = Depends(get_db)):
    """Return registered players ranked by total best scores across maps."""
    session = require_session(request, db)
    user = db.get(UserProfile, session.profile_id)
    if user is None or not is_registered(user):
        raise HTTPException(403, "Sign in to view the leaderboard")
    response.headers["Cache-Control"] = "no-store"
    return leaderboard_page(db, user.id, page)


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
    """Return a consenting player's map-score breakdown."""
    session = require_session(request, db)
    user = db.get(UserProfile, session.profile_id)
    if user is None or not is_registered(user):
        raise HTTPException(403, "Sign in to view the leaderboard")
    result = shared_player_results(db, run_id)
    response.headers["Cache-Control"] = "no-store"
    return result