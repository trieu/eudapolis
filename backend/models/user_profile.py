from datetime import datetime
from uuid import uuid4

from sqlalchemy import Boolean, CheckConstraint, DateTime, Integer, JSON, String, func
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base

PROFILE_ROLE_NORMAL = 1
PROFILE_ROLE_MODERATOR = 2
PROFILE_ROLE_ADMIN = 3

PROFILE_STATUS_PENDING = 0
PROFILE_STATUS_ACTIVE = 1
PROFILE_STATUS_INACTIVE = 2
PROFILE_STATUS_BANNED = 3


class UserProfile(Base):
    __tablename__ = "edp_user_profiles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    google_sub: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True)
    display_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    # 1 = Normal user
    # 2 = Moderator
    # 3 = Admin
    profile_role: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=PROFILE_ROLE_NORMAL,
        server_default="1",
    )
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    login_email: Mapped[str | None] = mapped_column(String(320), unique=True, nullable=True)
    password_hash: Mapped[str | None] = mapped_column(String(512), nullable=True)
    game_state: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    game_state_revision: Mapped[int] = mapped_column(Integer, default=0)
    # SQL expression default also supports databases created before the server default.
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=func.now(),
        server_default=func.now(),
    )
    # PostgreSQL NOW() on insert and ORM UPDATE statements.
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
    # Updated only by successful authentication/linking flows.
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    profile_status: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=PROFILE_STATUS_PENDING,
        server_default="0",
    )
    leaderboard_sharing: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )

    __table_args__ = (
        CheckConstraint(
            "profile_role IN (1, 2, 3)",
            name="ck_user_profile_role",
        ),
        CheckConstraint(
            "profile_status IN (0, 1, 2, 3)",
            name="ck_user_profile_status",
        ),
    )
