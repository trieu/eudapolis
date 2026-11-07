
"""City map and initial civilization conditions."""

from datetime import datetime
from uuid import uuid4

from sqlalchemy import (
    JSON,
    DateTime,
    Float,
    Integer,
    String,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from backend.models.base import Base

class CityMap(Base):
    """Identify a city map and define its initial civilization state."""

    __tablename__ = "edp_city_maps"

    id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False),
        primary_key=True,
        default=lambda: str(uuid4()),
    )

    name: Mapped[str] = mapped_column(String(200), nullable=False)

    # Geographic identity
    country_code: Mapped[str] = mapped_column(String(3), default="", nullable=False)
    country_name: Mapped[str] = mapped_column(String(100), default="", nullable=False)
    region: Mapped[str] = mapped_column(String(150), default="", nullable=False)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    area_km2: Mapped[float] = mapped_column(Float, default=100.0, nullable=False)
    elevation_m: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    # Historical baseline
    base_year: Mapped[int] = mapped_column(Integer, default=100, nullable=False)

    # Base demographics (independent of housing)
    base_population: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    
    # Base popular weather conditions
    popular_weather_conditions: Mapped[dict] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        default=dict,
        nullable=False,
    )
    

    # Annual rates (proportions, not percentages)
    base_population_growth_rate: Mapped[float] = mapped_column(Float, default=0.01, nullable=False)  # 1%
    base_birth_rate: Mapped[float] = mapped_column(Float, default=0.020, nullable=False)              # 20 / 1,000
    base_death_rate: Mapped[float] = mapped_column(Float, default=0.010, nullable=False)              # 10 / 1,000
    base_immigration_rate: Mapped[float] = mapped_column(Float, default=0.002, nullable=False)       # 2 / 1,000
    base_emigration_rate: Mapped[float] = mapped_column(Float, default=0.002, nullable=False)        # 2 / 1,000
    base_average_household_size: Mapped[float] = mapped_column(Float, default=4.0, nullable=False)
    base_median_age: Mapped[float] = mapped_column(Float, default=28.0, nullable=False)

    # Base economy
    base_gdp_per_capita: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    base_employment_rate: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    base_poverty_rate: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    base_inflation_rate: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    # Base infrastructure and public services
    base_housing_units: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    base_food_security_rate: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    base_water_security_rate: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    base_healthcare_coverage_rate: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    base_education_access_rate: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    base_electricity_access_rate: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    # Base environmental conditions
    base_environmental_quality: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    base_pollution_level: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    base_water_availability: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    base_natural_resource_level: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    # Base governance and social conditions
    base_governance_quality: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    base_social_cohesion: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    base_public_safety: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    base_social_trust: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    # Extensible geographic, historical and simulation configuration
    metadata_json: Mapped[dict] = mapped_column(
        "metadata",
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=False,
        default=dict,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )