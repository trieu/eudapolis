from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from backend.models import base as base_models
from backend.models.city_map import CityMap
from backend.models.city_map_progress import CityMapProgress
from backend.models.lesson import Lesson
from backend.models.user_profile import PROFILE_ROLE_ADMIN, PROFILE_ROLE_NORMAL, PROFILE_STATUS_ACTIVE, UserProfile
from backend.scripts.seed_dev_users import (
    DEVELOPER_ENERGY,
    DEV_START_MARKER,
    developer_game_state,
    published_bilingual_lesson_ids,
    seed_developer_progress,
    validate_dev_database,
)
from backend.utils.catalog import load_catalog


def first_easy_lesson_ids():
    return sorted(f"{category['id']}-easy-001" for category in load_catalog()["categories"])


def test_developer_state_unlocks_all_lessons_and_preserves_the_city():
    existing = {
        "placements": [{"x": 1, "y": 2, "type": "home"}],
        "mastery": {"lesson-a": 1},
        "lessonPath": ["lesson-a"],
        "energy": 3,
        "notes": [{"lessonId": "lesson-a", "x": "keep"}, {"lessonId": "old-lesson", "x": "drop"}],
        "drafts": {"lesson-a": "keep", "old-lesson": "drop"},
    }

    path = first_easy_lesson_ids()
    state = developer_game_state(existing, ["lesson-a", "lesson-b", *path], path)

    assert state["energy"] == DEVELOPER_ENERGY
    assert state["mastery"] == dict.fromkeys(["lesson-a", "lesson-b", *path], 6)
    assert state["lessonPath"] == path
    assert state["placements"] == existing["placements"]
    assert state["notes"] == [{"lessonId": "lesson-a", "x": "keep"}]
    assert state["drafts"] == {"lesson-a": "keep"}
    assert state["currentLesson"] is None
    assert state["quiz"] is None


def test_developer_progress_seeds_profile_and_existing_city_maps_idempotently():
    engine = create_engine("sqlite://")
    base_models.Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as db:
        user = UserProfile(
            display_name="Developer",
            email="developer@example.com",
            login_email="developer@example.com",
            profile_status=PROFILE_STATUS_ACTIVE,
            game_state={
                "schemaVersion": 1,
                "catalogVersion": "scenarios-v1",
                "placements": [{"x": 1, "y": 2, "type": "home"}],
                "mastery": {},
                "lessonPath": [],
                "energy": 1,
                "notes": [],
                "drafts": {},
                "selectedBuilding": "home",
                "currentLesson": None,
                "quiz": None,
                "quizResult": None,
                "lessonLevel": "easy",
                "lessonPage": 0,
                "buildingCategory": "housing",
                "camera": None,
                "lastRunId": None,
                "previousSimulationScore": None,
                "cityChangesSinceRun": 0,
                "simulationAttemptCount": 0,
            },
        )
        city_map = CityMap(name="Development test map", metadata_json={})
        path = first_easy_lesson_ids()
        db.add_all([user, city_map, *[
            Lesson(
                key=key, language_code=language, title=key, difficulty="easy",
                creator_type="human", impact_scores={}, content_json={}, answer_key_json={},
                metadata_json={"unlock_category_id": key.removesuffix("-easy-001")},
                status="published", sort_order=index,
            )
            for index, key in enumerate(path) for language in ("en", "vi")
        ]])
        db.commit()

        updated, lessons = seed_developer_progress(db, user, path)
        progress = db.get(CityMapProgress, (user.id, city_map.id))

        assert lessons == 21
        assert updated == 2
        assert user.game_state["energy"] == DEVELOPER_ENERGY
        assert user.game_state["mastery"] == dict.fromkeys(path, 6)
        assert user.game_state["lessonPath"] == path
        assert user.game_state["placements"] == [{"x": 1, "y": 2, "type": "home"}]
        assert progress.state["cityMapId"] == city_map.id
        assert progress.state["energy"] == DEVELOPER_ENERGY
        assert progress.revision == 0

        assert seed_developer_progress(db, user, path) == (0, 21)


def test_only_published_bilingual_lessons_are_unlocked():
    engine = create_engine("sqlite://")
    base_models.Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all([
            Lesson(key="shared", language_code=language, title="Shared", difficulty="easy",
                   creator_type="human", impact_scores={}, content_json={}, answer_key_json={},
                   metadata_json={}, status="published", sort_order=0)
            for language in ("en", "vi")
        ])
        db.add(Lesson(
            key="draft", language_code="en", title="Draft", difficulty="easy",
            creator_type="human", impact_scores={}, content_json={}, answer_key_json={},
            metadata_json={}, status="draft", sort_order=1
        ))
        db.add(Lesson(
            key="english-only", language_code="en", title="English only", difficulty="easy",
            creator_type="human", impact_scores={}, content_json={}, answer_key_json={},
            metadata_json={}, status="published", sort_order=2
        ))
        db.commit()
        assert published_bilingual_lesson_ids(db) == ["shared"]


def test_developer_seeder_refuses_remote_or_non_compose_databases(monkeypatch):
    monkeypatch.setenv("POSTGRES_DB", "eudapolis")
    monkeypatch.setenv("POSTGRES_USER", "eudapolis")
    local = validate_dev_database(
        "postgresql+psycopg://eudapolis:password@127.0.0.1:5601/eudapolis"
    )
    assert local.host == "127.0.0.1"
    for database_url in (
        "postgresql+psycopg://eudapolis:password@db.example:5601/eudapolis",
        "postgresql+psycopg://eudapolis:password@127.0.0.1:5432/eudapolis",
    ):
        with pytest.raises(RuntimeError, match="local Compose"):
            validate_dev_database(database_url)
    with pytest.raises(RuntimeError, match="configured local Compose database"):
        validate_dev_database("postgresql+psycopg://eudapolis:password@127.0.0.1:5601/production")


def test_dev_start_is_the_only_developer_seeder_entry_point(monkeypatch):
    from backend.scripts.seed_dev_users import main

    monkeypatch.delenv(DEV_START_MARKER, raising=False)
    monkeypatch.delenv("EUDAPOLIS_DEV", raising=False)
    monkeypatch.setattr("backend.scripts.seed_dev_users.load_dotenv", lambda *_args, **_kwargs: None)
    with pytest.raises(RuntimeError, match="through ./dev_start.sh only"):
        main()

    root = Path(__file__).resolve().parents[1]
    dev_start = (root / "dev_start.sh").read_text()
    seed_data = (root / "seed_data.sh").read_text()
    lesson_seeder = (root / "backend/scripts/seed_lessons.py").read_text()
    assert "backend.scripts.seed_dev_users" in dev_start
    assert "EUDAPOLIS_DEV_START=1" in dev_start
    assert "seed_dev_users" not in seed_data
    assert "seed_dev_account" not in lesson_seeder


@pytest.mark.parametrize("existing", [False, True])
def test_dev_start_grants_admin_only_to_configured_account(monkeypatch, tmp_path, existing):
    from backend.scripts.seed_dev_users import main
    from backend.utils import database

    engine = create_engine(f"sqlite:///{tmp_path / 'dev-test.db'}")
    base_models.Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as db:
        db.add(UserProfile(
            login_email="other@example.com", profile_role=PROFILE_ROLE_NORMAL,
            profile_status=PROFILE_STATUS_ACTIVE,
        ))
        if existing:
            db.add(UserProfile(
                login_email="developer@example.com", profile_role=PROFILE_ROLE_NORMAL,
                profile_status=PROFILE_STATUS_ACTIVE, password_hash="existing-hash",
            ))
        db.commit()
    monkeypatch.setattr("backend.scripts.seed_dev_users.load_dotenv", lambda *_args, **_kwargs: None)
    monkeypatch.setenv(DEV_START_MARKER, "1")
    monkeypatch.setenv("EUDAPOLIS_DEV", "1")
    monkeypatch.setenv("DEV_ACCOUNT_EMAIL", "developer@example.com")
    monkeypatch.setenv("DEV_ACCOUNT_PASSWORD", "test-dev-password")
    monkeypatch.setenv("COOKIE_SECURE", "false")
    monkeypatch.delenv("POSTGRES_DB", raising=False)
    monkeypatch.delenv("POSTGRES_USER", raising=False)
    monkeypatch.setattr(database, "DATABASE_URL", "postgresql+psycopg://user:password@localhost:5601/game")
    monkeypatch.setattr(database, "engine", engine)
    monkeypatch.setattr(database, "SessionLocal", factory)

    main()
    main()
    with factory() as db:
        developer = db.query(UserProfile).filter_by(login_email="developer@example.com").one()
        other = db.query(UserProfile).filter_by(login_email="other@example.com").one()
        assert developer.profile_role == PROFILE_ROLE_ADMIN
        assert developer.profile_status == PROFILE_STATUS_ACTIVE
        assert other.profile_role == PROFILE_ROLE_NORMAL
        if existing:
            assert developer.password_hash == "existing-hash"
    engine.dispose()
