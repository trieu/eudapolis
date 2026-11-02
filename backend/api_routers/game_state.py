from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from backend.api_routers.common import utc_timestamp
from backend.api_routers.dependencies import current_session, require_session
from backend.models.game_state import GameStateUpdate
from backend.game_agents.simulation import RIVER
from backend.utils.database import get_db
from backend.models.building import Building
from backend.models.game_state_archive import GameStateArchive
from backend.models.city_map_progress import CityMapProgress
from backend.models.lesson import Lesson
from backend.models.simulation_run import SimulationRun
from backend.models.user_profile import UserProfile
from backend.services.city_maps import selected_city_map, valid_placement_terrain
from backend.services.lesson_progression import category_scores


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
def save_game_state(body: GameStateUpdate, request: Request, response: Response, db: Session = Depends(get_db)):
    """Validate and persist a new game-state revision."""
    session = current_session(request, db, for_update=True)
    if session is None:
        raise HTTPException(401, "A valid profile session is required")
    user = db.get(UserProfile, session.profile_id, with_for_update=True)
    if user is None:
        raise HTTPException(500, "Session profile is missing")
    city_map, grid = selected_city_map(request, db)
    if body.state.cityMapId != (city_map.id if city_map else None):
        raise HTTPException(422, "Game state does not match the selected city map")
    progress = db.get(CityMapProgress, (user.id, city_map.id)) if city_map else None
    revision = (progress.revision if progress else 0) if city_map else user.game_state_revision
    if revision != body.revision:
        raise HTTPException(409, "Game progress changed in another session")
    data = body.state.model_dump()
    if "lessonPath" not in body.state.model_fields_set:
        data.pop("lessonPath")
    if body.state.quizResult and "energyEarned" not in body.state.quizResult.model_fields_set:
        data["quizResult"].pop("energyEarned")
    if not city_map:
        data.pop("cityMapId")
    width = grid.width if grid else None
    height = grid.height if grid else len(RIVER)
    river = grid.river if grid else RIVER
    protected = {(area.x, area.y) for area in grid.natural_areas} if grid else set()
    if grid and (len(data["placements"]) > grid.width * grid.height
                 or (data["camera"] and (
                     abs(data["camera"]["targetX"]) > grid.width * grid.cell_size / 2
                     or abs(data["camera"]["targetZ"]) > grid.height * grid.cell_size / 2))):
        raise HTTPException(422, "Game state is outside the selected map")
    buildings = {item.key: item for item in db.scalars(select(Building).where(Building.language_code == "en"))}
    lesson_ids = set(data["mastery"]) | set(data["drafts"]) | set(data.get("lessonPath", [])) | {note["lessonId"] for note in data["notes"]}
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
    unlocked_categories = category_scores(data["lessonPath"], data["mastery"], lessons) if data.get("lessonPath") else None

    def building_unlocked(key):
        """Check whether a building is unlocked by completed lessons."""
        lesson_order = buildings[key].metadata_json["unlockLesson"]
        if lesson_order < 0:
            return True
        if unlocked_categories is not None:
            return buildings[key].metadata_json.get("category") in unlocked_categories
        lesson_key = lessons_by_order.get(lesson_order)
        return lesson_key is not None and data["mastery"].get(lesson_key, -1) >= 3

    if data["selectedBuilding"] != "erase" and not building_unlocked(data["selectedBuilding"]):
        raise HTTPException(422, "Selected building is locked")
    occupied = set()
    for item in data["placements"]:
        point = (item["x"], item["y"])
        if (point in occupied or item["type"] not in buildings
                or item["y"] >= height or (width is not None and item["x"] >= width)
                or not valid_placement_terrain(item["x"], item["y"], item["type"], river, protected)):
            raise HTTPException(422, "Invalid building placement in game state")
        if not building_unlocked(item["type"]):
            raise HTTPException(422, "Game state contains a locked building")
        occupied.add(point)
    if data["quiz"]:
        quiz = data["quiz"]
        if unlocked_categories is not None:
            current_index = len(unlocked_categories)
            if current_index >= len(data["lessonPath"]) or quiz["lessonId"] != data["lessonPath"][current_index]:
                raise HTTPException(422, "Quiz is not the next lesson in the path")
        questions = lessons[quiz["lessonId"]].content_json["questions"]
        if quiz["question"] >= len(questions) or (quiz["locked"] and (
            quiz["selectedOption"] is None or quiz["selectedOption"] >= len(questions[quiz["question"]]["options"])
        )):
            raise HTTPException(422, "Invalid quiz state")
    if data["quizResult"] and any(key not in buildings for key in data["quizResult"]["unlockedBuildings"]):
        raise HTTPException(422, "Invalid unlocked building")
    if data["lastRunId"] and not db.scalar(select(SimulationRun.id).where(
        SimulationRun.id == data["lastRunId"], SimulationRun.profile_id == user.id,
        SimulationRun.city_map_id == (city_map.id if city_map else None)
    )):
        raise HTTPException(422, "Simulation run does not belong to this profile")
    if city_map:
        if progress is None:
            progress = CityMapProgress(profile_id=user.id, city_map_id=city_map.id, revision=0)
            db.add(progress)
        progress.state = data
        progress.revision += 1
        revision = progress.revision
    else:
        user.game_state = data
        user.game_state_revision += 1
        session.game_state = data
        session.game_state_revision = user.game_state_revision
        revision = user.game_state_revision
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return {"profile_id": user.id, "revision": revision}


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
