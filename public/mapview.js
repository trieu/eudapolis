import * as pc from "playcanvas";
import { BuildingRenderer } from "./building-models/BuildingRenderer.js";

const NATURAL_AREA_TYPES = new Set([
  "forest",
  "mountain",
  "water",
  "wetland",
  "desert",
  "grassland"
]);
const HORIZONTAL_ROAD_ROWS = new Set([2, 5, 8, 10]);
const VERTICAL_ROAD_COLUMNS = new Set([2, 6, 10, 13]);
const RIVER_NEIGHBORS = Object.freeze([
  Object.freeze({ dx: -1, dy: 0 }),
  Object.freeze({ dx: 1, dy: 0 }),
  Object.freeze({ dx: 0, dy: -1 }),
  Object.freeze({ dx: 0, dy: 1 })
]);
const INFLUENCE_ZONE_STYLES = Object.freeze({
  factory: { color: "#f97316", emissive: "#9a3412" },
  market: { color: "#22c55e", emissive: "#166534" },
  park: { color: "#22c55e", emissive: "#166534" }
});

/**
* Owns the PlayCanvas city scene, camera, markers, and pointer interaction.
*/
export class CityMapView {
  constructor({
    canvas,
    buildingMarkersRoot,
    query,
    translate,
    isLocaleReady,
    getSelectedBuilding,
    getMap,
    getBuildingAt,
    getBuildingDefinitions,
    getRunState,
    onTileSelected,
    onBuildingSelected,
    onNaturalAreaSelected,
    onScheduleSave
  }) {
    const hasRequiredDependencies = (
      canvas &&
      buildingMarkersRoot &&
      typeof query === "function" &&
      typeof translate === "function" &&
      typeof getSelectedBuilding === "function" &&
      typeof getMap === "function" &&
      typeof getBuildingDefinitions === "function" &&
      typeof getRunState === "function" &&
      typeof onTileSelected === "function"
    );

    if (!hasRequiredDependencies) {
      throw new Error("CityMapView is missing a required dependency.");
    }

    this.canvas = canvas;
    this.buildingMarkersRoot = buildingMarkersRoot;
    this.query = query;
    this.translate = translate;
    this.isLocaleReady = isLocaleReady || (() => true);
    this.getSelectedBuilding = getSelectedBuilding;
    this.getMap = getMap;
    this.getBuildingAt = getBuildingAt || ((x, y) => {
      const type = this.getMap()[`${x},${y}`];
      return type ? { x, y, type } : null;
    });
    this.getBuildingDefinitions = getBuildingDefinitions;
    this.getRunState = getRunState;
    this.onTileSelected = onTileSelected;
    this.onScheduleSave = onScheduleSave || (() => {});
    this.onBuildingSelected = onBuildingSelected || onTileSelected;
    this.onNaturalAreaSelected = onNaturalAreaSelected || (() => {});

    this.W = 0;
    this.H = 0;
    this.CELL = 1;
    this.RX = [];
    this.naturalAreas = new Map();
    this.hoverEffectSignature = null;
    this.MIN_MAP_ZOOM = 0.9;
    this.MAX_MAP_ZOOM = 21;
    this.MIN_MAP_PITCH = .55;
    this.DEFAULT_MAP_PITCH = .82;
    this.DEFAULT_MAP_YAW = -.55;
    this.zoom = this.defaultMapZoom();
    this.yaw = this.DEFAULT_MAP_YAW;
    this.pitch = this.DEFAULT_MAP_PITCH;
    this.dragState = null;
    this.touchPointers = new Map();
    this.pinchStartDistance = 0;
    this.pinchStartZoom = this.zoom;
    this.pinchStartAngle = 0;
    this.pinchStartYaw = this.yaw;
    this.pinchStartMidpoint = null;
    this.pinchLastMidpoint = null;
    this.pinchPanActive = false;
    this.pinchZoomActive = false;
    this.pinchRotateActive = false;
    this.touchGestureWasMultitouch = false;
    this.touchGestureChanged = false;
    this.hovered = null;
    this.cameraTargetX = 0;
    this.cameraTargetZ = 0;
    this.mapMode = matchMedia("(max-width: 767px)").matches ? "pan" : "rotate";
    this.mats = {};
    this.buildingRenderer = new BuildingRenderer(this);
  }

  /** Marker records ({ key, x, y, element, screenX, screenY, hitBounds }) kept by the renderer. */
  get buildingMarkers() {
    return this.buildingRenderer.markers.items;
  }

  defaultMapZoom() {
    const baseZoom = matchMedia("(max-width: 767px)").matches ? 11 : 8.8;
    const mapScale = Math.max(1, this.W / 15, this.H / 12);
    return Math.min(this.MAX_MAP_ZOOM, baseZoom * mapScale);
  }

  setGrid(grid) {
    const isValidGrid = (
      grid &&
      Number.isInteger(grid.width) &&
      grid.width >= 1 &&
      Number.isInteger(grid.height) &&
      grid.height >= 1 &&
      Number.isFinite(grid.cell_size) &&
      grid.cell_size > 0 &&
      Array.isArray(grid.river) &&
      grid.river.length === grid.height &&
      grid.river.every(riverX => Number.isInteger(riverX) && riverX >= 0 && riverX < grid.width)
    );

    if (!isValidGrid) {
      throw new Error("Invalid grid configuration.");
    }

    const naturalAreas = new Map();
    if (grid.natural_areas !== undefined && !Array.isArray(grid.natural_areas)) {
      throw new Error("Invalid natural areas.");
    }
    for (const area of grid.natural_areas || []) {
      const key = `${area?.x},${area?.y}`;
      if (!area || !Number.isInteger(area.x) || !Number.isInteger(area.y) ||
        area.x < 0 || area.x >= grid.width || area.y < 0 || area.y >= grid.height ||
        !NATURAL_AREA_TYPES.has(area.type) ||
        area.x === grid.river[area.y] || naturalAreas.has(key)) {
        throw new Error("Invalid natural areas.");
      }
      naturalAreas.set(key, area.type);
    }

    this.W = grid.width;
    this.H = grid.height;
    this.CELL = grid.cell_size;
    this.RX = grid.river.slice();
    this.naturalAreas = naturalAreas;
    this.buildingRenderer?.invalidate();
  }

  setConfiguration(grid) {
    this.setGrid(grid);
  }

  /** Return the serializable camera state used by game progress. */
  getCameraState() {
    return {
      zoom: this.zoom,
      yaw: this.yaw,
      pitch: this.pitch,
      targetX: this.cameraTargetX,
      targetZ: this.cameraTargetZ,
      mode: this.mapMode
    };
  }

  /** Restore camera state without requiring the renderer to be initialized. */
  setCameraState(state) {
    if (!state) {
      this.zoom = this.defaultMapZoom();
      this.yaw = this.DEFAULT_MAP_YAW;
      this.pitch = this.DEFAULT_MAP_PITCH;
      this.cameraTargetX = 0;
      this.cameraTargetZ = 0;
      this.mapMode = matchMedia("(max-width: 767px)").matches ? "pan" : "rotate";
    } else {
      this.zoom = state.zoom;
      this.yaw = state.yaw;
      this.pitch = state.pitch;
      this.cameraTargetX = state.targetX;
      this.cameraTargetZ = state.targetZ;
      this.mapMode = state.mode;
      this.zoom = this.clampMapZoom(this.zoom);
      this.pitch = Math.max(this.MIN_MAP_PITCH, Math.min(1.34, this.pitch));
    }

    this.updateCameraPose();
    this.renderMapMode();
  }

  /** Capture the currently rendered city canvas as a PNG. */
  captureScreenshot() {
    const app = this.app;
    if (!app || typeof this.canvas?.toBlob !== "function") {
      return Promise.reject(new Error("The city canvas is not ready for capture."));
    }

    return new Promise((resolve, reject) => {
      let completed = false;
      const finish = (callback, value) => {
        if (completed) return;
        completed = true;
        clearTimeout(timeout);
        app.off("postrender", capture);
        callback(value);
      };
      const capture = () => {
        if (completed) return;
        completed = true;
        clearTimeout(timeout);
        app.off("postrender", capture);
        try {
          this.canvas.toBlob(blob => {
            if (blob) resolve(blob);
            else reject(new Error("The browser could not encode the city canvas."));
            }, "image/png");
        } catch (error) {
          reject(error);
        }
      };
      const timeout = setTimeout(
        () => finish(reject, new Error("The city canvas did not finish rendering.")),
        5000
      );
      app.on("postrender", capture);
      app.renderNextFrame = true;
    });
  }

  clampMapZoom(zoom) {
    return Math.max(this.MIN_MAP_ZOOM, Math.min(this.MAX_MAP_ZOOM, zoom));
  }

  setMapMode(mode) {
    if (mode !== "pan" && mode !== "rotate") throw new Error("Invalid map mode.");
    this.mapMode = mode;
    this.renderMapMode();
  }

  renderMapMode() {
    if (!this.isLocaleReady()) return;

    const isPanMode = this.mapMode === "pan";
    const label = this.translate(isPanMode ? "mapPan" : "mapRotate");
    const $button = this.query("#map-mode");
    this.query("#map-mode-label").text(label);
    $button.attr("aria-pressed", String(isPanMode));
    $button.attr("aria-label", this.translate("mapModeSwitch", { mode: label }));
    $button.find("i").attr("class", `bi ${isPanMode ? "bi-arrows-move" : "bi-arrow-repeat"}`);

    const selectedBuilding = this.getSelectedBuilding();
    const isWaterfrontBuilding = [
      "port", "ferry_terminal", "flood_barrier", "flood_pumping_station"
    ].includes(selectedBuilding);
    const helpKey = isWaterfrontBuilding
    ? (isPanMode ? "mapWaterfrontPanHelp" : "mapWaterfrontRotateHelp")
    : (isPanMode ? "mapPanHelp" : "mapRotateHelp");
    this.query("#map-help").text(this.translate(helpKey));
  }

  createMaterial(key, hex, options = {}) {
    if (this.mats[key]) return this.mats[key];

    const material = new pc.StandardMaterial();
    material.diffuse = new pc.Color().fromString(hex);
    material.metalness = options.metalness ?? .02;
    material.gloss = options.gloss ?? 35;

    if (options.opacity !== undefined) {
      material.opacity = options.opacity;
      material.blendType = pc.BLEND_NORMAL;
      material.depthWrite = false;
    }
    if (options.emissive) {
      material.emissive = new pc.Color().fromString(options.emissive);
    }

    material.update();
    this.mats[key] = material;
    return material;
  }

  addScenePrimitive(parent, name, type, position, scale, mat, rotation = [0, 0, 0]) {
    const primitive = new pc.Entity(name);
    primitive.addComponent("render", {
      type,
      material: mat,
      castShadows: false,
      receiveShadows: true
    });
    parent.addChild(primitive);
    primitive.setLocalPosition(...position);
    primitive.setLocalScale(...scale);
    primitive.setLocalEulerAngles(...rotation);
    return primitive;
  }

  clearEntityChildren(root) {
    if (!root) return;
    for (const child of [...root.children]) {
      child.destroy();
    }
  }

  gridXToWorld(x) {
    return (x - (this.W - 1) / 2) * this.CELL;
  }

  gridYToWorld(y) {
    return (y - (this.H - 1) / 2) * this.CELL;
  }

  updateCameraPose() {
    if (!this.cameraEntity) return;

    const radius = 23;
    const horizontalDistance = radius * Math.cos(this.pitch);
    const cameraX = this.cameraTargetX + Math.sin(this.yaw) * horizontalDistance;
    const cameraY = radius * Math.sin(this.pitch);
    const cameraZ = this.cameraTargetZ + Math.cos(this.yaw) * horizontalDistance;

    this.cameraEntity.setPosition(cameraX, cameraY, cameraZ);
    this.cameraEntity.lookAt(this.cameraTargetX, 0, this.cameraTargetZ);
    this.cameraEntity.camera.orthoHeight = this.zoom;
    this.updateBuildingMarkers();
  }

  isRoadTile(x, y) {
    if (!Number.isInteger(x) || !Number.isInteger(y) ||
      x < 0 || x >= this.W || y < 0 || y >= this.H) {
      return false;
    }
    if (x === this.RX[y] || this.naturalAreas.has(`${x},${y}`)) return false;
    return HORIZONTAL_ROAD_ROWS.has(y) || VERTICAL_ROAD_COLUMNS.has(x);
  }

  getRoadOrientation(x, y) {
    if (!this.isRoadTile(x, y)) return null;
    if (HORIZONTAL_ROAD_ROWS.has(y) && VERTICAL_ROAD_COLUMNS.has(x)) {
      return "intersection";
    }
    return HORIZONTAL_ROAD_ROWS.has(y) ? "horizontal" : "vertical";
  }

  getAdjacentRiverDirection(x, y) {
    if (!Number.isInteger(x) || !Number.isInteger(y) ||
      x < 0 || x >= this.W || y < 0 || y >= this.H) {
      return null;
    }

    for (const direction of RIVER_NEIGHBORS) {
      const riverX = x + direction.dx;
      const riverY = y + direction.dy;
      if (riverY >= 0 && riverY < this.H && this.RX[riverY] === riverX) {
        return { ...direction };
      }
    }
    return null;
  }

  isAdjacentToRiver(x, y) {
    return this.getAdjacentRiverDirection(x, y) !== null;
  }

  addRoadNetwork(landMats, road, lane) {
    for (let y = 0; y < this.H; y++) {
      for (let x = 0; x < this.W; x++) {
        if (x === this.RX[y] || this.naturalAreas.has(`${x},${y}`)) continue;
        const centerX = this.gridXToWorld(x);
        const centerZ = this.gridYToWorld(y);
        const landMaterial = landMats[(x * 3 + y * 5) % landMats.length];
        const isRoad = this.isRoadTile(x, y);

        if (isRoad && HORIZONTAL_ROAD_ROWS.has(y)) {
          this.addScenePrimitive(
            this.terrainRoot,
            `Road horizontal ${x}-${y}`,
            "box",
            [centerX, .085, centerZ],
            [this.CELL * .92, .025, this.CELL * .2],
            road
          );
          this.addScenePrimitive(
            this.terrainRoot,
            `Lane horizontal ${x}-${y}`,
            "box",
            [centerX, .102, centerZ],
            [this.CELL * .48, .012, .025],
            lane
          );
        }
        if (isRoad && VERTICAL_ROAD_COLUMNS.has(x)) {
          this.addScenePrimitive(
            this.terrainRoot,
            `Road vertical ${x}-${y}`,
            "box",
            [centerX, .087, centerZ],
            [this.CELL * .2, .027, this.CELL * .92],
            road
          );
          this.addScenePrimitive(
            this.terrainRoot,
            `Lane vertical ${x}-${y}`,
            "box",
            [centerX, .104, centerZ],
            [.025, .012, this.CELL * .48],
            lane
          );
        }
        if (!isRoad && (x * 7 + y * 11) % 9 === 0) {
          this.addScenePrimitive(
            this.terrainRoot,
            `Landscape patch ${x}-${y}`,
            "box",
            [centerX, .09, centerZ],
            [this.CELL * .34, .018, this.CELL * .34],
            landMaterial
          );
        }
      }
    }
  }

  addLandscapeTrees(leaf, trunk) {
    const treeTiles = [];
    for (let y = 0; y < this.H; y++) {
      for (let x = 0; x < this.W; x++) {
        const isOccupiedByTerrain = x === this.RX[y] || this.naturalAreas.has(`${x},${y}`);
        const hasTreePattern = (x * 5 + y * 3) % 8 === 0;
        if (isOccupiedByTerrain || this.isRoadTile(x, y) || !hasTreePattern) continue;
        treeTiles.push([x, y]);
      }
    }
    treeTiles.slice(0, 20).forEach(([x, y], index) => {
      const group = new pc.Entity(`Landscape grove ${x}-${y}`);
      this.terrainRoot.addChild(group);
      group.gridKey = `${x},${y}`;
      group.setPosition(this.gridXToWorld(x), .1, this.gridYToWorld(y));
      const scale = index % 3 === 0 ? 1.15 : .85;
      this.addScenePrimitive(
        group,
        "Tree trunk",
        "cylinder",
        [0, .28 * scale, 0],
        [.06 * scale, .42 * scale, .06 * scale],
        trunk
      );
      this.addScenePrimitive(
        group,
        "Tree crown",
        "sphere",
        [0, .66 * scale, 0],
        [.32 * scale, .4 * scale, .32 * scale],
        leaf
      );
      if (index % 4 === 0) {
        this.addScenePrimitive(
          group,
          "Tree crown second",
          "sphere",
          [.2 * scale, .52 * scale, .12 * scale],
          [.22 * scale, .28 * scale, .22 * scale],
          leaf
        );
      }
    });
  }

  /** Add decorative features within protected natural cells and return their scene group. */
  addNaturalArea(x, y, type, mountainDirection = null) {
    const group = new pc.Entity(`Protected ${type} ${x}-${y}`);
    this.terrainRoot.addChild(group);
    group.setPosition(this.gridXToWorld(x), .075, this.gridYToWorld(y));
    group.setLocalScale(this.CELL, this.CELL, this.CELL);

    const add = (name, shape, position, size, material, rotation) =>
      this.addScenePrimitive(group, name, shape, position, size, material, rotation);

    switch (type) {
      case "forest": {
        const trunk = this.createMaterial("natural-trunk", "#76543a");
        const foliage = this.createMaterial("natural-foliage", "#286a40");
        const foliageLight = this.createMaterial("natural-foliage-light", "#438b50");
        for (const [treeX, treeZ, height, crown] of [
          [-.25, -.22, .58, foliage], [.22, -.15, .72, foliageLight], [-.02, .25, .65, foliage]
        ]) {
          add("Forest trunk", "cylinder", [treeX, .2, treeZ], [.075, .4, .075], trunk);
          add("Forest canopy", "cone", [treeX, .26 + height / 2, treeZ], [.38, height, .38], crown);
        }
        add("Forest understory", "sphere", [.27, .08, .27], [.24, .16, .2], foliageLight);
        return group;
      }

      case "mountain": {
        const grass = this.createMaterial("natural-mountain-grass", "#83b83d");
        const grassEdge = this.createMaterial("natural-mountain-grass-edge", "#477b30");
        const rock = this.createMaterial("natural-rock", "#49685f");
        const rockLight = this.createMaterial("natural-rock-light", "#718b78");
        const darkRock = this.createMaterial("natural-rock-dark", "#304b46");
        const snow = this.createMaterial("natural-snow", "#eef4e9");
        const spanX = mountainDirection === "x" ? 1.9 : .9;
        const spanZ = mountainDirection === "z" ? 1.9 : .9;
        const centerX = mountainDirection === "x" ? .5 : 0;
        const centerZ = mountainDirection === "z" ? .5 : 0;
        const height = mountainDirection ? 1.5 : 1.08;
        const baseY = .06;
        add("Mountain grass edge", "box", [centerX, .025, centerZ],
          [spanX * 1.02, .05, spanZ * 1.02], grassEdge);
        add("Mountain grass platform", "box", [centerX, .065, centerZ], [spanX, .06, spanZ], grass);
        add("Mountain", "cone", [centerX, baseY + height / 2, centerZ], [spanX, height, spanZ], rock);
        add("Mountain ridge shoulder", "cone",
          [centerX + spanX * .22, baseY + height * .3, centerZ + spanZ * .08],
          [spanX * .56, height * .62, spanZ * .58], rockLight, [0, 0, -8]);
        add("Mountain shadow facet", "cone",
          [centerX - spanX * .22, baseY + height * .28, centerZ + spanZ * .18],
          [spanX * .5, height * .57, spanZ * .5], darkRock, [0, 0, 12]);
        add("Mountain peak", "cone",
          [centerX - spanX * .035, baseY + height * .84, centerZ - spanZ * .04],
          [spanX * .29, height * .3, spanZ * .29], snow);
        add("Mountain snow ridge", "cone",
          [centerX + spanX * .23, baseY + height * .68, centerZ - spanZ * .05],
          [spanX * .16, height * .19, spanZ * .17], snow, [0, 0, -12]);
        add("Mountain foothill", "cone",
          [centerX - spanX * .3, baseY + .28, centerZ + spanZ * .12],
          [spanX * .38, .62, spanZ * .43], darkRock);
        return group;
      }

      case "water": {
        const surface = this.createMaterial("natural-water", "#3b95b5", { gloss: 80 });
        const ripple = this.createMaterial("natural-water-ripple", "#89cfdb", { gloss: 75 });
        add("Lake surface", "box", [0, .02, 0], [.94, .025, .94], surface);
        add("Lake ripple", "box", [-.17, .036, -.18], [.3, .006, .018], ripple);
        add("Lake ripple", "box", [.16, .036, .17], [.22, .006, .018], ripple);
        return group;
      }

      case "wetland": {
        const reed = this.createMaterial("natural-reed", "#71834c");
        const reedHead = this.createMaterial("natural-reed-head", "#755a3c");
        add("Wetland water", "sphere", [0, .015, 0], [.83, .035, .72],
          this.createMaterial("natural-wet-water", "#609f94", { gloss: 65 }));
        for (const [reedX, reedZ, height] of [[-.3, -.25, .31], [.28, .12, .38], [-.15, .3, .27]]) {
          add("Wetland reeds", "cylinder", [reedX, height / 2, reedZ], [.035, height, .035], reed);
          add("Wetland reed head", "cylinder", [reedX, height, reedZ], [.06, .12, .06], reedHead);
        }
        return group;
      }

      case "desert": {
        const dune = this.createMaterial("natural-dune", "#d4aa6b");
        const duneLight = this.createMaterial("natural-dune-light", "#eacb91");
        add("Sand dune", "sphere", [-.1, .08, -.06], [.78, .22, .54], dune, [0, 25, 0]);
        add("Sand dune ridge", "sphere", [.2, .055, .23], [.45, .13, .27], duneLight, [0, -20, 0]);
        add("Desert stone", "sphere", [-.34, .035, .29], [.12, .07, .1],
          this.createMaterial("natural-desert-stone", "#aa8a62"));
        return group;
      }

      case "grassland": {
        const grass = this.createMaterial("natural-grass", "#6e9a47");
        const grassLight = this.createMaterial("natural-grass-light", "#90ad58");
        for (const [grassX, grassZ, height] of [[-.25, -.2, .2], [.22, .17, .25], [-.1, .3, .17], [.28, -.3, .19]]) {
          add("Meadow grass", "cone", [grassX, height / 2, grassZ], [.16, height, .16], grass);
        }
        add("Meadow patch", "sphere", [0, .018, -.03], [.36, .035, .25], grassLight);
        return group;
      }

      default: {
      return group;
      }
    }
  }

  /** Create the PlayCanvas scene and attach map interaction handlers. */
  initialize() {
    this.renderMapMode();

    this.initializeApplication();
    this.initializeCamera();
    this.initializeLights();
    this.initializeSceneRoots();
    this.initializeTerrain();
    this.bindResizeHandler();

    this.app.start();
    this.render();

    this.bindPointerHandlers();
    this.bindMapControls();
  }

  initializeApplication() {
    const isMobile = matchMedia("(max-width: 767px)").matches;
    this.app = new pc.Application(this.canvas, {
      graphicsDeviceOptions: { antialias: true, alpha: false }
    });
    this.app.graphicsDevice.maxPixelRatio = Math.min(
      window.devicePixelRatio || 1,
      isMobile ? 1.5 : 1.7
    );
    this.app.setCanvasResolution(pc.RESOLUTION_AUTO);
    this.app.scene.ambientLight = new pc.Color(.48, .55, .64);
    this.app.scene.exposure = 1.1;
    this.app.scene.toneMapping = pc.TONEMAP_ACES;
  }

  initializeCamera() {
    this.cameraEntity = new pc.Entity("City camera");
    this.cameraEntity.addComponent("camera", {
      projection: pc.PROJECTION_ORTHOGRAPHIC,
      orthoHeight: this.zoom,
      nearClip: .1,
      farClip: 100,
      clearColor: new pc.Color(.76, .86, .88)
    });
    this.app.root.addChild(this.cameraEntity);
    this.updateCameraPose();
  }

  initializeLights() {
    const sun = new pc.Entity("Sunlight");
    sun.addComponent("light", {
      type: "directional",
      color: new pc.Color(1, .91, .78),
      intensity: 1.65
    });
    sun.setEulerAngles(42, 28, 0);
    this.app.root.addChild(sun);

    const fill = new pc.Entity("Fill light");
    fill.addComponent("light", {
      type: "directional",
      color: new pc.Color(.55, .72, 1),
      intensity: .48
    });
    fill.setEulerAngles(150, -120, 0);
    this.app.root.addChild(fill);
  }

  initializeSceneRoots() {
    this.terrainRoot = new pc.Entity("Terrain");
    this.effectsRoot = new pc.Entity("Influence zones");
    this.buildingsRoot = new pc.Entity("City buildings");
    this.hoverRoot = new pc.Entity("Tile hover");

    this.app.root.addChild(this.terrainRoot);
    this.app.root.addChild(this.effectsRoot);
    this.app.root.addChild(this.buildingsRoot);
    this.app.root.addChild(this.hoverRoot);
  }

  initializeTerrain() {
    const base = this.createMaterial("base", "#52756d");
    this.addScenePrimitive(
      this.terrainRoot,
      "Terrain base",
      "box",
      [0, -.22, 0],
      [this.W * this.CELL + .5, .32, this.H * this.CELL + .5],
      base
    );

    const landColors = ["#83ac79", "#8cb580", "#7fa875", "#91b887"];
    const landMats = landColors.map((color, index) => this.createMaterial(`land${index}`, color));
    const water = this.createMaterial("water", "#50a9be", { gloss: 75, metalness: .08 });
    const bank = this.createMaterial("bank", "#c5bd98", { gloss: 35 });
    const road = this.createMaterial("road", "#52655e", { gloss: 30 });
    const lane = this.createMaterial("lane", "#f5e7a5", { gloss: 30 });
    const trunk = this.createMaterial("landscape-trunk", "#76543a");
    const leaf = this.createMaterial("landscape-leaf", "#32834b", { gloss: 42 });
    const naturalColors = {
      forest: "#6d9d65",
      mountain: "#83b83d",
      water: "#3b95b5",
      wetland: "#80a88b",
      desert: "#e1c18b",
      grassland: "#a7bd78"
    };

    const pairedMountains = new Set();
    const naturalBatchGroups = new Map();
    const batchNaturalArea = (group, x, y) => {
      const batcher = this.app?.batcher;
      if (typeof batcher?.addGroup !== "function") return;
      const chunk = `${Math.floor(x / 5)},${Math.floor(y / 5)}`;
      if (!naturalBatchGroups.has(chunk)) {
        naturalBatchGroups.set(chunk, batcher.addGroup(`Natural areas ${chunk}`, false, this.CELL * 8).id);
      }
      for (const render of group.findComponents("render")) {
        render.batchGroupId = naturalBatchGroups.get(chunk);
      }
    };
    for (let y = 0; y < this.H; y++) {
      for (let x = 0; x < this.W; x++) {
        const river = x === this.RX[y];
        const nature = this.naturalAreas.get(`${x},${y}`);
        let tileMaterial = water;
        if (!river) {
          tileMaterial = (
            nature
            ? this.createMaterial(`natural-${nature}`, naturalColors[nature])
            : landMats[(x * 3 + y * 5) % landMats.length]
          );
        }

        this.addScenePrimitive(
          this.terrainRoot,
          `Tile ${x}-${y}`,
          "box",
          [this.gridXToWorld(x), -.015, this.gridYToWorld(y)],
          [this.CELL * .985, .16, this.CELL * .985],
          tileMaterial
        );

        if (river) {
          this.addScenePrimitive(
            this.terrainRoot,
            `River bank ${x}-${y}`,
            "box",
            [this.gridXToWorld(x), .006, this.gridYToWorld(y)],
            [this.CELL * .99, .018, this.CELL * .99],
            bank
          );
          this.addScenePrimitive(
            this.terrainRoot,
            `River water ${x}-${y}`,
            "box",
            [this.gridXToWorld(x), .03, this.gridYToWorld(y)],
            [this.CELL * .86, .026, this.CELL * .86],
            water
          );
        }

        if (nature === "mountain" && !pairedMountains.has(`${x},${y}`)) {
          let direction = null;
          if (this.naturalAreas.get(`${x + 1},${y}`) === "mountain" &&
              !pairedMountains.has(`${x + 1},${y}`)) {
            direction = "x";
            pairedMountains.add(`${x + 1},${y}`);
          } else if (this.naturalAreas.get(`${x},${y + 1}`) === "mountain" &&
              !pairedMountains.has(`${x},${y + 1}`)) {
            direction = "z";
            pairedMountains.add(`${x},${y + 1}`);
          }
          batchNaturalArea(this.addNaturalArea(x, y, nature, direction), x, y);
        } else if (nature && nature !== "mountain") {
          batchNaturalArea(this.addNaturalArea(x, y, nature), x, y);
        }
      }
    }

    this.addRoadNetwork(landMats, road, lane);
    this.addLandscapeTrees(leaf, trunk);

    this.hoverTile = this.addScenePrimitive(
      this.hoverRoot,
      "Hover tile",
      "box",
      [0, .105, 0],
      [this.CELL * .88, .025, this.CELL * .88],
      this.createMaterial("hover", "#7dd3fc", { opacity: .38, emissive: "#0c4a6e" })
    );
    this.hoverTile.enabled = false;
  }

  bindResizeHandler() {
    let resizeFrame = 0;
    const resize = () => {
      if (resizeFrame) return;
      resizeFrame = requestAnimationFrame(() => {
        resizeFrame = 0;
        this.app.resizeCanvas();
        this.updateBuildingMarkers();
      });
    };
    window.addEventListener("resize", resize, { passive: true });
    window.visualViewport?.addEventListener("resize", resize, { passive: true });

    if (typeof ResizeObserver === "function") {
      this.canvasResizeObserver = new ResizeObserver(resize);
      if (this.canvas.parentElement) {
        this.canvasResizeObserver.observe(this.canvas.parentElement);
      }
    }
  }

  bindPointerHandlers() {
    // Keep native pointer events for pointer capture and unmodified map coordinates.
    this.canvas.addEventListener("pointerdown", event => this.handleMapPointerDown(event));
    this.canvas.addEventListener("pointermove", event => this.handleMapPointerMove(event));
    this.canvas.addEventListener("pointerup", event => this.handleMapPointerUp(event));
    this.canvas.addEventListener("pointercancel", event => this.handleMapPointerCancel(event));
    this.canvas.addEventListener("lostpointercapture", event => this.handleMapPointerCancel(event));
    this.canvas.addEventListener("pointerleave", () => {
      if (!this.dragState) this.updateHoveredGridCell(null);
    });
    this.canvas.addEventListener("contextmenu", event => event.preventDefault());
    this.canvas.addEventListener("wheel", event => {
      event.preventDefault();
      this.zoom = this.clampMapZoom(this.zoom + Math.sign(event.deltaY) * .75);
      this.updateCameraPose();
      this.onScheduleSave(500);
    }, { passive: false });
  }

  bindMapControls() {
    this.query("#camera-reset").on("click", () => {
      this.yaw = this.DEFAULT_MAP_YAW;
      this.pitch = this.DEFAULT_MAP_PITCH;
      this.zoom = this.defaultMapZoom();
      this.cameraTargetX = 0;
      this.cameraTargetZ = 0;
      this.updateCameraPose();
      this.onScheduleSave();
    });

    this.query("#map-mode").on("click", () => {
      this.mapMode = this.mapMode === "pan" ? "rotate" : "pan";
      this.renderMapMode();
      this.onScheduleSave();
    });

    this.query("#zoom-in").on("click", () => {
      this.zoom = this.clampMapZoom(this.zoom - .8);
      this.updateCameraPose();
      this.onScheduleSave();
    });

    this.query("#zoom-out").on("click", () => {
      this.zoom = this.clampMapZoom(this.zoom + .8);
      this.updateCameraPose();
      this.onScheduleSave();
    });
  }

  mapPoint(clientX, clientY) {
    if (!this.cameraEntity?.camera) return null;

    const rect = this.canvas.getBoundingClientRect();
    const px = clientX - rect.left;
    const py = clientY - rect.top;
    const camera = this.cameraEntity.camera;
    const near = camera.screenToWorld(px, py, camera.nearClip);
    const far = camera.screenToWorld(px, py, camera.farClip);
    const verticalDistance = far.y - near.y;
    if (Math.abs(verticalDistance) < .0001) return null;

    const groundIntersection = (.11 - near.y) / verticalDistance;
    if (groundIntersection < 0) return null;

    return {
      x: near.x + (far.x - near.x) * groundIntersection,
      z: near.z + (far.z - near.z) * groundIntersection
    };
  }

  pickGridCellFromPointer(event) {
    const hit = this.mapPoint(event.clientX, event.clientY);
    if (!hit) return null;

    const x = Math.floor(hit.x / this.CELL + this.W / 2);
    const y = Math.floor(hit.z / this.CELL + this.H / 2);
    const isInGrid = x >= 0 && x < this.W && y >= 0 && y < this.H;
    return isInGrid ? [x, y] : null;
  }

  handleMapPointerDown(event) {
    if (event.button !== undefined && event.button !== 0) return;

    if (event.pointerType === "touch") {
      event.preventDefault?.();
      if (this.touchPointers.size >= 2) return;
      this.touchPointers.set(event.pointerId, {
        x: event.clientX,
        y: event.clientY
      });
      this.canvas.setPointerCapture?.(event.pointerId);

      if (this.touchPointers.size >= 2) {
        const [first, second] = [...this.touchPointers.values()].slice(0, 2);
        this.pinchStartDistance = Math.hypot(second.x - first.x, second.y - first.y);
        this.pinchStartZoom = this.zoom;
        this.pinchStartAngle = Math.atan2(second.y - first.y, second.x - first.x);
        this.pinchStartYaw = this.yaw;
        this.pinchStartMidpoint = {
          x: (first.x + second.x) / 2,
          y: (first.y + second.y) / 2
        };
        this.pinchLastMidpoint = {
          x: (first.x + second.x) / 2,
          y: (first.y + second.y) / 2
        };
        this.pinchPanActive = false;
        this.pinchZoomActive = false;
        this.pinchRotateActive = false;
        this.touchGestureWasMultitouch = true;
        this.touchGestureChanged = false;
        this.dragState = null;
        this.updateHoveredGridCell(null);
      } else {
        const tile = this.pickMapTarget(event);
        this.dragState = {
          pointerId: event.pointerId,
          x: event.clientX,
          y: event.clientY,
          lastX: event.clientX,
          lastY: event.clientY,
          moved: false,
          tile
        };
        this.updateHoveredGridCell(tile);
      }
      return;
    }

    if (this.dragState || !event.isPrimary) {
      if (this.dragState) this.dragState.moved = true;
      return;
    }

    const tile = this.pickMapTarget(event);
    this.dragState = {
      pointerId: event.pointerId,
      x: event.clientX,
      y: event.clientY,
      lastX: event.clientX,
      lastY: event.clientY,
      moved: false,
      tile
    };
    this.canvas.setPointerCapture?.(event.pointerId);
  }

  handleMapPointerMove(event) {
    if (event.pointerType === "touch") {
      event.preventDefault?.();
      if (!this.touchPointers.has(event.pointerId)) return;
      this.touchPointers.set(event.pointerId, {
        x: event.clientX,
        y: event.clientY
      });

      if (this.touchPointers.size >= 2) {
        const [first, second] = [...this.touchPointers.values()].slice(0, 2);
        const currentDistance = Math.hypot(second.x - first.x, second.y - first.y);
        if (this.pinchStartDistance > 0 && currentDistance > 0) {
          const midpoint = {
            x: (first.x + second.x) / 2,
            y: (first.y + second.y) / 2
          };
          const midpointMovement = this.pinchStartMidpoint
            ? Math.hypot(
              midpoint.x - this.pinchStartMidpoint.x,
              midpoint.y - this.pinchStartMidpoint.y
            )
            : 0;
          this.pinchPanActive ||= midpointMovement >= 4;
          if (this.pinchPanActive && this.pinchLastMidpoint) {
            this.panCameraFromPointer(
              {
                lastX: this.pinchLastMidpoint.x,
                lastY: this.pinchLastMidpoint.y
              },
              {
                clientX: midpoint.x,
                clientY: midpoint.y
              }
            );
            this.touchGestureChanged = true;
          }
          this.pinchLastMidpoint = midpoint;

          this.pinchZoomActive ||= Math.abs(currentDistance - this.pinchStartDistance) >= 4;
          if (this.pinchZoomActive) {
            this.zoom = this.clampMapZoom(
              this.pinchStartZoom * this.pinchStartDistance / currentDistance
            );
            this.touchGestureChanged = true;
          }

          const currentAngle = Math.atan2(second.y - first.y, second.x - first.x);
          const angleDelta = Math.atan2(
            Math.sin(currentAngle - this.pinchStartAngle),
            Math.cos(currentAngle - this.pinchStartAngle)
          );
          this.pinchRotateActive ||= Math.abs(angleDelta) >= .025;
          if (this.pinchRotateActive) {
            this.yaw = this.pinchStartYaw + angleDelta;
            this.touchGestureChanged = true;
          }

          if (this.touchGestureChanged) this.updateCameraPose();
        }
        return;
      }
    }

    const dragState = this.dragState;
    const isDragging = (
      dragState &&
      event.pointerId === dragState.pointerId &&
      (event.pointerType === "touch" || event.buttons)
    );

    if (!isDragging) {
      const tile = this.pickMapTarget(event);
      if (!this.isSameGridCell(tile, this.hovered)) this.updateHoveredGridCell(tile);
      return;
    }

    const deltaX = event.clientX - dragState.lastX;
    const deltaY = event.clientY - dragState.lastY;
    const dragThreshold = event.pointerType === "touch" ? 10 : 4;
    const distance = Math.hypot(event.clientX - dragState.x, event.clientY - dragState.y);
    if (distance > dragThreshold) dragState.moved = true;

    if (dragState.moved) {
      if (this.mapMode === "pan") {
        this.panCameraFromPointer(dragState, event);
      } else {
        this.yaw -= deltaX * .008;
        this.pitch = Math.max(this.MIN_MAP_PITCH, Math.min(1.34, this.pitch + deltaY * .006));
      }
      this.updateCameraPose();
    }

    dragState.lastX = event.clientX;
    dragState.lastY = event.clientY;
  }

  panCameraFromPointer(dragState, event) {
    const previousPoint = this.mapPoint(dragState.lastX, dragState.lastY);
    const currentPoint = this.mapPoint(event.clientX, event.clientY);
    if (!previousPoint || !currentPoint) return;

    const maxX = this.W * this.CELL / 2;
    const maxZ = this.H * this.CELL / 2;
    this.cameraTargetX = Math.max(
      -maxX,
      Math.min(maxX, this.cameraTargetX + previousPoint.x - currentPoint.x)
    );
    this.cameraTargetZ = Math.max(
      -maxZ,
      Math.min(maxZ, this.cameraTargetZ + previousPoint.z - currentPoint.z)
    );
  }

  handleMapPointerUp(event) {
    if (event.pointerType === "touch") {
      event.preventDefault?.();
      this.touchPointers.delete(event.pointerId);

      if (this.touchPointers.size === 1) {
        const [pointerId, point] = [...this.touchPointers.entries()][0];
        this.dragState = {
          pointerId,
          x: point.x,
          y: point.y,
          lastX: point.x,
          lastY: point.y,
          moved: false,
          suppressSelection: true,
          tile: null
        };
        this.pinchStartDistance = 0;
        this.pinchStartAngle = 0;
        this.pinchLastMidpoint = null;
        return;
      }

      if (this.touchPointers.size === 0) {
        const dragState = this.dragState;
        const wasMultitouch = this.touchGestureWasMultitouch;
        const gestureChanged = this.touchGestureChanged;
        this.dragState = null;
        this.resetTouchGesture();
        if (wasMultitouch) {
          if (gestureChanged || dragState?.moved) this.onScheduleSave();
          return;
        }
        this.finishMapPointer(event, dragState);
      }
      return;
    }

    if (!this.dragState || event.pointerId !== this.dragState.pointerId) return;
    const dragState = this.dragState;
    this.dragState = null;
    this.finishMapPointer(event, dragState);
  }

  handleMapPointerCancel(event) {
    if (event.pointerType === "touch") {
      this.touchPointers.delete(event.pointerId);
      if (this.touchPointers.size === 0) {
        const dragState = this.dragState;
        const changed = this.touchGestureChanged || dragState?.moved;
        this.dragState = null;
        this.resetTouchGesture();
        if (changed) this.onScheduleSave();
      } else if (this.touchPointers.size === 1) {
        const [pointerId, point] = [...this.touchPointers.entries()][0];
        this.dragState = {
          pointerId,
          x: point.x,
          y: point.y,
          lastX: point.x,
          lastY: point.y,
          moved: false,
          suppressSelection: true,
          tile: null
        };
        this.pinchStartDistance = 0;
        this.pinchStartAngle = 0;
        this.pinchLastMidpoint = null;
      }
      return;
    }

    if (this.dragState?.pointerId === event.pointerId) this.dragState = null;
  }

  resetTouchGesture() {
    this.pinchStartDistance = 0;
    this.pinchStartAngle = 0;
    this.pinchStartMidpoint = null;
    this.pinchLastMidpoint = null;
    this.pinchPanActive = false;
    this.pinchZoomActive = false;
    this.pinchRotateActive = false;
    this.touchGestureWasMultitouch = false;
    this.touchGestureChanged = false;
  }

  finishMapPointer(event, dragState) {
    if (!dragState) return;
    if (dragState.suppressSelection) return;
    if (dragState.moved) {
      this.onScheduleSave();
      return;
    }

    const tile = this.pickMapTarget(event) || dragState.tile;
    if (!tile) return;

    const building = this.getBuildingAt(tile[0], tile[1]);
    if (building) {
      this.onBuildingSelected(building.x, building.y, building.type);
      return;
    }
    if (this.getRunState()) return;

    const naturalAreaType = this.naturalAreas.get(`${tile[0]},${tile[1]}`);
    if (naturalAreaType) {
      this.onNaturalAreaSelected(tile[0], tile[1], naturalAreaType);
      return;
    }
    this.onTileSelected(tile[0], tile[1]);
  }

  isSameGridCell(a, b) {
    return (!a && !b) || (!!a && !!b && a[0] === b[0] && a[1] === b[1]);
  }

  pickMapTarget(event) {
    this.buildingRenderer.markers.flush();

    let closestMarker = null;
    let closestDistance = Infinity;
    for (const marker of this.buildingMarkers) {
      const distance = Math.hypot(event.clientX - marker.screenX, event.clientY - marker.screenY);
      const bounds = marker.hitBounds;
      const isInsideBounds = (
        bounds &&
        event.clientX >= bounds.left &&
        event.clientX <= bounds.right &&
        event.clientY >= bounds.top &&
        event.clientY <= bounds.bottom
      );

      if ((isInsideBounds || distance <= 13) && distance < closestDistance) {
        closestMarker = marker;
        closestDistance = distance;
      }
    }

    if (closestMarker) return [closestMarker.x, closestMarker.y];
    return this.pickGridCellFromPointer(event);
  }

  updateHoveredGridCell(tile) {
    this.hovered = tile;
    const building = tile ? this.getBuildingAt(tile[0], tile[1]) : null;
    const hoveredKey = building ? `${building.x},${building.y}` : "";
    const type = building?.type;
    const influenceType = type && Object.hasOwn(INFLUENCE_ZONE_STYLES, type) ? type : null;
    const signature = `${this.W}x${this.H}x${this.CELL}:${hoveredKey}:${influenceType || ""}`;
    if (signature !== this.hoverEffectSignature) {
      this.clearEntityChildren(this.effectsRoot);
      if (influenceType) this.addBuildingInfluenceZone(building.x, building.y, influenceType);
      this.hoverEffectSignature = signature;
    }
    if (this.hoverTile) {
      this.hoverTile.enabled = Boolean(tile) && !this.getRunState();
      if (tile) this.hoverTile.setPosition(this.gridXToWorld(tile[0]), .105, this.gridYToWorld(tile[1]));
    }
    this.buildingRenderer.markers.setHovered(hoveredKey);
  }

  addBuildingInfluenceZone(x, y, type) {
    const style = INFLUENCE_ZONE_STYLES[type];
    const material = this.createMaterial(`zone-${type}`, style.color, {
      opacity: .18,
      emissive: style.emissive
    });
    const halfWidth = 2.5 * this.CELL;
    const centerX = this.gridXToWorld(x);
    const centerZ = this.gridYToWorld(y);
    const left = Math.max(-this.W * this.CELL / 2, centerX - halfWidth);
    const right = Math.min(this.W * this.CELL / 2, centerX + halfWidth);
    const top = Math.max(-this.H * this.CELL / 2, centerZ - halfWidth);
    const bottom = Math.min(this.H * this.CELL / 2, centerZ + halfWidth);

    this.addScenePrimitive(
      this.effectsRoot,
      `${type} influence`,
      "box",
      [(left + right) / 2, .1, (top + bottom) / 2],
      [right - left, .025, bottom - top],
      material
    );
  }

  updateBuildingMarkers(immediate = false) {
    this.buildingRenderer.markers.requestUpdate(immediate);
  }

  /** Sync building models and markers with the current map (only changed tiles are rebuilt). */
  render() {
    if (!this.app || !this.buildingsRoot) return;
    this.buildingRenderer.sync();
    if (this.hovered) this.updateHoveredGridCell(this.hovered);
    this.updateBuildingMarkers();
  }

}

export default CityMapView;
