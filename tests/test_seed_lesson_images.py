import os
import shutil
import subprocess
from pathlib import Path

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.models.base import Base
from backend.models.lesson import Lesson
from backend.scripts.seed_lesson_images import seed_missing_lesson_images
from backend.services.lesson_media import LessonMediaService
from backend.utils.media_generation import GeneratedImage


IMAGE_BYTES = b"\x89PNG\r\n\x1a\nseeded-image"


def create_lesson(key, language_code, media_url=None):
    return Lesson(
        key=key,
        language_code=language_code,
        title=f"{key} lesson",
        difficulty="easy",
        creator_type="human",
        primary_media_url=media_url,
        impact_scores={},
        content_json={
            "summary": "Plan a connected neighborhood.",
            "facts": ["Access changes across the neighborhood."],
            "questions": [{"prompt": "Do not include this question in the image prompt."}],
        },
        answer_key_json={},
        metadata_json={},
        status="published",
    )


def create_factory():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return engine, sessionmaker(bind=engine, expire_on_commit=False)


def test_seed_images_generates_only_missing_urls_and_preserves_existing(tmp_path):
    engine, factory = create_factory()
    media_service = LessonMediaService(tmp_path)
    prompts = []

    class FakeGenerator:
        def generate(self, lesson_content):
            prompts.append(lesson_content)
            return GeneratedImage(IMAGE_BYTES, "image/png")

    try:
        with factory() as db:
            db.add_all([
                create_lesson("with-image", "en", "https://example.com/existing.png"),
                create_lesson("needs-image", "vi"),
                create_lesson("empty-string", "en", ""),
            ])
            db.commit()

        generated, reused, skipped, failed = seed_missing_lesson_images(
            factory,
            FakeGenerator(),
            media_service,
        )

        with factory() as db:
            lessons = db.scalars(select(Lesson).order_by(Lesson.key)).all()

        assert (generated, reused, skipped, failed) == (1, 0, 0, 0)
        assert lessons[0].primary_media_url == ""
        assert lessons[1].primary_media_url == (
            "/media-assets/generated-assets/needs-image_vi.png"
        )
        assert lessons[2].primary_media_url == "https://example.com/existing.png"
        assert len(prompts) == 1
        assert "Do not include this question" not in prompts[0]
        assert (media_service.generated_directory / "needs-image_vi.png").read_bytes() == IMAGE_BYTES
        assert seed_missing_lesson_images(factory, FakeGenerator(), media_service) == (0, 0, 0, 0)
        assert len(prompts) == 1
    finally:
        engine.dispose()


def test_seed_continues_after_one_lesson_generation_exception(tmp_path):
    engine, factory = create_factory()
    media_service = LessonMediaService(tmp_path)
    attempted_lessons = []

    class PartiallyFailingGenerator:
        def generate(self, lesson_content):
            attempted_lessons.append(lesson_content)
            if '"broken lesson"' in lesson_content:
                raise RuntimeError("provider failed for this lesson")
            return GeneratedImage(IMAGE_BYTES, "image/png")

    try:
        with factory() as db:
            db.add_all([
                create_lesson("broken", "en"),
                create_lesson("successful", "en"),
            ])
            db.commit()

        assert seed_missing_lesson_images(
            factory,
            PartiallyFailingGenerator(),
            media_service,
        ) == (1, 0, 0, 1)

        with factory() as db:
            lessons = {
                lesson.key: lesson.primary_media_url
                for lesson in db.scalars(select(Lesson)).all()
            }
        assert lessons["broken"] is None
        assert lessons["successful"] == (
            "/media-assets/generated-assets/successful_en.png"
        )
        assert len(attempted_lessons) == 2
    finally:
        engine.dispose()


def test_seed_attaches_existing_valid_image_without_calling_generator(tmp_path):
    engine, factory = create_factory()
    media_service = LessonMediaService(tmp_path)
    existing_image = b"\x89PNG\r\n\x1a\npreviously-generated"
    asset = media_service.generated_directory / "resumable_en.png"
    asset.parent.mkdir(parents=True)
    asset.write_bytes(existing_image)

    class GeneratorMustNotRun:
        def generate(self, lesson_content):
            pytest.fail("Existing generated image should be reused")

    try:
        with factory() as db:
            db.add(create_lesson("resumable", "en"))
            db.commit()

        assert seed_missing_lesson_images(
            factory,
            GeneratorMustNotRun(),
            media_service,
        ) == (0, 1, 0, 0)

        with factory() as db:
            lesson = db.scalar(select(Lesson).where(Lesson.key == "resumable"))
        assert lesson is not None
        assert lesson.primary_media_url == (
            "/media-assets/generated-assets/resumable_en.png"
        )
        assert asset.read_bytes() == existing_image
    finally:
        engine.dispose()


def test_seed_preserves_admin_image_created_during_generation(tmp_path):
    engine, factory = create_factory()
    media_service = LessonMediaService(tmp_path)
    admin_image = b"\x89PNG\r\n\x1a\nadmin-image"
    asset = media_service.generated_directory / "raced-lesson_en.png"
    asset.parent.mkdir(parents=True)

    class ConcurrentAdminGenerator:
        def generate(self, _lesson_content):
            asset.write_bytes(admin_image)
            with factory() as db:
                lesson = db.scalar(select(Lesson).where(Lesson.key == "raced-lesson"))
                assert lesson is not None
                lesson.primary_media_url = "/media-assets/generated-assets/raced-lesson_en.png"
                db.commit()
            return GeneratedImage(IMAGE_BYTES, "image/png")

    try:
        with factory() as db:
            db.add(create_lesson("raced-lesson", "en"))
            db.commit()
        assert seed_missing_lesson_images(factory, ConcurrentAdminGenerator(), media_service) == (0, 0, 1, 0)
        assert asset.read_bytes() == admin_image
    finally:
        engine.dispose()


def test_seed_refuses_to_replace_existing_file_when_database_url_is_null(tmp_path):
    engine, factory = create_factory()
    media_service = LessonMediaService(tmp_path)
    asset = media_service.generated_directory / "existing_en.png"
    asset.parent.mkdir(parents=True)
    asset.write_bytes(b"manually retained image")

    class FakeGenerator:
        def generate(self, _lesson_content):
            return GeneratedImage(IMAGE_BYTES, "image/png")

    try:
        with factory() as db:
            db.add(create_lesson("existing", "en"))
            db.commit()
        assert seed_missing_lesson_images(
            factory, FakeGenerator(), media_service
        ) == (0, 0, 0, 1)
        assert asset.read_bytes() == b"manually retained image"
        with factory() as db:
            assert db.scalar(select(Lesson.primary_media_url)) is None
    finally:
        engine.dispose()


def test_seed_images_does_not_overwrite_media_set_during_generation(tmp_path):
    engine, factory = create_factory()
    media_service = LessonMediaService(tmp_path)

    class ConcurrentUpdateGenerator:
        def generate(self, _lesson_content):
            with factory() as db:
                lesson = db.scalar(select(Lesson).where(Lesson.key == "raced-lesson"))
                assert lesson is not None
                lesson.primary_media_url = "https://example.com/concurrent.png"
                db.commit()
            return GeneratedImage(IMAGE_BYTES, "image/png")

    try:
        with factory() as db:
            db.add(create_lesson("raced-lesson", "en"))
            db.commit()

        generated, reused, skipped, failed = seed_missing_lesson_images(
            factory,
            ConcurrentUpdateGenerator(),
            media_service,
        )

        with factory() as db:
            lesson = db.scalar(select(Lesson).where(Lesson.key == "raced-lesson"))

        assert (generated, reused, skipped, failed) == (0, 0, 1, 0)
        assert lesson is not None
        assert lesson.primary_media_url == "https://example.com/concurrent.png"
        assert not (
            media_service.generated_directory / "raced-lesson_en.png"
        ).exists()
    finally:
        engine.dispose()


def test_seed_does_not_call_generator_if_admin_sets_media_before_generation(tmp_path):
    engine, factory = create_factory()

    class AdminUpdateMediaService(LessonMediaService):
        def attach_existing_generated_asset_if_empty(
            self, db, lesson_id, lesson_key, language_code
        ):
            with factory() as concurrent_db:
                lesson = concurrent_db.get(Lesson, lesson_id)
                assert lesson is not None
                lesson.primary_media_url = "https://example.com/admin-image.png"
                concurrent_db.commit()
            return None

    class GeneratorMustNotRun:
        def generate(self, lesson_content):
            pytest.fail("Generator should not run after admin sets media")

    try:
        with factory() as db:
            db.add(create_lesson("admin-updated", "en"))
            db.commit()
        assert seed_missing_lesson_images(
            factory,
            GeneratorMustNotRun(),
            AdminUpdateMediaService(tmp_path),
        ) == (0, 0, 1, 0)
    finally:
        engine.dispose()


def test_seed_skips_lesson_renamed_during_generation(tmp_path):
    engine, factory = create_factory()
    media_service = LessonMediaService(tmp_path)

    class RenamingGenerator:
        def generate(self, _lesson_content):
            with factory() as db:
                lesson = db.scalar(select(Lesson).where(Lesson.key == "old-key"))
                assert lesson is not None
                lesson.key = "new-key"
                db.commit()
            return GeneratedImage(IMAGE_BYTES, "image/png")

    try:
        with factory() as db:
            db.add(create_lesson("old-key", "en"))
            db.commit()
        assert seed_missing_lesson_images(factory, RenamingGenerator(), media_service) == (0, 0, 1, 0)
        with factory() as db:
            lesson = db.scalar(select(Lesson).where(Lesson.key == "new-key"))
            assert lesson is not None
            assert lesson.primary_media_url is None
        assert not (media_service.generated_directory / "old-key_en.png").exists()
    finally:
        engine.dispose()


def test_seed_data_dispatches_lesson_images(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    shutil.copy2(Path(__file__).resolve().parents[1] / "seed_data.sh", project)
    interpreter = project / ".venv" / "bin" / "python"
    interpreter.parent.mkdir(parents=True)
    interpreter.write_text(
        '#!/bin/sh\nif [ "$1" = "-c" ]; then exit 0; fi\nprintf "%s\\n" "$@"\n',
        encoding="utf-8",
    )
    interpreter.chmod(0o755)
    environment = {**os.environ, "DATABASE_URL": "sqlite:///unused"}
    result = subprocess.run(
        [str(project / "seed_data.sh"), "lesson-images"],
        cwd=project, env=environment, capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == ["-m", "backend.scripts.seed_lesson_images"]

    invalid = subprocess.run(
        [str(project / "seed_data.sh"), "lesson-images", "--unexpected"],
        cwd=project, env=environment, capture_output=True, text=True, check=False,
    )
    assert invalid.returncode != 0
    assert "Usage: ./seed_data.sh lesson-images" in invalid.stderr
