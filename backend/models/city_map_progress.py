"""Map-specific saved progress."""

from sqlalchemy import ForeignKey, Integer, JSON, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base


class CityMapProgress(Base):
    """Store a profile's independently versioned progress on one map."""

    __tablename__ = "edp_city_map_progress"

    profile_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("edp_user_profiles.id", ondelete="CASCADE"), primary_key=True
    )
    city_map_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("edp_city_maps.id", ondelete="CASCADE"), primary_key=True
    )
    state: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
