from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    JSON,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import Uuid

from backend.models.base import Base


class EnvironmentData(Base):
    """Immutable version of one map's environmental state and hazards."""

    __tablename__ = "edp_environment_data"
    __table_args__ = (
        UniqueConstraint(
            "map_id", "state_version", name="uq_edp_environment_map_version"
        ),
        UniqueConstraint("id", "map_id", name="uq_edp_environment_id_map"),
        CheckConstraint(
            "jsonb_typeof(environment_state) = 'object'",
            name="ck_edp_environment_state_object",
        ).ddl_if(dialect="postgresql"),
        CheckConstraint(
            "jsonb_typeof(resource_state) = 'object'",
            name="ck_edp_environment_resource_object",
        ).ddl_if(dialect="postgresql"),
        CheckConstraint(
            "jsonb_typeof(hazard_state) = 'object'",
            name="ck_edp_environment_hazard_object",
        ).ddl_if(dialect="postgresql"),
        Index("ix_edp_environment_map_year", "map_id", text("simulation_year DESC")),
    )

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer(), "sqlite"),
        Identity(),
        primary_key=True,
    )
    map_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False),
        ForeignKey("edp_city_maps.id", ondelete="CASCADE"),
        nullable=False,
    )
    state_version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default="1"
    )
    simulation_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    environment_state: Mapped[dict] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=False,
        default=dict,
        server_default=text("'{}'"),
    )
    resource_state: Mapped[dict] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=False,
        default=dict,
        server_default=text("'{}'"),
    )
    hazard_state: Mapped[dict] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=False,
        default=dict,
        server_default=text("'{}'"),
    )
    metadata_json: Mapped[dict] = mapped_column(
        "metadata",
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=False,
        default=dict,
        server_default=text("'{}'"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
