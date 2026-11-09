from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.api_routers.api_common import utc_timestamp
from backend.api_routers.dependencies_api import current_session, require_session
from backend.models.game_state import GameStateUpdate
from backend.utils.database import get_db
from backend.models.game_state_archive import GameStateArchive
from backend.models.city_map_progress import CityMapProgress
from backend.models.user_profile import UserProfile
from backend.services.city_maps import selected_city_map
from backend.services.game_state import persist_game_state


router = APIRouter()


@router.get("/api/game-state")
def read_game_state(request: Request, response: Response, db: Session = Depends(get_db)):
    """Return the current profile's saved game state."""
    session = require_session(request, db)
    user = db.get(UserProfile, session.profile_id)
    if user is None:
        raise HTTPException(500, "Session profile is missing")
    city_map, _ = selected_city_map(request, db)
    if city_map is not None:
        progress = db.get(CityMapProgress, (user.id, city_map.id))
        response.headers["Cache-Control"] = "no-store"
        return {"profile_id": user.id, "revision": progress.revision if progress else 0,
                "state": progress.state if progress else None}
    response.headers["Cache-Control"] = "no-store"
    return {"profile_id": user.id, "revision": user.game_state_revision, "state": user.game_state}


@router.put("/api/game-state")
def save_game_state(
    body: GameStateUpdate,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    """Validate and persist a new game-state revision."""
    session = current_session(request, db, for_update=True)
    if session is None:
        raise HTTPException(401, "A valid profile session is required")
    user = db.get(UserProfile, session.profile_id, with_for_update=True)
    if user is None:
        raise HTTPException(500, "Session profile is missing")
    city_map, grid = selected_city_map(request, db)
    result = persist_game_state(db, user, body, city_map, grid)
    response.headers["Cache-Control"] = "no-store"
    return result


@router.get("/api/game-state/archives")
def game_state_archives(request: Request, response: Response, db: Session = Depends(get_db)):
    """Return archived game states for the current profile."""
    session = require_session(request, db)
    city_map, _ = selected_city_map(request, db)
    archives = db.scalars(select(GameStateArchive).where(
        GameStateArchive.profile_id == session.profile_id,
        GameStateArchive.city_map_id == (city_map.id if city_map else None))
                          .order_by(GameStateArchive.created_at.desc(), GameStateArchive.id.desc()).limit(100)).all()
    response.headers["Cache-Control"] = "no-store"
    return {"items": [{"id": item.id, "source": item.source, "state": item.state,
                       "created_at": utc_timestamp(item.created_at)} for item in archives]}
