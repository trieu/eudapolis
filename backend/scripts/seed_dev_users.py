"""Seed the local developer account with development-only game progress."""

from __future__ import annotations

import os
from collections import defaultdict
from typing import TYPE_CHECKING

from dotenv import load_dotenv
from sqlalchemy import select
from sqlalchemy.engine import URL, make_url
from sqlalchemy.orm import Session

if TYPE_CHECKING:
    from backend.models.user_profile import UserProfile

CATALOG_VERSION = "scenarios-v1"
DEVELOPER_ENERGY = 10_000
DEV_START_MARKER = "EUDAPOLIS_DEV_START"


def validate_dev_database(database_url: str | URL) -> URL:
    """Require the local Compose database before making development-only changes."""
    url = make_url(database_url)
    if (
        url.drivername != "postgresql+psycopg"
        or url.host not in ("localhost", "127.0.0.1")
        or url.port != 5601
        or url.query
        or not url.database
        or url.database in ("postgres", "template0", "template1")
    ):
        raise RuntimeError(
            "Developer account seeding requires the local Compose PostgreSQL database on port 5601"
        )
    expected_database = os.getenv("POSTGRES_DB")
    expected_user = os.getenv("POSTGRES_USER")
    if ((expected_database and url.database != expected_database)
            or (expected_user and url.username != expected_user)):
        raise RuntimeError("DATABASE_URL does not match the configured local Compose database")
    return url


def developer_game_state(
    existing: dict | None,
    lesson_ids: list[str],
    lesson_path: list[str],
    *,
    city_map_id: str | None = None,
) -> dict:
    """Return saved progress with all available lessons mastered for development."""
    from backend.models.game_state import GameState
    from backend.services.lesson_progression import LESSON_PATH_LENGTH

    lesson_ids = sorted(set(lesson_ids))
    if len(lesson_ids) > 2000:
        raise RuntimeError("Developer progress exceeds the supported lesson mastery limit")
    if (
        len(lesson_path) != LESSON_PATH_LENGTH
        or len(set(lesson_path)) != LESSON_PATH_LENGTH
        or not set(lesson_path).issubset(lesson_ids)
    ):
        raise RuntimeError("Developer progress requires a complete first-easy lesson path")

    state = {
        "schemaVersion": 1,
        "catalogVersion": CATALOG_VERSION,
        "placements": [],
        "mastery": {},
        "lessonPath": lesson_path,
        "energy": DEVELOPER_ENERGY,
        "notes": [],
        "drafts": {},
        "selectedBuilding": "home",
        "currentLesson": None,
        "quiz": None,
        "quizResult": None,
        "lessonLevel": "easy",
        "lessonPage": 0,
        "buildingCategory": "housing",
        "lastRunId": None,
        "camera": None,
        "previousSimulationScore": None,
        "cityChangesSinceRun": 0,
        "simulationAttemptCount": 0,
    }
    if existing is not None:
        if not isinstance(existing, dict):
            raise RuntimeError("Developer game progress is not a valid object")
        state.update(existing)

    available_lessons = set(lesson_ids)
    state.update({
        "schemaVersion": 1,
        "catalogVersion": CATALOG_VERSION,
        "mastery": {lesson_id: 6 for lesson_id in lesson_ids},
        "lessonPath": lesson_path,
        "energy": DEVELOPER_ENERGY,
        "notes": [
            note for note in state["notes"]
            if isinstance(note, dict) and note.get("lessonId") in available_lessons
        ],
        "drafts": {
            lesson_id: draft for lesson_id, draft in state["drafts"].items()
            if lesson_id in available_lessons
        },
        "currentLesson": None,
        "quiz": None,
        "quizResult": None,
        "lessonLevel": "easy",
        "lessonPage": 0,
    })
    if city_map_id is None:
        state.pop("cityMapId", None)
    else:
        state["cityMapId"] = city_map_id

    validated = GameState.model_validate(state)
    return validated.model_dump(exclude={"cityMapId"} if city_map_id is None else set())


def published_bilingual_lesson_ids(db: Session) -> list[str]:
    """Return published lesson IDs available in both supported library languages."""
    from backend.models.lesson import Lesson

    languages_by_lesson = defaultdict(set)
    rows = db.execute(select(Lesson.key, Lesson.language_code).where(
        Lesson.status == "published",
        Lesson.language_code.in_(("en", "vi")),
    ))
    for key, language in rows:
        languages_by_lesson[key].add(language)
    return sorted(key for key, languages in languages_by_lesson.items()
                  if languages == {"en", "vi"})


def seed_developer_progress(
    db: Session,
    user: UserProfile,
    lesson_ids: list[str],
) -> tuple[int, int]:
    """Upgrade the developer profile and its saved maps without resetting city layouts."""
    from backend.models.city_map import CityMap
    from backend.models.city_map_progress import CityMapProgress
    from backend.services.lesson_progression import create_lesson_path

    if not lesson_ids:
        db.commit()
        return 0, 0
    lesson_path = sorted(create_lesson_path(db))
    updated = 0
    profile_state = developer_game_state(user.game_state, lesson_ids, lesson_path)
    if profile_state != user.game_state:
        user.game_state = profile_state
        user.game_state_revision = (user.game_state_revision or 0) + 1
        updated += 1

    maps = db.scalars(select(CityMap)).all()
    progress_by_map = {
        progress.city_map_id: progress
        for progress in db.scalars(select(CityMapProgress).where(
            CityMapProgress.profile_id == user.id
        ))
    }
    for city_map in maps:
        progress = progress_by_map.get(city_map.id)
        if progress is None:
            db.add(CityMapProgress(
                profile_id=user.id,
                city_map_id=city_map.id,
                state=developer_game_state(None, lesson_ids, lesson_path, city_map_id=city_map.id),
                revision=0,
            ))
            updated += 1
            continue
        state = developer_game_state(progress.state, lesson_ids, lesson_path, city_map_id=city_map.id)
        if state != progress.state:
            progress.state = state
            progress.revision += 1
            updated += 1

    db.commit()
    return updated, len(lesson_ids)


def main() -> None:
    """Seed developer progress only when explicitly invoked by dev_start.sh."""
    load_dotenv(".env", override=False)
    if os.getenv(DEV_START_MARKER) != "1" or os.getenv("EUDAPOLIS_DEV") != "1":
        raise RuntimeError("Run developer account seeding through ./dev_start.sh only")

    email = os.getenv("DEV_ACCOUNT_EMAIL", "")
    password = os.getenv("DEV_ACCOUNT_PASSWORD", "")
    if not email and not password:
        print("No developer account is configured; skipping developer progress seeding.")
        return

    import backend.models as models

    from backend.models.user_profile import PROFILE_ROLE_ADMIN, UserProfile
    from backend.utils.accounts import normalize_email, seed_dev_account
    from backend.utils.database import DATABASE_URL, SessionLocal, engine

    url = validate_dev_database(DATABASE_URL)
    models.base.Base.metadata.create_all(engine)
    try:
        with SessionLocal() as db:
            seed_dev_account(db, url)
            normalized_email = normalize_email(email)
            user = db.scalar(select(UserProfile).where(UserProfile.login_email == normalized_email))
            if user is None:
                raise RuntimeError("Configured developer account was not created")
            user.profile_role = PROFILE_ROLE_ADMIN
            lesson_ids = published_bilingual_lesson_ids(db)
            updated, lesson_count = seed_developer_progress(db, user, lesson_ids)
    finally:
        engine.dispose()

    if not lesson_count:
        print("No published bilingual lessons were found; seed lessons, then restart dev_start.sh.")
    print(
        f"Developer progress ready: {lesson_count} lessons unlocked, "
        f"{updated} progress record(s) updated."
    )


if __name__ == "__main__":
    main()
