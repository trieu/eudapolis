"""Validation and persistence for city map metadata."""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models.city_map import CityMap
from backend.models.weather_data import WeatherData
from backend.services.housing import HousingThresholds

NaturalAreaType = Literal["forest", "mountain", "water", "wetland", "desert", "grassland"]
CITY_MAP_NAMES_KEY = "names"
CITY_MAP_INITIAL_RESILIENCE_KEY = "initial_resilience"
CITY_MAP_TRANSLATION_LANGUAGES = frozenset({"vi"})
LANGUAGE_CODE_PATTERN = re.compile(r"[a-z]{2}(?:-[A-Z]{2})?")


class NaturalArea(BaseModel):
    """A protected natural terrain cell."""

    model_config = ConfigDict(extra="forbid")

    x: int = Field(ge=0, strict=True)
    y: int = Field(ge=0, strict=True)
    type: NaturalAreaType


class CityMapGrid(BaseModel):
    """Grid geometry consumed by the city renderer."""

    model_config = ConfigDict(extra="forbid")

    width: int = Field(ge=15, le=30, strict=True)
    height: int = Field(ge=12, le=30, strict=True)
    cell_size: float = Field(gt=0, allow_inf_nan=False, strict=True)
    river: list[Annotated[int, Field(strict=True)]] = Field(max_length=30)
    natural_areas: list[NaturalArea] = Field(default_factory=list, max_length=900)

    @model_validator(mode="after")
    def validate_river(self):
        """Require one in-bounds river cell for each grid row."""
        if len(self.river) != self.height or any(x < 0 or x >= self.width for x in self.river):
            raise ValueError("River must contain one in-bounds column per row")
        occupied: set[tuple[int, int]] = set()
        for area in self.natural_areas:
            point = (area.x, area.y)
            if area.x >= self.width or area.y >= self.height:
                raise ValueError("Natural area must be within the grid")
            if point in occupied or area.x == self.river[area.y]:
                raise ValueError("Natural areas cannot overlap each other or the river")
            occupied.add(point)
        return self


class CityMapGeography(BaseModel):
    """Validated geographic identity for a city-map baseline."""

    model_config = ConfigDict(extra="forbid")

    country_code: str = Field(default="", max_length=3, pattern=r"^[A-Z]{0,3}$")
    country_name: str = Field(default="", max_length=100)
    region: str = Field(default="", max_length=150)
    latitude: float | None = Field(default=None, ge=-90, le=90, allow_inf_nan=False)
    longitude: float | None = Field(default=None, ge=-180, le=180, allow_inf_nan=False)
    area_km2: float = Field(default=100.0, gt=0, le=1_000_000_000, allow_inf_nan=False)
    elevation_m: float = Field(default=0.0, ge=-500, le=9_000, allow_inf_nan=False)

    @model_validator(mode="before")
    @classmethod
    def reject_boolean_values(cls, values: Any) -> Any:
        if isinstance(values, dict) and any(isinstance(value, bool) for value in values.values()):
            raise ValueError("City-map geography must use numeric coordinates and measurements")
        return values

    @model_validator(mode="after")
    def validate_coordinates(self) -> "CityMapGeography":
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Latitude and longitude must be provided together")
        return self


class CityMapBaseDemographics(BaseModel):
    """Validated starting population, housing stock, and household assumptions."""

    model_config = ConfigDict(extra="forbid")

    base_year: int = Field(default=100, ge=-5000, le=3000)
    base_population: int = Field(default=100, gt=0, le=1_000_000_000_000)
    base_housing_units: int = Field(default=0, ge=0, le=1_000_000_000)
    base_average_household_size: float = Field(default=4.0, gt=0, le=20, allow_inf_nan=False)
    base_median_age: float = Field(default=28.0, ge=0, le=120, allow_inf_nan=False)

    @model_validator(mode="before")
    @classmethod
    def reject_boolean_values(cls, values: Any) -> Any:
        if isinstance(values, dict) and any(isinstance(value, bool) for value in values.values()):
            raise ValueError("City-map demographics must be numeric, not boolean")
        return values


class CityMapAnnualRates(BaseModel):
    """Validated annual population rates, expressed as proportions."""

    model_config = ConfigDict(extra="forbid")

    base_population_growth_rate: float = Field(default=0.01, ge=-0.2, le=0.3, allow_inf_nan=False)
    base_birth_rate: float = Field(default=0.020, ge=0, le=0.2, allow_inf_nan=False)
    base_death_rate: float = Field(default=0.010, ge=0, le=0.2, allow_inf_nan=False)
    base_immigration_rate: float = Field(default=0.002, ge=0, le=0.2, allow_inf_nan=False)
    base_emigration_rate: float = Field(default=0.002, ge=0, le=0.2, allow_inf_nan=False)

    @model_validator(mode="before")
    @classmethod
    def reject_boolean_values(cls, values: Any) -> Any:
        if isinstance(values, dict) and any(isinstance(value, bool) for value in values.values()):
            raise ValueError("City-map annual rates must be numeric, not boolean")
        return values


@dataclass(frozen=True, slots=True)
class CityMapCreateRequest:
    """Validated service inputs for creating a city map."""

    name: str
    grid: CityMapGrid
    names: Mapping[str, str] | None = None
    base_demographics: CityMapBaseDemographics | None = None
    annual_rates: CityMapAnnualRates | None = None
    housing_thresholds: HousingThresholds | None = None
    geography: CityMapGeography | None = None
    popular_weather_conditions: Mapping[str, str] | None = None


def validate_city_map_configuration(
    city_map: CityMap,
) -> tuple[CityMapBaseDemographics, CityMapAnnualRates, HousingThresholds]:
    """Validate persisted city-map demographics and housing thresholds."""
    try:
        demographics = CityMapBaseDemographics.model_validate({
            key: getattr(city_map, key, None) if getattr(city_map, key, None) is not None else default
            for key, default in {
                "base_year": 100,
                "base_population": 100,
                "base_housing_units": 0,
                "base_average_household_size": 4.0,
                "base_median_age": 28.0,
            }.items()
        })
        rates = CityMapAnnualRates.model_validate({
            key: getattr(city_map, key, None) if getattr(city_map, key, None) is not None else default
            for key, default in {
                "base_population_growth_rate": 0.01,
                "base_birth_rate": 0.020,
                "base_death_rate": 0.010,
                "base_immigration_rate": 0.002,
                "base_emigration_rate": 0.002,
            }.items()
        })
        metadata = city_map.metadata_json if isinstance(city_map.metadata_json, dict) else {}
        thresholds = HousingThresholds.model_validate(metadata.get("housing_thresholds", {}))
    except ValidationError as error:
        raise HTTPException(503, "City map demographic or housing configuration is invalid") from error
    return demographics, rates, thresholds


def validate_city_map_geography(city_map: CityMap) -> CityMapGeography:
    """Validate persisted city-map geography before exposing or simulating it."""
    try:
        return CityMapGeography.model_validate({
            key: getattr(city_map, key, None) if getattr(city_map, key, None) is not None else default
            for key, default in {
                "country_code": "",
                "country_name": "",
                "region": "",
                "latitude": None,
                "longitude": None,
                "area_km2": 100.0,
                "elevation_m": 0.0,
            }.items()
        })
    except ValidationError as error:
        raise HTTPException(503, "City map geographic identity is invalid") from error


def is_adjacent_to_river(x: int, y: int, river: list[int]) -> bool:
    """Return whether a grid cell shares an edge with a river cell."""
    if x < 0 or y < 0 or y >= len(river):
        return False
    return any(
        0 <= neighbor_y < len(river)
        and neighbor_x >= 0
        and river[neighbor_y] == neighbor_x
        for neighbor_x, neighbor_y in (
            (x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)
        )
    )


WATERFRONT_BUILDING_TYPES = frozenset({
    "port", "ferry_terminal", "flood_barrier", "flood_pumping_station",
})
HORIZONTAL_ROAD_ROWS = frozenset({2, 5, 8, 10})
VERTICAL_ROAD_COLUMNS = frozenset({2, 6, 10, 13})


def is_road_tile(x: int, y: int, river: list[int] | None = None) -> bool:
    """Return whether the standard road layout reserves this grid cell."""
    if river is not None and 0 <= y < len(river) and x == river[y]:
        return False
    return y in HORIZONTAL_ROAD_ROWS or x in VERTICAL_ROAD_COLUMNS


def valid_placement_terrain(
    x: int, y: int, building_type: str, river: list[int],
    protected: set[tuple[int, int]],
) -> bool:
    """Validate river, road, and protected-terrain placement rules."""
    if x < 0 or (x, y) in protected or not 0 <= y < len(river):
        return False
    on_river = x == river[y]
    if building_type == "bridge":
        return on_river
    if on_river:
        return False
    if building_type == "street_lighting":
        return y in HORIZONTAL_ROAD_ROWS or x in VERTICAL_ROAD_COLUMNS
    if building_type in WATERFRONT_BUILDING_TYPES:
        return is_adjacent_to_river(x, y, river)
    return True


def valid_placement_footprint_cell(
    x: int,
    y: int,
    building_type: str,
    footprint_index: int,
    river: list[int],
    protected: set[tuple[int, int]],
) -> bool:
    """Validate one cell, including the river-facing part of a port footprint."""
    if building_type == "port" and footprint_index >= 2:
        return (
            0 <= y < len(river)
            and x == river[y]
            and (x, y) not in protected
        )
    return valid_placement_terrain(x, y, building_type, river, protected)


def valid_placement_footprint(
    cells: tuple[tuple[int, int], ...],
    building_type: str,
    width: int,
    height: int,
    river: list[int],
    protected: set[tuple[int, int]],
    occupied: set[tuple[int, int]],
) -> bool:
    """Validate all occupied cells against the map and existing buildings."""
    return bool(cells) and all(
        0 <= x < width
        and 0 <= y < height
        and (x, y) not in occupied
        and valid_placement_footprint_cell(x, y, building_type, index, river, protected)
        and (len(cells) == 1 or not is_road_tile(x, y, river))
        for index, (x, y) in enumerate(cells)
    )


def validate_city_map_names(names: Mapping[str, str] | None) -> dict[str, str]:
    """Validate the supported translated city map names."""
    if names is None:
        return {}
    if not isinstance(names, Mapping):
        raise TypeError("names must be a mapping of language codes to names")
    unsupported = set(names) - CITY_MAP_TRANSLATION_LANGUAGES
    if unsupported:
        raise ValueError(f"Unsupported city map languages: {sorted(unsupported)}")
    normalized = {}
    for language, translated_name in names.items():
        if not isinstance(translated_name, str) or not 1 <= len(translated_name.strip()) <= 200:
            raise ValueError(f"City map name for {language} must contain 1 to 200 non-whitespace characters")
        normalized[language] = translated_name.strip()
    return normalized


def create_city_map(
    db: Session,
    request: CityMapCreateRequest,
) -> CityMap:
    """Persist a map from a named creation request.

    Args:
        db: Database session used to persist the map.
        request: Map properties and optional simulation settings.

    Returns:
        The persisted city map with its generated database identifier.
    """
    if (
        not isinstance(request.name, str)
        or not 1 <= len(request.name.strip()) <= 200
    ):
        raise ValueError(
            "Map name must contain 1 to 200 non-whitespace characters"
        )
    if not isinstance(request.grid, CityMapGrid):
        raise TypeError("grid must be validated city map geometry")
    metadata = {"grid": request.grid.model_dump(exclude_defaults=True)}
    translated_names = validate_city_map_names(request.names)
    if translated_names:
        metadata[CITY_MAP_NAMES_KEY] = translated_names
    demographics = (
        request.base_demographics or CityMapBaseDemographics()
    )
    rates = request.annual_rates or CityMapAnnualRates()
    thresholds = request.housing_thresholds or HousingThresholds()
    geographic_identity = request.geography or CityMapGeography()
    conditions = validate_popular_weather_conditions(
        db,
        request.popular_weather_conditions,
    )
    threshold_overrides = thresholds.model_dump(exclude_defaults=True)
    if threshold_overrides:
        metadata["housing_thresholds"] = threshold_overrides
    city_map = CityMap(
        name=request.name.strip(),
        country_code=geographic_identity.country_code,
        country_name=geographic_identity.country_name,
        region=geographic_identity.region,
        latitude=geographic_identity.latitude,
        longitude=geographic_identity.longitude,
        area_km2=geographic_identity.area_km2,
        elevation_m=geographic_identity.elevation_m,
        popular_weather_conditions=conditions,
        base_year=demographics.base_year,
        base_population=demographics.base_population,
        base_housing_units=demographics.base_housing_units,
        base_average_household_size=demographics.base_average_household_size,
        base_median_age=demographics.base_median_age,
        base_population_growth_rate=rates.base_population_growth_rate,
        base_birth_rate=rates.base_birth_rate,
        base_death_rate=rates.base_death_rate,
        base_immigration_rate=rates.base_immigration_rate,
        base_emigration_rate=rates.base_emigration_rate,
        metadata_json=metadata,
    )
    db.add(city_map)
    db.commit()
    db.refresh(city_map)
    return city_map


def validate_popular_weather_conditions(
    db: Session,
    conditions: Mapping[str, str] | None,
) -> dict[str, str]:
    """Require each seasonal condition to reference an existing WeatherData.name."""
    if conditions is None:
        return {}
    if not isinstance(conditions, Mapping) or len(conditions) > 12:
        raise HTTPException(422, "Popular weather conditions must be a mapping of up to 12 entries")
    if any(
        not isinstance(label, str)
        or not 1 <= len(label.strip()) <= 80
        or not isinstance(profile_name, str)
        or not 1 <= len(profile_name.strip()) <= 100
        for label, profile_name in conditions.items()
    ):
        raise HTTPException(422, "Popular weather condition labels and profile names are invalid")
    normalized = {
        label.strip(): profile_name.strip()
        for label, profile_name in conditions.items()
    }
    if not normalized:
        return {}
    profiles = {
        profile_name: metadata
        for profile_name, metadata in db.execute(
            select(WeatherData.name, WeatherData.metadata_json).where(
                WeatherData.name.in_(set(normalized.values()))
            )
        )
    }
    unknown_names = sorted(set(normalized.values()) - set(profiles))
    if unknown_names:
        raise HTTPException(
            422,
            f"Popular weather conditions reference unknown WeatherData names: {', '.join(unknown_names)}",
        )
    has_disaster_profile = False
    for profile_name, metadata in profiles.items():
        if not isinstance(metadata, dict):
            raise HTTPException(503, f"Weather metadata is invalid: {profile_name}")
        family = metadata.get("hazard_family")
        if not isinstance(family, str) or not family:
            raise HTTPException(503, f"Weather hazard family is invalid: {profile_name}")
        if family not in {"reference", "benign_weather"}:
            has_disaster_profile = True
    if not has_disaster_profile:
        raise HTTPException(422, "Popular weather conditions must include at least one hazard profile")
    return normalized


def list_city_maps(db: Session, *, offset: int, limit: int) -> list[CityMap]:
    """Return a stable page of city maps."""
    if offset < 0 or not 1 <= limit <= 100:
        raise ValueError("Invalid map pagination")
    return list(db.scalars(
        select(CityMap).order_by(CityMap.created_at, CityMap.id).offset(offset).limit(limit)
    ))


def city_map_data(city_map: CityMap, *, language: str = "en") -> dict[str, Any]:
    """Return the public metadata of a city map with a localized display name."""
    if not LANGUAGE_CODE_PATTERN.fullmatch(language):
        raise ValueError("Invalid language code")
    metadata = city_map.metadata_json if isinstance(city_map.metadata_json, dict) else {}
    names = metadata.get(CITY_MAP_NAMES_KEY, {})
    localized_name = names.get(language) if isinstance(names, dict) else None
    demographics, rates, thresholds = validate_city_map_configuration(city_map)
    geography = validate_city_map_geography(city_map)
    conditions = getattr(city_map, "popular_weather_conditions", None)
    if conditions is None:
        conditions = {}
    if not isinstance(conditions, dict) or any(
        not isinstance(label, str)
        or not label.strip()
        or not isinstance(profile_name, str)
        or not profile_name.strip()
        for label, profile_name in conditions.items()
    ):
        raise HTTPException(503, "City map popular weather conditions are invalid")
    return {
        "id": city_map.id,
        "name": localized_name if isinstance(localized_name, str) else city_map.name,
        "metadata": city_map.metadata_json,
        "geography": geography.model_dump(),
        "popular_weather_conditions": conditions,
        "base_demographics": demographics.model_dump(),
        "annual_rates": rates.model_dump(),
        "housing_thresholds": thresholds.model_dump(),
    }


def selected_city_map(request: Request, db: Session) -> tuple[CityMap | None, CityMapGrid | None]:
    """Resolve and validate the map identified by the request header."""
    identifier = request.headers.get("X-City-Map")
    if identifier is None:
        return None, None
    try:
        map_id = str(UUID(identifier))
    except ValueError as error:
        raise HTTPException(400, "Invalid city map ID") from error
    city_map = db.get(CityMap, map_id)
    if city_map is None:
        raise HTTPException(404, "City map not found")
    try:
        grid = CityMapGrid.model_validate(city_map.metadata_json["grid"])
    except (KeyError, TypeError, ValidationError) as error:
        raise HTTPException(500, "City map configuration is invalid") from error
    return city_map, grid
