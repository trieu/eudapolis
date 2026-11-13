"""Grid footprints for buildings that occupy more than one tile."""

BUILDING_FOOTPRINTS: dict[str, tuple[int, int]] = {
    "stadium": (2, 2),
    "port": (2, 2),
}


def building_footprint(building_type: str) -> tuple[int, int]:
    """Return a building's width and height in grid cells."""
    return BUILDING_FOOTPRINTS.get(building_type, (1, 1))


def building_footprint_cells(
    building_type: str, x: int, y: int, river: list[int] | None = None
) -> tuple[tuple[int, int], ...]:
    """Return occupied cells; a port's shore cells precede its river cells."""
    if building_type == "port" and river is not None:
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            river_y = y + dy
            river_x = x + dx
            if 0 <= river_y < len(river) and river[river_y] == river_x:
                tangent_x, tangent_y = -dy, dx
                return (
                    (x, y),
                    (x + tangent_x, y + tangent_y),
                    (x + dx, y + dy),
                    (x + dx + tangent_x, y + dy + tangent_y),
                )
        return ((x, y),)
    width, height = building_footprint(building_type)
    return tuple(
        (x + offset_x, y + offset_y)
        for offset_y in range(height)
        for offset_x in range(width)
    )
