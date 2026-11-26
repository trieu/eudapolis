from typing import Any

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base


class Lesson(Base):
    __tablename__ = "edp_lessons"

    __table_args__ = (
        UniqueConstraint(
            "key",
            "language_code",
            name="uq_lesson_key_language",
        ),
        CheckConstraint(
            "difficulty IN ('easy', 'medium', 'hard')",
            name="ck_lesson_difficulty",
        ),
        CheckConstraint(
            "status IN ('draft', 'published', 'archived')",
            name="ck_lesson_status",
        ),
        Index(
            "ix_edp_lessons_language_status_sort",
            "language_code",
            "status",
            "sort_order",
        ),
    )

    # Primary key
    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    # Business key
    key: Mapped[str] = mapped_column(
        String(80),
        nullable=False,
        index=True,
    )

    language_code: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        index=True,
    )

    title: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    difficulty: Mapped[str] = mapped_column(
        String(10),
        nullable=False,
        index=True,
    )

    # human / ai / system
    creator_type: Mapped[str] = mapped_column(
        String(10),
        nullable=False,
        default="human",
    )

    creator_id: Mapped[str | None] = mapped_column(
        String(200),
        nullable=True,
    )
    # URL to the primary media asset (for example, an image) for the lesson.
    primary_media_url: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
        default=None,
    )

    # URL to the primary YouTube video for the lesson.
    primary_video_url: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
        default=None,
    )

    # Authoritative values from catalog.json.
    impact_scores: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
    )

    # Player-facing content.
    content_json: Mapped[dict[str, Any]] = mapped_column(
        "content",
        JSON,
        nullable=False,
        default=dict,
    )

    # Must never be exposed through the public lesson API.
    answer_key_json: Mapped[dict[str, Any]] = mapped_column(
        "answer_key",
        JSON,
        nullable=False,
        default=dict,
    )

    # Generation metadata, not lesson content.
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        "metadata",
        JSON,
        nullable=False,
        default=dict,
    )

    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="draft",
        index=True,
    )

    sort_order: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        index=True,
    )