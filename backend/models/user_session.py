from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base


class UserSession(Base):
    __tablename__ = "edp_user_sessions"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    profile_id: Mapped[str] = mapped_column(
        ForeignKey("edp_user_profiles.id", ondelete="CASCADE")
    )
    csrf_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    game_state: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    game_state_revision: Mapped[int] = mapped_column(Integer, default=0)
