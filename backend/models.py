from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import Boolean, CheckConstraint, DateTime, Float, ForeignKey, Index, Integer, JSON, String, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def now():
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class WeatherData(Base):
    __tablename__ = "edp_weather_data"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    flood_severity: Mapped[float] = mapped_column(Float)
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, default=dict)


class EconomicsData(Base):
    __tablename__ = "edp_economics_data"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    recession_severity: Mapped[float] = mapped_column(Float)
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, default=dict)


class DemographicsData(Base):
    __tablename__ = "edp_demographics_data"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    growth_per_decade: Mapped[float] = mapped_column(Float)
    people_per_home: Mapped[int] = mapped_column(Integer)
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, default=dict)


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


class Building(Base):
    __tablename__ = "edp_buildings"
    __table_args__ = (UniqueConstraint("key", "language_code"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(80), index=True)
    language_code: Mapped[str] = mapped_column(String(16), index=True)
    name: Mapped[str] = mapped_column(String(200))
    purpose: Mapped[str] = mapped_column(String(300))
    creator_type: Mapped[str] = mapped_column(String(10), default="human")
    creator_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    impact_scores: Mapped[dict] = mapped_column(JSON)
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON)


class Lesson(Base):
    __tablename__ = "edp_lessons"
    __table_args__ = (UniqueConstraint("key", "language_code"),
                      CheckConstraint("difficulty IN ('easy', 'medium', 'hard')", name="ck_lesson_difficulty"))
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(80), index=True)
    language_code: Mapped[str] = mapped_column(String(16), index=True)
    title: Mapped[str] = mapped_column(String(200))
    difficulty: Mapped[str] = mapped_column(String(10), index=True)
    creator_type: Mapped[str] = mapped_column(String(10), default="human")
    creator_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    impact_scores: Mapped[dict] = mapped_column(JSON)
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON)
    sort_order: Mapped[int] = mapped_column(Integer)


class UserProfile(Base):
    __tablename__ = "edp_user_profiles"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    google_sub: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True)
    display_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    login_email: Mapped[str | None] = mapped_column(String(320), unique=True, nullable=True)
    password_hash: Mapped[str | None] = mapped_column(String(512), nullable=True)
    game_state: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    game_state_revision: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class UserSession(Base):
    __tablename__ = "edp_user_sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("edp_user_profiles.id", ondelete="CASCADE"))
    csrf_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    game_state: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    game_state_revision: Mapped[int] = mapped_column(Integer, default=0)


class SimulationRun(Base):
    __tablename__ = "edp_simulation_runs"
    __table_args__ = (Index("ix_simulation_runs_profile_created", "profile_id", "created_at", "id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    profile_id: Mapped[str] = mapped_column(ForeignKey("edp_user_profiles.id", ondelete="CASCADE"))
    rule_id: Mapped[int] = mapped_column(ForeignKey("edp_simulation_rules.id"))
    rule_version: Mapped[int] = mapped_column(Integer)
    city_input: Mapped[dict] = mapped_column(JSON)
    result: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class GameStateArchive(Base):
    __tablename__ = "edp_game_state_archives"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    profile_id: Mapped[str] = mapped_column(ForeignKey("edp_user_profiles.id", ondelete="CASCADE"), index=True)
    source: Mapped[str] = mapped_column(String(30))
    state: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
