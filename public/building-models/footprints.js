export const BUILDING_FOOTPRINTS = Object.freeze({
  stadium: Object.freeze({ width: 2, height: 2 }),
  port: Object.freeze({ width: 2, height: 2 })
});

/** Return the nominal grid dimensions of a building. */
export function getBuildingFootprint(type) {
  return BUILDING_FOOTPRINTS[type] ?? { width: 1, height: 1 };
}

function riverDirectionAt(x, y, river) {
  if (!Array.isArray(river) || y < 0 || y >= river.length) return null;
  for (const [dx, dy] of [[-1, 0], [1, 0], [0, -1], [0, 1]]) {
    const riverY = y + dy;
    const riverX = x + dx;
    if (riverY >= 0 && riverY < river.length && river[riverY] === riverX) {
      return { dx, dy };
    }
  }
  return null;
}

/** Return the model transform and marker offset for an anchored building. */
export function getBuildingFootprintLayout(type, x, y, cellSize, river) {
  const { width, height } = getBuildingFootprint(type);
  if (type === "port") {
    const direction = riverDirectionAt(x, y, river);
    if (!direction) {
      return {
        width, height, offsetX: 0, offsetZ: 0, scaleX: 1, scaleZ: 1,
        markerOffsetX: 0, markerOffsetZ: 0
      };
    }
    const tangentX = -direction.dy;
    const tangentY = direction.dx;
    return {
      width, height, offsetX: 0, offsetZ: 0, scaleX: 1, scaleZ: 1,
      markerOffsetX: (direction.dx + tangentX) * cellSize / 2,
      markerOffsetZ: (direction.dy + tangentY) * cellSize / 2
    };
  }
  const scaleX = width > 1 ? width * cellSize : 1;
  const scaleZ = height > 1 ? height * cellSize : 1;
  const offsetX = width > 1 ? (width - 1) * cellSize / 2 : 0;
  const offsetZ = height > 1 ? (height - 1) * cellSize / 2 : 0;
  return {
    width, height, offsetX, offsetZ, scaleX, scaleZ,
    markerOffsetX: offsetX, markerOffsetZ: offsetZ
  };
}

/** Return occupied cells; a port's shore cells precede its river cells. */
export function getBuildingFootprintTiles(x, y, type, river) {
  if (type === "port") {
    const direction = riverDirectionAt(x, y, river);
    if (!direction) return [{ x, y }];
    const tangentX = -direction.dy;
    const tangentY = direction.dx;
    return [
      { x, y },
      { x: x + tangentX, y: y + tangentY },
      { x: x + direction.dx, y: y + direction.dy },
      { x: x + direction.dx + tangentX, y: y + direction.dy + tangentY }
    ];
  }
  const { width, height } = getBuildingFootprint(type);
  return Array.from({ length: width * height }, (_, index) => ({
    x: x + index % width,
    y: y + Math.floor(index / width)
  }));
}

/** Find the building occupying a cell, including cells away from its anchor. */
export function findBuildingAnchorAt(x, y, placements, river) {
  for (const [key, type] of Object.entries(placements)) {
    const [anchorX, anchorY] = key.split(",").map(Number);
    if (getBuildingFootprintTiles(anchorX, anchorY, type, river)
      .some(cell => cell.x === x && cell.y === y)) {
      return { x: anchorX, y: anchorY, type };
    }
  }
  return null;
}
