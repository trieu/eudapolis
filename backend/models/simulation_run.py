from datetime import datetime
from uuid import uuid4

from sqlalchemy import DateTime, ForeignKey, Index, Integer, JSON, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, now


class SimulationRun(Base):
    __tablename__ = "edp_simulation_runs"
    __table_args__ = (Index("ix_simulation_runs_profile_created", "profile_id", "created_at", "id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    profile_id: Mapped[str] = mapped_column(
        ForeignKey("edp_user_profiles.id", ondelete="CASCADE")
    )
    city_map_id: Mapped[str | None] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("edp_city_maps.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    rule_id: Mapped[int] = mapped_column(ForeignKey("edp_simulation_rules.id"))
    rule_version: Mapped[int] = mapped_column(Integer)
    city_input: Mapped[dict] = mapped_column(JSON)
    result: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
