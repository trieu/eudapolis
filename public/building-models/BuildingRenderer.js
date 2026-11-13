import * as pc from "playcanvas";
import { BuildContext } from "./BuildingModel.js";
import { BuildingMarkerLayer } from "./BuildingMarkerLayer.js";
import {
  getBuildingFootprintLayout,
  getBuildingFootprintTiles
} from "./footprints.js";
import { createDefaultRegistry } from "./registry.js";

const BUILDING_Y = .09;

/**
 * Turns the game's `{ "x,y": type }` map into PlayCanvas building entities and HTML
 * markers. Differences from the old render():
 *  - sync() only builds/destroys the tiles that changed since the last call;
 *  - buildings are merged into static batches (one draw call per material per chunk
 *    instead of one per primitive), when the engine's BatchManager is available;
 *  - markers are persistent DOM elements (see BuildingMarkerLayer).
 */
export class BuildingRenderer {
  /**
   * @param {object} view CityMapView (needs app, buildingsRoot, terrainRoot, getMap, getBuildingDefinitions, ...)
   * @param {object} [options]
   * @param {boolean} [options.batching=true] merge building meshes with app.batcher
   * @param {number} [options.batchChunkTiles=5] batch chunk edge in tiles; 0 = one group for the whole city
   */
  constructor(view, { registry = createDefaultRegistry(), batching = true, batchChunkTiles = 5 } = {}) {
    this.view = view;
    this.registry = registry;
    this.batching = batching;
    this.batchChunkTiles = batchChunkTiles;
    this.markers = new BuildingMarkerLayer(view);
    this.tiles = new Map();          // "x,y" -> { type, category, group, marker }
    this.batchGroupIds = new Map();  // chunk key -> BatchGroup id
    this.gridSignature = "";
    this.groves = [];
    this.grovesTerrainSize = -1;
  }

  /** Force the next sync() to rebuild every building (grid or art changed). */
  invalidate() { this.gridSignature = ""; }

  /** Bring the scene in line with view.getMap(). Cheap when nothing changed. */
  sync() {
    const view = this.view;
    if (!view.app || !view.buildingsRoot) return;
    const map = view.getMap();
    const definitions = view.getBuildingDefinitions();
    const signature = `${view.W}x${view.H}x${view.CELL}`;
    if (signature !== this.gridSignature) {
      this.#clear();
      this.gridSignature = signature;
    }
    for (const [key, tile] of this.tiles) {
      const type = map[key];
      if (type === undefined || type !== tile.type || tile.category !== definitions[type]?.category) {
        this.#remove(key, tile);
      }
    }
    for (const key of Object.keys(map)) {
      const type = map[key];
      const definition = definitions[type];
      const existing = this.tiles.get(key);
      if (existing) {
        if (existing.marker && definition) this.markers.refresh(existing.marker, definition);
        continue;
      }
      const [x, y] = key.split(",").map(Number);
      const group = this.buildModel(x, y, type, definition);
      const marker = definition
        ? this.markers.add(
          key, x, y, definition,
          getBuildingFootprintLayout(type, x, y, view.CELL, view.RX)
        )
        : null;
      this.tiles.set(key, { type, category: definition?.category, group, marker });
    }
    this.#syncTerrain();
  }

  /** Build one building under buildingsRoot. Throws (after cleaning up) on an unknown type. */
  buildModel(x, y, type, definition = this.view.getBuildingDefinitions()[type]) {
    const view = this.view;
    const group = new pc.Entity(`${type} ${x}-${y}`);
    view.buildingsRoot.addChild(group);
    const footprint = getBuildingFootprintLayout(type, x, y, view.CELL, view.RX);
    group.setPosition(
      view.gridXToWorld(x) + footprint.offsetX,
      BUILDING_Y,
      view.gridYToWorld(y) + footprint.offsetZ
    );
    if (footprint.scaleX !== 1 || footprint.scaleZ !== 1) {
      group.setLocalScale(footprint.scaleX, 1, footprint.scaleZ);
    }
    try {
      const category = definition?.category;
      this.registry.resolve(type, category).build(new BuildContext(view, group, { type, x, y, category }));
    } catch (error) {
      group.destroy();
      throw error;
    }
    this.#batch(group, x, y);
    return group;
  }

  #remove(key, tile) {
    tile.group.destroy(); // the engine drops its meshes from the batch group
    this.markers.remove(key);
    this.tiles.delete(key);
  }

  #clear() {
    for (const tile of this.tiles.values()) tile.group.destroy();
    this.tiles.clear();
    this.markers.clear();
  }

  /** Hide the decorative grove that sits on a tile once a building occupies it. */
  #syncTerrain() {
    const terrain = this.view.terrainRoot;
    if (!terrain) return;
    if (terrain.children.length !== this.grovesTerrainSize) {
      this.groves = terrain.children.filter(child => child.gridKey);
      this.grovesTerrainSize = terrain.children.length;
    }
    const occupied = new Set();
    for (const [key, tile] of this.tiles) {
      const [anchorX, anchorY] = key.split(",").map(Number);
      for (const cell of getBuildingFootprintTiles(anchorX, anchorY, tile.type, this.view.RX)) {
        occupied.add(`${cell.x},${cell.y}`);
      }
    }
    for (const grove of this.groves) {
      grove.enabled = !occupied.has(grove.gridKey);
    }
  }

  #batchGroupFor(x, y) {
    const batcher = this.view.app.batcher;
    if (typeof batcher?.addGroup !== "function") { this.batching = false; return null; }
    const size = this.batchChunkTiles;
    const chunkKey = size > 0 ? `${Math.floor(x / size)},${Math.floor(y / size)}` : "all";
    let id = this.batchGroupIds.get(chunkKey);
    if (id === undefined) {
      id = batcher.addGroup(`City buildings ${chunkKey}`, false, 1000).id;
      this.batchGroupIds.set(chunkKey, id);
    }
    return id;
  }

  #batch(group, x, y) {
    if (!this.batching) return;
    const id = this.#batchGroupFor(x, y);
    if (id === null) return;
    for (const render of group.findComponents("render")) render.batchGroupId = id;
  }
}
