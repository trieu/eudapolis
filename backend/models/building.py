from sqlalchemy import JSON, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base


class Building(Base):
    __tablename__ = "edp_buildings"
    __table_args__ = (UniqueConstraint("key", "language_code"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(80), index=True)
    language_code: Mapped[str] = mapped_column(String(16), index=True)
    name: Mapped[str] = mapped_column(String(200))
    purpose: Mapped[str] = mapped_column(String(300))
    creator_type: Mapped[str] = mapped_column(String(10), default="human")
    creator_id: Mapped[str | None] = mapped_column(String(200), nullable=True, default="human")
    impact_scores: Mapped[dict] = mapped_column(JSON)
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON)
