from datetime import datetime
from uuid import uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import Uuid

from backend.models.base import Base


class SimulationEvent(Base):
    """Validated scheduled or completed occurrence in a simulated map."""

    __tablename__ = "edp_simulation_events"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'scheduled', 'active', 'completed', 'cancelled')",
            name="ck_edp_sim_event_status",
        ),
        CheckConstraint(
            "source_type IN ('system', 'player', 'agent', 'historical', 'scenario')",
            name="ck_edp_sim_event_source_type",
        ),
        CheckConstraint(
            "end_year IS NULL OR end_year >= start_year",
            name="ck_edp_sim_event_year_range",
        ),
        CheckConstraint(
            "duration_steps IS NULL OR duration_steps > 0",
            name="ck_edp_sim_event_duration_positive",
        ),
        CheckConstraint(
            "severity IS NULL OR (severity >= 0 AND severity <= 100)",
            name="ck_edp_sim_event_severity",
        ),
        CheckConstraint(
            "probability IS NULL OR (probability >= 0 AND probability <= 1)",
            name="ck_edp_sim_event_probability",
        ),
        CheckConstraint(
            "jsonb_typeof(source_ref) = 'object'",
            name="ck_edp_sim_event_source_ref_object",
        ).ddl_if(dialect="postgresql"),
        CheckConstraint(
            "jsonb_typeof(trigger_condition) = 'object'",
            name="ck_edp_sim_event_trigger_object",
        ).ddl_if(dialect="postgresql"),
        CheckConstraint(
            "jsonb_typeof(event_payload) = 'object'",
            name="ck_edp_sim_event_payload_object",
        ).ddl_if(dialect="postgresql"),
        CheckConstraint(
            "jsonb_typeof(affected_entities) = 'array'",
            name="ck_edp_sim_event_affected_entities_array",
        ).ddl_if(dialect="postgresql"),
        CheckConstraint(
            "jsonb_typeof(causal_context) = 'object'",
            name="ck_edp_sim_event_causal_context_object",
        ).ddl_if(dialect="postgresql"),
        CheckConstraint(
            "jsonb_typeof(metadata) = 'object'",
            name="ck_edp_sim_event_metadata_object",
        ).ddl_if(dialect="postgresql"),
        Index("ix_edp_sim_events_map_status", "map_id", "status", "category"),
        Index("ix_edp_sim_events_map_year", "map_id", "start_year", "end_year"),
        Index(
            "ix_edp_sim_events_affected_domains",
            "affected_domains",
            postgresql_using="gin",
        ).ddl_if(dialect="postgresql"),
        Index(
            "ix_edp_sim_events_payload",
            "event_payload",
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
    simulation_run_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("edp_simulation_runs.id", ondelete="SET NULL"),
        nullable=True,
    )
    event_key: Mapped[str] = mapped_column(String(120), nullable=False)
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)
    category: Mapped[str] = mapped_column(String(50), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    start_year: Mapped[int] = mapped_column(Integer, nullable=False)
    end_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_steps: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="scheduled", server_default="scheduled"
    )
    source_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="system", server_default="system"
    )
    source_ref: Mapped[dict] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=False,
        default=dict,
        server_default=text("'{}'"),
    )
    trigger_condition: Mapped[dict] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=False,
        default=dict,
        server_default=text("'{}'"),
    )
    event_payload: Mapped[dict] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=False,
        default=dict,
        server_default=text("'{}'"),
    )
    affected_domains: Mapped[list[str]] = mapped_column(
        JSON().with_variant(ARRAY(Text()), "postgresql"),
        nullable=False,
        default=list,
        server_default=text("'{}'"),
    )
    affected_entities: Mapped[list] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=False,
        default=list,
        server_default=text("'[]'"),
    )
    causal_context: Mapped[dict] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=False,
        default=dict,
        server_default=text("'{}'"),
    )
    severity: Mapped[float | None] = mapped_column(Float, nullable=True)
    probability: Mapped[float | None] = mapped_column(Float, nullable=True)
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
