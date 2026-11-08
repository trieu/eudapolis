"""Validation and persistence for player game state."""

from typing import Any

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from backend.game_agents.simulation import RIVER
from backend.models.building import Building
from backend.models.city_map import CityMap
from backend.models.city_map_progress import CityMapProgress
from backend.models.game_state import GameStateUpdate
from backend.models.lesson import Lesson
from backend.models.simulation_run import SimulationRun
from backend.models.user_profile import UserProfile
from backend.services.city_maps import CityMapGrid, valid_placement_terrain
from backend.services.lesson_progression import category_scores


def persist_game_state(
    db: Session,
    user: UserProfile,
    update: GameStateUpdate,
    city_map: CityMap | None,
    grid: CityMapGrid | None,
) -> dict[str, int | str]:
    """Validate and persist a new revision of a player's game state.

    Args:
        db: Database session used for validation and persistence.
        user: Locked profile whose state is being updated.
        update: Versioned state payload from the client.
        city_map: Selected map, or ``None`` for the default map.
        grid: Selected map geometry, when a map is selected.

    Returns:
        The updated profile ID and game-state revision.
    """
    _validate_selected_map(update, city_map)
    progress = _get_map_progress(db, user, city_map)
    revision = _current_revision(user, progress, city_map)
    if revision != update.revision:
        raise HTTPException(409, "Game progress changed in another session")

    state = _normalize_state(update, city_map)
    _validate_map_bounds(state, grid)
    buildings = _load_buildings(db)
    lessons = _load_lessons(db, state, buildings)
    unlocked_categories = _validate_buildings_and_placements(
        state,
        buildings,
        lessons,
        grid,
    )
    _validate_quiz_state(state, lessons, unlocked_categories)
    _validate_quiz_result(state, buildings)
    _validate_last_run(db, state, user, city_map)

    revision = _save_state(db, user, city_map, progress, state)
    db.commit()
    return {"profile_id": user.id, "revision": revision}


def _validate_selected_map(
    update: GameStateUpdate,
    city_map: CityMap | None,
) -> None:
    """Ensure the payload belongs to the map selected by the request."""
    expected_map_id = city_map.id if city_map else None
    if update.state.cityMapId != expected_map_id:
        raise HTTPException(
            422,
            "Game state does not match the selected city map",
        )


def _get_map_progress(
    db: Session,
    user: UserProfile,
    city_map: CityMap | None,
) -> CityMapProgress | None:
    """Return saved progress for the selected map, if one is selected."""
    if city_map is None:
        return None
    return db.get(CityMapProgress, (user.id, city_map.id))


def _current_revision(
    user: UserProfile,
    progress: CityMapProgress | None,
    city_map: CityMap | None,
) -> int:
    """Return the revision counter for the default city or selected map."""
    if city_map is None:
        return user.game_state_revision
    return progress.revision if progress is not None else 0


def _normalize_state(
    update: GameStateUpdate,
    city_map: CityMap | None,
) -> dict[str, Any]:
    """Preserve omitted optional fields and legacy default-map storage."""
    state = update.state.model_dump()
    if "lessonPath" not in update.state.model_fields_set:
        state.pop("lessonPath")
    if (
        update.state.quizResult
        and "energyEarned" not in update.state.quizResult.model_fields_set
    ):
        state["quizResult"].pop("energyEarned")
    if city_map is None:
        state.pop("cityMapId")
    return state


def _validate_map_bounds(
    state: dict[str, Any],
    grid: CityMapGrid | None,
) -> None:
    """Validate placement count and camera target against map geometry."""
    if grid is None:
        return
    camera = state["camera"]
    outside_grid = (
        len(state["placements"]) > grid.width * grid.height
        or (
            camera is not None
            and (
                abs(camera["targetX"]) > grid.width * grid.cell_size / 2
                or abs(camera["targetZ"]) > grid.height * grid.cell_size / 2
            )
        )
    )
    if outside_grid:
        raise HTTPException(422, "Game state is outside the selected map")


def _load_buildings(db: Session) -> dict[str, Building]:
    """Load catalog buildings referenced when validating a saved state."""
    return {
        building.key: building
        for building in db.scalars(select(Building))
    }


def _state_lesson_ids(state: dict[str, Any]) -> set[str]:
    """Collect every lesson identifier referenced by the state."""
    lesson_ids = (
        set(state["mastery"])
        | set(state["drafts"])
        | set(state.get("lessonPath", []))
        | {note["lessonId"] for note in state["notes"]}
    )
    if state["currentLesson"]:
        lesson_ids.add(state["currentLesson"])
    if state["quiz"]:
        lesson_ids.add(state["quiz"]["lessonId"])
    if state["quizResult"]:
        lesson_ids.add(state["quizResult"]["lessonId"])
    return lesson_ids


def _load_lessons(
    db: Session,
    state: dict[str, Any],
    buildings: dict[str, Building],
) -> dict[str, Lesson]:
    """Load published lessons used by state and building unlock rules."""
    lesson_ids = _state_lesson_ids(state)
    used_buildings = {
        placement["type"] for placement in state["placements"]
    }
    used_buildings.add(state["selectedBuilding"])
    if not used_buildings.issubset(buildings):
        raise HTTPException(422, "Game state references an unknown building")

    unlock_orders = {
        buildings[key].metadata_json["unlockLesson"]
        for key in used_buildings
    }
    lessons = {
        lesson.key: lesson
        for lesson in db.scalars(
            select(Lesson).where(
                Lesson.language_code == "en",
                Lesson.status == "published",
                or_(
                    Lesson.key.in_(lesson_ids),
                    Lesson.sort_order.in_(unlock_orders),
                ),
            )
        )
    }
    if not lesson_ids.issubset(lessons):
        raise HTTPException(422, "Game state references an unknown lesson")
    return lessons


def _building_is_unlocked(
    key: str,
    state: dict[str, Any],
    buildings: dict[str, Building],
    lessons_by_order: dict[int, str],
    unlocked_categories: dict[str, int] | None,
) -> bool:
    """Check a building's mastery requirement against the submitted state."""
    metadata = buildings[key].metadata_json
    lesson_order = metadata["unlockLesson"]
    if lesson_order < 0:
        return True
    if unlocked_categories is not None:
        return metadata.get("category") in unlocked_categories
    lesson_key = lessons_by_order.get(lesson_order)
    return (
        lesson_key is not None
        and state["mastery"].get(lesson_key, -1) >= 3
    )


def _validate_buildings_and_placements(
    state: dict[str, Any],
    buildings: dict[str, Building],
    lessons: dict[str, Lesson],
    grid: CityMapGrid | None,
) -> dict[str, int] | None:
    """Validate unlock rules and occupied terrain for placed buildings."""
    lesson_path = state.get("lessonPath", [])
    unlocked_categories = (
        category_scores(lesson_path, state["mastery"], lessons)
        if lesson_path
        else None
    )
    lessons_by_order = {
        lesson.sort_order: lesson.key for lesson in lessons.values()
    }
    if not _building_is_unlocked(
        state["selectedBuilding"],
        state,
        buildings,
        lessons_by_order,
        unlocked_categories,
    ):
        raise HTTPException(422, "Selected building is locked")
    _validate_placements(
        state,
        buildings,
        lessons_by_order,
        unlocked_categories,
        grid,
    )
    return unlocked_categories


def _validate_placements(
    state: dict[str, Any],
    buildings: dict[str, Building],
    lessons_by_order: dict[int, str],
    unlocked_categories: dict[str, int] | None,
    grid: CityMapGrid | None,
) -> None:
    """Validate placement bounds, occupancy, terrain, and unlocks."""
    width = grid.width if grid else None
    height = grid.height if grid else len(RIVER)
    river = grid.river if grid else RIVER
    protected = (
        {(area.x, area.y) for area in grid.natural_areas}
        if grid
        else set()
    )
    occupied: set[tuple[int, int]] = set()
    for placement in state["placements"]:
        point = (placement["x"], placement["y"])
        invalid = (
            point in occupied
            or placement["type"] not in buildings
            or placement["y"] >= height
            or (width is not None and placement["x"] >= width)
            or not valid_placement_terrain(
                placement["x"],
                placement["y"],
                placement["type"],
                river,
                protected,
            )
        )
        if invalid:
            raise HTTPException(
                422,
                "Invalid building placement in game state",
            )
        if not _building_is_unlocked(
            placement["type"],
            state,
            buildings,
            lessons_by_order,
            unlocked_categories,
        ):
            raise HTTPException(422, "Game state contains a locked building")
        occupied.add(point)


def _validate_quiz_state(
    state: dict[str, Any],
    lessons: dict[str, Lesson],
    unlocked_categories: dict[str, int] | None,
) -> None:
    """Validate active quiz progression and question selections."""
    quiz = state["quiz"]
    if quiz is None:
        return
    lesson_path = state.get("lessonPath", [])
    if unlocked_categories is not None:
        current_index = len(unlocked_categories)
        is_next_lesson = (
            current_index < len(lesson_path)
            and quiz["lessonId"] == lesson_path[current_index]
        )
        if not is_next_lesson:
            raise HTTPException(422, "Quiz is not the next lesson in the path")
    questions = lessons[quiz["lessonId"]].content_json["questions"]
    if quiz["question"] >= len(questions):
        raise HTTPException(422, "Invalid quiz state")
    if quiz["locked"] and (
        quiz["selectedOption"] is None
        or quiz["selectedOption"]
        >= len(questions[quiz["question"]]["options"])
    ):
        raise HTTPException(422, "Invalid quiz state")


def _validate_quiz_result(
    state: dict[str, Any],
    buildings: dict[str, Building],
) -> None:
    """Reject completed quiz results that unlock unknown buildings."""
    quiz_result = state["quizResult"]
    if quiz_result and any(
        key not in buildings for key in quiz_result["unlockedBuildings"]
    ):
        raise HTTPException(422, "Invalid unlocked building")


def _validate_last_run(
    db: Session,
    state: dict[str, Any],
    user: UserProfile,
    city_map: CityMap | None,
) -> None:
    """Ensure the referenced run belongs to this profile and map."""
    run_id = state["lastRunId"]
    if not run_id:
        return
    city_map_id = city_map.id if city_map else None
    run_exists = db.scalar(
        select(SimulationRun.id).where(
            SimulationRun.id == run_id,
            SimulationRun.profile_id == user.id,
            SimulationRun.city_map_id == city_map_id,
        )
    )
    if not run_exists:
        raise HTTPException(
            422,
            "Simulation run does not belong to this profile",
        )


def _save_state(
    db: Session,
    user: UserProfile,
    city_map: CityMap | None,
    progress: CityMapProgress | None,
    state: dict[str, Any],
) -> int:
    """Save default-city or map state and return its new revision."""
    if city_map is None:
        user.game_state = state
        user.game_state_revision += 1
        return user.game_state_revision

    if progress is None:
        progress = CityMapProgress(
            profile_id=user.id,
            city_map_id=city_map.id,
            revision=0,
        )
        db.add(progress)
    progress.state = state
    progress.revision += 1
    return progress.revision
