from datetime import datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy import MetaData, create_engine, select
from sqlalchemy.orm import Session

from backend.admin.profile_dao import ProfileDAO
from backend.models import base
from backend.models.city_map import CityMap
from backend.models.city_map_progress import CityMapProgress
from backend.models.game_state_archive import GameStateArchive
from backend.models.leaderboard_sharing import LeaderboardSharing
from backend.models.simulation_run import SimulationRun
from backend.models.user_profile import PROFILE_ROLE_ADMIN, UserProfile
from backend.models.user_session import UserSession


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    base.Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


def test_delete_by_id_removes_profile_and_related_data(db):
    profile_id = str(uuid4())
    db.add(UserProfile(id=profile_id))
    city_map = CityMap(name="Test", metadata_json={})
    db.add(city_map)
    db.flush()
    db.add(CityMapProgress(profile_id=profile_id, city_map_id=city_map.id, state={}, revision=1))
    db.add(LeaderboardSharing(profile_id=profile_id, enabled=True))
    db.add(UserSession(
        token_hash="a" * 64,
        profile_id=profile_id,
        expires_at=datetime.now(timezone.utc),
    ))
    db.add(GameStateArchive(
        id=str(uuid4()),
        profile_id=profile_id,
        source="test",
        state={},
    ))
    db.add(SimulationRun(
        id=str(uuid4()),
        profile_id=profile_id,
        rule_id=1,
        rule_version=1,
        city_input={},
        result={},
    ))
    db.commit()

    assert ProfileDAO(db).delete_by_id(profile_id) is True
    assert db.scalar(select(UserProfile).where(UserProfile.id == profile_id)) is None
    assert db.scalar(select(UserSession).where(UserSession.profile_id == profile_id)) is None
    assert db.scalar(
        select(GameStateArchive).where(GameStateArchive.profile_id == profile_id)
    ) is None
    assert db.scalar(select(CityMapProgress).where(CityMapProgress.profile_id == profile_id)) is None
    assert db.get(LeaderboardSharing, profile_id) is None
    assert db.get(CityMap, city_map.id) is not None
    assert db.scalar(
        select(SimulationRun).where(SimulationRun.profile_id == profile_id)
    ) is None


def test_delete_by_id_returns_false_for_missing_profile(db):
    assert ProfileDAO(db).delete_by_id(str(uuid4())) is False


def test_created_at_insert_expression_supports_existing_schema_without_server_default():
    engine = create_engine("sqlite://")
    legacy_metadata = MetaData()
    legacy_profile_table = UserProfile.__table__.to_metadata(legacy_metadata)
    legacy_profile_table.c.created_at.server_default = None
    legacy_metadata.create_all(engine)

    try:
        with Session(engine) as session:
            profile = UserProfile()
            session.add(profile)
            session.flush()
            assert profile.created_at is not None
            assert profile.updated_at is not None
    finally:
        engine.dispose()


def test_upsert_by_login_email_creates_and_updates_profile(db):
    dao = ProfileDAO(db)
    created = dao.upsert_by_login_email(
        "admin@example.com",
        display_name="Administrator",
        email="admin@example.com",
        password_hash="first-hash",
        profile_role=PROFILE_ROLE_ADMIN,
    )

    updated = dao.upsert_by_login_email(
        "admin@example.com",
        display_name="Game Administrator",
        email="admin@example.com",
        password_hash="second-hash",
    )

    assert updated.id == created.id
    assert updated.display_name == "Game Administrator"
    assert updated.password_hash == "second-hash"
    assert updated.profile_role == PROFILE_ROLE_ADMIN
    assert db.query(UserProfile).count() == 1


@pytest.mark.parametrize("login_email", ["", None])
def test_upsert_by_login_email_requires_email(db, login_email):
    with pytest.raises(ValueError):
        ProfileDAO(db).upsert_by_login_email(
            login_email,
            display_name="Administrator",
            email="admin@example.com",
            password_hash="hash",
        )


def test_upsert_by_login_email_rejects_unknown_role(db):
    with pytest.raises(ValueError, match="profile_role"):
        ProfileDAO(db).upsert_by_login_email(
            "admin@example.com",
            display_name="Administrator",
            email="admin@example.com",
            password_hash="hash",
            profile_role=4,
        )


@pytest.mark.parametrize("profile_id", ["", "not-a-uuid", None])
def test_profile_id_is_validated(db, profile_id):
    with pytest.raises((TypeError, ValueError)):
        ProfileDAO(db).get_by_id(profile_id)
