"""Player consent for sharing the latest leaderboard result."""

from sqlalchemy import Boolean, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base


class LeaderboardSharing(Base):
    """Store an explicit, revocable per-profile sharing preference."""

    __tablename__ = "edp_leaderboard_sharing"

    profile_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("edp_user_profiles.id", ondelete="CASCADE"), primary_key=True
    )
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
