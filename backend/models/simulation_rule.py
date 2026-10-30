from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, now


class SimulationRule(Base):
    __tablename__ = "edp_simulation_rules"
    __table_args__ = (UniqueConstraint("name", "version"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    version: Mapped[int] = mapped_column(Integer)
    active: Mapped[bool] = mapped_column(Boolean, default=False)
    engine_type: Mapped[str] = mapped_column(String(30), default="deterministic")
    weather_data_id: Mapped[int] = mapped_column(ForeignKey("edp_weather_data.id"))
    economics_data_id: Mapped[int] = mapped_column(ForeignKey("edp_economics_data.id"))
    demographics_data_id: Mapped[int] = mapped_column(ForeignKey("edp_demographics_data.id"))
    hyperparameters: Mapped[dict] = mapped_column(JSON)
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, default=dict)
    # Agent/model configuration is descriptive only; no untrusted model code is executed.
    agent_config: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
