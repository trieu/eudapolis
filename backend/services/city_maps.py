"""Validation and persistence for city map metadata."""

import re
from collections.abc import Mapping
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models.city_map import CityMap

NaturalAreaType = Literal["forest", "mountain", "water", "wetland", "desert", "grassland"]
CITY_MAP_NAMES_KEY = "names"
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


def valid_placement_terrain(x: int, y: int, building_type: str, river: list[int],
                            protected: set[tuple[int, int]]) -> bool:
    """Require bridges on rivers, ports/ferries on riverbanks, and others on land."""
    if x < 0 or (x, y) in protected or not 0 <= y < len(river):
        return False
    on_river = x == river[y]
    if building_type == "bridge":
        return on_river
    if on_river:
        return False
    if building_type in {"port", "ferry_terminal"}:
        return is_adjacent_to_river(x, y, river)
    return True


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
    name: str,
    grid: CityMapGrid,
    names: Mapping[str, str] | None = None,
) -> CityMap:
    """Persist a named map with validated rendering geometry and translations."""
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 200:
        raise ValueError("Map name must contain 1 to 200 non-whitespace characters")
    if not isinstance(grid, CityMapGrid):
        raise TypeError("grid must be validated city map geometry")
    metadata = {"grid": grid.model_dump(exclude_defaults=True)}
    translated_names = validate_city_map_names(names)
    if translated_names:
        metadata[CITY_MAP_NAMES_KEY] = translated_names
    city_map = CityMap(name=name.strip(), metadata_json=metadata)
    db.add(city_map)
    db.commit()
    db.refresh(city_map)
    return city_map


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
    return {
        "id": city_map.id,
        "name": localized_name if isinstance(localized_name, str) else city_map.name,
        "metadata": city_map.metadata_json,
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
