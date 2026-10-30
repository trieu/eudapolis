"""Import ORM modules so all tables are registered in shared metadata."""

from . import (
    base,
    building,
    demographics_data,
    economics_data,
    game_state_archive,
    lesson,
    simulation_rule,
    simulation_run,
    user_profile,
    user_session,
    weather_data,
)

__all__ = [
    "base",
    "building",
    "demographics_data",
    "economics_data",
    "game_state_archive",
    "lesson",
    "simulation_rule",
    "simulation_run",
    "user_profile",
    "user_session",
    "weather_data",
]