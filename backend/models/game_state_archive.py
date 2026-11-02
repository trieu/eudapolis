from datetime import datetime
from uuid import uuid4

from sqlalchemy import DateTime, ForeignKey, JSON, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, now


class GameStateArchive(Base):
    __tablename__ = "edp_game_state_archives"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    profile_id: Mapped[str] = mapped_column(
        ForeignKey("edp_user_profiles.id", ondelete="CASCADE"),
        index=True,
    )
    city_map_id: Mapped[str | None] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("edp_city_maps.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    source: Mapped[str] = mapped_column(String(30))
    state: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
