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
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import Uuid

from backend.models.base import Base


class GovernanceData(Base):
    """Immutable version of one map's political, governance, and fiscal state."""

    __tablename__ = "edp_governance_data"
    __table_args__ = (
        UniqueConstraint(
            "map_id", "state_version", name="uq_edp_governance_map_version"
        ),
        UniqueConstraint("id", "map_id", name="uq_edp_governance_id_map"),
        CheckConstraint(
            "jsonb_typeof(political_state) = 'object'",
            name="ck_edp_governance_political_object",
        ).ddl_if(dialect="postgresql"),
        CheckConstraint(
            "jsonb_typeof(governance_state) = 'object'",
            name="ck_edp_governance_state_object",
        ).ddl_if(dialect="postgresql"),
        CheckConstraint(
            "jsonb_typeof(public_finance_state) = 'object'",
            name="ck_edp_governance_finance_object",
        ).ddl_if(dialect="postgresql"),
        Index("ix_edp_governance_map_year", "map_id", text("simulation_year DESC")),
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
    country_name: Mapped[str] = mapped_column(String(150), nullable=False)
    state_version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default="1"
    )
    simulation_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    political_state: Mapped[dict] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=False,
        default=dict,
        server_default=text("'{}'"),
    )
    governance_state: Mapped[dict] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=False,
        default=dict,
        server_default=text("'{}'"),
    )
    public_finance_state: Mapped[dict] = mapped_column(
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
