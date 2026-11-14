"""Generate missing lesson images and safely attach them to PostgreSQL lessons."""

from __future__ import annotations

import logging
import os
from collections.abc import Callable
from typing import Protocol

from dotenv import load_dotenv
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from backend.models.lesson import Lesson
from backend.services.lesson_media import LessonMediaService
from backend.utils.logging_utils import get_logger
from backend.utils.redis_utils import invalidate_content_cache
from backend.utils.media_generation import (
    GeneratedImage,
    LessonImageGenerator,
    build_lesson_image_context,
)

logger = get_logger("backend.scripts.seed_lesson_images")

SessionFactory = Callable[[], Session]

DEFAULT_DIFFICULTY = "easy"
DEFAULT_LANGUAGE_CODE = "vi"


class LessonImageGeneratorProtocol(Protocol):
    """Generate an illustration from serialized lesson content."""

    def generate(self, lesson_content: str, /) -> GeneratedImage:
        """Return the generated lesson image."""
        ...


def seed_missing_lesson_images(
    session_factory: SessionFactory,
    generator: LessonImageGeneratorProtocol,
    media_service: LessonMediaService,
) -> tuple[int, int, int, int]:
    """Generate missing images, reuse valid files, and preserve existing media."""
    with session_factory() as session:
        lessons = session.execute(
            select(
                Lesson.id,
                Lesson.key,
                Lesson.language_code,
                Lesson.title,
                Lesson.content_json,
            )
            .where(
                Lesson.primary_media_url.is_(None),
                Lesson.difficulty == DEFAULT_DIFFICULTY,
                Lesson.language_code == DEFAULT_LANGUAGE_CODE,
            )
            .order_by(Lesson.sort_order.asc())
        ).all()

    generated_count = 0
    reused_count = 0
    skipped_count = 0
    failed_count = 0
    total = len(lessons)
    if total == 0:
        logger.info(
            "No lessons have a NULL primary_media_url for difficulty=%s language=%s.",
            DEFAULT_DIFFICULTY,
            DEFAULT_LANGUAGE_CODE,
        )
        return generated_count, reused_count, skipped_count, failed_count

    logger.info(
        "Found %d lessons with a NULL primary_media_url for difficulty=%s language=%s.",
        total,
        DEFAULT_DIFFICULTY,
        DEFAULT_LANGUAGE_CODE,
    )

    for position, row in enumerate(lessons, start=1):
        try:
            logger.info(
                "Checking lesson image %d/%d: key=%s language=%s",
                position,
                total,
                row.key,
                row.language_code,
            )

            # Reuse an image left by an interrupted run before making another provider call.
            with session_factory() as session:
                existing_url = media_service.attach_existing_generated_asset_if_empty(
                    session,
                    row.id,
                    row.key,
                    row.language_code,
                )

            if existing_url is not None:
                invalidate_content_cache([row.language_code])
                reused_count += 1
                logger.info("Attached existing lesson image: %s", existing_url)
                continue

            if not _lesson_still_needs_image(
                session_factory,
                row.id,
                row.key,
                row.language_code,
            ):
                skipped_count += 1
                logger.info(
                    "Skipped lesson because its media or identity changed: "
                    "key=%s language=%s",
                    row.key,
                    row.language_code,
                )
                continue

            lesson_content = build_lesson_image_context(row.title, row.content_json)
            logger.info(
                "Generating lesson image: key=%s language=%s",
                row.key,
                row.language_code,
            )
            generated = generator.generate(lesson_content)
            with session_factory() as session:
                media_url = media_service.set_lesson_media_if_empty(
                    session,
                    row.id,
                    row.key,
                    row.language_code,
                    generated.content,
                    generated.media_type,
                )

            if media_url is not None:
                invalidate_content_cache([row.language_code])
                generated_count += 1
                logger.info("Saved lesson image: %s", media_url)
            else:
                skipped_count += 1
                logger.info(
                    "Skipped lesson image because the lesson changed or media was set: "
                    "key=%s language=%s",
                    row.key,
                    row.language_code,
                )
        except Exception:
            failed_count += 1
            logger.exception(
                "Failed to seed lesson image; continuing with remaining lessons: "
                "key=%s language=%s",
                row.key,
                row.language_code,
            )

    return generated_count, reused_count, skipped_count, failed_count


def _lesson_still_needs_image(
    session_factory: SessionFactory,
    lesson_id: int,
    lesson_key: str,
    language_code: str,
) -> bool:
    """Recheck the seed candidate after file reuse before requesting an image."""
    with session_factory() as session:
        return session.scalar(
            select(Lesson.id).where(
                Lesson.id == lesson_id,
                Lesson.key == lesson_key,
                Lesson.language_code == language_code,
                Lesson.primary_media_url.is_(None),
            )
        ) is not None


def main() -> None:
    """Run the resumable lesson-image generation command."""
    load_dotenv(override=False)
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise RuntimeError("DATABASE_URL is missing from environment or .env")
    engine = create_engine(database_url, pool_pre_ping=True)
    factory = sessionmaker(bind=engine, expire_on_commit=False, class_=Session)
    try:
        generated, reused, skipped, failed = seed_missing_lesson_images(
            factory,
            LessonImageGenerator(),
            LessonMediaService(),
        )
        logger.info(
            "Lesson image seeding complete: generated=%d reused=%d skipped=%d failed=%d",
            generated,
            reused,
            skipped,
            failed,
        )
        if failed:
            raise SystemExit(1)
    finally:
        engine.dispose()


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    main()