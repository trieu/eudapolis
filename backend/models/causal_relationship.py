from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import Uuid

from backend.models.base import Base


class CausalRelationship(Base):
    """Versioned definition of a modeled cause-to-effect mechanism."""

    __tablename__ = "edp_causal_relationships"
    __table_args__ = (
        CheckConstraint(
            "expected_direction IN "
            "('positive', 'negative', 'mixed', 'context_dependent', 'unknown')",
            name="ck_edp_causal_direction",
        ),
        CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)",
            name="ck_edp_causal_confidence",
        ),
        CheckConstraint("version > 0", name="ck_edp_causal_version_positive"),
        CheckConstraint(
            "jsonb_typeof(conditions) = 'object'",
            name="ck_edp_causal_conditions_object",
        ).ddl_if(dialect="postgresql"),
        CheckConstraint(
            "jsonb_typeof(source_refs) = 'array'",
            name="ck_edp_causal_source_refs_array",
        ).ddl_if(dialect="postgresql"),
        CheckConstraint(
            "jsonb_typeof(evidence) = 'object'",
            name="ck_edp_causal_evidence_object",
        ).ddl_if(dialect="postgresql"),
        CheckConstraint(
            "jsonb_typeof(metadata) = 'object'",
            name="ck_edp_causal_metadata_object",
        ).ddl_if(dialect="postgresql"),
        Index("ix_edp_causal_map_active", "map_id", "is_active"),
        Index(
            "ix_edp_causal_variables",
            "cause_domain",
            "cause_variable",
            "effect_domain",
            "effect_variable",
        ),
        Index(
            "uq_edp_causal_relationship_key_version",
            "relationship_key",
            "version",
            unique=True,
            postgresql_where=text("relationship_key IS NOT NULL"),
            sqlite_where=text("relationship_key IS NOT NULL"),
        ),
        Index(
            "ix_edp_causal_source_domains",
            "source_domains",
            postgresql_using="gin",
        ).ddl_if(dialect="postgresql"),
    )

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer(), "sqlite"),
        Identity(),
        primary_key=True,
    )
    map_id: Mapped[str | None] = mapped_column(
        Uuid(as_uuid=False),
        ForeignKey("edp_city_maps.id", ondelete="CASCADE"),
        nullable=True,
    )
    world_state_id: Mapped[str | None] = mapped_column(
        Uuid(as_uuid=False),
        ForeignKey("edp_world_state.id", ondelete="SET NULL"),
        nullable=True,
    )
    relationship_key: Mapped[str | None] = mapped_column(String(160), nullable=True)
    cause_domain: Mapped[str] = mapped_column(String(60), nullable=False)
    cause_variable: Mapped[str] = mapped_column(String(160), nullable=False)
    effect_domain: Mapped[str] = mapped_column(String(60), nullable=False)
    effect_variable: Mapped[str] = mapped_column(String(160), nullable=False)
    expected_direction: Mapped[str] = mapped_column(String(30), nullable=False)
    mechanism: Mapped[str] = mapped_column(Text, nullable=False)
    lag_period: Mapped[str | None] = mapped_column(String(80), nullable=True)
    conditions: Mapped[dict] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=False,
        default=dict,
        server_default=text("'{}'"),
    )
    source_domains: Mapped[list[str]] = mapped_column(
        JSON().with_variant(ARRAY(Text()), "postgresql"),
        nullable=False,
        default=list,
        server_default=text("'{}'"),
    )
    source_refs: Mapped[list] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=False,
        default=list,
        server_default=text("'[]'"),
    )
    confidence: Mapped[float | None] = mapped_column(Numeric(5, 4), nullable=True)
    evidence: Mapped[dict] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=False,
        default=dict,
        server_default=text("'{}'"),
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default="1"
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
