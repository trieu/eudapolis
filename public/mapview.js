import * as pc from "playcanvas";

const BUILDING_CATEGORY_COLORS = Object.freeze({
  housing: "#b4533c",
  industry_logistics: "#64748b",
  local_business: "#d49a24",
  transport_networks: "#2563eb",
  green_space: "#2f855a",
  healthcare: "#dc5151",
  community_services: "#0d9488",
  education: "#3478b9",
  public_transit: "#0891b2",
  emergency_response: "#ea580c",
  public_safety: "#dc2626",
  water_supply: "#0284c7",
  sanitation_waste: "#65a30d",
  energy_utilities: "#ca8a04",
  culture_recreation: "#8b5cf6",
  civic_governance: "#475569",
  digital_connectivity: "#4f46e5",
  food_systems: "#65a30d",
  flood_protection: "#0e7490",
  climate_adaptation: "#059669",
  religion: "#a16207"
});

/**
 * Owns the PlayCanvas city scene, camera, markers, and pointer interaction.
 */
export class CityMapView {
  constructor({
    canvas, buildingMarkersRoot, query, translate, isLocaleReady, getSelectedBuilding, getMap,
    getBuildingDefinitions, getRunState, onTileSelected, onBuildingSelected, onNaturalAreaSelected, onScheduleSave
  }) {
    if (!canvas || !buildingMarkersRoot || typeof query !== "function" || typeof translate !== "function" ||
        typeof getSelectedBuilding !== "function" || typeof getMap !== "function" ||
        typeof getBuildingDefinitions !== "function" || typeof getRunState !== "function" ||
        typeof onTileSelected !== "function") {
      throw new Error("CityMapView is missing a required dependency.");
    }
    this.canvas = canvas; this.buildingMarkersRoot = buildingMarkersRoot; this.query = query;
    this.translate = translate; this.isLocaleReady = isLocaleReady || (() => true);
    this.getSelectedBuilding = getSelectedBuilding; this.getMap = getMap;
    this.getBuildingDefinitions = getBuildingDefinitions; this.getRunState = getRunState;
    this.onTileSelected = onTileSelected; this.onScheduleSave = onScheduleSave || (() => {});
    this.onBuildingSelected = onBuildingSelected || onTileSelected;
    this.onNaturalAreaSelected = onNaturalAreaSelected || (() => {});
    this.W = 0; this.H = 0; this.CELL = 1; this.RX = []; this.naturalAreas = new Map();
    this.MIN_MAP_PITCH = .55; this.DEFAULT_MAP_PITCH = .82; this.DEFAULT_MAP_YAW = -.55;
    this.defaultMapZoom = () => {
      const base = matchMedia("(max-width: 767px)").matches ? 11.5 : 8.8;
      return Math.min(21, base * Math.max(1, this.W / 15, this.H / 12));
    };
    this.zoom = this.defaultMapZoom(); this.yaw = this.DEFAULT_MAP_YAW; this.pitch = this.DEFAULT_MAP_PITCH;
    this.dragState = null; this.hovered = null; this.cameraTargetX = 0; this.cameraTargetZ = 0;
    this.mapMode = matchMedia("(max-width: 767px)").matches ? "pan" : "rotate"; this.mats = {};
    this.buildingMarkers = [];
  }

  setGrid(grid) {
    if (!grid || !Number.isInteger(grid.width) || grid.width < 1 ||
        !Number.isInteger(grid.height) || grid.height < 1 ||
        !Number.isFinite(grid.cell_size) || grid.cell_size <= 0 ||
        !Array.isArray(grid.river) || grid.river.length !== grid.height ||
        grid.river.some(x => !Number.isInteger(x) || x < 0 || x >= grid.width)) {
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
          !["forest", "mountain", "water", "wetland", "desert", "grassland"].includes(area.type) ||
          area.x === grid.river[area.y] || naturalAreas.has(key)) {
        throw new Error("Invalid natural areas.");
      }
      naturalAreas.set(key, area.type);
    }
    this.W = grid.width; this.H = grid.height; this.CELL = grid.cell_size; this.RX = grid.river.slice();
    this.naturalAreas = naturalAreas;
  }

  setConfiguration(grid) { this.setGrid(grid); }

  /** Return the serializable camera state used by game progress. */
  getCameraState() {
    return { zoom: this.zoom, yaw: this.yaw, pitch: this.pitch, targetX: this.cameraTargetX, targetZ: this.cameraTargetZ, mode: this.mapMode };
  }

  /** Restore camera state without requiring the renderer to be initialized. */
  setCameraState(state) {
    if (!state) {
      this.zoom = this.defaultMapZoom(); this.yaw = this.DEFAULT_MAP_YAW; this.pitch = this.DEFAULT_MAP_PITCH;
      this.cameraTargetX = this.cameraTargetZ = 0;
      this.mapMode = matchMedia("(max-width: 767px)").matches ? "pan" : "rotate";
    } else {
      ({ zoom: this.zoom, yaw: this.yaw, pitch: this.pitch, targetX: this.cameraTargetX, targetZ: this.cameraTargetZ, mode: this.mapMode } = state);
      this.pitch = Math.max(this.MIN_MAP_PITCH, Math.min(1.34, this.pitch));
    }
    this.updateCameraPose(); this.renderMapMode();
  }

  setMapMode(mode) {
    if (mode !== "pan" && mode !== "rotate") throw new Error("Invalid map mode.");
    this.mapMode = mode; this.renderMapMode();
  }

  setSelection() { this.renderMapMode(); }

  renderMapMode() {
      if (!this.isLocaleReady()) return;
      const label = this.translate(this.mapMode === "pan" ? "mapPan" : "mapRotate");
      const $button = this.query("#map-mode");
      this.query("#map-mode-label").text(label);
      $button.attr("aria-pressed", String(this.mapMode === "pan"));
      $button.attr("aria-label", this.translate("mapModeSwitch", { mode: label }));
      $button.find("i").attr("class", `bi ${this.mapMode === "pan" ? "bi-arrows-move" : "bi-arrow-repeat"}`);
      const helpKey = this.getSelectedBuilding() === "erase"
        ? (this.mapMode === "pan" ? "mapRemovePanHelp" : "mapRemoveRotateHelp")
        : (this.mapMode === "pan" ? "mapPanHelp" : "mapRotateHelp");
      this.query("#map-help").text(this.translate(helpKey));
    }

  createMaterial(key, hex, options = {}) {
      if (this.mats[key]) return this.mats[key];
      const color = new pc.Color().fromString(hex);
      const m = new pc.StandardMaterial();
      m.diffuse = color;
      m.metalness = options.metalness ?? .02;
      m.gloss = options.gloss ?? 35;
      if (options.opacity !== undefined) {
        m.opacity = options.opacity;
        m.blendType = pc.BLEND_NORMAL;
        m.depthWrite = false;
      }
      if (options.emissive) m.emissive = new pc.Color().fromString(options.emissive);
      m.update();
      this.mats[key] = m;
      return m;
    }

  addScenePrimitive(parent, name, type, position, scale, mat, rotation = [0, 0, 0]) {
      const entity = new pc.Entity(name);
      entity.addComponent("render", { type, material: mat, castShadows: false, receiveShadows: true });
      parent.addChild(entity);
      entity.setLocalPosition(position[0], position[1], position[2]);
      entity.setLocalScale(scale[0], scale[1], scale[2]);
      entity.setLocalEulerAngles(rotation[0], rotation[1], rotation[2]);
      return entity;
    }

  clearEntityChildren(root) {
      if (!root) return;
      [...root.children].forEach(child => child.destroy());
    }

  gridXToWorld(x) { return (x - (this.W - 1) / 2) * this.CELL; }
  gridYToWorld(y) { return (y - (this.H - 1) / 2) * this.CELL; }

  updateCameraPose() {
      if (!this.cameraEntity) return;
      const radius = 23;
      const horizontal = radius * Math.cos(this.pitch);
      this.cameraEntity.setPosition(this.cameraTargetX + Math.sin(this.yaw) * horizontal, radius * Math.sin(this.pitch), this.cameraTargetZ + Math.cos(this.yaw) * horizontal);
      this.cameraEntity.lookAt(this.cameraTargetX, 0, this.cameraTargetZ);
      this.cameraEntity.camera.orthoHeight = this.zoom;
      this.updateBuildingMarkers();
    }

  isRoadTile(x, y) {
      if (!Number.isInteger(x) || !Number.isInteger(y) || x < 0 || y < 0 || y >= this.H || x >= this.W) return false;
      if (x === this.RX[y] || this.naturalAreas.has(`${x},${y}`)) return false;
      return [2, 5, 8, 10].includes(y) || [2, 6, 10, 13].includes(x);
    }

  addRoadNetwork(landMats, road, lane) {
      for (let y = 0; y < this.H; y++) {
        for (let x = 0; x < this.W; x++) {
          if (x === this.RX[y] || this.naturalAreas.has(`${x},${y}`)) continue;
          const centerX = this.gridXToWorld(x), centerZ = this.gridYToWorld(y);
          const landMaterial = landMats[(x * 3 + y * 5) % landMats.length];
          if (this.isRoadTile(x, y) && [2, 5, 8, 10].includes(y)) {
            this.addScenePrimitive(this.terrainRoot, `Road horizontal ${x}-${y}`, "box",
              [centerX, .085, centerZ], [this.CELL * .92, .025, this.CELL * .2], road);
            this.addScenePrimitive(this.terrainRoot, `Lane horizontal ${x}-${y}`, "box",
              [centerX, .102, centerZ], [this.CELL * .48, .012, .025], lane);
          }
          if (this.isRoadTile(x, y) && [2, 6, 10, 13].includes(x)) {
            this.addScenePrimitive(this.terrainRoot, `Road vertical ${x}-${y}`, "box",
              [centerX, .087, centerZ], [this.CELL * .2, .027, this.CELL * .92], road);
            this.addScenePrimitive(this.terrainRoot, `Lane vertical ${x}-${y}`, "box",
              [centerX, .104, centerZ], [.025, .012, this.CELL * .48], lane);
          }
          if (!this.isRoadTile(x, y) && (x * 7 + y * 11) % 9 === 0) {
            this.addScenePrimitive(this.terrainRoot, `Landscape patch ${x}-${y}`, "box",
              [centerX, .09, centerZ], [this.CELL * .34, .018, this.CELL * .34], landMaterial);
          }
        }
      }
    }

  addLandscapeTrees(leaf, trunk) {
      const treeTiles = [];
      for (let y = 0; y < this.H; y++) {
        for (let x = 0; x < this.W; x++) {
          if (x === this.RX[y] || this.naturalAreas.has(`${x},${y}`) || this.isRoadTile(x, y) || (x * 5 + y * 3) % 8 !== 0) continue;
          treeTiles.push([x, y]);
        }
      }
      treeTiles.slice(0, 20).forEach(([x, y], index) => {
        const group = new pc.Entity(`Landscape grove ${x}-${y}`);
        this.terrainRoot.addChild(group);
        group.gridKey = `${x},${y}`;
        group.setPosition(this.gridXToWorld(x), .1, this.gridYToWorld(y));
        const scale = index % 3 === 0 ? 1.15 : .85;
        this.addScenePrimitive(group, "Tree trunk", "cylinder", [0, .28 * scale, 0],
          [.06 * scale, .42 * scale, .06 * scale], trunk);
        this.addScenePrimitive(group, "Tree crown", "sphere", [0, .66 * scale, 0],
          [.32 * scale, .4 * scale, .32 * scale], leaf);
        if (index % 4 === 0) {
          this.addScenePrimitive(group, "Tree crown second", "sphere",
            [.2 * scale, .52 * scale, .12 * scale],
            [.22 * scale, .28 * scale, .22 * scale], leaf);
        }
      });
    }

  /** Add decorative features for one protected natural cell. */
  addNaturalArea(x, y, type) {
      const group = new pc.Entity(`Protected ${type} ${x}-${y}`);
      this.terrainRoot.addChild(group);
      group.setPosition(this.gridXToWorld(x), .075, this.gridYToWorld(y));
      const add = (name, shape, position, size, material, rotation) =>
        this.addScenePrimitive(group, name, shape, position, size, material, rotation);
      const trunk = this.createMaterial("natural-trunk", "#76543a");
      const foliage = this.createMaterial("natural-foliage", "#286a40");
      if (type === "forest") {
        for (const [tx, tz, height] of [[-.25, -.2, .62], [.22, -.15, .76], [0, .24, .68]]) {
          add("Forest trunk", "cylinder", [tx, .2, tz], [.08, .4, .08], trunk);
          add("Forest canopy", "cone", [tx, height / 2 + .27, tz], [.4, height, .4], foliage);
        }
      } else if (type === "mountain") {
        const rock = this.createMaterial("natural-rock", "#788686");
        const snow = this.createMaterial("natural-snow", "#f0f3ef");
        add("Mountain", "cone", [0, .5, 0], [.98, 1, .95], rock);
        add("Mountain peak", "cone", [0, .89, 0], [.22, .22, .22], snow);
      } else if (type === "water") {
        add("Lake surface", "box", [0, .02, 0], [this.CELL * .94, .025, this.CELL * .94],
          this.createMaterial("natural-water", "#3b95b5", { gloss: 80 }));
      } else if (type === "wetland") {
        const reed = this.createMaterial("natural-reed", "#71834c");
        add("Wetland water", "box", [0, .02, 0], [this.CELL * .75, .02, this.CELL * .7],
          this.createMaterial("natural-wet-water", "#609f94"));
        for (const [rx, rz] of [[-.3, -.25], [.28, .12], [-.15, .3]]) {
          add("Wetland reeds", "cylinder", [rx, .18, rz], [.05, .32, .05], reed);
        }
      } else if (type === "desert") {
        add("Sand dune", "sphere", [0, .12, 0], [.8, .25, .6],
          this.createMaterial("natural-dune", "#d4aa6b"));
      } else if (type === "grassland") {
        const grass = this.createMaterial("natural-grass", "#6e9a47");
        for (const [gx, gz] of [[-.25, -.2], [.22, .17], [-.1, .3]]) {
          add("Meadow grass", "cone", [gx, .13, gz], [.18, .24, .18], grass);
        }
      }
    }

  /** Create the PlayCanvas scene and attach map interaction handlers. */
  initialize() {
      this.renderMapMode();
      this.app = new pc.Application(this.canvas, { graphicsDeviceOptions: { antialias: true, alpha: false } });
      this.app.graphicsDevice.maxPixelRatio = Math.min(window.devicePixelRatio || 1, 1.7);
      this.app.setCanvasResolution(pc.RESOLUTION_AUTO);
      this.app.scene.ambientLight = new pc.Color(.48, .55, .64);
      this.app.scene.exposure = 1.1;
      this.app.scene.toneMapping = pc.TONEMAP_ACES;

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

      const sun = new pc.Entity("Sunlight");
      sun.addComponent("light", { type: "directional", color: new pc.Color(1, .91, .78), intensity: 1.65 });
      sun.setEulerAngles(42, 28, 0);
      this.app.root.addChild(sun);
      const fill = new pc.Entity("Fill light");
      fill.addComponent("light", { type: "directional", color: new pc.Color(.55, .72, 1), intensity: .48 });
      fill.setEulerAngles(150, -120, 0);
      this.app.root.addChild(fill);

      this.terrainRoot = new pc.Entity("Terrain");
      this.effectsRoot = new pc.Entity("Influence zones");
      this.buildingsRoot = new pc.Entity("City buildings");
      this.hoverRoot = new pc.Entity("Tile hover");
      this.app.root.addChild(this.terrainRoot); this.app.root.addChild(this.effectsRoot); this.app.root.addChild(this.buildingsRoot); this.app.root.addChild(this.hoverRoot);

      const base = this.createMaterial("base", "#52756d");
      this.addScenePrimitive(this.terrainRoot, "Terrain base", "box", [0, -.22, 0], [this.W * this.CELL + .5, .32, this.H * this.CELL + .5], base);
      const landColors = ["#83ac79", "#8cb580", "#7fa875", "#91b887"];
      const landMats = landColors.map((c, i) => this.createMaterial("land" + i, c));
      const water = this.createMaterial("water", "#50a9be", { gloss: 75, metalness: .08 });
      const bank = this.createMaterial("bank", "#c5bd98", { gloss: 35 });
      const road = this.createMaterial("road", "#52655e", { gloss: 30 });
      const lane = this.createMaterial("lane", "#f5e7a5", { gloss: 30 });
      const trunk = this.createMaterial("landscape-trunk", "#76543a");
      const leaf = this.createMaterial("landscape-leaf", "#32834b", { gloss: 42 });
      const naturalColors = {
        forest: "#6d9d65", mountain: "#a1aaa0", water: "#3b95b5",
        wetland: "#80a88b", desert: "#e1c18b", grassland: "#a7bd78"
      };
      for (let y = 0; y < this.H; y++) {
        for (let x = 0; x < this.W; x++) {
          const river = x === this.RX[y];
          const nature = this.naturalAreas.get(`${x},${y}`);
          const tileMat = river ? water : nature
            ? this.createMaterial(`natural-${nature}`, naturalColors[nature])
            : landMats[(x * 3 + y * 5) % landMats.length];
          this.addScenePrimitive(this.terrainRoot, `Tile ${x}-${y}`, "box", [this.gridXToWorld(x), -.015, this.gridYToWorld(y)], [this.CELL * .985, .16, this.CELL * .985], tileMat);
          if (river) {
            this.addScenePrimitive(this.terrainRoot, `River bank ${x}-${y}`, "box", [this.gridXToWorld(x), .006, this.gridYToWorld(y)], [this.CELL * .99, .018, this.CELL * .99], bank);
            this.addScenePrimitive(this.terrainRoot, `River water ${x}-${y}`, "box", [this.gridXToWorld(x), .03, this.gridYToWorld(y)], [this.CELL * .86, .026, this.CELL * .86], water);
          }
          if (nature) this.addNaturalArea(x, y, nature);
        }
      }
      this.addRoadNetwork(landMats, road, lane);
      this.addLandscapeTrees(leaf, trunk);
      this.hoverTile = this.addScenePrimitive(this.hoverRoot, "Hover tile", "box", [0, .105, 0], [this.CELL * .88, .025, this.CELL * .88], this.createMaterial("hover", "#7dd3fc", { opacity: .38, emissive: "#0c4a6e" }));
      this.hoverTile.enabled = false;
      window.addEventListener("resize", () => {
        this.app.resizeCanvas();
        this.updateBuildingMarkers();
      });
      this.app.start();
      this.render();
      // Keep native pointer events for pointer capture and unmodified map coordinates.
      this.canvas.addEventListener("pointerdown", event => this.handleMapPointerDown(event));
      this.canvas.addEventListener("pointermove", event => this.handleMapPointerMove(event));
      this.canvas.addEventListener("pointerup", event => this.handleMapPointerUp(event));
      this.canvas.addEventListener("pointercancel", event => {
        if (this.dragState?.pointerId === event.pointerId) this.dragState = null;
      });
      this.canvas.addEventListener("pointerleave", () => { if (!this.dragState) this.updateHoveredGridCell(null); });
      this.canvas.addEventListener("wheel", event => {
        event.preventDefault(); this.zoom = Math.max(6.4, Math.min(21, this.zoom + Math.sign(event.deltaY) * .75)); this.updateCameraPose(); this.onScheduleSave(500);
      }, { passive: false });
      this.query("#camera-reset").on("click", () => { this.yaw = this.DEFAULT_MAP_YAW; this.pitch = this.DEFAULT_MAP_PITCH; this.zoom = this.defaultMapZoom(); this.cameraTargetX = this.cameraTargetZ = 0; this.updateCameraPose(); this.onScheduleSave(); });
      this.query("#map-mode").on("click", () => { this.mapMode = this.mapMode === "pan" ? "rotate" : "pan"; this.renderMapMode(); this.onScheduleSave(); });
      this.query("#zoom-in").on("click", () => { this.zoom = Math.max(6.4, this.zoom - .8); this.updateCameraPose(); this.onScheduleSave(); });
      this.query("#zoom-out").on("click", () => { this.zoom = Math.min(21, this.zoom + .8); this.updateCameraPose(); this.onScheduleSave(); });
    }

  mapPoint(clientX, clientY) {
      if (!this.cameraEntity?.camera) return null;
      const rect = this.canvas.getBoundingClientRect();
      const px = clientX - rect.left;
      const py = clientY - rect.top;
      const near = this.cameraEntity.camera.screenToWorld(px, py, this.cameraEntity.camera.nearClip);
      const far = this.cameraEntity.camera.screenToWorld(px, py, this.cameraEntity.camera.farClip);
      const dy = far.y - near.y;
      if (Math.abs(dy) < .0001) return null;
      const t = (.11 - near.y) / dy;
      if (t < 0) return null;
      return { x: near.x + (far.x - near.x) * t, z: near.z + (far.z - near.z) * t };
    }

  pickGridCellFromPointer(event) {
      const hit = this.mapPoint(event.clientX, event.clientY);
      if (!hit) return null;
      const hitX = hit.x, hitZ = hit.z;
      const x = Math.floor(hitX / this.CELL + this.W / 2);
      const y = Math.floor(hitZ / this.CELL + this.H / 2);
      return x >= 0 && x < this.W && y >= 0 && y < this.H ? [x, y] : null;
    }

  handleMapPointerDown(event) {
      if (event.button !== undefined && event.button !== 0) return;
      if (this.dragState || !event.isPrimary) {
        if (this.dragState) this.dragState.moved = true;
        return;
      }
      const tile = this.pickMapTarget(event);
      this.dragState = { pointerId: event.pointerId, x: event.clientX, y: event.clientY, lastX: event.clientX, lastY: event.clientY, moved: false, tile };
      if (event.pointerType === "touch") this.updateHoveredGridCell(tile);
      this.canvas.setPointerCapture?.(event.pointerId);
    }
  handleMapPointerMove(event) {
      if (this.dragState && event.pointerId === this.dragState.pointerId && event.buttons) {
        const dx = event.clientX - this.dragState.lastX, dy = event.clientY - this.dragState.lastY;
        if (Math.hypot(event.clientX - this.dragState.x, event.clientY - this.dragState.y) > (event.pointerType === "touch" ? 10 : 4)) this.dragState.moved = true;
        if (this.dragState.moved) {
          if (this.mapMode === "pan") {
            const previous = this.mapPoint(this.dragState.lastX, this.dragState.lastY);
            const current = this.mapPoint(event.clientX, event.clientY);
            if (previous && current) {
              this.cameraTargetX = Math.max(-this.W * this.CELL / 2, Math.min(this.W * this.CELL / 2, this.cameraTargetX + previous.x - current.x));
              this.cameraTargetZ = Math.max(-this.H * this.CELL / 2, Math.min(this.H * this.CELL / 2, this.cameraTargetZ + previous.z - current.z));
            }
          } else {
            this.yaw -= dx * .008;
            this.pitch = Math.max(this.MIN_MAP_PITCH, Math.min(1.34, this.pitch + dy * .006));
          }
          this.updateCameraPose();
        }
        this.dragState.lastX = event.clientX; this.dragState.lastY = event.clientY;
      } else {
        const tile = this.pickMapTarget(event);
        if (!this.isSameGridCell(tile, this.hovered)) this.updateHoveredGridCell(tile);
      }
    }
  handleMapPointerUp(event) {
      if (!this.dragState || event.pointerId !== this.dragState.pointerId) return;
      const state = this.dragState; this.dragState = null;
      if (state.moved) this.onScheduleSave();
      if (!state.moved) {
        const tile = this.pickMapTarget(event) || state.tile;
        if (tile) {
          const building = this.getMap()[`${tile[0]},${tile[1]}`];
          if (building) this.onBuildingSelected(tile[0], tile[1], building);
          else if (!this.getRunState()) {
            const naturalAreaType = this.naturalAreas.get(`${tile[0]},${tile[1]}`);
            if (naturalAreaType) this.onNaturalAreaSelected(tile[0], tile[1], naturalAreaType);
            else this.onTileSelected(tile[0], tile[1]);
          }
        }
      }
    }
  isSameGridCell(a, b) { return (!a && !b) || (!!a && !!b && a[0] === b[0] && a[1] === b[1]); }
  pickMapTarget(event) {
      let closest = null, distance = Infinity;
      for (const marker of this.buildingMarkers) {
        const d = Math.hypot(event.clientX - marker.screenX, event.clientY - marker.screenY);
        const bounds = marker.hitBounds;
        const insideBounds = bounds && event.clientX >= bounds.left && event.clientX <= bounds.right &&
          event.clientY >= bounds.top && event.clientY <= bounds.bottom;
        if ((insideBounds || d <= 13) && d < distance) { closest = marker; distance = d; }
      }
      return closest ? [closest.x, closest.y] : this.pickGridCellFromPointer(event);
    }

  updateHoveredGridCell(tile) {
      this.hovered = tile;
      if (!this.hoverTile) return;
      this.hoverTile.enabled = !!tile && !this.getRunState();
      if (tile) this.hoverTile.setPosition(this.gridXToWorld(tile[0]), .105, this.gridYToWorld(tile[1]));
      const hoveredKey = tile ? `${tile[0]},${tile[1]}` : "";
      this.clearEntityChildren(this.effectsRoot);
      const type = this.getMap()[hoveredKey];
      if (type === "factory" || type === "market" || type === "park") {
        this.addBuildingInfluenceZone(tile[0], tile[1], type);
      }
      this.buildingMarkers.forEach(marker =>
        marker.element.classList.toggle("is-hovered", marker.key === hoveredKey)
      );
    }

  addBuildingInfluenceZone(x, y, type) {
      const color = type === "factory" ? "#f97316" : "#22c55e";
      const mat = this.createMaterial(`zone-${type}`, color, {
        opacity: .18,
        emissive: type === "factory" ? "#9a3412" : "#166534"
      });
      const left = Math.max(-this.W * this.CELL / 2, this.gridXToWorld(x) - 2.5 * this.CELL), right = Math.min(this.W * this.CELL / 2, this.gridXToWorld(x) + 2.5 * this.CELL);
      const top = Math.max(-this.H * this.CELL / 2, this.gridYToWorld(y) - 2.5 * this.CELL), bottom = Math.min(this.H * this.CELL / 2, this.gridYToWorld(y) + 2.5 * this.CELL);
      this.addScenePrimitive(this.effectsRoot, `${type} influence`, "box", [(left + right) / 2, .1, (top + bottom) / 2], [right - left, .025, bottom - top], mat);
    }

  /** Add a stylized model for a faith-based building. */
  addWorshipModel(group, type, materials) {
      const { stone, dark, roof, wood, glass, white, gold, blue } = materials;
      const add = (name, shape, position, size, material, rotation) =>
        this.addScenePrimitive(group, name, shape, position, size, material, rotation);
      const base = (width = .82) => {
        add("Worship foundation", "box", [0, .06, 0], [.98, .1, .92], dark);
        add("Worship hall", "box", [0, .39, 0], [width, .6, .76], stone);
        add("Worship entrance", "box", [0, .25, .39], [.18, .32, .035], wood);
      };
      if (["church", "cathedral", "basilica", "chapel", "parish_church", "pilgrimage_church"].includes(type)) {
        base(type === "chapel" ? .65 : .82);
        add("Church roof", "cone", [0, .82, 0], [.98, .34, .9], roof, [0, 45, 0]);
        const towers = type === "cathedral" ? [-.3, .3] : [0];
        for (const x of towers) {
          add("Church tower", "box", [x, .88, -.2], [.18, .4, .18], stone);
          add("Church steeple", "cone", [x, 1.17, -.2], [.24, .24, .24], roof);
        }
        add("Church cross upright", "box", [0, 1.19, .12], [.045, .28, .045], gold);
        add("Church cross bar", "box", [0, 1.22, .12], [.16, .045, .045], gold);
        if (type === "basilica" || type === "pilgrimage_church") {
          add("Church dome", "sphere", [0, .91, .08], [.34, .28, .34], gold);
        }
      } else if (type === "mosque") {
        base();
        add("Mosque roof", "box", [0, .73, 0], [.88, .08, .82], blue);
        add("Mosque dome", "sphere", [0, .84, 0], [.58, .38, .58], gold);
        add("Mosque minaret", "cylinder", [.39, .66, -.3], [.12, 1.18, .12], white);
        add("Minaret roof", "cone", [.39, 1.3, -.3], [.19, .16, .19], gold);
      } else if (["temple", "hindu_temple", "buddhist_temple", "jain_temple"].includes(type)) {
        base();
        if (type === "buddhist_temple") {
          for (let i = 0; i < 3; i++) {
            add("Temple roof tier", "box", [0, .73 + i * .16, 0], [.95 - i * .2, .1, .9 - i * .2], roof);
          }
          add("Temple finial", "cone", [0, 1.18, 0], [.16, .2, .16], gold);
        } else {
          add("Temple roof", "box", [0, .73, 0], [.92, .1, .86], roof);
          add("Temple sanctuary tower", "cone", [0, .99, 0], [.55, .48, .55], type === "hindu_temple" ? gold : stone);
          if (type === "jain_temple") add("Temple dome", "sphere", [0, .95, .22], [.26, .2, .26], white);
          add("Temple finial", "sphere", [0, 1.25, 0], [.1, .1, .1], gold);
        }
      } else if (type === "synagogue") {
        base();
        add("Synagogue roof", "box", [0, .73, 0], [.92, .1, .86], blue);
        add("Synagogue tablets", "box", [0, .92, .39], [.34, .27, .05], white);
        add("Tablet divider", "box", [0, .92, .42], [.025, .24, .02], dark);
        for (const x of [-.28, .28]) add("Synagogue window", "box", [x, .45, .39], [.12, .22, .03], glass);
      } else if (type === "gurdwara") {
        base();
        add("Gurdwara roof", "box", [0, .73, 0], [.92, .1, .86], white);
        add("Gurdwara dome", "sphere", [0, .88, 0], [.48, .4, .48], gold);
        add("Gurdwara flagpole", "cylinder", [.38, .68, .25], [.035, 1.22, .035], dark);
        add("Gurdwara flag", "box", [.46, 1.2, .25], [.18, .12, .025], gold);
      } else if (type === "bahai_house_of_worship") {
        add("Bahai foundation", "cylinder", [0, .07, 0], [.95, .12, .95], dark);
        add("Bahai hall", "cylinder", [0, .39, 0], [.72, .6, .72], stone);
        for (let i = 0; i < 9; i++) {
          const angle = i * 2 * Math.PI / 9;
          add("Bahai column", "cylinder", [Math.sin(angle) * .38, .42, Math.cos(angle) * .38],
            [.08, .7, .08], white);
        }
        add("Bahai dome", "sphere", [0, .83, 0], [.76, .48, .76], white);
        add("Bahai finial", "sphere", [0, 1.1, 0], [.1, .1, .1], gold);
      } else {
        base();
        add("Worship roof", "box", [0, .73, 0], [.92, .1, .86], roof);
      }
    }

  createBuildingModel(x, y, type) {
      const group = new pc.Entity(`${type} ${x}-${y}`);
      this.buildingsRoot.addChild(group);
      group.setPosition(this.gridXToWorld(x), .09, this.gridYToWorld(y));
      const stone = this.createMaterial("stone", "#e6e8e4"), dark = this.createMaterial("dark", "#334155"), roof = this.createMaterial("roof", "#b4533c"), wood = this.createMaterial("wood", "#9a6b43"), glass = this.createMaterial("glass", "#8dd3e8", { metalness: .18, gloss: 85 }), leaf = this.createMaterial("leaf", "#2f855a"), trunk = this.createMaterial("trunk", "#76543a"), white = this.createMaterial("white", "#f8fafc"), red = this.createMaterial("red", "#dc5151"), gold = this.createMaterial("gold", "#e7b94f"), blue = this.createMaterial("blue", "#3478b9");
      if (type === "home") {
        const trim = this.createMaterial("home-trim", "#f5eee0");
        const windowLight = this.createMaterial("home-window-light", "#b9edfa", { emissive: "#316a78", gloss: 80 });
        this.addScenePrimitive(group, "House foundation", "box", [0, .08, 0], [.9, .16, .84], dark);
        this.addScenePrimitive(group, "House body", "box", [0, .39, 0], [.68, .56, .62], stone);
        this.addScenePrimitive(group, "House front trim", "box", [0, .12, .325], [.76, .07, .045], trim);
        this.addScenePrimitive(group, "Residential pitched roof front", "box", [0, .78, .17], [.98, .11, .48], roof, [35, 0, 0]);
        this.addScenePrimitive(group, "Residential pitched roof back", "box", [0, .78, -.17], [.98, .11, .48], roof, [-35, 0, 0]);
        this.addScenePrimitive(group, "House roof ridge", "box", [0, .96, 0], [1, .07, .075], roof);
        this.addScenePrimitive(group, "House chimney", "box", [.28, .96, -.16], [.13, .36, .14], wood);
        this.addScenePrimitive(group, "Front door", "box", [.12, .31, .316], [.16, .4, .035], wood);
        this.addScenePrimitive(group, "Front door handle", "sphere", [.2, .31, .34], [.035, .035, .035], gold);
        this.addScenePrimitive(group, "Window A", "box", [-.2, .47, .322], [.17, .18, .035], windowLight);
        this.addScenePrimitive(group, "Window B", "box", [.2, .47, .322], [.15, .18, .035], windowLight);
        this.addScenePrimitive(group, "Window divider A", "box", [-.2, .47, .344], [.025, .18, .018], trim);
        this.addScenePrimitive(group, "Window divider B", "box", [.2, .47, .344], [.025, .18, .018], trim);
        this.addScenePrimitive(group, "House porch", "box", [.12, .1, .4], [.42, .08, .22], wood);
        this.addScenePrimitive(group, "House porch post", "box", [-.08, .28, .46], [.045, .36, .045], trim);
        this.addScenePrimitive(group, "House porch post", "box", [.32, .28, .46], [.045, .36, .045], trim);
      } else if (type === "factory") {
        this.addScenePrimitive(group, "Factory hall", "box", [0, .43, 0], [.9, .78, .82], stone);
        this.addScenePrimitive(group, "Factory roof", "box", [0, .86, 0], [.98, .12, .9], dark);
        this.addScenePrimitive(group, "Chimney", "cylinder", [.28, 1.22, -.2], [.19, .78, .19], roof);
        this.addScenePrimitive(group, "Chimney cap", "cylinder", [.28, 1.63, -.2], [.24, .1, .24], dark);
        for (let i = 0; i < 3; i++) this.addScenePrimitive(group, `Factory window ${i}`, "box", [-.28 + i * .27, .48, .416], [.13, .16, .025], glass);
      } else if (type === "market") {
        this.addScenePrimitive(group, "Market base", "box", [0, .32, 0], [.86, .58, .76], gold);
        this.addScenePrimitive(group, "Market canopy", "box", [0, .7, 0], [1, .16, .9], roof);
        for (let i = -2; i <= 2; i++) this.addScenePrimitive(group, `Canopy stripe ${i}`, "box", [i * .17, .71, .02], [.055, .17, .92], i % 2 ? white : red);
        this.addScenePrimitive(group, "Counter", "box", [0, .19, .4], [.78, .2, .12], wood);
      } else if (type === "bridge") {
        this.addScenePrimitive(group, "Bridge deck", "box", [0, .14, 0], [1.38, .15, .55], wood);
        for (let i = -2; i <= 2; i++) this.addScenePrimitive(group, `Bridge plank ${i}`, "box", [i * .25, .225, 0], [.035, .025, .57], gold);
        for (const z of [-.25, .25]) {
          this.addScenePrimitive(group, "Bridge rail", "box", [0, .37, z], [1.36, .07, .055], dark);
          for (let i = -2; i <= 2; i++) this.addScenePrimitive(group, "Bridge post", "box", [i * .31, .29, z], [.055, .26, .07], wood);
        }
      } else if (type === "park") {
        this.addScenePrimitive(group, "Park lawn", "box", [0, .035, 0], [.98, .055, .98], this.createMaterial("park-grass", "#54a66f"));
        for (const [tx, tz] of [[-.25, -.18], [.25, .16], [-.12, .3]]) {
          this.addScenePrimitive(group, "Tree trunk", "cylinder", [tx, .31, tz], [.09, .55, .09], trunk);
          this.addScenePrimitive(group, "Tree crown", "sphere", [tx, .7, tz], [.48, .54, .48], leaf);
        }
        this.addScenePrimitive(group, "Park path", "box", [.27, .075, -.2], [.16, .035, .8], this.createMaterial("path", "#d7c9a6"), [0, 0, 22]);
      } else if (type === "clinic") {
        this.addScenePrimitive(group, "Clinic building", "box", [0, .4, 0], [.9, .72, .8], white);
        this.addScenePrimitive(group, "Clinic roof", "box", [0, .79, 0], [.98, .12, .88], blue);
        this.addScenePrimitive(group, "Clinic cross vertical", "box", [0, .53, .412], [.13, .43, .035], red);
        this.addScenePrimitive(group, "Clinic cross horizontal", "box", [0, .56, .414], [.36, .12, .04], red);
        this.addScenePrimitive(group, "Clinic window", "box", [.28, .35, .414], [.2, .18, .03], glass);
      } else if (type === "hall") {
        this.addScenePrimitive(group, "Hall base", "box", [0, .37, 0], [.95, .68, .82], stone);
        this.addScenePrimitive(group, "Hall roof", "box", [0, .75, 0], [1.02, .13, .9], roof);
        this.addScenePrimitive(group, "Hall dome", "sphere", [0, .91, -.04], [.44, .36, .44], gold);
        this.addScenePrimitive(group, "Hall entry", "box", [0, .25, .42], [.25, .45, .045], wood);
        this.addScenePrimitive(group, "Hall window left", "box", [-.29, .48, .42], [.15, .2, .035], glass);
        this.addScenePrimitive(group, "Hall window right", "box", [.29, .48, .42], [.15, .2, .035], glass);
      } else if (type === "school") {
        this.addScenePrimitive(group, "School body", "box", [0, .4, 0], [.98, .76, .82], gold);
        this.addScenePrimitive(group, "School roof", "box", [0, .82, 0], [1.08, .15, .92], blue);
        this.addScenePrimitive(group, "School entrance", "box", [0, .24, .42], [.22, .43, .04], wood);
        for (let i = -1; i <= 1; i++) this.addScenePrimitive(group, "School window", "box", [i * .28, .52, .42], [.16, .17, .035], glass);
        this.addScenePrimitive(group, "Flag pole", "cylinder", [.39, 1.1, -.12], [.045, .72, .045], dark);
        this.addScenePrimitive(group, "School flag", "box", [.52, 1.36, -.12], [.26, .16, .035], red);
      } else if (type === "street_lighting") {
        const safetyAccent = this.createMaterial(
          "catalog-public_safety", BUILDING_CATEGORY_COLORS.public_safety
        );
        for (const x of [-.3, 0, .3]) {
          this.addScenePrimitive(group, "Street light pole", "cylinder", [x, .43, 0], [.045, .82, .045], dark);
          this.addScenePrimitive(group, "Street light arm", "box", [x + .08, .82, 0], [.2, .035, .035], dark);
          this.addScenePrimitive(group, "Street light lantern", "sphere", [x + .16, .8, 0], [.11, .08, .11], safetyAccent);
        }
      } else {
        const category = this.getBuildingDefinitions()[type]?.category;
        const accent = this.createMaterial(
          `catalog-${category}`, BUILDING_CATEGORY_COLORS[category] || "#64748b"
        );
        const add = (name, shape, position, size, material, rotation) =>
          this.addScenePrimitive(group, name, shape, position, size, material, rotation);
        const addTree = (tx, tz) => {
          add("Tree trunk", "cylinder", [tx, .23, tz], [.07, .4, .07], trunk);
          add("Tree crown", "sphere", [tx, .54, tz], [.32, .36, .32], leaf);
        };
        if (category === "religion") {
          this.addWorshipModel(group, type, { stone, dark, roof, wood, glass, white, gold, blue });
        } else if (type === "wind_turbine") {
          add("Turbine base", "cylinder", [0, .08, 0], [.38, .12, .38], stone);
          add("Turbine tower", "cylinder", [0, .65, 0], [.09, 1.2, .09], white);
          add("Turbine hub", "sphere", [0, 1.27, .04], [.14, .14, .14], accent);
          for (const angle of [0, 120, 240]) {
            const radians = angle * Math.PI / 180;
            add("Turbine blade", "box", [Math.sin(radians) * .19, 1.27 + Math.cos(radians) * .19, .04],
              [.07, .4, .035], white, [0, 0, -angle]);
          }
        } else if (type === "solar_plant") {
          add("Solar field", "box", [0, .06, 0], [.95, .08, .9], stone);
          for (const z of [-.22, .22]) {
            add("Solar panel", "box", [0, .22, z], [.78, .05, .3], blue, [18, 0, 0]);
            add("Panel support", "box", [0, .12, z], [.08, .15, .08], dark);
          }
        } else if (type === "solar_rooftop") {
          add("Solar building", "box", [0, .35, 0], [.82, .6, .76], stone);
          add("Solar building roof", "box", [0, .68, 0], [.92, .08, .86], dark);
          for (const z of [-.2, .2]) {
            add("Rooftop solar panel", "box", [0, .76, z], [.76, .05, .28], blue, [12, 0, 0]);
          }
          add("Solar building entrance", "box", [0, .24, .39], [.18, .3, .035], wood);
        } else if (type === "data_center") {
          const serverGlass = this.createMaterial("data-center-glass", "#83d9ec", {
            metalness: .24, gloss: 90, emissive: "#145b76"
          });
          const serverDark = this.createMaterial("data-center-server", "#16344c", { gloss: 70 });
          add("Data center foundation", "box", [0, .07, 0], [1, .14, .92], dark);
          add("Data center body", "box", [0, .75, 0], [.78, 1.28, .72], serverDark);
          add("Data center roof", "box", [0, 1.42, 0], [.9, .12, .84], accent);
          add("Data center front glass", "box", [0, .77, .37], [.64, 1.14, .035], serverGlass);
          for (let floor = 0; floor < 3; floor++) {
            for (const x of [-.2, 0, .2]) {
              const y = .4 + floor * .34;
              add("Data center server rack", "box", [x, y, .395], [.13, .24, .025], serverDark);
              add("Data center status light", "box", [x, y + .02, .414], [.035, .045, .012], accent);
            }
          }
          add("Data center entrance", "box", [0, .25, .405], [.2, .34, .045], blue);
          add("Data center cooling unit", "box", [-.24, 1.54, 0], [.23, .12, .25], dark);
          add("Data center cooling unit", "box", [.2, 1.54, 0], [.23, .12, .25], dark);
          add("Data center antenna", "cylinder", [.34, 1.62, -.22], [.035, .32, .035], white);
        } else if (type === "electrical_substation") {
          add("Substation foundation", "box", [0, .06, 0], [.96, .1, .9], stone);
          for (const x of [-.25, .25]) {
            add("Transformer", "box", [x, .35, 0], [.3, .5, .45], dark);
            add("Transformer terminal", "cylinder", [x, .68, 0], [.08, .18, .08], gold);
          }
        } else if (["green_space", "food_systems"].includes(category) || type === "floodplain_park") {
          if (type === "grain_silo") {
            for (const x of [-.23, .23]) {
              add("Grain silo", "cylinder", [x, .42, 0], [.3, .78, .3], stone);
              add("Grain silo roof", "cone", [x, .84, 0], [.34, .2, .34], accent);
            }
          } else if (type === "food_market") {
            for (const x of [-.28, 0, .28]) {
              add("Food market stall", "box", [x, .31, 0], [.22, .48, .36], wood);
              add("Food market canopy", "box", [x, .57, 0], [.27, .08, .46], accent);
            }
          } else if (type === "community_kitchen") {
            add("Community kitchen", "box", [0, .34, 0], [.72, .54, .68], stone);
            add("Community kitchen roof", "box", [0, .63, 0], [.82, .08, .78], accent);
            add("Community kitchen chimney", "cylinder", [.24, .86, -.15], [.12, .38, .12], dark);
            add("Community kitchen door", "box", [0, .23, .35], [.2, .34, .035], wood);
          } else {
            add("Garden plot", "box", [0, .04, 0], [.96, .06, .92], leaf);
            if (category === "food_systems") {
              for (const z of [-.28, 0, .28]) add("Garden row", "box", [0, .09, z], [.78, .07, .1], wood);
              for (const x of [-.28, .28]) add("Crop trellis", "box", [x, .28, 0], [.035, .42, .035], trunk);
            } else {
              add("Garden path", "box", [0, .08, 0], [.18, .02, .88], stone);
              addTree(-.28, -.2); addTree(.28, .2);
            }
          }
          if (type === "community_garden") {
            for (const z of [-.26, 0, .26]) add("Raised garden bed", "box", [0, .12, z], [.68, .08, .14], wood);
          } else if (type === "playground") {
            add("Playground slide platform", "box", [-.18, .35, 0], [.3, .08, .28], gold);
            add("Playground slide", "box", [-.12, .2, .16], [.12, .34, .48], blue, [28, 0, 0]);
            add("Playground swing bar", "box", [.2, .62, -.08], [.42, .045, .045], dark);
            for (const x of [.04, .36]) add("Playground swing support", "box", [x, .35, -.08], [.04, .58, .04], roof);
          } else if (type === "urban_forest") {
            for (const [x, z] of [[-.3, -.25], [.3, -.18], [-.08, .25]]) addTree(x, z);
          } else if (type === "botanical_garden") {
            add("Botanical greenhouse", "box", [0, .35, 0], [.7, .52, .68], glass);
            add("Botanical greenhouse roof", "cone", [0, .66, 0], [.82, .22, .8], leaf, [0, 45, 0]);
          } else if (type === "floodplain_park") {
            add("Floodplain berm", "box", [0, .11, -.38], [.94, .16, .13], accent);
            add("Floodplain water channel", "box", [0, .08, .36], [.9, .025, .16], blue);
          }
        } else if (type === "water_tower") {
          add("Tower support", "cylinder", [0, .42, 0], [.18, .8, .18], dark);
          add("Water tank", "cylinder", [0, .92, 0], [.68, .4, .68], accent);
          add("Tank roof", "cone", [0, 1.2, 0], [.72, .22, .72], white);
        } else {
          const tall = (category === "housing" && !["townhouse", "shelter"].includes(type)) ||
            category === "digital_connectivity" ||
            ["hospital", "university", "hotel", "office"].includes(type);
          const low = ["industry_logistics", "transport_networks", "public_transit",
            "water_supply", "sanitation_waste", "energy_utilities", "flood_protection"].includes(category);
          const height = tall ? 1.12 : low ? .48 : .7;
          add("Building foundation", "box", [0, .06, 0], [.96, .1, .9], dark);
          add("Building body", "box", [0, .1 + height / 2, 0], [.82, height, .76], stone);
          add("Building roof", "box", [0, .12 + height, 0], [.9, .1, .84], accent);
          add("Building entrance", "box", [0, .25, .39], [.18, .3, .035], wood);
          const floors = tall ? 3 : 1;
          for (let floor = 0; floor < floors; floor++) {
            for (const wx of [-.27, .27]) {
              add("Building window", "box", [wx, .36 + floor * .27, .39], [.15, .14, .035], glass);
            }
          }
          if (category === "housing") {
            if (type === "shelter") {
              add("Shelter canopy", "box", [0, .62, .02], [.96, .09, .88], accent);
              add("Shelter support", "box", [-.34, .35, .3], [.045, .55, .045], dark);
              add("Shelter support", "box", [.34, .35, .3], [.045, .55, .045], dark);
            } else if (type === "townhouse") {
              add("Residential pitched roof", "cone", [0, .27 + height, 0], [1, .32, .94], roof, [0, 45, 0]);
              add("Townhouse party wall", "box", [0, .43, -.01], [.035, .6, .7], white);
              add("Townhouse entry step", "box", [0, .08, .4], [.5, .08, .18], wood);
            } else {
              for (let floor = 0; floor < (tall ? 3 : 2); floor++) {
                add("Housing balcony", "box", [0, .34 + floor * .27, .42], [.9, .045, .12], accent);
                for (const x of [-.3, .3]) add("Balcony rail", "box", [x, .4 + floor * .27, .48], [.025, .09, .025], white);
              }
            }
          } else if (category === "industry_logistics") {
            if (["warehouse", "distribution_center"].includes(type)) {
              add("Loading bay", "box", [0, .29, .39], [.4, .36, .04], dark);
              for (const x of [-.3, .3]) add("Shipping crate", "box", [x, .17, -.28], [.25, .24, .25], accent);
            } else {
              add("Industrial stack", "cylinder", [.25, .1 + height + .25, -.18], [.13, .45, .13], dark);
              if (["workshop", "repair_workshop"].includes(type)) {
                add("Workshop workbench", "box", [0, .18, .39], [.52, .12, .12], wood);
                add("Workshop tool cabinet", "box", [-.28, .34, .2], [.14, .32, .18], accent);
              }
            }
          } else if (category === "local_business") {
            add("Storefront awning", "box", [0, .58, .48], [.88, .1, .14], accent);
            add("Storefront sign", "box", [0, .72, .4], [.48, .13, .05], white);
            if (type === "restaurant") {
              for (const x of [-.25, .25]) add("Restaurant patio table", "cylinder", [x, .12, .5], [.19, .035, .19], wood);
            } else if (type === "bank") {
              for (const x of [-.25, .25]) add("Bank column", "cylinder", [x, .37, .42], [.075, .58, .075], gold);
            } else if (type === "hotel") {
              add("Hotel sign", "box", [.43, .82, .1], [.08, .48, .14], accent);
            }
          } else if (category === "transport_networks") {
            if (type === "airport") {
              add("Airport runway", "box", [0, .09, .5], [.96, .035, .16], dark);
              for (const x of [-.28, -.14, 0, .14, .28]) add("Runway marker", "box", [x, .112, .5], [.055, .012, .025], white);
              add("Airport control tower", "box", [.31, .75, -.15], [.2, 1.15, .2], blue);
              add("Airport control room", "box", [.31, 1.15, -.15], [.28, .16, .28], glass);
            } else if (type === "port") {
              add("Port loading quay", "box", [0, .1, -.3], [.96, .12, .26], dark);
              add("Port crane mast", "box", [.28, .68, -.3], [.08, 1.2, .08], accent);
              add("Port crane arm", "box", [.05, 1.22, -.3], [.58, .07, .08], accent);
              add("Port container", "box", [-.24, .27, .22], [.38, .34, .3], red);
            } else if (type === "freight_terminal") {
              for (const x of [-.28, .1]) add("Freight container", "box", [x, .27, .2], [.35, .35, .3], accent);
              add("Freight gantry", "box", [.28, .63, -.2], [.08, 1.1, .08], dark);
            } else if (type === "ferry_terminal") {
              add("Ferry pier", "box", [0, .12, .42], [.48, .1, .45], wood);
              for (const x of [-.18, .18]) add("Ferry bollard", "cylinder", [x, .21, .46], [.07, .16, .07], dark);
              add("Ferry boarding canopy", "box", [0, .67, .1], [.84, .1, .4], accent);
            }
          } else if (category === "healthcare") {
            add("Healthcare cross vertical", "box", [0, .1 + height + .15, .04], [.09, .3, .08], red);
            add("Healthcare cross horizontal", "box", [0, .1 + height + .15, .04], [.3, .09, .08], red);
            if (type === "nursing_home") {
              addTree(-.32, -.2); addTree(.32, -.2);
              add("Care home entrance canopy", "box", [0, .56, .46], [.58, .08, .18], white);
            } else if (type === "pharmacy") {
              add("Pharmacy green cross", "box", [.34, .6, .42], [.12, .22, .06], leaf);
            }
          } else if (category === "community_services") {
            add("Community arch", "box", [0, .77, .39], [.68, .08, .08], gold);
            for (const x of [-.3, .3]) add("Community arch column", "box", [x, .45, .39], [.08, .56, .08], white);
            if (type === "youth_center") {
              add("Youth center court", "box", [0, .08, -.3], [.78, .025, .3], blue);
              add("Youth center hoop", "box", [.28, .37, -.3], [.06, .52, .06], dark);
              add("Youth center backboard", "box", [.28, .63, -.3], [.22, .16, .035], white);
            } else if (type === "place_of_worship") {
              add("Community worship dome", "sphere", [0, .93, -.04], [.4, .3, .4], gold);
            }
          } else if (category === "education") {
            add("Education sign", "box", [0, .1 + height + .12, .16], [.3, .18, .06], gold);
            if (type === "university") {
              add("University tower", "box", [.32, .76, -.18], [.2, 1.3, .2], accent);
              add("University tower roof", "cone", [.32, 1.46, -.18], [.28, .2, .28], roof);
            } else if (type === "library" || type === "adult_learning_center") {
              add("Learning book sign", "box", [0, .56, .43], [.34, .24, .04], white);
              add("Learning book spine", "box", [0, .56, .46], [.035, .2, .02], accent);
            } else if (type === "childcare") {
              add("Childcare play yard", "box", [0, .08, -.36], [.78, .025, .25], leaf);
              add("Childcare play block", "box", [.22, .2, -.36], [.22, .22, .2], gold);
            }
          } else if (category === "public_transit") {
            add("Transit canopy", "box", [0, .45, .48], [.85, .08, .18], accent);
            if (type === "rail_station") {
              for (const z of [-.22, -.08]) add("Rail platform track", "box", [0, .1, z], [.92, .025, .035], dark);
              add("Rail station sign", "box", [0, .76, .4], [.34, .15, .04], white);
            } else if (type === "bicycle_hub") {
              for (const x of [-.3, -.1, .1, .3]) add("Bicycle rack", "cylinder", [x, .2, .25], [.06, .32, .06], blue);
            } else if (type === "metro_station") {
              add("Metro entrance", "box", [0, .16, .36], [.62, .22, .3], dark);
              add("Metro station sign", "cylinder", [0, .58, .38], [.22, .22, .22], red);
            }
          } else if (category === "emergency_response") {
            add("Emergency service sign", "box", [0, .1 + height + .14, 0], [.3, .22, .08], white);
            add("Emergency garage", "box", [.24, .3, .39], [.25, .38, .04], dark);
            add("Emergency vehicle", "box", [-.22, .18, -.26], [.34, .2, .48], red);
            add("Emergency beacon", "sphere", [-.22, .3, -.26], [.1, .06, .1], gold);
          } else if (category === "public_safety") {
            add("Safety shield sign", "box", [0, .1 + height + .14, 0], [.28, .3, .08], red);
            add("Security camera", "box", [.34, .78, .38], [.18, .1, .12], dark);
            add("Security camera lens", "sphere", [.34, .78, .45], [.07, .07, .07], blue);
          } else if (category === "water_supply") {
            add("Water treatment tank", "cylinder", [-.24, .32, -.12], [.34, .5, .34], blue);
            add("Water treatment tank", "cylinder", [.22, .32, -.12], [.34, .5, .34], accent);
            add("Water supply pipe", "cylinder", [0, .58, .28], [.08, .42, .08], white, [90, 0, 0]);
          } else if (category === "sanitation_waste") {
            add("Wastewater basin", "box", [0, .12, -.28], [.74, .16, .35], blue);
            for (const x of [-.3, 0, .3]) add("Recycling bins", "box", [x, .21, .35], [.2, .28, .2], leaf);
            if (type === "wastewater_plant") {
              add("Wastewater pipe", "cylinder", [.3, .5, -.12], [.1, .58, .1], dark);
            }
          } else if (category === "energy_utilities") {
            add("Power station cooling tower", "cylinder", [.25, .43, -.18], [.38, .78, .38], stone);
            add("Power station exhaust", "cylinder", [.25, .87, -.18], [.42, .12, .42], white);
            add("Power station stack", "cylinder", [-.24, .92, .1], [.16, 1.1, .16], dark);
          } else if (category === "culture_recreation") {
            add("Culture landmark", "cylinder", [0, .1 + height + .14, 0], [.32, .2, .32], gold);
            if (type === "theater") {
              add("Theater marquee", "box", [0, .63, .43], [.74, .18, .06], red);
              add("Theater columns", "cylinder", [-.28, .36, .42], [.06, .5, .06], gold);
              add("Theater columns", "cylinder", [.28, .36, .42], [.06, .5, .06], gold);
            } else if (type === "swimming_pool") {
              add("Swimming pool", "box", [0, .09, -.34], [.78, .035, .32], blue);
              add("Pool lane marker", "box", [0, .112, -.34], [.68, .012, .018], white);
            } else if (type === "sports_center") {
              add("Sports scoreboard", "box", [0, .82, .4], [.42, .24, .05], dark);
            }
          } else if (category === "civic_governance") {
            for (const x of [-.28, 0, .28]) add("Civic column", "cylinder", [x, .42, .42], [.07, .68, .07], white);
            if (type === "city_hall") {
              add("City hall clock tower", "box", [0, .92, -.2], [.2, .66, .2], accent);
              add("City hall clock", "cylinder", [0, 1.28, -.08], [.18, .18, .18], gold);
            } else if (type === "post_office") {
              add("Post office box", "box", [.32, .28, .42], [.14, .28, .12], red);
              add("Post office flag", "box", [.39, .42, .42], [.08, .08, .025], white);
            } else if (type === "courthouse") {
              add("Courthouse pediment", "cone", [0, .95, .4], [.62, .24, .25], white);
            }
          } else if (category === "digital_connectivity") {
            add("Network antenna", "cylinder", [.25, .1 + height + .28, -.2], [.045, .58, .045], dark);
            add("Network antenna dish", "sphere", [.25, .1 + height + .5, -.2], [.2, .1, .2], blue);
            for (const z of [-.22, 0, .22]) add("Fiber hub window", "box", [z, .48, .4], [.12, .12, .035], glass);
          } else if (category === "flood_protection") {
            if (type === "retention_pond") {
              add("Flood retention basin", "box", [0, .1, 0], [.92, .1, .8], blue);
              add("Retention pond bank", "box", [0, .16, .43], [.96, .12, .08], accent);
            } else if (type === "drainage_channel") {
              add("Drainage channel", "box", [0, .08, 0], [.94, .08, .25], blue);
              for (const z of [-.34, .34]) add("Drainage bank", "box", [0, .12, z], [.96, .12, .12], stone);
            } else if (type === "flood_pumping_station") {
              add("Flood pump", "cylinder", [0, .42, .34], [.28, .55, .28], blue);
              add("Flood pump pipe", "cylinder", [.25, .45, 0], [.08, .5, .08], white, [0, 0, 90]);
            } else {
              add("Flood defense levee", "box", [0, .22, -.3], [.96, .28, .2], accent);
              add("Flood barrier", "box", [0, .34, -.3], [.92, .08, .12], dark);
            }
          } else if (category === "climate_adaptation") {
            add("Climate green roof", "box", [0, .2 + height, 0], [.72, .08, .68], leaf);
            if (type === "cooling_center") {
              for (const x of [-.22, .22]) add("Cooling center fan", "cylinder", [x, .1 + height + .16, 0], [.2, .06, .2], blue);
            } else if (type === "climate_shelter") {
              add("Climate shelter canopy", "box", [0, .6, .02], [.96, .08, .78], leaf);
            } else if (type === "early_warning_station") {
              add("Climate warning mast", "cylinder", [.28, .1 + height + .38, -.2], [.045, .72, .045], dark);
              add("Climate warning beacon", "sphere", [.28, .1 + height + .76, -.2], [.16, .16, .16], red);
            }
          }
        }
      }
    }

  updateBuildingMarkers() {
      if (!this.cameraEntity?.camera || !this.buildingMarkersRoot || !this.buildingMarkers.length) return;
      const canvasRect = this.canvas.getBoundingClientRect();
      const stageRect = this.buildingMarkersRoot.getBoundingClientRect();
      this.buildingMarkers.forEach(marker => {
        const worldX = this.gridXToWorld(marker.x), worldZ = this.gridYToWorld(marker.y);
        const screen = this.cameraEntity.camera.worldToScreen(new pc.Vec3(worldX, 1.45, worldZ));
        const left = screen.x + canvasRect.left - stageRect.left;
        const top = screen.y + canvasRect.top - stageRect.top;
        const visible = Number.isFinite(left) && Number.isFinite(top) &&
          left >= -36 && left <= stageRect.width + 36 &&
          top >= -36 && top <= stageRect.height + 36;
        marker.element.hidden = !visible;
        if (visible) {
          marker.screenX = canvasRect.left + screen.x;
          marker.screenY = canvasRect.top + screen.y;
          marker.element.style.left = `${left}px`;
          marker.element.style.top = `${top}px`;
          const hitPoints = [];
          for (const y of [.12, 1.65]) {
            for (const dx of [-.42, .42]) {
              for (const dz of [-.42, .42]) {
                const point = this.cameraEntity.camera.worldToScreen(new pc.Vec3(
                  worldX + dx * this.CELL, y, worldZ + dz * this.CELL
                ));
                if (Number.isFinite(point.x) && Number.isFinite(point.y)) hitPoints.push(point);
              }
            }
          }
          marker.hitBounds = hitPoints.length ? {
            left: Math.min(...hitPoints.map(point => point.x + canvasRect.left)),
            right: Math.max(...hitPoints.map(point => point.x + canvasRect.left)),
            top: Math.min(...hitPoints.map(point => point.y + canvasRect.top)),
            bottom: Math.max(...hitPoints.map(point => point.y + canvasRect.top))
          } : null;
        } else {
          marker.screenX = marker.screenY = Number.NaN;
          marker.hitBounds = null;
        }
      });
    }

  /** Rebuild terrain overlays, building models, and HTML markers from the current map. */
  render() {
      if (!this.app || !this.buildingsRoot) return;
      this.clearEntityChildren(this.effectsRoot); this.clearEntityChildren(this.buildingsRoot);
      this.buildingMarkersRoot?.replaceChildren();
      this.buildingMarkers = [];
      const map = this.getMap();
      this.terrainRoot.children.forEach(child => {
        if (child.gridKey) child.enabled = !map[child.gridKey];
      });
      for (const key of Object.keys(this.getMap())) {
        const [x, y] = key.split(",").map(Number), type = this.getMap()[key];
        this.createBuildingModel(x, y, type);
        const definition = this.getBuildingDefinitions()[type];
        if (definition && this.buildingMarkersRoot) {
          const marker = document.createElement("span");
          marker.className = "city-building-marker";
          marker.title = definition.name;
          marker.setAttribute("aria-hidden", "true");
          marker.dataset.tile = key;
          const icon = document.createElement("span");
          icon.className = "city-building-marker-icon";
          icon.textContent = definition.icon;
          const label = document.createElement("span");
          label.className = "city-building-marker-label";
          label.textContent = definition.name;
          marker.append(icon, label);
          this.buildingMarkersRoot.append(marker);
          this.buildingMarkers.push({ key, x, y, element: marker });
        }
      }
      if (this.hovered) this.updateHoveredGridCell(this.hovered);
      this.updateBuildingMarkers();
    }

}

export default CityMapView;
