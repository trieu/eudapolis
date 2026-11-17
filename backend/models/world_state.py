from datetime import datetime
from uuid import uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    JSON,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import Uuid

from backend.models.base import Base


class WorldState(Base):
    """Canonical aggregate snapshot linking map domains and global inputs."""

    __tablename__ = "edp_world_state"
    __table_args__ = (
        UniqueConstraint(
            "map_id",
            "simulation_year",
            "revision",
            name="uq_edp_world_state_map_year_revision",
        ),
        CheckConstraint(
            "jsonb_typeof(joint_state) = 'object'",
            name="ck_edp_world_state_joint_object",
        ).ddl_if(dialect="postgresql"),
        CheckConstraint(
            "joint_embedding IS NULL OR jsonb_typeof(joint_embedding) = 'object'",
            name="ck_edp_world_state_embedding_object",
        ).ddl_if(dialect="postgresql"),
        CheckConstraint("revision > 0", name="ck_edp_world_state_revision_positive"),
        ForeignKeyConstraint(
            ["infrastructure_data_id", "map_id"],
            ["edp_infrastructure_data.id", "edp_infrastructure_data.map_id"],
            name="edp_world_state_infrastructure_map_fkey",
        ),
        ForeignKeyConstraint(
            ["environment_data_id", "map_id"],
            ["edp_environment_data.id", "edp_environment_data.map_id"],
            name="edp_world_state_environment_map_fkey",
        ),
        ForeignKeyConstraint(
            ["governance_data_id", "map_id"],
            ["edp_governance_data.id", "edp_governance_data.map_id"],
            name="edp_world_state_governance_map_fkey",
        ),
        Index(
            "ix_edp_world_state_map_year",
            "map_id",
            text("simulation_year DESC"),
            text("revision DESC"),
        ),
        Index("ix_edp_world_state_profile_id", "profile_id"),
        Index(
            "ix_edp_world_state_joint_state_gin",
            "joint_state",
            postgresql_using="gin",
        ).ddl_if(dialect="postgresql"),
    )

    id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), primary_key=True, default=lambda: str(uuid4())
    )
    map_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False),
        ForeignKey("edp_city_maps.id", ondelete="CASCADE"),
        nullable=False,
    )
    profile_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("edp_user_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    simulation_year: Mapped[int] = mapped_column(Integer, nullable=False)
    revision: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default="1"
    )
    weather_data_id: Mapped[int] = mapped_column(
        ForeignKey("edp_weather_data.id"), nullable=False
    )
    economics_data_id: Mapped[int] = mapped_column(
        ForeignKey("edp_economics_data.id"), nullable=False
    )
    demographics_data_id: Mapped[int] = mapped_column(
        ForeignKey("edp_demographics_data.id"), nullable=False
    )
    infrastructure_data_id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer(), "sqlite"),
        nullable=False,
    )
    environment_data_id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer(), "sqlite"),
        nullable=False,
    )
    governance_data_id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer(), "sqlite"),
        nullable=False,
    )
    joint_state: Mapped[dict] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=False,
        default=dict,
        server_default=text("'{}'"),
    )
    joint_embedding: Mapped[dict | None] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"), nullable=True
    )
    embedding_model: Mapped[str | None] = mapped_column(String(200), nullable=True)
    embedding_version: Mapped[str | None] = mapped_column(String(80), nullable=True)
    source_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)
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
