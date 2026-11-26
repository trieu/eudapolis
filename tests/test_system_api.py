from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend import main as app_module
from backend.models.base import Base
from backend.models.building import Building
from backend.models.lesson import Lesson
from backend.models.simulation_run import SimulationRun
from backend.models.user_profile import (
    PROFILE_ROLE_ADMIN,
    PROFILE_ROLE_MODERATOR,
    PROFILE_ROLE_NORMAL,
    UserProfile,
)
from backend.models.user_session import UserSession
from backend.models.weather_data import WeatherData
from backend.utils.accounts import hasher
from backend.utils.catalog import load_catalog
from backend.utils.database import get_db
from backend.api_routers.api_common import digest
from backend.services.lesson_media import LessonMediaService, normalize_youtube_video_url
from backend.services.system_management import _media_asset_origin


@pytest.fixture
def system_api():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as db:
        admin = UserProfile(
            display_name="Admin",
            email="admin@example.com",
            login_email="admin@example.com",
            password_hash=hasher.hash("admin-password"),
            profile_role=PROFILE_ROLE_ADMIN,
        )
        moderator = UserProfile(
            display_name="Moderator",
            login_email="moderator@example.com",
            profile_role=PROFILE_ROLE_MODERATOR,
        )
        normal = UserProfile(
            display_name="Player",
            login_email="player@example.com",
            profile_role=PROFILE_ROLE_NORMAL,
        )
        db.add_all([admin, moderator, normal])
        db.flush()
        db.add_all([
            UserSession(
                token_hash=digest("admin-token"),
                profile_id=admin.id,
                csrf_hash=digest("csrf"),
                expires_at=datetime.now(timezone.utc) + timedelta(days=1),
            ),
            UserSession(
                token_hash=digest("moderator-token"),
                profile_id=moderator.id,
                csrf_hash=digest("csrf"),
                expires_at=datetime.now(timezone.utc) + timedelta(days=1),
            ),
            UserSession(
                token_hash=digest("normal-token"),
                profile_id=normal.id,
                expires_at=datetime.now(timezone.utc) + timedelta(days=1),
            ),
        ])
        db.add(Building(
            key="library",
            name="Library",
            purpose="Learning",
            creator_type="human",
            impact_scores={"education": 1},
            metadata_json={},
            language_json={"en": {"name": "Library"}},
        ))
        db.add(Lesson(
            key="lesson-1",
            language_code="en",
            title="Lesson",
            difficulty="easy",
            creator_type="human",
            impact_scores={"education": 1},
            content_json={"questions": []},
            answer_key_json={"questions": []},
            metadata_json={},
            status="draft",
        ))
        db.add_all([
            WeatherData(
                name="heatwave_mild",
                weather_type="heatwave",
                severity=25,
                metadata_json={"hazard_family": "heat_hazard"},
            ),
            WeatherData(
                name="heavy_rain_moderate",
                weather_type="heavy_rain",
                severity=50,
                metadata_json={"hazard_family": "flood_hazard"},
            ),
        ])
        db.commit()
        ids = {"admin": admin.id, "moderator": moderator.id, "normal": normal.id}
        ids["factory"] = factory

    def override_db():
        with factory() as db:
            yield db

    @asynccontextmanager
    async def no_startup(_app):
        yield

    old_lifespan = app_module.app.router.lifespan_context
    app_module.app.router.lifespan_context = no_startup
    app_module.app.dependency_overrides[get_db] = override_db
    with TestClient(app_module.app) as client:
        yield client, ids
    app_module.app.dependency_overrides.clear()
    app_module.app.router.lifespan_context = old_lifespan
    engine.dispose()


def session_request(client, method, url, token, **kwargs):
    headers = dict(kwargs.pop("headers", {}) or {})
    for name in tuple(headers):
        if name.lower() == "cookie":
            del headers[name]
    headers["Cookie"] = f"eudapolis_session={token}"
    return client.request(method, url, headers=headers, **kwargs)


def test_admin_route_has_local_login_modal(system_api):
    client, _ = system_api
    response = client.get("/admin")
    assert response.status_code == 200
    assert 'id="adminLoginModal"' in response.text
    assert "Lesson library sorted by order ascending, then language ascending" in response.text
    assert 'aria-sort="ascending">Order' in response.text
    assert "accounts.google.com/gsi/client" not in response.text


def test_system_roles_are_enforced(system_api):
    client, _ = system_api
    assert client.get("/api/system/summary").status_code == 401

    assert session_request(client, "GET", "/api/system/summary", "normal-token").status_code == 403
    assert client.get("/api/system/summary").status_code == 401

    assert session_request(client, "GET", "/api/system/lessons", "moderator-token").status_code == 200
    assert session_request(client, "GET", "/api/system/buildings", "moderator-token").status_code == 200
    assert session_request(client, "GET", "/api/system/profiles", "moderator-token").status_code == 200

    assert session_request(client, "GET", "/api/system/profiles", "admin-token").status_code == 200


@pytest.mark.parametrize(
    ("domain", "expected"),
    [
        ("eudapolis.example.com", "https://eudapolis.example.com"),
        ("http://localhost:8686", "http://localhost:8686"),
    ],
)
def test_domain_builds_admin_media_origin(monkeypatch, domain, expected):
    monkeypatch.setenv("DOMAIN", domain)
    assert _media_asset_origin() == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (
            "https://eudapolis.example.com/media-assets/generated-assets/lesson.png",
            "/media-assets/generated-assets/lesson.png",
        ),
        (
            "https://images.example.org/lesson.png",
            "https://images.example.org/lesson.png",
        ),
        (
            "https://eudapolis.example.com/media-assets/uploaded-assets/lesson.png?v=2",
            "/media-assets/uploaded-assets/lesson.png",
        ),
    ],
)
def test_local_media_urls_are_stored_relative_to_domain(
    monkeypatch, value, expected
):
    monkeypatch.setenv("DOMAIN", "eudapolis.example.com")
    assert LessonMediaService().validate_url(value) == expected


def test_media_cleanup_rejects_traversal_paths(tmp_path):
    media_directory = tmp_path / "media-assets"
    manual_asset = tmp_path / "lesson-cover.png"
    manual_asset.write_bytes(b"manual asset")

    LessonMediaService(media_directory).delete_local_asset(
        "/media-assets/uploaded-assets/../lesson-cover.png"
    )

    assert manual_asset.exists()


def test_replacing_shared_media_keeps_file_referenced_by_another_lesson(
    system_api, tmp_path
):
    _, fixture_data = system_api
    media_url = "/media-assets/generated-assets/shared-lesson_en.png"
    service = LessonMediaService(tmp_path)
    asset = service.generated_directory / "shared-lesson_en.png"
    asset.parent.mkdir(parents=True)
    asset.write_bytes(b"shared image")

    with fixture_data["factory"]() as db:
        first = Lesson(
            key="shared-lesson",
            language_code="en",
            title="English lesson",
            difficulty="easy",
            creator_type="human",
            primary_media_url=media_url,
            impact_scores={},
            content_json={},
            answer_key_json={},
            metadata_json={},
            status="draft",
        )
        second = Lesson(
            key="shared-lesson",
            language_code="vi",
            title="Vietnamese lesson",
            difficulty="easy",
            creator_type="human",
            primary_media_url="/media-assets/generated-assets/shared-lesson_en.png",
            impact_scores={},
            content_json={},
            answer_key_json={},
            metadata_json={},
            status="draft",
        )
        db.add_all((first, second))
        db.commit()
        service.replace_lesson_media(db, first, None)

    assert asset.read_bytes() == b"shared image"


def test_failed_media_commit_restores_previous_same_key_asset(
    system_api, monkeypatch, tmp_path
):
    _, fixture_data = system_api
    service = LessonMediaService(tmp_path)

    with fixture_data["factory"]() as db:
        lesson = db.get(Lesson, 1)
        assert lesson is not None
        previous_url = f"/media-assets/generated-assets/{lesson.key}_en.png"
        asset = service.generated_directory / f"{lesson.key}_en.png"
        asset.parent.mkdir(parents=True)
        asset.write_bytes(b"previous image")
        lesson.primary_media_url = previous_url
        db.commit()
        new_url = service.save_generated_bytes(
            b"\x89PNG\r\n\x1a\nreplacement",
            lesson.key,
            lesson.language_code,
        )

        def fail_commit():
            raise SQLAlchemyError("simulated commit failure")

        monkeypatch.setattr(db, "commit", fail_commit)

        with pytest.raises(SQLAlchemyError, match="simulated commit failure"):
            service.replace_lesson_media(db, lesson, new_url)

    assert asset.read_bytes() == b"previous image"


@pytest.mark.parametrize(
    ("lesson_key", "expected"),
    [
        ("religion-medium-004", "religion-medium-004"),
        ("lesson/one", "lesson-one-"),
    ],
)
def test_media_filename_stem_is_safe_and_key_based(lesson_key, expected):
    stem = LessonMediaService._safe_filename_stem(lesson_key)

    assert stem.startswith(expected)
    if "/" in lesson_key:
        assert stem != LessonMediaService._safe_filename_stem("lesson-one")


def test_media_filename_stem_distinguishes_language_variants():
    filename_for_english = LessonMediaService._lesson_filename_stem(
        "healthcare-easy-003",
        "en",
    )
    filename_for_vietnamese = LessonMediaService._lesson_filename_stem(
        "healthcare-easy-003",
        "vi",
    )

    assert filename_for_english == "healthcare-easy-003_en"
    assert filename_for_vietnamese == "healthcare-easy-003_vi"
    assert filename_for_english != filename_for_vietnamese


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (
            "https://youtu.be/dQw4w9WgXcQ?t=10",
            "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        ),
        (
            "https://www.youtube.com/shorts/dQw4w9WgXcQ",
            "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        ),
        (None, None),
        ("", None),
    ],
)
def test_youtube_video_url_is_normalized(value, expected):
    assert normalize_youtube_video_url(value) == expected


@pytest.mark.parametrize(
    "value",
    [
        "https://example.com/video",
        "https://www.youtube.com/watch",
        "https://www.youtube.com/watch?v=short",
        "javascript:alert(1)",
    ],
)
def test_youtube_video_url_rejects_invalid_values(value):
    with pytest.raises(ValueError):
        normalize_youtube_video_url(value)


def test_lesson_media_is_admin_only_and_supports_url_upload_and_clear(
    system_api, monkeypatch, tmp_path
):
    client, _ = system_api
    monkeypatch.setattr(
        "backend.api_routers.system_api.LessonMediaService",
        lambda: LessonMediaService(tmp_path),
    )

    assert session_request(
        client,
        "PUT",
        "/api/system/lessons/1/media",
        "moderator-token",
        data={"csrfToken": "csrf", "media_url": "https://example.com/lesson.jpg"},
    ).status_code == 403

    url_response = session_request(
        client,
        "PUT",
        "/api/system/lessons/1/media",
        "admin-token",
        data={
            "csrfToken": session_request(
                client, "GET", "/api/auth/csrf", "admin-token"
            ).json()["csrfToken"],
            "media_url": "https://example.com/lesson.jpg",
        },
    )
    assert url_response.status_code == 200
    assert url_response.json()["primary_media_url"] == "https://example.com/lesson.jpg"

    upload_response = session_request(
        client,
        "PUT",
        "/api/system/lessons/1/media",
        "admin-token",
        data={
            "csrfToken": session_request(
                client, "GET", "/api/auth/csrf", "admin-token"
            ).json()["csrfToken"]
        },
        files={"media_file": ("lesson.png", b"\x89PNG\r\n\x1a\nasset", "image/png")},
    )
    assert upload_response.status_code == 200
    uploaded_url = upload_response.json()["primary_media_url"]
    assert uploaded_url == "/media-assets/uploaded-assets/lesson-1_en.png"
    uploaded_path = tmp_path / uploaded_url.removeprefix("/media-assets/")
    assert uploaded_path.read_bytes().endswith(b"asset")

    replacement_response = session_request(
        client,
        "PUT",
        "/api/system/lessons/1/media",
        "admin-token",
        data={
            "csrfToken": session_request(
                client, "GET", "/api/auth/csrf", "admin-token"
            ).json()["csrfToken"]
        },
        files={"media_file": ("new.png", b"\x89PNG\r\n\x1a\nreplacement", "image/png")},
    )
    assert replacement_response.status_code == 200
    assert replacement_response.json()["primary_media_url"] == uploaded_url
    assert uploaded_path.read_bytes().endswith(b"replacement")

    clear_response = session_request(
        client,
        "PUT",
        "/api/system/lessons/1/media",
        "admin-token",
        data={
            "csrfToken": session_request(
                client, "GET", "/api/auth/csrf", "admin-token"
            ).json()["csrfToken"],
            "media_url": "",
            "clear_media": "true",
        },
    )
    assert clear_response.status_code == 200
    assert clear_response.json()["primary_media_url"] is None
    assert not uploaded_path.exists()


@pytest.mark.parametrize(
    "media_url",
    ["javascript:alert(1)", "data:image/png;base64,abc", "not-a-url"],
)
def test_lesson_media_rejects_non_http_urls(system_api, media_url):
    client, _ = system_api
    response = session_request(
        client,
        "PUT",
        "/api/system/lessons/1/media",
        "admin-token",
        data={
            "csrfToken": session_request(
                client, "GET", "/api/auth/csrf", "admin-token"
            ).json()["csrfToken"],
            "media_url": media_url,
        },
    )
    assert response.status_code == 422


def test_lesson_media_rejects_unsupported_upload_type(system_api):
    client, _ = system_api
    response = session_request(
        client,
        "PUT",
        "/api/system/lessons/1/media",
        "admin-token",
        data={
            "csrfToken": session_request(
                client, "GET", "/api/auth/csrf", "admin-token"
            ).json()["csrfToken"]
        },
        files={"media_file": ("lesson.txt", b"not media", "text/plain")},
    )
    assert response.status_code == 415


def test_lesson_media_rejects_bytes_that_do_not_match_upload_type(system_api):
    client, _ = system_api
    response = session_request(
        client,
        "PUT",
        "/api/system/lessons/1/media",
        "admin-token",
        data={
            "csrfToken": session_request(
                client, "GET", "/api/auth/csrf", "admin-token"
            ).json()["csrfToken"]
        },
        files={"media_file": ("lesson.png", b"not a png", "image/png")},
    )
    assert response.status_code == 415


def test_admin_can_generate_lesson_media(system_api, monkeypatch, tmp_path):
    client, fixture_data = system_api
    with fixture_data["factory"]() as db:
        lesson = db.get(Lesson, 1)
        assert lesson is not None
        lesson.primary_media_url = "https://example.com/previous-image.png"
        db.commit()

    generated = type(
        "GeneratedImage",
        (),
        {"content": b"\x89PNG\r\n\x1a\nai-image", "media_type": "image/png"},
    )()

    class FakeLessonImageGenerator:
        def generate(self, lesson_content):
            assert "Lesson" in lesson_content
            return generated

    monkeypatch.setattr(
        "backend.api_routers.system_api.LessonImageGenerator",
        FakeLessonImageGenerator,
    )
    monkeypatch.setattr(
        "backend.api_routers.system_api.LessonMediaService",
        lambda: LessonMediaService(tmp_path),
    )

    moderator_response = session_request(
        client,
        "POST",
        "/api/system/lessons/1/media/generate",
        "moderator-token",
        json={"csrfToken": "csrf"},
    )
    assert moderator_response.status_code == 403

    csrf = session_request(
        client, "GET", "/api/auth/csrf", "admin-token"
    ).json()["csrfToken"]
    response = session_request(
        client,
        "POST",
        "/api/system/lessons/1/media/generate",
        "admin-token",
        json={"csrfToken": csrf},
    )

    assert response.status_code == 200
    media_url = response.json()["primary_media_url"]
    assert media_url == "/media-assets/generated-assets/lesson-1_en.png"
    assert (tmp_path / media_url.removeprefix("/media-assets/")).read_bytes().endswith(
        b"ai-image"
    )
    asset = tmp_path / media_url.removeprefix("/media-assets/")
    asset.write_bytes(b"\x89PNG\r\n\x1a\nprevious-image")
    csrf = session_request(
        client, "GET", "/api/auth/csrf", "admin-token"
    ).json()["csrfToken"]
    response = session_request(
        client,
        "POST",
        "/api/system/lessons/1/media/generate",
        "admin-token",
        json={"csrfToken": csrf},
    )
    assert response.status_code == 200
    assert response.json()["primary_media_url"] == media_url
    assert asset.read_bytes().endswith(b"ai-image")


@pytest.mark.parametrize("token", ["moderator-token", "admin-token"])
def test_managers_can_create_city_map_metadata(system_api, token):
    client, _ = system_api
    grid = {"width": 15, "height": 12, "cell_size": 1.18, "river": [5] * 12}
    response = session_request(
        client, "POST", "/api/system/city-maps", token,
        json={
            "name": "  Test city  ",
            "names": {"vi": "  Thành phố thử nghiệm  "},
            "grid": grid,
            "csrfToken": "csrf",
        },
    )
    assert response.status_code == 201
    created = response.json()
    assert created["name"] == "Test city"
    assert created["metadata"] == {"grid": grid, "names": {"vi": "Thành phố thử nghiệm"}}
    assert client.get("/api/city-maps").json()["items"] == [created]
    assert client.get("/api/city-maps", params={"language": "vi"}).json()["items"][0]["name"] == (
        "Thành phố thử nghiệm"
    )


def test_city_map_creation_validates_and_publishes_demographic_inputs(system_api):
    client, _ = system_api
    response = session_request(
        client,
        "POST",
        "/api/system/city-maps",
        "admin-token",
        json={
            "name": "Demographic city",
            "grid": {"width": 15, "height": 12, "cell_size": 1.18, "river": [5] * 12},
            "base_demographics": {
                "base_year": 2025,
                "base_population": 100_000,
                "base_housing_units": 30_000,
                "base_average_household_size": 3.5,
            },
            "geography": {
                "country_code": "EUD",
                "country_name": "Eudapolis (fictional)",
                "region": "Northern Basin",
                "latitude": 21.5,
                "longitude": 109.2,
                "area_km2": 120,
                "elevation_m": 350,
            },
            "annual_rates": {
                "base_population_growth_rate": 0.007,
                "base_birth_rate": 0.012,
                "base_death_rate": 0.008,
                "base_immigration_rate": 0.004,
                "base_emigration_rate": 0.001,
            },
            "housing_thresholds": {
                "healthy_supply_demand_min": 1.08,
                "healthy_supply_demand_max": 1.2,
                "oversupply_ratio": 1.4,
            },
            "popular_weather_conditions": {
                "summer": "heatwave_mild",
                "wet_season": "heavy_rain_moderate",
            },
            "csrfToken": "csrf",
        },
    )

    assert response.status_code == 201
    created = response.json()
    assert created["base_demographics"]["base_population"] == 100_000
    assert created["annual_rates"]["base_population_growth_rate"] == 0.007
    assert created["housing_thresholds"]["oversupply_ratio"] == 1.4
    assert created["popular_weather_conditions"] == {
        "summer": "heatwave_mild",
        "wet_season": "heavy_rain_moderate",
    }
    assert created["geography"] == {
        "country_code": "EUD",
        "country_name": "Eudapolis (fictional)",
        "region": "Northern Basin",
        "latitude": 21.5,
        "longitude": 109.2,
        "area_km2": 120,
        "elevation_m": 350,
    }
    assert created["metadata"]["housing_thresholds"]["oversupply_ratio"] == 1.4


def test_city_map_rejects_invalid_demographic_rates(system_api):
    client, _ = system_api
    response = session_request(
        client,
        "POST",
        "/api/system/city-maps",
        "admin-token",
        json={
            "name": "Invalid demographic city",
            "grid": {"width": 15, "height": 12, "cell_size": 1.18, "river": [5] * 12},
            "annual_rates": {"base_birth_rate": 0.8},
            "csrfToken": "csrf",
        },
    )

    assert response.status_code == 422


def test_city_map_rejects_unknown_weather_data_names(system_api):
    client, _ = system_api
    response = session_request(
        client,
        "POST",
        "/api/system/city-maps",
        "admin-token",
        json={
            "name": "Unknown weather city",
            "grid": {"width": 15, "height": 12, "cell_size": 1.18, "river": [5] * 12},
            "popular_weather_conditions": {"summer": "unknown_weather_name"},
            "csrfToken": "csrf",
        },
    )

    assert response.status_code == 422
    assert "WeatherData names" in response.json()["detail"]


def test_city_map_creation_requires_manager_and_csrf(system_api):
    client, _ = system_api
    body = {
        "name": "Test city",
        "grid": {"width": 15, "height": 12, "cell_size": 1.18, "river": [5] * 12},
        "csrfToken": "csrf",
    }
    assert client.post("/api/system/city-maps", json=body).status_code == 401
    assert session_request(client, "POST", "/api/system/city-maps", "normal-token", json=body).status_code == 403
    body["csrfToken"] = "invalid"
    assert session_request(client, "POST", "/api/system/city-maps", "admin-token", json=body).status_code == 403
    assert client.get("/api/city-maps").json()["items"] == []


@pytest.mark.parametrize("grid", [
    {"width": 15, "height": 12, "cell_size": 1.18, "river": [5] * 11},
    {"width": 15, "height": 12, "cell_size": 1.18, "river": [15] * 12},
    {"width": 15, "height": 12, "cell_size": 1.18, "river": [True] * 12},
    {"width": 14, "height": 12, "cell_size": 1.18, "river": [5] * 12},
    {"width": 15, "height": 12, "cell_size": 0, "river": [5] * 12},
])
def test_city_map_rejects_invalid_grid(system_api, grid):
    client, _ = system_api
    response = session_request(
        client, "POST", "/api/system/city-maps", "admin-token",
        json={"name": "Test city", "grid": grid, "csrfToken": "csrf"},
    )
    assert response.status_code == 422
    assert client.get("/api/city-maps").json()["items"] == []


def test_lesson_catalog_sorts_by_order_then_language_across_pages(system_api):
    client, fixture_data = system_api
    lessons = [
        ("lesson-en-1", "en", 1),
        ("lesson-vi-1", "vi", 1),
        ("lesson-en-2", "en", 2),
        ("lesson-vi-2", "vi", 2),
    ]
    with fixture_data["factory"]() as db:
        db.query(Lesson).filter_by(key="lesson-1", language_code="en").one().sort_order = 1
        db.add_all([
            Lesson(
                key=key,
                language_code=language,
                title=key,
                difficulty="easy",
                creator_type="human",
                impact_scores={},
                content_json={},
                answer_key_json={},
                metadata_json={},
                status="draft",
                sort_order=sort_order,
            )
            for key, language, sort_order in lessons
        ])
        db.commit()

    pages = [
        session_request(
            client,
            "GET",
            f"/api/system/lessons?page={page}&page_size=2",
            "moderator-token",
        ).json()
        for page in (1, 2, 3)
    ]
    records = [item for result in pages for item in result["items"]]
    assert [(item["sort_order"], item["language_code"], item["key"]) for item in records] == [
        (1, "en", "lesson-1"),
        (1, "en", "lesson-en-1"),
        (1, "vi", "lesson-vi-1"),
        (2, "en", "lesson-en-2"),
        (2, "vi", "lesson-vi-2"),
    ]


def test_lesson_list_defaults_to_twelve_and_paginates(system_api):
    client, fixture_data = system_api
    with fixture_data["factory"]() as db:
        db.add_all([
            Lesson(
                key=f"page-lesson-{index}",
                language_code="en",
                title=f"Page lesson {index}",
                difficulty="easy",
                creator_type="human",
                impact_scores={},
                content_json={},
                answer_key_json={},
                metadata_json={},
                status="draft",
                sort_order=index,
            )
            for index in range(12)
        ])
        db.commit()

    pages = [
        session_request(
            client,
            "GET",
            f"/api/system/lessons?page={page}",
            "moderator-token",
        ).json()
        for page in (1, 2)
    ]
    assert pages[0]["page_size"] == 12
    assert pages[0]["total"] == 13
    assert pages[0]["pages"] == 2
    assert len(pages[0]["items"]) == 12
    assert len(pages[1]["items"]) == 1
    ids = [lesson["id"] for page in pages for lesson in page["items"]]
    assert len(ids) == len(set(ids)) == 13


def test_admin_cannot_delete_self(system_api):
    client, ids = system_api
    response = session_request(
        client,
        "DELETE",
        f"/api/system/profiles/{ids['admin']}",
        "admin-token",
        json={"csrfToken": "csrf"},
    )
    assert response.status_code == 409


def test_manager_can_copy_lesson_and_building(system_api):
    client, _ = system_api
    lesson = session_request(client, "GET", "/api/system/lessons", "moderator-token").json()["items"][0]
    copied_lesson = session_request(
        client,
        "POST",
        f"/api/system/lessons/{lesson['id']}/copy",
        "moderator-token",
        json={"key": "lesson-copy", "language_code": "en", "title": "Copied lesson", "csrfToken": "csrf"},
    )
    assert copied_lesson.status_code == 200
    assert copied_lesson.json()["status"] == "draft"

    csrf = session_request(client, "GET", "/api/auth/csrf", "moderator-token").json()["csrfToken"]
    building = session_request(client, "GET", "/api/system/buildings", "moderator-token").json()["items"][0]
    copied_building = session_request(
        client,
        "POST",
        f"/api/system/buildings/{building['key']}/copy",
        "moderator-token",
        json={"key": "library-copy", "name": "Copied library", "csrfToken": csrf},
    )
    assert copied_building.status_code == 200
    assert copied_building.json()["name"] == "Copied library"
    assert copied_building.json()["language_json"] == building["language_json"]


def test_admin_and_moderator_mutations_are_audited_without_values(caplog, system_api):
    client, ids = system_api
    caplog.set_level("INFO", logger="backend.api_routers.system_api")
    building = {
        "key": "audit-building",
        "name": "Audit Building",
        "purpose": "Audit test",
        "creator_type": "human",
        "creator_id": None,
        "impact_scores": {},
        "metadata_json": {},
        "language_json": {"en": {"name": "Audit Building"}, "vi": {"name": "Tòa nhà"}},
        "csrfToken": "csrf",
    }
    created = session_request(
        client,
        "POST",
        "/api/system/buildings",
        "moderator-token",
        json=building,
    )
    assert created.status_code == 200
    update_csrf = session_request(
        client, "GET", "/api/auth/csrf", "moderator-token"
    ).json()["csrfToken"]
    updated = session_request(
        client,
        "PUT",
        f"/api/system/buildings/{created.json()['key']}",
        "moderator-token",
        json={
            **building,
            "name": "Updated Audit Building",
            "language_json": {"en": {"name": "Updated Audit Building"}, "vi": {"name": "Tòa nhà"}},
            "csrfToken": update_csrf,
        },
    )
    assert updated.status_code == 200
    assert updated.json()["language_json"]["en"]["name"] == "Updated Audit Building"
    profile_csrf = session_request(
        client, "GET", "/api/auth/csrf", "admin-token"
    ).json()["csrfToken"]
    profile_update = session_request(
        client,
        "PATCH",
        f"/api/system/profiles/{ids['normal']}",
        "admin-token",
        json={"display_name": "Updated Player", "csrfToken": profile_csrf},
    )
    assert profile_update.status_code == 200

    events = [
        json.loads(record.getMessage().split(" ", 1)[1])
        for record in caplog.records
        if record.name == "backend.api_routers.system_api"
        and record.getMessage().startswith("manager_api_mutation ")
    ]
    assert any(
        event["actor_profile_id"] == ids["moderator"]
        and event["actor_role"] == "moderator"
        and event["action"] == "updated"
        and event["resource"] == "building"
        and event["resource_id"] == created.json()["key"]
        and "name" in event["fields"]
        for event in events
    )
    assert any(
        event["actor_profile_id"] == ids["admin"]
        and event["actor_role"] == "administrator"
        and event["action"] == "updated"
        and event["resource"] == "profile"
        and event["resource_id"] == ids["normal"]
        and event["fields"] == ["display_name"]
        for event in events
    )
    assert "Updated Audit Building" not in caplog.text
    assert "Updated Player" not in caplog.text


def test_manager_sets_and_copies_lesson_unlock_category(system_api):
    client, _ = system_api
    categories = session_request(client, "GET", "/api/system/building-categories", "moderator-token").json()
    assert {item["id"] for item in categories} == {item["id"] for item in load_catalog()["categories"]}
    payload = {
        "key": "custom-lesson", "language_code": "en", "title": "Custom lesson",
        "difficulty": "medium", "impact_scores": {}, "content_json": {}, "answer_key_json": {},
        "metadata_json": {"source": "manual"}, "unlock_category_id": "education", "csrfToken": "csrf",
    }
    created = session_request(client, "POST", "/api/system/lessons", "moderator-token", json=payload)
    assert created.status_code == 200
    assert created.json()["unlock_category_id"] == "education"
    assert created.json()["metadata_json"]["source"] == "manual"
    csrf = session_request(client, "GET", "/api/auth/csrf", "moderator-token").json()["csrfToken"]
    updated = session_request(client, "PUT", f"/api/system/lessons/{created.json()['id']}",
                              "moderator-token", json={**payload, "unlock_category_id": "healthcare", "csrfToken": csrf})
    assert updated.status_code == 200
    assert updated.json()["metadata_json"]["unlock_category_id"] == "healthcare"
    csrf = session_request(client, "GET", "/api/auth/csrf", "moderator-token").json()["csrfToken"]
    copied = session_request(client, "POST", f"/api/system/lessons/{created.json()['id']}/copy",
                            "moderator-token", json={"key": "custom-copy", "language_code": "en",
                                                      "unlock_category_id": "religion", "csrfToken": csrf})
    assert copied.status_code == 200
    assert copied.json()["unlock_category_id"] == "religion"
    invalid = session_request(client, "POST", "/api/system/lessons", "moderator-token",
                              json={**payload, "unlock_category_id": "not-a-category"})
    assert invalid.status_code == 422


def test_lesson_video_is_admin_managed_and_canonicalized(system_api):
    client, _ = system_api
    lesson = session_request(
        client,
        "GET",
        "/api/system/lessons",
        "admin-token",
    ).json()["items"][0]
    payload = {
        key: lesson[key]
        for key in (
            "key",
            "language_code",
            "title",
            "difficulty",
            "creator_type",
            "creator_id",
            "impact_scores",
            "content_json",
            "answer_key_json",
            "metadata_json",
            "unlock_category_id",
            "status",
            "sort_order",
        )
    }
    payload.update({
        "primary_video_url": "https://youtu.be/dQw4w9WgXcQ?t=5",
        "csrfToken": session_request(
            client, "GET", "/api/auth/csrf", "admin-token"
        ).json()["csrfToken"],
    })

    updated = session_request(
        client,
        "PUT",
        f"/api/system/lessons/{lesson['id']}",
        "admin-token",
        json=payload,
    )
    assert updated.status_code == 200
    assert (
        updated.json()["primary_video_url"]
        == "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
    )

    unchanged = session_request(
        client,
        "PUT",
        f"/api/system/lessons/{lesson['id']}",
        "moderator-token",
        json={
            key: value
            for key, value in payload.items()
            if key not in {"primary_video_url", "csrfToken"}
        } | {"csrfToken": "csrf"},
    )
    assert unchanged.status_code == 200
    assert (
        unchanged.json()["primary_video_url"]
        == "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
    )

    forbidden = session_request(
        client,
        "PUT",
        f"/api/system/lessons/{lesson['id']}",
        "moderator-token",
        json={
            **payload,
            "primary_video_url": "https://youtu.be/9bZkp7q19f0",
            "csrfToken": "csrf",
        },
    )
    assert forbidden.status_code == 403

    invalid = session_request(
        client,
        "PUT",
        f"/api/system/lessons/{lesson['id']}",
        "admin-token",
        json={
            **payload,
            "primary_video_url": "https://example.com/not-youtube",
            "csrfToken": session_request(
                client, "GET", "/api/auth/csrf", "admin-token"
            ).json()["csrfToken"],
        },
    )
    assert invalid.status_code == 422


def test_profile_list_defaults_to_ten_and_pages_stably(system_api):
    client, fixture_data = system_api
    with fixture_data["factory"]() as db:
        db.add_all([
            UserProfile(
                display_name=f"Player {index}",
                login_email=f"player-{index}@example.com",
                created_at=datetime(2025, 1, 1, tzinfo=timezone.utc) + timedelta(minutes=index),
            )
            for index in range(9)
        ])
        db.commit()

    pages = [
        session_request(
            client,
            "GET",
            f"/api/system/profiles?page={page}",
            "moderator-token",
        ).json()
        for page in (1, 2)
    ]
    assert pages[0]["page_size"] == 10
    assert pages[0]["total"] == 12
    assert pages[0]["pages"] == 2
    assert len(pages[0]["items"]) == 10
    assert len(pages[1]["items"]) == 2
    ids = [profile["id"] for page in pages for profile in page["items"]]
    assert len(ids) == len(set(ids)) == 12
    assert all("password_hash" not in profile for page in pages for profile in page["items"])


def test_building_category_filter_uses_catalog_purpose_codes(system_api):
    client, fixture_data = system_api
    with fixture_data["factory"]() as db:
        db.add_all([
            Building(
                key="housing-building",
                name="Housing building",
                purpose="housing",
                creator_type="human",
                impact_scores={},
                metadata_json={"category": "housing"},
                language_json={"en": {"name": "Housing building"}},
            ),
            Building(
                key="park-building",
                name="Park building",
                purpose="green_space",
                creator_type="human",
                impact_scores={},
                metadata_json={"category": "green_space"},
                language_json={"en": {"name": "Park building"}},
            ),
        ])
        db.commit()

    all_buildings = session_request(client, "GET", "/api/system/buildings", "moderator-token").json()
    expected_codes = [category["id"] for category in load_catalog()["categories"]]
    assert all_buildings["category_purpose_codes"] == expected_codes

    filtered = session_request(
        client,
        "GET",
        "/api/system/buildings?category_purpose_code=housing",
        "moderator-token",
    ).json()
    assert filtered["total"] == 1
    assert [item["key"] for item in filtered["items"]] == ["housing-building"]
    assert filtered["category_purpose_codes"] == expected_codes

    no_matches = session_request(
        client,
        "GET",
        "/api/system/buildings?category_purpose_code=not_a_catalog_category",
        "moderator-token",
    ).json()
    assert no_matches["total"] == 0
    assert no_matches["category_purpose_codes"] == expected_codes


def test_building_list_defaults_to_twelve_and_pages_stably(system_api):
    client, fixture_data = system_api
    with fixture_data["factory"]() as db:
        db.add_all([
            Building(
                key=f"page-building-{index}",
                name=f"Page building {index}",
                purpose="housing",
                creator_type="human",
                impact_scores={},
                metadata_json={"category": "housing"},
                language_json={"en": {"name": f"Page building {index}"}},
            )
            for index in range(12)
        ])
        db.commit()

    pages = [
        session_request(
            client,
            "GET",
            f"/api/system/buildings?page={page}",
            "moderator-token",
        ).json()
        for page in (1, 2)
    ]
    assert pages[0]["page_size"] == 12
    assert pages[0]["total"] == 13
    assert pages[0]["pages"] == 2
    assert len(pages[0]["items"]) == 12
    assert len(pages[1]["items"]) == 1
    ids = [building["key"] for page in pages for building in page["items"]]
    assert len(ids) == len(set(ids)) == 13
    assert pages[0]["category_purpose_codes"] == pages[1]["category_purpose_codes"]


def test_building_locales_share_one_row_and_support_filters(system_api):
    client, fixture_data = system_api
    with fixture_data["factory"]() as db:
        building = db.get(Building, "library")
        building.language_json = {
            "en": {"name": "Library"},
            "vi": {"name": "Thư viện"},
        }
        db.commit()

    summary = session_request(client, "GET", "/api/system/summary", "moderator-token").json()
    assert summary["buildings"]["total"] == 1
    assert summary["buildings"]["languages"] == 2
    report = session_request(client, "GET", "/api/system/insights", "moderator-token").json()
    assert report["buildings"]["total"] == 1
    assert {row["label"]: row["count"] for row in report["buildings"]["languages"]} == {"en": 1, "vi": 1}
    for language in ("en", "vi"):
        response = session_request(
            client, "GET", f"/api/system/buildings?language_code={language}", "moderator-token"
        )
        assert response.status_code == 200
        assert [item["key"] for item in response.json()["items"]] == ["library"]
    assert session_request(
        client, "GET", "/api/system/buildings?language_code=fr", "moderator-token"
    ).json()["total"] == 0
    assert session_request(
        client, "GET", "/api/system/buildings", "moderator-token", params={"search": "Thư viện"}
    ).json()["total"] == 1


def test_building_rejects_duplicate_keys_and_invalid_translations(system_api):
    client, _ = system_api
    payload = {
        "key": "library", "name": "Another library", "purpose": "Learning",
        "impact_scores": {}, "metadata_json": {},
        "language_json": {"en": {"name": "Library"}, "vi": {"name": "Thư viện"}},
        "csrfToken": "csrf",
    }
    response = session_request(client, "POST", "/api/system/buildings", "moderator-token", json=payload)
    assert response.status_code == 409
    csrf = session_request(client, "GET", "/api/auth/csrf", "moderator-token").json()["csrfToken"]
    payload.update(key="new-library", language_json={"vi": {"name": " "}}, csrfToken=csrf)
    assert session_request(client, "POST", "/api/system/buildings", "moderator-token", json=payload).status_code == 422
    assert session_request(
        client, "POST", "/api/system/buildings/library/copy", "moderator-token",
        json={"key": "copy", "language_json": {}, "csrfToken": csrf},
    ).status_code == 422


def test_building_educational_fields_create_update_copy_and_validation(system_api):
    client, _ = system_api
    activity = {"en": ["Read books"], "vi": ["Đọc sách"]}
    history = {"events": [{
        "date": "1900", "description": {"en": "Opened", "vi": "Khai trương"},
        "source": "Example municipal archive",
    }]}
    payload = {
        "key": "historic-library", "name": "Historic library", "purpose": "Learning",
        "impact_scores": {}, "metadata_json": {},
        "language_json": {"en": {"name": "Library"}, "vi": {"name": "Thư viện"}},
        "activity_log": activity, "history": history, "csrfToken": "csrf",
    }
    created = session_request(client, "POST", "/api/system/buildings", "moderator-token", json=payload)
    assert created.status_code == 200, created.text
    record = created.json()
    assert record["activity_log"] == activity and record["history"] == history
    created_at = datetime.fromisoformat(record["created_at"])
    updated_at = datetime.fromisoformat(record["updated_at"])
    assert created_at.tzinfo is not None and updated_at.tzinfo is not None
    csrf = session_request(client, "GET", "/api/auth/csrf", "moderator-token").json()["csrfToken"]
    updated = session_request(
        client, "PUT", "/api/system/buildings/historic-library", "moderator-token",
        json={**payload, "name": "Renamed", "csrfToken": csrf},
    )
    assert updated.status_code == 200
    assert updated.json()["created_at"] == record["created_at"]
    assert datetime.fromisoformat(updated.json()["updated_at"]) > updated_at
    csrf = session_request(client, "GET", "/api/auth/csrf", "moderator-token").json()["csrfToken"]
    copied = session_request(
        client, "POST", "/api/system/buildings/historic-library/copy", "moderator-token",
        json={"key": "historic-library-copy", "csrfToken": csrf},
    )
    assert copied.status_code == 200
    assert copied.json()["activity_log"] == activity and copied.json()["history"] == history
    assert copied.json()["created_at"] != record["created_at"]
    csrf = session_request(client, "GET", "/api/auth/csrf", "moderator-token").json()["csrfToken"]
    assert session_request(
        client, "POST", "/api/system/buildings/historic-library/copy", "moderator-token",
        json={"key": "invalid", "history": {"events": [{"date": "1900"}]}, "csrfToken": csrf},
    ).status_code == 422
    assert session_request(
        client, "PUT", "/api/system/buildings/historic-library", "moderator-token",
        json={**payload, "activity_log": {"en": "Read books"}, "csrfToken": csrf},
    ).status_code == 422
    csrf = session_request(client, "GET", "/api/auth/csrf", "moderator-token").json()["csrfToken"]
    legacy_payload = {key: value for key, value in payload.items() if key not in ("activity_log", "history")}
    preserved = session_request(
        client, "PUT", "/api/system/buildings/historic-library", "moderator-token",
        json={**legacy_payload, "csrfToken": csrf},
    )
    assert preserved.status_code == 200
    assert preserved.json()["activity_log"] == activity and preserved.json()["history"] == history


def test_manager_can_read_game_insights(system_api):
    client, _ = system_api
    response = session_request(client, "GET", "/api/system/insights", "moderator-token")
    assert response.status_code == 200
    payload = response.json()
    assert {"lessons", "buildings", "leaderboard"} <= payload.keys()
    assert payload["lessons"]["total"] == 1
    assert payload["buildings"]["total"] == 1


def test_insights_reports_have_correct_denominators_and_exclude_invalid_scores(system_api):
    client, fixture_data = system_api
    with fixture_data["factory"]() as db:
        db.add_all([
            Lesson(
                key="published-hard",
                language_code="en",
                title="Published hard lesson",
                difficulty="hard",
                creator_type="human",
                impact_scores={},
                content_json={},
                answer_key_json={},
                metadata_json={},
                status="published",
            ),
            Lesson(
                key="published-vi",
                language_code="vi",
                title="Bài học đã xuất bản",
                difficulty="medium",
                creator_type="human",
                impact_scores={},
                content_json={},
                answer_key_json={},
                metadata_json={},
                status="published",
            ),
            Building(
                key="school",
                name="School",
                purpose="Education",
                creator_type="human",
                impact_scores={},
                metadata_json={"category": "education"},
                language_json={"en": {"name": "School"}},
            ),
            Building(
                key="park",
                name="Công viên",
                purpose="Green space",
                creator_type="human",
                impact_scores={},
                metadata_json={"category": "green_space"},
                language_json={"vi": {"name": "Công viên"}},
            ),
        ])
        for owner, score_value in (
            (fixture_data["admin"], 60),
            (fixture_data["admin"], 85),
            (fixture_data["moderator"], 80),
            (fixture_data["normal"], 101),
        ):
            db.add(SimulationRun(
                profile_id=owner,
                rule_id=1,
                rule_version=1,
                city_input={"placements": [{"type": "home"}]},
                result={"summary": {"score": score_value}},
            ))
        db.add(SimulationRun(
            profile_id=fixture_data["normal"],
            rule_id=1,
            rule_version=1,
            city_input={"placements": [{"type": "home"}]},
            result={"summary": {}},
        ))
        db.commit()

    report = session_request(client, "GET", "/api/system/insights", "moderator-token")
    assert report.status_code == 200
    payload = report.json()
    lessons = payload["lessons"]
    assert lessons["total"] == 3
    assert lessons["published"] == 2
    assert lessons["unpublished"] == 1
    assert lessons["published_rate"] == 66.7
    assert lessons["language_count"] == 2
    assert lessons["published_languages"] == 2
    assert {row["label"]: row["published_rate"] for row in lessons["languages"]} == {
        "en": 50.0,
        "vi": 100.0,
    }

    buildings = payload["buildings"]
    assert buildings["total"] == 3
    assert buildings["category_count"] == 3
    assert buildings["uncategorized"] == 1

    leaderboard = payload["leaderboard"]
    assert payload["leaderboard_summary"] == {
        "scored_players": 2,
        "scored_simulations": 3,
        "average_score": 75.0,
    }
    assert [row["best_score"] for row in leaderboard] == [85, 80]
    assert leaderboard[0]["scored_simulations"] == 2
    assert "profile_id" not in leaderboard[0]


def test_admin_can_create_profile(system_api):
    client, _ = system_api
    response = session_request(
        client,
        "POST",
        "/api/system/profiles",
        "admin-token",
        json={
            "display_name": "New moderator",
            "email": "new-moderator@example.com",
            "login_email": "new-moderator@example.com",
            "profile_role": 2,
            "password": "valid-profile-password",
            "csrfToken": "csrf",
        },
    )
    assert response.status_code == 200
    assert response.json()["profile_role"] == 2
    assert response.json()["profile_status"] == 1
    assert response.json()["created_at"]
    assert response.json()["updated_at"]
    assert response.json()["last_login_at"] is None
    assert response.json()["has_local_password"] is True
    assert "password_hash" not in response.json()


def test_admin_password_reset_updates_hash_revokes_sessions_and_audits(caplog, system_api):
    client, ids = system_api
    new_password = "new-player-password-123"
    with ids["factory"]() as db:
        player = db.get(UserProfile, ids["normal"])
        player.password_hash = hasher.hash("old-player-password-123")
        db.commit()

    csrf = session_request(client, "GET", "/api/auth/csrf", "admin-token").json()["csrfToken"]
    caplog.set_level("INFO", logger="backend.api_routers.system_api")
    response = session_request(
        client,
        "POST",
        f"/api/system/profiles/{ids['normal']}/reset-password",
        "admin-token",
        json={
            "password": new_password,
            "confirmPassword": new_password,
            "csrfToken": csrf,
        },
    )

    assert response.status_code == 204
    with ids["factory"]() as db:
        player = db.get(UserProfile, ids["normal"])
        assert hasher.verify(player.password_hash, new_password)
        assert db.get(UserSession, digest("normal-token")) is None
        assert db.get(UserSession, digest("admin-token")) is not None
    assert session_request(client, "GET", "/api/system/summary", "normal-token").status_code == 401
    audit = next(
        record for record in caplog.records
        if record.name == "backend.api_routers.system_api"
        and record.getMessage().startswith("admin_password_reset ")
    )
    event = json.loads(audit.getMessage().split(" ", 1)[1])
    assert event["actor_profile_id"] == ids["admin"]
    assert event["target_profile_id"] == ids["normal"]
    assert event["occurred_at"]
    assert new_password not in audit.getMessage()


def test_password_reset_is_admin_only_local_only_and_not_self_service(system_api):
    client, ids = system_api
    request_body = {"password": "temporary-password-123", "confirmPassword": "temporary-password-123", "csrfToken": "csrf"}
    assert session_request(
        client,
        "POST",
        f"/api/system/profiles/{ids['normal']}/reset-password",
        "moderator-token",
        json=request_body,
    ).status_code == 403

    local_only_reset = session_request(
        client,
        "POST",
        f"/api/system/profiles/{ids['normal']}/reset-password",
        "admin-token",
        json=request_body,
    )
    assert local_only_reset.status_code == 409
    assert "local password" in local_only_reset.json()["detail"]

    request_body["csrfToken"] = session_request(client, "GET", "/api/auth/csrf", "admin-token").json()["csrfToken"]
    self_reset = session_request(
        client,
        "POST",
        f"/api/system/profiles/{ids['admin']}/reset-password",
        "admin-token",
        json=request_body,
    )
    assert self_reset.status_code == 409
    assert "own password" in self_reset.json()["detail"]

    legacy_password_patch = session_request(
        client,
        "PATCH",
        f"/api/system/profiles/{ids['normal']}",
        "admin-token",
        json={"password": "temporary-password-123", "csrfToken": "csrf"},
    )
    assert legacy_password_patch.status_code == 422
