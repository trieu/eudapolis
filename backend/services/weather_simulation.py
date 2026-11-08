"""Resolve weather profiles into city-level simulation effects."""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from fastapi import HTTPException

from backend.models.building import Building
from backend.models.weather_data import WeatherData

if TYPE_CHECKING:
    from backend.game_agents.simulation import Placement

INDICATORS = ("wellbeing", "wealth", "happiness")
_IMPACT_FIELDS = {
    "wellbeing": "wellbeing_impact",
    "wealth": "wealth_impact",
    "happiness": "happiness_impact",
}
_METRIC_MITIGATION_CATEGORIES = {
    "wellbeing": frozenset({
        "climate_adaptation", "community_services", "emergency_response",
        "energy_utilities", "flood_protection", "food_systems", "green_space",
        "healthcare", "public_safety", "sanitation_waste", "water_supply",
    }),
    "wealth": frozenset({
        "climate_adaptation", "energy_utilities", "flood_protection",
        "food_systems", "industry_logistics", "local_business",
        "public_transit", "transport_networks", "water_supply",
    }),
    "happiness": frozenset({
        "climate_adaptation", "community_services", "energy_utilities",
        "flood_protection", "green_space", "healthcare", "public_safety",
        "public_transit", "transport_networks",
    }),
}


@dataclass(frozen=True, slots=True)
class ResolvedWeatherProfile:
    """A catalog row or same-type interpolation at one requested severity."""

    profile_id: int
    name: str
    weather_type: str
    severity: float
    duration_hours: float
    recovery_days: float
    impacts: Mapping[str, float]
    metadata: Mapping[str, Any]


def resolve_weather_profile(
    profiles: Sequence[WeatherData],
    weather_type: str,
    severity: float,
) -> ResolvedWeatherProfile:
    """Select or interpolate a same-type profile at the requested severity.

    Args:
        profiles: Candidate weather profiles.
        weather_type: Required profile category.
        severity: Requested severity from 0 to 100.

    Returns:
        The exact, nearest-boundary, or interpolated profile.
    """
    _validate_weather_selection(weather_type, severity)
    candidates = _weather_candidates(profiles, weather_type)
    exact_match = next(
        (profile for profile in candidates if profile.severity == severity),
        None,
    )
    if exact_match is not None:
        return _from_profile(exact_match)
    if severity <= candidates[0].severity:
        return _from_profile(candidates[0])
    if severity >= candidates[-1].severity:
        return _from_profile(candidates[-1])

    lower = max(
        (profile for profile in candidates if profile.severity < severity),
        key=lambda profile: (profile.severity, profile.id),
    )
    upper = min(
        (profile for profile in candidates if profile.severity > severity),
        key=lambda profile: (profile.severity, profile.id),
    )
    return _interpolate_profile(lower, upper, weather_type, severity)


def _validate_weather_selection(
    weather_type: str,
    severity: float,
) -> None:
    """Reject invalid weather type or severity selection values."""
    if (
        not isinstance(weather_type, str)
        or not weather_type.strip()
        or not isinstance(severity, (int, float))
        or isinstance(severity, bool)
        or not math.isfinite(severity)
        or not 0 <= severity <= 100
    ):
        raise HTTPException(503, "Weather profile selection is invalid")


def _weather_candidates(
    profiles: Sequence[WeatherData],
    weather_type: str,
) -> list[WeatherData]:
    """Return severity-ordered profiles matching one weather type."""
    candidates = sorted(
        (
            profile for profile in profiles
            if profile.weather_type == weather_type
        ),
        key=lambda profile: (profile.severity, profile.id),
    )
    if not candidates:
        raise HTTPException(
            503,
            f"No weather profiles are available for {weather_type}",
        )
    return candidates


def _interpolate_profile(
    lower: WeatherData,
    upper: WeatherData,
    weather_type: str,
    severity: float,
) -> ResolvedWeatherProfile:
    """Interpolate values between the neighboring profiles."""
    span = upper.severity - lower.severity
    if span <= 0:
        raise HTTPException(
            503,
            "Weather profile severities are not strictly ordered",
        )
    ratio = (severity - lower.severity) / span
    metadata = lower.metadata_json if ratio < 0.5 else upper.metadata_json
    nearest = lower if ratio < 0.5 else upper
    return ResolvedWeatherProfile(
        profile_id=nearest.id,
        name=f"{weather_type}_severity_{severity:g}",
        weather_type=weather_type,
        severity=float(severity),
        duration_hours=_interpolate(
            lower.duration_hours,
            upper.duration_hours,
            ratio,
        ),
        recovery_days=_interpolate(
            lower.recovery_days,
            upper.recovery_days,
            ratio,
        ),
        impacts={
            indicator: _interpolate(
                getattr(lower, _IMPACT_FIELDS[indicator]),
                getattr(upper, _IMPACT_FIELDS[indicator]),
                ratio,
            )
            for indicator in INDICATORS
        },
        metadata=metadata,
    )


def calculate_weather_effect(
    profile: ResolvedWeatherProfile,
    *,
    placements: Sequence[Placement],
    buildings: Mapping[str, Building],
    mastery: Callable[[str], float],
    population: int,
    resilience_cap: float,
) -> dict[str, Any]:
    """Calculate weather impact and mitigation for a placed city.

    Args:
        profile: Resolved weather profile to apply.
        placements: Buildings placed in the city.
        buildings: Building definitions keyed by type.
        mastery: Function returning a building's mastery multiplier.
        population: Current city population.
        resilience_cap: Maximum mitigation factor from 0 to 1.

    Returns:
        Weather metadata, resilience factors, and effective impacts.
    """
    _validate_weather_effect_inputs(population, resilience_cap)
    mitigation_categories = _mitigation_categories(profile.metadata)
    category_capacity = _category_capacity(
        placements,
        buildings,
        mastery,
        mitigation_categories,
    )
    resilience = _resilience_factors(
        mitigation_categories,
        category_capacity,
        population,
        resilience_cap,
    )
    return _serialize_weather_effect(
        profile,
        mitigation_categories,
        resilience,
    )


def _serialize_weather_effect(
    profile: ResolvedWeatherProfile,
    mitigation_categories: set[str],
    resilience: Mapping[str, float],
) -> dict[str, Any]:
    """Serialize a profile with its calculated mitigation and impacts."""
    exposure = {indicator: 1.0 for indicator in INDICATORS}
    vulnerability = {indicator: 1.0 for indicator in INDICATORS}
    effective = _effective_impacts(
        profile.impacts,
        resilience,
        exposure,
        vulnerability,
    )
    return {
        "profile_id": profile.profile_id,
        "profile_name": profile.name,
        "weather_type": profile.weather_type,
        "severity": profile.severity,
        "duration_hours": profile.duration_hours,
        "recovery_days": profile.recovery_days,
        "base_impacts": dict(profile.impacts),
        "exposure_factors": exposure,
        "vulnerability_factors": vulnerability,
        "resilience_factors": resilience,
        "duration_factor": 1.0,
        "effective_impacts": effective,
        "mitigation_categories": sorted(mitigation_categories),
    }


def _validate_weather_effect_inputs(
    population: int,
    resilience_cap: float,
) -> None:
    """Validate population and maximum weather mitigation."""
    if (
        not isinstance(population, int)
        or isinstance(population, bool)
        or population < 0
        or not isinstance(resilience_cap, (int, float))
        or isinstance(resilience_cap, bool)
        or not math.isfinite(resilience_cap)
        or not 0 <= resilience_cap <= 1
    ):
        raise HTTPException(503, "Weather resilience inputs are invalid")


def _mitigation_categories(metadata: Mapping[str, Any]) -> set[str]:
    """Return validated mitigation categories from profile metadata."""
    if not isinstance(metadata, Mapping):
        raise HTTPException(503, "Weather profile metadata is invalid")
    categories = metadata.get("mitigation_categories")
    if (
        not isinstance(categories, list)
        or any(
            not isinstance(category, str) or not category.strip()
            for category in categories
        )
    ):
        raise HTTPException(503, "Weather mitigation categories are invalid")
    return set(categories)


def _category_capacity(
    placements: Sequence[Placement],
    buildings: Mapping[str, Building],
    mastery: Callable[[str], float],
    mitigation_categories: set[str],
) -> dict[str, float]:
    """Sum mastery-scaled capacity for relevant placed building categories."""
    category_capacity: dict[str, float] = {}
    for placement in placements:
        building = buildings[placement.type]
        building_metadata = building.metadata_json
        if not isinstance(building_metadata, dict):
            raise HTTPException(
                503,
                f"Building mitigation data is invalid: {placement.type}",
            )
        category = building_metadata.get("category")
        if category is not None and not isinstance(category, str):
            raise HTTPException(
                503,
                f"Building mitigation data is invalid: {placement.type}",
            )
        if category not in mitigation_categories:
            continue
        capacity = building_metadata.get("capacity", 0)
        if (
            not isinstance(category, str)
            or not isinstance(capacity, (int, float))
            or isinstance(capacity, bool)
            or not math.isfinite(capacity)
            or capacity < 0
        ):
            raise HTTPException(
                503,
                f"Building mitigation data is invalid: {placement.type}",
            )
        category_capacity[category] = (
            category_capacity.get(category, 0)
            + capacity * mastery(placement.type)
        )
    return category_capacity


def _resilience_factors(
    mitigation_categories: set[str],
    category_capacity: Mapping[str, float],
    population: int,
    resilience_cap: float,
) -> dict[str, float]:
    """Calculate capped mitigation coverage for each city metric."""
    resilience = {}
    for indicator in INDICATORS:
        relevant = mitigation_categories & _METRIC_MITIGATION_CATEGORIES[indicator]
        coverage = (
            sum(
                min(1.0, category_capacity.get(category, 0) / population)
                for category in relevant
            )
            / len(relevant)
            if relevant and population
            else 0.0
        )
        resilience[indicator] = min(resilience_cap, coverage)
    return resilience


def _effective_impacts(
    impacts: Mapping[str, float],
    resilience: Mapping[str, float],
    exposure: Mapping[str, float],
    vulnerability: Mapping[str, float],
) -> dict[str, float]:
    """Reduce negative weather impacts by resilience and preserve benefits."""
    effective = {}
    for indicator, impact in impacts.items():
        if impact > 0:
            effective[indicator] = impact * exposure[indicator]
        else:
            effective[indicator] = (
                impact
                * exposure[indicator]
                * vulnerability[indicator]
                * (1 - resilience[indicator])
            )
    return effective


def weather_effect_at_year(
    effect: Mapping[str, Any],
    *,
    event_year: int,
    current_year: int,
) -> dict[str, float]:
    """Return one event's remaining effect without reapplying it each step."""
    if current_year < event_year:
        return {indicator: 0.0 for indicator in INDICATORS}
    duration_hours = effect["duration_hours"]
    recovery_days = effect["recovery_days"]
    elapsed_recovery_days = max(
        0.0,
        (current_year - event_year) * 365 - duration_hours / 24,
    )
    if elapsed_recovery_days == 0:
        recovery_fraction = 1.0
    elif recovery_days <= 0 or elapsed_recovery_days >= recovery_days:
        recovery_fraction = 0.0
    else:
        recovery_fraction = 1 - elapsed_recovery_days / recovery_days
    return {
        indicator: effect["effective_impacts"][indicator] * recovery_fraction
        for indicator in INDICATORS
    }


def _from_profile(profile: WeatherData) -> ResolvedWeatherProfile:
    metadata = profile.metadata_json
    categories = metadata.get("mitigation_categories") if isinstance(metadata, dict) else None
    numeric_values = (
        profile.severity,
        profile.duration_hours,
        profile.recovery_days,
        *(getattr(profile, _IMPACT_FIELDS[indicator]) for indicator in INDICATORS),
    )
    if not isinstance(metadata, dict):
        raise HTTPException(503, "Weather profile metadata is invalid")
    if (
        not isinstance(categories, list)
        or any(not isinstance(category, str) or not category.strip() for category in categories)
    ):
        raise HTTPException(503, "Weather mitigation categories are invalid")
    if (
        not isinstance(profile.weather_type, str)
        or not profile.weather_type.strip()
        or any(
            not isinstance(value, (int, float))
            or isinstance(value, bool)
            or not math.isfinite(value)
            for value in numeric_values
        )
        or not 0 <= profile.severity <= 100
        or profile.duration_hours <= 0
        or profile.recovery_days < 0
    ):
        raise HTTPException(503, "Weather profile data is invalid")
    return ResolvedWeatherProfile(
        profile_id=profile.id,
        name=profile.name,
        weather_type=profile.weather_type,
        severity=profile.severity,
        duration_hours=profile.duration_hours,
        recovery_days=profile.recovery_days,
        impacts={
            indicator: getattr(profile, _IMPACT_FIELDS[indicator])
            for indicator in INDICATORS
        },
        metadata=metadata,
    )


def _interpolate(lower: float, upper: float, ratio: float) -> float:
    return lower + (upper - lower) * ratio
