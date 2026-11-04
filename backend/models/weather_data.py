"""Weather and weather-related hazard scenarios for Eudapolis city simulation.

Impact values are illustrative city-score-point deltas per event. They are not
empirical percentages or universal forecasts. Combine them with local exposure,
vulnerability, duration, preparedness and resilience in the simulation engine.
"""

from sqlalchemy import CheckConstraint, Float, Index, Integer, JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base


class WeatherData(Base):
    """A weather/hazard scenario and its modeled city-level effects.

    ``severity`` is a generalized game intensity from 0 to 100. Impact fields
    represent relative score-point changes on city indicators, not percentages.
    Negative values reduce an indicator; positive values increase it.
    """

    __tablename__ = "edp_weather_data"
    __table_args__ = (
        CheckConstraint(
            "severity >= 0 AND severity <= 100",
            name="ck_edp_weather_severity_range",
        ),
        CheckConstraint(
            "wellbeing_impact >= -100 AND wellbeing_impact <= 100",
            name="ck_edp_weather_wellbeing_impact_range",
        ),
        CheckConstraint(
            "wealth_impact >= -100 AND wealth_impact <= 100",
            name="ck_edp_weather_wealth_impact_range",
        ),
        CheckConstraint(
            "happiness_impact >= -100 AND happiness_impact <= 100",
            name="ck_edp_weather_happiness_impact_range",
        ),
        CheckConstraint(
            "duration_hours > 0",
            name="ck_edp_weather_duration_positive",
        ),
        CheckConstraint(
            "recovery_days >= 0",
            name="ck_edp_weather_recovery_nonnegative",
        ),
        CheckConstraint(
            "length(trim(weather_type)) > 0",
            name="ck_edp_weather_type_nonempty",
        ),
        Index("ix_edp_weather_data_type_severity", "weather_type", "severity"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    weather_type: Mapped[str] = mapped_column(String(50), nullable=False)
    severity: Mapped[float] = mapped_column(Float, nullable=False, default=0.0, server_default="0")

    # Relative city-indicator score-point deltas per event.
    wellbeing_impact: Mapped[float] = mapped_column(Float, nullable=False, default=0.0, server_default="0")
    wealth_impact: Mapped[float] = mapped_column(Float, nullable=False, default=0.0, server_default="0")
    happiness_impact: Mapped[float] = mapped_column(Float, nullable=False, default=0.0, server_default="0")

    duration_hours: Mapped[float] = mapped_column(Float, nullable=False, default=24.0, server_default="24")
    recovery_days: Mapped[float] = mapped_column(Float, nullable=False, default=0.0, server_default="0")

    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, nullable=False, default=dict)
