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
        typeof getBuildingDefinitions !== "function" ||
        typeof getRunState !== "function" ||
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
    this.MIN_MAP_ZOOM = 2.5; this.MAX_MAP_ZOOM = 21;
    this.MIN_MAP_PITCH = .55; this.DEFAULT_MAP_PITCH = .82; this.DEFAULT_MAP_YAW = -.55;
    this.defaultMapZoom = () => {
      const base = matchMedia("(max-width: 767px)").matches ? 11.5 : 8.8;
      return Math.min(this.MAX_MAP_ZOOM, base * Math.max(1, this.W / 15, this.H / 12));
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
      this.zoom = this.clampMapZoom(this.zoom);
      this.pitch = Math.max(this.MIN_MAP_PITCH, Math.min(1.34, this.pitch));
    }
    this.updateCameraPose(); this.renderMapMode();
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

  clampMapZoom(zoom) { return Math.max(this.MIN_MAP_ZOOM, Math.min(this.MAX_MAP_ZOOM, zoom)); }

  setMapMode(mode) {
    if (mode !== "pan" && mode !== "rotate") throw new Error("Invalid map mode.");
    this.mapMode = mode; this.renderMapMode();
  }

  renderMapMode() {
      if (!this.isLocaleReady()) return;
      const label = this.translate(this.mapMode === "pan" ? "mapPan" : "mapRotate");
      const $button = this.query("#map-mode");
      this.query("#map-mode-label").text(label);
      $button.attr("aria-pressed", String(this.mapMode === "pan"));
      $button.attr("aria-label", this.translate("mapModeSwitch", { mode: label }));
      $button.find("i").attr("class", `bi ${this.mapMode === "pan" ? "bi-arrows-move" : "bi-arrow-repeat"}`);
      const selectedBuilding = this.getSelectedBuilding();
      const helpKey = ["port", "ferry_terminal"].includes(selectedBuilding)
        ? (this.mapMode === "pan" ? "mapWaterfrontPanHelp" : "mapWaterfrontRotateHelp")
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

  getAdjacentRiverDirection(x, y) {
      if (!Number.isInteger(x) || !Number.isInteger(y) || x < 0 || x >= this.W || y < 0 || y >= this.H) {
        return null;
      }
      for (const direction of [
        { dx: -1, dy: 0 }, { dx: 1, dy: 0 }, { dx: 0, dy: -1 }, { dx: 0, dy: 1 }
      ]) {
        const riverX = x + direction.dx, riverY = y + direction.dy;
        if (riverY >= 0 && riverY < this.H && this.RX[riverY] === riverX) return direction;
      }
      return null;
    }

  isAdjacentToRiver(x, y) { return this.getAdjacentRiverDirection(x, y) !== null; }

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
        event.preventDefault(); this.zoom = this.clampMapZoom(this.zoom + Math.sign(event.deltaY) * .75); this.updateCameraPose(); this.onScheduleSave(500);
      }, { passive: false });
      this.query("#camera-reset").on("click", () => { this.yaw = this.DEFAULT_MAP_YAW; this.pitch = this.DEFAULT_MAP_PITCH; this.zoom = this.defaultMapZoom(); this.cameraTargetX = this.cameraTargetZ = 0; this.updateCameraPose(); this.onScheduleSave(); });
      this.query("#map-mode").on("click", () => { this.mapMode = this.mapMode === "pan" ? "rotate" : "pan"; this.renderMapMode(); this.onScheduleSave(); });
      this.query("#zoom-in").on("click", () => { this.zoom = this.clampMapZoom(this.zoom - .8); this.updateCameraPose(); this.onScheduleSave(); });
      this.query("#zoom-out").on("click", () => { this.zoom = this.clampMapZoom(this.zoom + .8); this.updateCameraPose(); this.onScheduleSave(); });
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
      const { stone, dark, roof, wood, glass, white, red, gold, blue } = materials;
      const add = (name, shape, position, size, material, rotation) =>
        this.addScenePrimitive(group, name, shape, position, size, material, rotation);
      const foundation = (name = "Worship foundation", material = dark) =>
        add(name, "box", [0, .07, 0], [.98, .14, .94], material);
      const pitchedRoof = (name, width, length, y, material) => {
        add(`${name} left slope`, "box", [-width * .22, y, 0], [width * .56, .09, length], material, [0, 0, 34]);
        add(`${name} right slope`, "box", [width * .22, y, 0], [width * .56, .09, length], material, [0, 0, -34]);
        add(`${name} ridge`, "box", [0, y + .17, 0], [.07, .065, length * 1.03], material);
      };
      const cross = (x, y, z, size = 1, name = "Church cross") => {
        add(`${name} upright`, "box", [x, y, z], [.045 * size, .28 * size, .045 * size], gold);
        add(`${name} bar`, "box", [x, y + .04 * size, z], [.17 * size, .045 * size, .045 * size], gold);
      };
      const churchNave = (width = .66, length = .7, wall = stone) => {
        foundation("Church stone plinth");
        add("Church nave", "box", [0, .4, -.04], [width, .58, length], wall);
        pitchedRoof("Church gabled roof", width + .12, length + .08, .77, roof);
        add("Church apse", "sphere", [0, .39, -.36], [.36, .44, .36], wall);
        add("Church entrance", "box", [0, .26, .34], [.16, .34, .04], wood);
        for (const x of [-.23, .23]) {
          add("Church stained-glass window", "box", [x, .45, .325], [.11, .22, .035], glass);
        }
      };
      const churchTower = (x, z, height = .62, name = "Church bell tower") => {
        add(name, "box", [x, .3 + height / 2, z], [.22, height, .22], stone);
        add(`${name} belfry opening`, "box", [x, .3 + height * .78, z + .116], [.09, .12, .025], dark);
        add(`${name} spire`, "cone", [x, .3 + height + .15, z], [.34, .32, .34], roof);
      };

      if (["church", "cathedral", "basilica", "chapel", "parish_church", "pilgrimage_church"].includes(type)) {
        const width = type === "chapel" ? .54 : type === "cathedral" ? .62 : .68;
        const length = type === "pilgrimage_church" ? .84 : .7;
        churchNave(width, length);
        add("Church front steps", "box", [0, .11, .48], [.45, .08, .22], stone);

        if (type === "cathedral") {
          add("Cathedral transept", "box", [0, .42, -.08], [.88, .48, .3], stone);
          for (const x of [-.34, .34]) {
            add("Cathedral buttress", "box", [x, .39, -.08], [.11, .54, .38], stone);
            add("Cathedral tower", "box", [x, .69, .29], [.2, .78, .2], stone);
            add("Cathedral tower cornice", "box", [x, 1.1, .29], [.27, .08, .27], roof);
            add("Cathedral tower spire", "cone", [x, 1.3, .29], [.29, .38, .29], roof);
          }
          add("Cathedral rose window", "sphere", [0, .58, .343], [.22, .22, .045], gold);
          add("Cathedral rose-window glass", "sphere", [0, .58, .37], [.14, .14, .025], blue);
          cross(0, 1.55, .29, .8, "Cathedral cross");
        } else if (type === "basilica") {
          for (const x of [-.39, .39]) {
            add("Basilica nave colonnade", "cylinder", [x, .37, -.02], [.075, .58, .075], white);
            add("Basilica nave capital", "box", [x, .68, -.02], [.12, .06, .12], gold);
          }
          add("Basilica dome drum", "cylinder", [0, .91, -.02], [.43, .35, .43], white);
          add("Basilica dome", "sphere", [0, 1.12, -.02], [.56, .46, .56], gold);
          add("Basilica dome lantern", "cylinder", [0, 1.38, -.02], [.12, .12, .12], white);
          cross(0, 1.5, -.02, .75, "Basilica cross");
        } else if (type === "chapel") {
          churchTower(0, .23, .48, "Chapel bell tower");
          cross(0, 1.25, .23, .72, "Chapel cross");
        } else if (type === "parish_church") {
          churchTower(.24, -.18, .6, "Parish church bell tower");
          cross(.24, 1.37, -.18, .75, "Parish church cross");
          add("Parish church porch", "box", [0, .52, .43], [.48, .08, .16], wood);
        } else if (type === "pilgrimage_church") {
          add("Pilgrimage church transept", "box", [0, .42, -.06], [.88, .46, .26], stone);
          add("Pilgrimage church crossing dome", "sphere", [0, .91, -.06], [.4, .34, .4], gold);
          churchTower(0, .3, .55, "Pilgrimage church bell tower");
          cross(0, 1.33, .3, .72, "Pilgrimage church cross");
        } else {
          churchTower(0, .24, .64, "Church bell tower");
          cross(0, 1.4, .24, .8, "Church cross");
        }
      } else if (type === "mosque") {
        foundation("Mosque courtyard plinth");
        add("Mosque prayer hall", "box", [0, .36, -.04], [.68, .5, .62], white);
        add("Mosque prayer hall roof", "box", [0, .63, -.04], [.77, .08, .72], blue);
        add("Mosque dome drum", "cylinder", [0, .8, -.04], [.36, .28, .36], white);
        add("Mosque dome", "sphere", [0, .99, -.04], [.5, .4, .5], gold);
        add("Mosque dome finial", "sphere", [0, 1.23, -.04], [.09, .12, .09], gold);
        add("Mosque entrance portico", "box", [0, .31, .38], [.42, .08, .16], blue);
        for (const x of [-.18, .18]) {
          add("Mosque portico column", "cylinder", [x, .32, .43], [.055, .38, .055], white);
        }
        for (const x of [-.4, .4]) {
          add("Mosque minaret", "cylinder", [x, .63, -.22], [.09, 1.12, .09], white);
          add("Mosque minaret balcony", "cylinder", [x, .92, -.22], [.16, .07, .16], gold);
          add("Mosque minaret crown", "cone", [x, 1.24, -.22], [.17, .24, .17], blue);
          add("Mosque minaret finial", "sphere", [x, 1.39, -.22], [.06, .09, .06], gold);
        }
        for (const x of [-.22, .22]) {
          add("Mosque arched window", "sphere", [x, .4, .335], [.11, .18, .035], glass);
        }
      } else if (type === "temple") {
        foundation("Classical temple foundation", stone);
        for (let step = 0; step < 3; step++) {
          add("Classical temple stair", "box", [0, .12 + step * .055, .39 - step * .1],
            [.78 - step * .12, .055, .18], white);
        }
        add("Classical temple cella", "box", [0, .43, -.02], [.56, .48, .58], stone);
        for (const x of [-.32, -.11, .11, .32]) {
          add("Classical temple column", "cylinder", [x, .48, .34], [.065, .62, .065], white);
          add("Classical temple capital", "cylinder", [x, .8, .34], [.1, .06, .1], gold);
        }
        add("Classical temple entablature", "box", [0, .84, .34], [.86, .1, .1], white);
        add("Classical temple pediment", "cone", [0, .99, .36], [.88, .25, .14], stone, [90, 0, 0]);
        add("Classical temple roof", "box", [0, .97, -.04], [.78, .08, .7], roof);
      } else if (type === "hindu_temple") {
        foundation("Hindu temple plinth", gold);
        add("Hindu temple mandapa", "box", [0, .31, .08], [.68, .43, .58], stone);
        for (const x of [-.25, .25]) {
          add("Hindu temple mandapa column", "cylinder", [x, .34, .39], [.055, .44, .055], gold);
        }
        add("Hindu temple sanctum", "box", [0, .36, -.25], [.42, .52, .34], white);
        for (let tier = 0; tier < 4; tier++) {
          const width = .55 - tier * .105;
          add("Temple sanctuary tower", "cone", [0, .72 + tier * .16, -.25],
            [width, .34, width], tier % 2 ? gold : roof);
        }
        add("Hindu temple kalasha finial", "sphere", [0, 1.42, -.25], [.11, .14, .11], gold);
        add("Hindu temple entry steps", "box", [0, .13, .47], [.42, .08, .18], stone);
      } else if (type === "buddhist_temple") {
        foundation("Buddhist temple plinth", dark);
        add("Buddhist temple hall", "box", [0, .34, 0], [.58, .48, .58], red);
        for (let tier = 0; tier < 4; tier++) {
          const y = .62 + tier * .18;
          const width = .96 - tier * .16;
          add("Temple roof tier", "box", [0, y, 0], [width, .075, width], roof);
          add("Pagoda eaves", "box", [0, y + .045, 0], [width + .08, .035, width + .08], gold);
          add("Pagoda roof tip", "cone", [0, y + .1, 0], [width * .72, .2, width * .72], roof);
        }
        add("Temple finial", "cylinder", [0, 1.42, 0], [.07, .28, .07], gold);
        add("Buddhist temple entrance", "box", [0, .27, .31], [.18, .29, .04], wood);
      } else if (type === "jain_temple") {
        foundation("Jain marble temple plinth", white);
        add("Jain temple sanctum", "box", [0, .37, -.08], [.5, .5, .5], white);
        for (const x of [-.33, -.11, .11, .33]) {
          add("Jain temple carved pillar", "cylinder", [x, .39, .3], [.055, .64, .055], gold);
          add("Jain temple pillar capital", "sphere", [x, .73, .3], [.09, .08, .09], white);
        }
        add("Jain temple mandapa roof", "box", [0, .76, .18], [.88, .08, .48], white);
        add("Jain temple dome", "sphere", [0, .98, -.08], [.46, .4, .46], white);
        add("Jain temple shikhara", "cone", [0, 1.08, -.08], [.28, .48, .28], gold);
        add("Jain temple entrance steps", "box", [0, .12, .43], [.44, .08, .18], stone);
      } else if (type === "synagogue") {
        foundation("Synagogue stone foundation");
        add("Synagogue sanctuary", "box", [0, .39, -.02], [.7, .56, .64], stone);
        pitchedRoof("Synagogue gabled roof", .82, .74, .72, blue);
        for (const x of [-.29, .29]) {
          add("Synagogue entrance column", "cylinder", [x, .4, .35], [.06, .5, .06], white);
          add("Synagogue arched window", "sphere", [x, .5, .34], [.13, .2, .035], glass);
        }
        add("Synagogue tablets", "box", [0, .68, .386], [.28, .24, .045], white);
        add("Synagogue tablet divider", "box", [0, .68, .413], [.025, .2, .02], blue);
        add("Synagogue Star of David upper", "cone", [0, 1.03, -.02], [.22, .22, .08], gold);
        add("Synagogue Star of David lower", "cone", [0, 1.03, -.02], [.22, .22, .08], gold, [0, 0, 180]);
      } else if (type === "gurdwara") {
        foundation("Gurdwara marble plinth", white);
        add("Gurdwara darbar hall", "box", [0, .37, 0], [.7, .56, .7], white);
        add("Gurdwara entrance canopy", "box", [0, .68, .39], [.5, .08, .17], gold);
        for (const x of [-.22, .22]) {
          add("Gurdwara entrance column", "cylinder", [x, .38, .41], [.055, .56, .055], white);
          add("Gurdwara arched window", "sphere", [x, .44, .36], [.12, .18, .035], blue);
        }
        add("Gurdwara dome drum", "cylinder", [0, .79, 0], [.34, .25, .34], white);
        add("Gurdwara dome", "sphere", [0, .98, 0], [.5, .42, .5], gold);
        add("Gurdwara dome finial", "cone", [0, 1.25, 0], [.14, .18, .14], gold);
        for (const x of [-.36, .36]) {
          add("Gurdwara corner chhatri", "sphere", [x, .84, -.27], [.2, .2, .2], white);
          add("Gurdwara corner dome", "sphere", [x, .96, -.27], [.16, .14, .16], gold);
        }
        add("Gurdwara Nishan Sahib pole", "cylinder", [.38, .7, .32], [.035, 1.2, .035], gold);
        add("Gurdwara Nishan Sahib flag", "box", [.46, 1.13, .32], [.17, .13, .025], gold);
      } else if (type === "bahai_house_of_worship") {
        foundation("Bahai House of Worship circular foundation", dark);
        add("Bahai House of Worship drum", "cylinder", [0, .39, 0], [.66, .62, .66], white);
        for (let i = 0; i < 9; i++) {
          const angle = i * 2 * Math.PI / 9;
          const x = Math.sin(angle) * .39, z = Math.cos(angle) * .39;
          add("Bahai House of Worship column", "cylinder", [x, .43, z], [.07, .74, .07], white);
          add("Bahai House of Worship window", "box", [x * .82, .42, z * .82], [.09, .3, .035], glass);
        }
        add("Bahai House of Worship dome", "sphere", [0, .91, 0], [.74, .46, .74], white);
        add("Bahai House of Worship lantern", "cylinder", [0, 1.19, 0], [.14, .12, .14], gold);
        add("Bahai House of Worship finial", "cone", [0, 1.31, 0], [.13, .2, .13], gold);
      } else {
        throw new Error(`Unknown worship building type: ${type}`);
      }
    }

  addEmergencyResponseModel(group, type, materials) {
      const { stone, dark, wood, glass, white, red, gold, blue, accent } = materials;
      const add = (name, shape, position, size, material, rotation) =>
        this.addScenePrimitive(group, name, shape, position, size, material, rotation);
      const foundation = name => add(name, "box", [0, .055, 0], [.98, .11, .94], dark);

      if (type === "fire_station") {
        foundation("Fire station apron");
        add("Fire station building", "box", [0, .35, -.15], [.82, .54, .52], red);
        add("Fire station roof", "box", [0, .64, -.15], [.92, .08, .62], dark);
        add("Fire station engine bay", "box", [0, .3, .13], [.43, .39, .035], dark);
        add("Fire station bay lintel", "box", [0, .51, .15], [.5, .055, .045], gold);
        add("Fire station bay divider", "box", [0, .3, .17], [.035, .34, .025], gold);
        add("Fire station watch tower", "box", [.33, .71, -.28], [.2, .86, .2], stone);
        add("Fire station tower window", "box", [.33, .9, -.165], [.12, .14, .025], glass);
        add("Fire station tower roof", "cone", [.33, 1.19, -.28], [.3, .24, .3], red);
        add("Fire station hose tower", "cylinder", [-.34, .64, -.25], [.12, .82, .12], white);
        add("Fire station hose reel", "torus", [-.34, .4, -.17], [.14, .14, .04], red, [90, 0, 0]);
        add("Fire station alarm bell", "sphere", [0, .77, -.15], [.12, .12, .12], gold);
        add("Fire station fire engine", "box", [0, .18, .4], [.5, .23, .22], red);
        add("Fire engine cab", "box", [.16, .29, .4], [.18, .13, .2], white);
        for (const x of [-.16, .2]) {
          add("Fire engine wheel", "cylinder", [x, .1, .47], [.11, .08, .11], dark, [0, 0, 90]);
        }
        add("Fire engine ladder", "box", [-.06, .34, .39], [.36, .035, .08], white);
      } else if (type === "emergency_center") {
        foundation("Emergency response center foundation");
        add("Emergency response center", "box", [0, .36, -.08], [.84, .56, .64], white);
        add("Emergency response center roof", "box", [0, .66, -.08], [.92, .08, .72], accent);
        add("Emergency command window", "box", [0, .43, .25], [.61, .28, .035], glass);
        add("Emergency response center entrance", "box", [0, .25, .29], [.16, .31, .035], dark);
        add("Emergency operations antenna mast", "cylinder", [.34, .83, -.28], [.035, .86, .035], dark);
        add("Emergency operations antenna crossbar", "box", [.34, 1.08, -.28], [.27, .035, .035], red);
        add("Emergency operations satellite dish", "sphere", [-.31, .82, -.28], [.24, .16, .12], blue);
        add("Emergency center alert beacon", "sphere", [0, .82, -.08], [.13, .13, .13], red);
        add("Emergency generator enclosure", "box", [-.32, .19, .32], [.23, .26, .2], dark);
        add("Emergency center generator vent", "box", [-.32, .2, .43], [.15, .12, .025], gold);
      } else if (type === "ambulance_depot") {
        foundation("Ambulance depot apron");
        add("Ambulance depot", "box", [0, .34, -.19], [.78, .5, .48], white);
        add("Ambulance depot roof", "box", [0, .61, -.19], [.88, .08, .58], blue);
        add("Ambulance garage bay", "box", [0, .29, .07], [.5, .35, .035], dark);
        add("Ambulance depot lintel", "box", [0, .48, .09], [.56, .045, .035], red);
        add("Ambulance vehicle chassis", "box", [0, .17, .36], [.58, .22, .25], white);
        add("Ambulance vehicle cab", "box", [.18, .3, .36], [.2, .18, .24], white);
        add("Ambulance windshield", "box", [.18, .31, .49], [.14, .12, .025], glass);
        add("Ambulance side window", "box", [-.04, .3, .49], [.16, .11, .025], glass);
        add("Ambulance red stripe", "box", [-.06, .22, .492], [.3, .045, .025], red);
        add("Ambulance medical cross vertical", "box", [-.13, .33, .51], [.045, .14, .025], red);
        add("Ambulance medical cross horizontal", "box", [-.13, .33, .512], [.12, .04, .025], red);
        for (const x of [-.2, .2]) {
          add("Ambulance wheel", "cylinder", [x, .1, .43], [.12, .09, .12], dark, [0, 0, 90]);
        }
        add("Ambulance roof beacon", "sphere", [.16, .41, .36], [.12, .07, .1], red);
        add("Ambulance depot medical cross", "box", [0, .66, .32], [.12, .3, .06], red);
        add("Ambulance depot medical crossbar", "box", [0, .66, .35], [.3, .09, .06], red);
      } else if (type === "rescue_station") {
        foundation("Rescue station hardstand");
        add("Rescue station", "box", [0, .34, -.2], [.76, .5, .48], stone);
        add("Rescue station roof", "box", [0, .61, -.2], [.86, .08, .58], accent);
        add("Rescue station vehicle bay", "box", [0, .28, .055], [.48, .34, .035], dark);
        add("Rescue station bay frame", "box", [0, .47, .08], [.55, .045, .035], gold);
        add("Rescue lookout tower", "box", [.34, .72, -.28], [.18, .88, .18], white);
        add("Rescue lookout cabin", "box", [.34, 1.13, -.28], [.25, .18, .25], glass);
        add("Rescue lookout roof", "cone", [.34, 1.29, -.28], [.32, .18, .32], red);
        add("Rescue truck", "box", [-.02, .18, .34], [.55, .22, .24], red);
        add("Rescue truck cab", "box", [.17, .29, .34], [.19, .15, .23], white);
        add("Rescue truck windshield", "box", [.17, .3, .465], [.13, .11, .025], glass);
        for (const x of [-.2, .2]) {
          add("Rescue truck wheel", "cylinder", [x, .1, .4], [.12, .09, .12], dark, [0, 0, 90]);
        }
        add("Rescue truck beacon", "sphere", [.17, .39, .34], [.1, .06, .09], gold);
        add("Rescue equipment rack", "box", [-.34, .22, .34], [.14, .28, .2], blue);
      } else if (type === "emergency_supply_depot") {
        const supplyRed = this.createMaterial("emergency-supply-red", "#dc5141");
        foundation("Emergency supply depot loading apron");
        add("Emergency supply warehouse", "box", [0, .35, -.16], [.82, .54, .52], stone);
        add("Emergency supply warehouse roof", "box", [0, .65, -.16], [.92, .08, .62], accent);
        add("Emergency supply loading bay", "box", [0, .29, .12], [.43, .34, .035], dark);
        add("Emergency supply loading door", "box", [0, .3, .145], [.32, .25, .025], blue);
        for (const x of [-.31, -.12, .12, .31]) {
          add("Emergency supply warehouse window", "box", [x, .43, .105], [.09, .12, .025], glass);
        }
        for (const [x, z, material] of [
          [-.31, .34, gold], [-.08, .34, supplyRed], [.17, .34, blue], [.35, .34, white]
        ]) {
          add("Emergency supply crate", "box", [x, .18, z], [.17, .2, .17], material);
          add("Emergency supply crate strap", "box", [x, .18, z + .088], [.025, .17, .012], dark);
        }
        add("Emergency supply pallet", "box", [0, .08, .35], [.82, .06, .23], wood);
        add("Emergency supply forklift", "box", [.33, .19, -.32], [.2, .2, .18], gold);
        add("Emergency supply forklift mast", "box", [.25, .32, -.2], [.035, .4, .035], dark);
        add("Emergency supply alert beacon", "sphere", [0, .78, -.16], [.1, .1, .1], red);
      } else {
        throw new Error(`Unknown emergency response building type: ${type}`);
      }
    }

  addHealthcareModel(group, type, materials) {
      const { stone, dark, wood, glass, white, red, gold, blue, leaf, accent } = materials;
      const add = (name, shape, position, size, material, rotation) =>
        this.addScenePrimitive(group, name, shape, position, size, material, rotation);
      const medicalCross = (x, y, z, size = 1, material = red, prefix = "Medical cross") => {
        add(`${prefix} vertical`, "box", [x, y, z], [.075 * size, .24 * size, .045], material);
        add(`${prefix} horizontal`, "box", [x, y, z + .025], [.22 * size, .065 * size, .045], material);
      };

      if (type === "clinic") {
        add("Clinic campus foundation", "box", [0, .055, 0], [.98, .11, .94], dark);
        add("Clinic outpatient building", "box", [0, .36, -.12], [.76, .52, .58], white);
        add("Clinic flat roof", "box", [0, .64, -.12], [.86, .08, .68], blue);
        add("Clinic entrance canopy", "box", [0, .49, .24], [.44, .07, .19], red);
        add("Clinic entrance", "box", [0, .25, .28], [.18, .32, .035], wood);
        for (const x of [-.29, -.1, .1, .29]) {
          add("Clinic treatment-room window", "box", [x, .4, .18], [.105, .17, .03], glass);
        }
        add("Clinic medical sign", "box", [0, .76, .08], [.25, .18, .06], white);
        medicalCross(0, .76, .115, .65, red, "Clinic medical cross");
        add("Clinic accessible ramp", "box", [0, .105, .44], [.4, .045, .18], stone);
        add("Clinic ambulance bay marking", "box", [.31, .12, -.3], [.24, .025, .32], gold);
      } else if (type === "hospital") {
        add("Hospital campus foundation", "box", [0, .055, 0], [.98, .11, .94], dark);
        add("Hospital main tower", "box", [0, .76, -.1], [.62, 1.28, .58], white);
        add("Hospital tower roof", "box", [0, 1.43, -.1], [.7, .08, .66], blue);
        add("Hospital east wing", "box", [.34, .35, -.14], [.25, .48, .55], stone);
        add("Hospital east wing roof", "box", [.34, .61, -.14], [.29, .06, .61], white);
        for (let floor = 0; floor < 4; floor++) {
          for (const x of [-.19, .19]) {
            add("Hospital patient-room window", "box", [x, .35 + floor * .27, .2], [.12, .13, .03], glass);
          }
          add("Hospital wing window", "box", [.34, .35 + floor * .1, .145], [.11, .08, .025], glass);
        }
        add("Hospital emergency entrance canopy", "box", [0, .39, .38], [.56, .09, .2], red);
        add("Hospital emergency entrance", "box", [0, .24, .33], [.2, .34, .035], blue);
        add("Hospital rooftop helipad", "cylinder", [0, 1.5, -.1], [.32, .025, .32], dark);
        add("Hospital helipad marking", "cylinder", [0, 1.52, -.1], [.22, .012, .22], white);
        medicalCross(.34, .76, .18, .9, red, "Hospital medical cross");
        add("Hospital ambulance", "box", [-.27, .18, .4], [.34, .22, .25], white);
        add("Hospital ambulance cab", "box", [-.29, .29, .4], [.17, .14, .23], white);
        add("Hospital ambulance beacon", "sphere", [-.29, .38, .4], [.1, .06, .09], red);
      } else if (type === "pharmacy") {
        add("Pharmacy foundation", "box", [0, .055, 0], [.98, .11, .94], dark);
        add("Pharmacy storefront", "box", [0, .31, -.12], [.76, .44, .62], white);
        add("Pharmacy storefront awning", "box", [0, .57, .25], [.86, .1, .18], accent);
        add("Pharmacy shopfront glass", "box", [0, .34, .2], [.62, .28, .035], glass);
        add("Pharmacy entrance", "box", [0, .23, .25], [.16, .29, .035], wood);
        for (const x of [-.27, -.16, .16, .27]) {
          add("Pharmacy medicine shelf", "box", [x, .35, .15], [.045, .23, .025], dark);
          for (let row = 0; row < 3; row++) {
            add("Pharmacy medicine package", "box", [x, .27 + row * .065, .18],
              [.055, .035, .02], row % 2 ? blue : white);
          }
        }
        add("Pharmacy sign", "box", [0, .73, .22], [.38, .13, .045], white);
        medicalCross(.3, .73, .25, .75, leaf, "Pharmacy green cross");
        add("Pharmacy side window", "box", [.4, .39, -.13], [.025, .2, .23], glass);
      } else if (type === "nursing_home") {
        add("Nursing home campus foundation", "box", [0, .055, 0], [.98, .11, .94], dark);
        add("Nursing home residence wing", "box", [0, .31, -.13], [.76, .44, .54], white);
        add("Nursing home roof", "box", [0, .55, -.13], [.86, .08, .64], accent);
        add("Nursing home sunroom", "box", [0, .28, .28], [.46, .32, .21], glass);
        add("Nursing home sunroom roof", "box", [0, .46, .28], [.54, .06, .26], gold);
        for (const x of [-.28, -.1, .1, .28]) {
          add("Nursing home bedroom window", "box", [x, .36, .15], [.1, .14, .03], glass);
        }
        add("Nursing home entrance", "box", [0, .22, .4], [.16, .26, .035], wood);
        add("Nursing home accessible ramp", "box", [0, .095, .47], [.42, .035, .18], stone, [0, 0, -6]);
        for (const x of [-.32, .32]) {
          add("Nursing home handrail post", "cylinder", [x, .19, .47], [.025, .18, .025], dark);
        }
        add("Nursing home garden", "box", [.3, .08, -.34], [.25, .025, .24], leaf);
        add("Nursing home garden tree trunk", "cylinder", [.3, .22, -.34], [.045, .28, .045], wood);
        add("Nursing home garden tree crown", "sphere", [.3, .4, -.34], [.2, .22, .2], leaf);
        add("Nursing home bench seat", "box", [-.3, .17, -.34], [.24, .045, .1], wood);
        medicalCross(.3, .67, .2, .65, red, "Nursing home care sign");
      } else {
        throw new Error(`Unknown healthcare building type: ${type}`);
      }
    }

  addEducationModel(group, type, materials) {
      const { stone, dark, wood, glass, white, red, gold, blue, leaf, accent } = materials;
      const add = (name, shape, position, size, material, rotation) =>
        this.addScenePrimitive(group, name, shape, position, size, material, rotation);

      if (type === "school") {
        add("School campus foundation", "box", [0, .055, 0], [.98, .11, .94], dark);
        add("School main building", "box", [0, .39, -.13], [.68, .58, .48], gold);
        add("School main roof", "box", [0, .7, -.13], [.76, .08, .56], blue);
        add("School classroom wing", "box", [-.28, .31, -.34], [.34, .42, .3], stone);
        add("School classroom wing roof", "box", [-.28, .54, -.34], [.4, .06, .36], red);
        add("School entrance canopy", "box", [0, .52, .16], [.42, .07, .19], red);
        add("School entrance steps", "box", [0, .12, .38], [.38, .08, .18], white);
        add("School double entrance", "box", [0, .27, .12], [.2, .34, .035], wood);
        for (const x of [-.24, 0, .24]) {
          add("School classroom window", "box", [x, .47, .12], [.12, .16, .035], glass);
        }
        add("School playground", "box", [.31, .09, -.28], [.25, .035, .42], leaf);
        add("School flag pole", "cylinder", [.39, .82, -.22], [.035, .74, .035], dark);
        add("School flag", "box", [.48, 1.12, -.22], [.18, .12, .025], red);
        add("School bell", "sphere", [0, .82, -.13], [.12, .1, .12], gold);
      } else if (type === "childcare") {
        add("Childcare campus foundation", "box", [0, .05, 0], [.96, .1, .92], dark);
        add("Childcare center", "box", [0, .3, -.2], [.68, .44, .48], white);
        add("Childcare center roof", "box", [0, .54, -.2], [.78, .08, .58], accent);
        add("Childcare entrance canopy", "box", [0, .46, .1], [.38, .06, .18], gold);
        add("Childcare entrance", "box", [0, .23, .05], [.17, .29, .035], wood);
        for (const x of [-.23, .23]) {
          add("Childcare colorful window", "box", [x, .34, .05], [.13, .15, .035], glass);
          add("Childcare window divider", "box", [x, .34, .075], [.022, .15, .018], white);
        }
        add("Childcare play yard", "box", [0, .08, .38], [.82, .035, .25], leaf);
        for (const x of [-.38, .38]) {
          add("Childcare yard fence post", "box", [x, .2, .4], [.04, .26, .04], wood);
        }
        add("Childcare playhouse", "box", [-.2, .2, .37], [.2, .22, .18], red);
        add("Childcare playhouse roof", "cone", [-.2, .34, .37], [.3, .16, .25], gold);
        add("Childcare slide", "box", [.23, .18, .4], [.1, .22, .24], blue, [25, 0, 0]);
      } else if (type === "university") {
        add("University campus foundation", "box", [0, .055, 0], [.98, .11, .94], dark);
        add("University academic hall", "box", [0, .38, -.12], [.78, .55, .54], stone);
        add("University hall roof", "box", [0, .68, -.12], [.88, .08, .64], accent);
        add("University central pediment", "cone", [0, .82, .18], [.72, .24, .16], white, [90, 0, 0]);
        for (const x of [-.3, -.1, .1, .3]) {
          add("University entrance column", "cylinder", [x, .39, .24], [.045, .48, .045], white);
        }
        add("University entrance", "box", [0, .25, .26], [.16, .32, .035], wood);
        for (const x of [-.3, -.1, .1, .3]) {
          add("University classroom window", "box", [x, .48, .158], [.09, .16, .025], glass);
        }
        add("University bell tower", "box", [.3, .87, -.28], [.19, .9, .19], stone);
        add("University tower clock", "cylinder", [.3, 1.19, -.175], [.13, .13, .035], gold, [90, 0, 0]);
        add("University tower roof", "cone", [.3, 1.4, -.28], [.28, .25, .28], red);
        add("University campus lawn", "box", [-.28, .09, .38], [.34, .035, .16], leaf);
      } else if (type === "library") {
        add("Library foundation", "box", [0, .055, 0], [.98, .11, .94], dark);
        add("Library reading hall", "box", [0, .37, -.08], [.78, .54, .62], stone);
        add("Library roof", "box", [0, .66, -.08], [.88, .08, .72], blue);
        add("Library glass reading facade", "box", [0, .39, .25], [.64, .34, .035], glass);
        add("Library entrance", "box", [0, .24, .29], [.17, .3, .035], wood);
        for (const x of [-.25, -.1, .1, .25]) {
          add("Library interior bookshelf", "box", [x, .37, .22], [.035, .25, .025], accent);
          for (let shelf = 0; shelf < 3; shelf++) {
            add("Library book row", "box", [x, .29 + shelf * .07, .24],
              [.055, .025, .02], shelf % 2 ? red : gold);
          }
        }
        add("Library reading-room roof skylight", "box", [0, .715, -.08], [.48, .025, .32], glass);
        add("Library steps", "box", [0, .11, .43], [.42, .06, .16], white);
        add("Library book sign", "box", [0, .76, .3], [.24, .14, .035], gold);
      } else if (type === "vocational_school") {
        add("Vocational school foundation", "box", [0, .05, 0], [.98, .1, .94], dark);
        add("Vocational workshop", "box", [0, .32, -.1], [.76, .48, .62], stone);
        add("Vocational workshop roof", "box", [0, .59, -.1], [.86, .08, .72], accent);
        add("Vocational workshop garage", "box", [0, .26, .23], [.4, .34, .035], dark);
        add("Vocational workshop garage frame", "box", [0, .45, .255], [.48, .045, .035], gold);
        for (const x of [-.28, -.1, .1, .28]) {
          add("Vocational workshop skylight", "box", [x, .68, -.1], [.12, .035, .5], glass, [0, 0, 12]);
        }
        add("Vocational welding screen", "box", [-.27, .22, .34], [.12, .18, .1], blue);
        add("Vocational lathe", "cylinder", [.24, .22, .34], [.12, .18, .12], dark);
        add("Vocational training block", "box", [.24, .36, .34], [.24, .045, .16], wood);
        add("Vocational classroom wing", "box", [.3, .28, -.32], [.22, .38, .3], white);
        add("Vocational classroom window", "box", [.3, .34, -.155], [.12, .15, .025], glass);
        add("Vocational school sign", "box", [0, .77, .31], [.34, .1, .035], gold);
      } else if (type === "adult_learning_center") {
        add("Adult learning center foundation", "box", [0, .05, 0], [.98, .1, .94], dark);
        add("Adult learning center", "box", [0, .32, -.1], [.74, .48, .62], white);
        add("Adult learning center roof", "box", [0, .58, -.1], [.84, .08, .72], blue);
        add("Adult learning center entrance canopy", "box", [0, .49, .27], [.46, .07, .18], accent);
        add("Adult learning center entrance", "box", [0, .23, .19], [.17, .3, .035], wood);
        add("Adult learning center access ramp", "box", [0, .1, .41], [.42, .045, .26], stone, [0, 0, -8]);
        for (const x of [-.27, -.09, .09, .27]) {
          add("Adult learning center classroom window", "box", [x, .38, .22], [.1, .17, .03], glass);
        }
        add("Adult learning center clock", "cylinder", [0, .69, .31], [.16, .16, .04], gold, [90, 0, 0]);
        add("Adult learning center book sign", "box", [0, .77, .31], [.3, .08, .04], white);
        add("Adult learning center parking", "box", [.34, .08, -.34], [.2, .025, .24], dark);
        for (const x of [.27, .41]) {
          add("Adult learning center parking line", "box", [x, .1, -.34], [.012, .008, .18], white);
        }
      } else {
        throw new Error(`Unknown education building type: ${type}`);
      }
    }

  addCultureRecreationModel(group, type, materials) {
      const { stone, dark, wood, glass, white, red, gold, blue, leaf, accent } = materials;
      const add = (name, shape, position, size, material, rotation) =>
        this.addScenePrimitive(group, name, shape, position, size, material, rotation);

      if (type === "sports_center") {
        const track = this.createMaterial("sports-stadium-track", "#a94e37");
        const turf = this.createMaterial("sports-stadium-turf", "#3d965a");
        const court = this.createMaterial("sports-multi-court", "#3478b9");
        const pool = this.createMaterial("sports-pool-water", "#35a9c5", {
          gloss: 88, metalness: .12, emissive: "#0d5264"
        });
        const seats = this.createMaterial("sports-stands-seats", "#d9a849");

        add("Sports campus foundation", "box", [0, .045, 0], [.98, .08, .96], dark);
        add("Sports stadium athletics track", "sphere", [0, .12, -.17], [.72, .045, .42], track);
        add("Sports stadium outer lane", "torus", [0, .15, -.17], [.66, .009, .37], white);
        add("Sports stadium inner lane", "torus", [0, .154, -.17], [.57, .009, .3], gold);
        add("Sports stadium football pitch", "box", [-.02, .16, -.17], [.46, .025, .2], turf);
        add("Sports stadium halfway line", "box", [-.02, .177, -.17], [.012, .01, .18], white);
        add("Sports stadium center circle", "torus", [-.02, .18, -.17], [.11, .009, .065], white);
        for (const x of [-.2, .16]) {
          add("Sports stadium penalty box", "box", [x, .178, -.17], [.075, .01, .12], white);
          add("Sports stadium goal", "box", [x, .23, -.17], [.035, .1, .075], white);
        }

        add("Sports stadium grandstand", "box", [-.02, .18, -.43], [.68, .12, .1], stone);
        for (let row = 0; row < 3; row++) {
          add("Sports stadium seating row", "box", [-.02, .25 + row * .055, -.39 - row * .04],
            [.64 - row * .08, .045, .035], seats);
        }
        add("Sports stadium scoreboard", "box", [-.02, .52, -.48], [.25, .16, .04], dark);
        add("Sports stadium scoreboard display", "box", [-.02, .53, -.455], [.19, .09, .015], red);
        for (const x of [-.32, .28]) {
          add("Sports stadium floodlight mast", "cylinder", [x, .43, -.31], [.025, .6, .025], white);
          add("Sports stadium floodlight bank", "box", [x, .74, -.31], [.13, .065, .07], gold);
        }

        add("Sports multi-use court", "box", [-.31, .105, .31], [.27, .035, .2], court);
        add("Sports court boundary", "box", [-.31, .126, .31], [.24, .009, .17], white);
        add("Sports court center line", "box", [-.31, .132, .31], [.012, .008, .16], gold);
        add("Sports basketball hoop", "torus", [-.31, .27, .2], [.07, .02, .07], red);
        add("Sports basketball backboard", "box", [-.31, .31, .2], [.15, .11, .025], white);
        add("Sports tennis court", "box", [0, .105, .31], [.27, .035, .2], turf);
        add("Sports tennis court lines", "box", [0, .128, .31], [.24, .009, .17], white);
        add("Sports tennis net", "box", [0, .18, .31], [.24, .07, .018], dark);
        add("Sports tennis net post", "cylinder", [-.12, .18, .31], [.02, .14, .02], white);
        add("Sports tennis net post", "cylinder", [.12, .18, .31], [.02, .14, .02], white);

        add("Sports swimming pool", "box", [.31, .105, .31], [.27, .035, .2], pool);
        for (const x of [.25, .31, .37]) {
          add("Sports swimming pool lane", "box", [x, .128, .31], [.012, .008, .18], white);
        }
        add("Sports aquatic center", "box", [.31, .3, .02], [.24, .34, .2], stone);
        add("Sports aquatic center roof", "box", [.31, .49, .02], [.28, .055, .24], accent);
        add("Sports aquatic center windows", "box", [.31, .31, .125], [.18, .2, .025], glass);

        add("Sports indoor multi-sport arena", "box", [.4, .32, -.16], [.16, .42, .32], stone);
        add("Sports indoor arena glass", "box", [.4, .34, .005], [.12, .24, .025], glass);
        add("Sports indoor arena roof", "box", [.4, .55, -.16], [.2, .055, .36], accent);
        add("Sports indoor court", "box", [.4, .12, -.16], [.12, .02, .24], court);
        add("Sports indoor court line", "box", [.4, .135, -.16], [.012, .008, .21], white);

        add("Sports locker rooms", "box", [-.4, .25, -.17], [.16, .32, .26], white);
        add("Sports locker room entrance", "box", [-.4, .21, -.02], [.08, .22, .025], blue);
        add("Sports first aid station", "box", [-.4, .2, .08], [.17, .24, .16], white);
        add("Sports first aid cross upright", "box", [-.4, .22, .165], [.04, .13, .02], red);
        add("Sports first aid cross bar", "box", [-.4, .24, .165], [.11, .035, .02], red);
        add("Sports stadium entrance", "box", [0, .13, .46], [.28, .08, .1], wood);
        add("Sports center ticket booth", "box", [-.17, .23, .43], [.12, .22, .1], gold);
        add("Sports center ticket window", "box", [-.17, .25, .485], [.075, .08, .02], glass);
        add("Sports center sign", "box", [0, .3, .46], [.3, .1, .035], gold);
      } else if (type === "museum") {
        add("Museum steps", "box", [0, .1, .37], [.88, .08, .32], stone);
        add("Museum foundation", "box", [0, .17, -.08], [.94, .12, .72], dark);
        add("Museum gallery", "box", [0, .42, -.14], [.78, .48, .55], stone);
        add("Museum roof", "box", [0, .68, -.14], [.88, .09, .65], white);
        for (const x of [-.33, -.11, .11, .33]) {
          add("Museum front column", "cylinder", [x, .4, .25], [.065, .52, .065], white);
          add("Museum column capital", "box", [x, .67, .25], [.12, .06, .12], gold);
        }
        add("Museum pediment", "cone", [0, .79, .29], [.9, .24, .2], white, [90, 0, 0]);
        add("Museum sculpture plinth", "box", [0, .22, .4], [.18, .22, .18], dark);
        add("Museum sculpture", "sphere", [0, .47, .4], [.2, .3, .16], gold);
        add("Museum entrance", "box", [0, .34, .27], [.16, .3, .04], wood);
      } else if (type === "theater") {
        add("Theater foundation", "box", [0, .08, 0], [.98, .16, .92], dark);
        add("Theater facade", "box", [0, .38, -.04], [.78, .56, .68], red);
        add("Theater roof", "box", [0, .68, -.04], [.9, .1, .78], dark);
        add("Theater marquee", "box", [0, .72, .39], [.78, .17, .08], gold);
        for (const x of [-.33, -.17, .17, .33]) {
          add("Theater entrance column", "cylinder", [x, .36, .39], [.055, .5, .055], white);
        }
        add("Theater entry", "box", [0, .29, .39], [.26, .38, .045], dark);
        add("Theater stage curtains", "box", [0, .44, .42], [.2, .23, .025], red);
        add("Theater ticket window", "box", [.34, .34, .4], [.13, .18, .035], glass);
      } else if (type === "art_gallery") {
        add("Art gallery foundation", "box", [0, .06, 0], [.98, .12, .92], dark);
        add("Art gallery pavilion", "box", [0, .32, -.08], [.78, .48, .66], white);
        add("Art gallery glass front", "box", [0, .34, .26], [.65, .3, .035], glass);
        add("Art gallery roof", "box", [0, .59, -.08], [.92, .08, .78], white);
        add("Art gallery skylight", "box", [0, .65, -.08], [.44, .025, .3], blue);
        add("Art gallery entrance", "box", [0, .22, .29], [.16, .28, .04], wood);
        for (const x of [-.31, .31]) {
          add("Art gallery sculpture plinth", "box", [x, .18, .4], [.16, .18, .16], stone);
          add("Art gallery sculpture", "sphere", [x, .39, .4], [.18, .24, .14], accent);
        }
        add("Art gallery wall art", "box", [0, .43, .29], [.19, .16, .025], gold);
      } else if (type === "swimming_pool") {
        const water = this.createMaterial("swimming-pool-water", "#35a9c5", {
          gloss: 88, metalness: .12, emissive: "#0d5264"
        });
        add("Swimming pool deck", "box", [0, .08, 0], [.98, .12, .96], stone);
        add("Swimming pool basin", "box", [0, .13, 0], [.76, .04, .72], blue);
        add("Swimming pool water", "box", [0, .16, 0], [.69, .025, .64], water);
        for (const x of [-.22, 0, .22]) {
          add("Swimming pool lane divider", "box", [x, .18, 0], [.012, .012, .59], white);
        }
        add("Swimming pool end marker", "box", [0, .18, -.29], [.68, .012, .018], gold);
        add("Swimming pool diving board", "box", [-.34, .4, -.34], [.24, .035, .1], white);
        add("Swimming pool diving stand", "box", [-.43, .27, -.34], [.055, .26, .055], blue);
        add("Swimming pool ladder rail", "cylinder", [.39, .27, .18], [.035, .35, .035], dark);
        add("Swimming pool changing pavilion", "box", [.29, .28, -.36], [.28, .4, .25], accent);
        add("Swimming pool pavilion roof", "box", [.29, .5, -.36], [.34, .06, .3], white);
      } else {
        throw new Error(`Unknown culture or recreation building type: ${type}`);
      }
    }

  addPublicTransitModel(group, type, materials) {
      const { stone, dark, wood, glass, white, red, gold, blue, accent } = materials;
      const add = (name, shape, position, size, material, rotation) =>
        this.addScenePrimitive(group, name, shape, position, size, material, rotation);

      if (type === "bus_station") {
        const bus = this.createMaterial("bus-station-vehicle", "#3c87bf");
        add("Bus station platform", "box", [0, .08, .05], [.96, .12, .86], stone);
        add("Bus station shelter", "box", [0, .52, -.19], [.82, .08, .5], accent);
        for (const x of [-.36, .36]) {
          add("Bus station shelter support", "box", [x, .32, -.19], [.045, .42, .045], dark);
        }
        add("Bus station glass panel", "box", [0, .34, -.4], [.68, .34, .025], glass);
        add("Bus station bench", "box", [0, .22, -.31], [.42, .07, .12], wood);
        add("Bus station sign", "box", [0, .73, .13], [.34, .14, .045], white);
        add("Bus station route display", "box", [0, .74, .158], [.19, .075, .018], blue);
        add("Bus station stop pole", "cylinder", [.4, .36, .12], [.035, .56, .035], dark);
        add("Bus station stop flag", "box", [.4, .65, .12], [.13, .14, .035], gold);
        add("Bus station bus body", "box", [0, .26, .32], [.72, .34, .36], bus);
        add("Bus station bus windshield", "box", [0, .35, .51], [.48, .15, .025], glass);
        add("Bus station bus door", "box", [.12, .26, .505], [.12, .22, .025], dark);
        add("Bus station bus destination sign", "box", [0, .44, .515], [.2, .045, .02], gold);
        for (const x of [-.25, .25]) {
          add("Bus station bus headlight", "sphere", [x, .2, .515], [.055, .045, .025], white);
        }
        for (const x of [-.25, .25]) {
          add("Bus station bus window", "box", [x, .35, .13], [.16, .13, .025], glass);
          add("Bus station bus wheel", "cylinder", [x, .11, .38], [.14, .12, .14], dark, [0, 0, 90]);
        }
      } else if (type === "rail_station") {
        const rail = this.createMaterial("rail-station-track", "#38434a", { metalness: .3, gloss: 76 });
        const train = this.createMaterial("rail-station-train", "#dce8ee", { gloss: 64 });
        add("Rail station platform", "box", [0, .08, -.28], [.98, .12, .28], stone);
        add("Rail station tactile platform edge", "box", [0, .15, -.11], [.94, .025, .045], gold);
        add("Rail station canopy", "box", [0, .6, -.28], [.9, .08, .38], accent);
        for (const x of [-.38, .38]) {
          add("Rail station canopy support", "cylinder", [x, .34, -.28], [.045, .5, .045], dark);
        }
        for (const x of [-.26, .26]) {
          add("Rail station track", "box", [x, .1, .27], [.035, .03, .94], rail);
        }
        for (const z of [-.26, -.02, .22, .46]) {
          add("Rail station sleeper", "box", [0, .08, z], [.72, .025, .08], wood);
        }
        add("Rail station train carriage", "box", [0, .33, .28], [.58, .38, .34], train);
        add("Rail station train roof", "box", [0, .54, .28], [.62, .06, .38], blue);
        add("Rail station train windshield", "box", [0, .38, .46], [.28, .16, .025], glass);
        add("Rail station train front", "cone", [0, .29, .48], [.48, .3, .15], train, [90, 0, 0]);
        add("Rail station train headlight", "sphere", [0, .24, .565], [.07, .05, .025], gold);
        add("Rail station platform stairs", "box", [-.34, .17, -.44], [.18, .16, .2], white);
        add("Rail station ticket kiosk", "box", [.34, .25, -.31], [.16, .32, .16], blue);
        add("Rail station kiosk screen", "box", [.34, .34, -.22], [.1, .1, .025], glass);
        add("Rail station clock", "cylinder", [0, .79, -.27], [.16, .16, .035], gold, [90, 0, 0]);
        for (const x of [-.2, 0, .2]) {
          add("Rail station train window", "box", [x, .39, .105], [.12, .14, .025], glass);
        }
        add("Rail station sign", "box", [0, .76, -.28], [.38, .14, .045], white);
      } else if (type === "bicycle_hub") {
        const bike = this.createMaterial("bicycle-hub-frame", "#2976b7", { metalness: .2, gloss: 68 });
        add("Bicycle hub plaza", "box", [0, .055, 0], [.98, .11, .94], stone);
        add("Bicycle hub shelter roof", "box", [0, .62, -.16], [.86, .08, .58], accent);
        for (const x of [-.37, .37]) {
          add("Bicycle hub shelter post", "cylinder", [x, .34, -.16], [.045, .55, .045], dark);
        }
        const addBicycle = (x, z) => {
          add("Bicycle wheel", "torus", [x - .13, .2, z], [.13, .13, .035], dark, [90, 0, 0]);
          add("Bicycle wheel", "torus", [x + .13, .2, z], [.13, .13, .035], dark, [90, 0, 0]);
          add("Bicycle frame lower tube", "cylinder", [x, .25, z], [.22, .025, .025], bike, [0, 0, 90]);
          add("Bicycle frame upper tube", "cylinder", [x, .31, z], [.2, .025, .025], bike, [0, 0, -35]);
          add("Bicycle seat post", "cylinder", [x - .03, .33, z], [.09, .02, .02], dark, [0, 0, 25]);
          add("Bicycle handlebar", "box", [x + .15, .36, z], [.12, .025, .025], dark);
        };
        addBicycle(-.2, .27);
        addBicycle(.24, .27);
        add("Bicycle hub repair stand", "box", [0, .31, -.32], [.2, .42, .16], blue);
        add("Bicycle hub sign", "box", [0, .58, -.32], [.24, .11, .035], white);
        add("Bicycle hub repair sign", "box", [0, .58, -.29], [.15, .06, .02], gold);
        for (const x of [-.32, .32]) {
          add("Bicycle hub locking rack", "torus", [x, .19, .08], [.12, .18, .035], dark, [90, 0, 0]);
          add("Bicycle hub charging post", "cylinder", [x, .22, -.35], [.065, .32, .065], blue);
        }
        add("Bicycle hub access ramp", "box", [0, .1, .43], [.58, .035, .18], white);
      } else if (type === "metro_station") {
        add("Metro station plaza", "box", [0, .06, 0], [.98, .12, .94], stone);
        add("Metro entrance stairwell", "box", [0, .14, .12], [.62, .16, .5], dark);
        add("Metro entrance canopy", "box", [0, .52, .12], [.72, .07, .58], accent);
        for (let step = 0; step < 4; step++) {
          add("Metro entrance stair", "box", [0, .19 + step * .035, .28 - step * .12],
            [.46, .035, .12], stone);
        }
        for (const x of [-.34, .34]) {
          add("Metro entrance wall", "box", [x, .28, .12], [.07, .42, .5], white);
          add("Metro handrail", "cylinder", [x * .72, .42, .12], [.035, .48, .035], blue, [90, 0, 0]);
        }
        add("Metro station sign post", "cylinder", [.34, .48, -.28], [.045, .76, .045], dark);
        add("Metro station roundel", "cylinder", [.34, .82, -.28], [.27, .08, .27], red, [90, 0, 0]);
        add("Metro station roundel bar", "box", [.34, .82, -.23], [.32, .06, .035], white);
        add("Metro station ventilation", "box", [-.34, .17, -.34], [.22, .12, .18], dark);
        add("Metro station vent slat", "box", [-.34, .22, -.235], [.17, .025, .025], gold);
        add("Metro train platform", "box", [0, .12, -.34], [.9, .08, .2], stone);
        add("Metro train carriage", "box", [0, .3, -.43], [.72, .3, .32], blue);
        add("Metro train windshield", "box", [0, .33, -.255], [.28, .16, .025], glass);
        add("Metro train headlight", "sphere", [0, .24, -.25], [.07, .055, .025], gold);
        for (const x of [-.24, 0, .24]) {
          add("Metro train window", "box", [x, .34, -.595], [.13, .12, .025], glass);
        }
        add("Metro station platform edge", "box", [0, .17, -.22], [.86, .025, .045], gold);
      } else {
        throw new Error(`Unknown public transit building type: ${type}`);
      }
    }

  addTransportNetworkModel(group, type, materials, x, y) {
      const { stone, dark, roof, wood, glass, white, red, gold, blue, accent } = materials;
      const add = (name, shape, position, size, material, rotation) =>
        this.addScenePrimitive(group, name, shape, position, size, material, rotation);

      if (type === "airport") {
        const tarmac = this.createMaterial("airport-tarmac", "#53636a");
        const runwayLine = this.createMaterial("airport-runway-line", "#f7e9ae", { emissive: "#655e38" });
        const plane = this.createMaterial("airport-plane", "#f8fafc", { gloss: 72 });
        add("Airport apron", "box", [0, .045, 0], [.98, .07, .96], tarmac);
        add("Airport terminal", "box", [0, .3, -.22], [.8, .42, .42], white);
        add("Airport glass facade", "box", [0, .32, .005], [.7, .27, .035], glass);
        add("Airport terminal roof", "box", [0, .54, -.22], [.88, .08, .5], accent);
        add("Airport runway", "box", [0, .09, .37], [.98, .025, .18], dark);
        for (const px of [-.32, -.16, 0, .16, .32]) {
          add("Airport runway marker", "box", [px, .108, .37], [.065, .012, .018], runwayLine);
        }
        add("Airport control tower", "box", [.34, .58, -.27], [.16, .95, .17], stone);
        add("Airport control room", "box", [.34, 1.08, -.27], [.25, .17, .25], glass);
        add("Airport tower roof", "box", [.34, 1.18, -.27], [.29, .055, .29], accent);
        add("Airport aircraft fuselage", "cylinder", [-.2, .2, .36], [.14, .12, .5], plane, [90, 0, 0]);
        add("Airport aircraft wings", "box", [-.2, .2, .34], [.62, .035, .16], plane);
        add("Airport aircraft tail", "box", [-.2, .23, .56], [.27, .035, .12], plane);
        add("Airport aircraft fin", "box", [-.2, .27, .56], [.045, .12, .12], blue);
      } else if (type === "port") {
        const riverDirection = this.getAdjacentRiverDirection(x, y);
        const dx = riverDirection?.dx || 0, dz = riverDirection?.dy || 0;
        const alongX = Boolean(dz);
        const quay = this.createMaterial("port-quay", "#777d78");
        const containerRed = this.createMaterial("port-container-red", "#ce5a42");
        const containerBlue = this.createMaterial("port-container-blue", "#3478b9");
        const terminalX = -dx * .24, terminalZ = -dz * .24;
        add("Port quay foundation", "box", [terminalX, .045, terminalZ], [.96, .08, .9], quay);
        add("Port cargo terminal", "box", [terminalX, .3, terminalZ], [.62, .46, .52], stone);
        add("Port cargo terminal roof", "box", [terminalX, .55, terminalZ], [.72, .08, .6], accent);
        const terminalFrontX = terminalX + dx * .28, terminalFrontZ = terminalZ + dz * .28;
        add("Port terminal glazing", "box", [terminalFrontX, .34, terminalFrontZ],
          Math.abs(dx) ? [.025, .22, .45] : [.45, .22, .025], glass);
        add("Port terminal entrance", "box", [terminalFrontX, .23, terminalFrontZ],
          Math.abs(dx) ? [.03, .28, .14] : [.14, .28, .03], wood);
        const quayBand = [dx * .22, .1, dz * .22];
        add("Port loading quay", "box", quayBand,
          Math.abs(dx) ? [.45, .12, .94] : [.94, .12, .45], dark);
        const craneX = -dx * .3, craneZ = -dz * .3;
        for (const side of [-1, 1]) {
          add("Port crane leg", "box", [craneX + (alongX ? 0 : side * .28), .48,
            craneZ + (alongX ? side * .28 : 0)], [.07, .82, .07], accent);
        }
        add("Port crane crossbeam", "box", [craneX, .91, craneZ],
          alongX ? [.09, .08, .72] : [.72, .08, .09], accent);
        add("Port crane boom", "box", [craneX + dx * .12, .79, craneZ + dz * .12],
          alongX ? [.075, .045, .58] : [.58, .045, .075], gold, [0, 0, alongX ? -25 : 25]);
        const hookX = dx * .42, hookZ = dz * .42;
        add("Port crane cable", "cylinder", [hookX, .55, hookZ], [.025, .54, .025], dark);
        add("Port cargo hook", "torus", [hookX, .28, hookZ], [.09, .06, .025], gold);
        for (const [cx, material] of [[-.28, containerRed], [0, containerBlue], [.28, containerRed]]) {
          add("Port container", "box", [cx - dx * .27, .23, -dz * .27],
            [.24, .28, .24], material);
        }
        if (riverDirection) {
          const pierPosition = [dx * .53, .12, dz * .53];
          add("Port cargo pier", "box", pierPosition,
            alongX ? [.26, .1, .68] : [.68, .1, .26], wood);
          for (const side of [-1, 1]) {
            add("Port mooring bollard",
              "cylinder",
              [pierPosition[0] + (alongX ? 0 : side * .13), .22,
                pierPosition[2] + (alongX ? side * .34 : 0)],
              [.055, .16, .055], dark);
          }
          const vesselX = dx * .91, vesselZ = dz * .91;
          const hull = this.createMaterial("port-cargo-ship-hull", "#e7edf0", { gloss: 72 });
          add("Port cargo ship hull", "box", [vesselX, .14, vesselZ],
            alongX ? [.32, .15, .76] : [.76, .15, .32], hull);
          add("Port cargo ship deck", "box", [vesselX, .225, vesselZ],
            alongX ? [.27, .035, .6] : [.6, .035, .27], wood);
          add("Port cargo ship bridge", "box",
            [vesselX - (alongX ? 0 : .2), .38, vesselZ - (alongX ? .2 : 0)],
            [.25, .3, .24], white);
          add("Port cargo ship windows", "box",
            [vesselX - (alongX ? 0 : .2), .4, vesselZ - (alongX ? .2 : 0) + (alongX ? 0 : .13)],
            alongX ? [.27, .12, .025] : [.18, .12, .025], blue);
          for (const offset of [-.16, 0, .16]) {
            add("Port ship cargo container", "box",
              [vesselX + (alongX ? offset : 0), .32,
                vesselZ + (alongX ? 0 : offset)],
              alongX ? [.12, .16, .2] : [.2, .16, .12],
              offset === 0 ? containerRed : containerBlue);
          }
        } else {
          add("Port quay warning bollard", "cylinder", [0, .2, .42], [.08, .2, .08], gold);
        }
      } else if (type === "freight_terminal") {
        const rail = this.createMaterial("freight-rail", "#46535a", { metalness: .32, gloss: 72 });
        add("Freight terminal foundation", "box", [0, .05, 0], [.98, .08, .94], stone);
        add("Freight terminal shed", "box", [0, .36, -.2], [.72, .56, .42], white);
        add("Freight terminal roof", "box", [0, .66, -.2], [.84, .09, .52], accent);
        add("Freight loading door", "box", [0, .3, .025], [.36, .34, .035], dark);
        add("Freight door frame", "box", [0, .49, .05], [.43, .04, .035], gold);
        for (const tx of [-.3, .3]) {
          add("Freight rail", "box", [tx, .11, .38], [.045, .025, .9], rail);
        }
        for (const tz of [-.28, -.08, .12, .32]) {
          add("Freight sleeper", "box", [0, .09, tz], [.78, .025, .08], wood);
        }
        add("Freight container", "box", [-.25, .2, -.24], [.34, .26, .3], red);
        add("Freight container", "box", [.2, .2, -.24], [.34, .26, .3], blue);
        add("Freight loading gantry", "box", [0, .83, .4], [.86, .07, .08], dark);
        for (const tx of [-.38, .38]) {
          add("Freight gantry support", "box", [tx, .47, .4], [.06, .75, .06], dark);
        }
      } else if (type === "ferry_terminal") {
        const riverDirection = this.getAdjacentRiverDirection(x, y);
        const dx = riverDirection?.dx || 0, dz = riverDirection?.dy || 0;
        const hull = this.createMaterial("ferry-hull", "#e7edf0", { gloss: 70 });
        const cabin = this.createMaterial("ferry-cabin", "#f8fafc");
        add("Ferry terminal plaza", "box", [0, .045, 0], [.98, .08, .92], stone);
        add("Ferry terminal building", "box", [0, .31, -.22], [.72, .5, .42], cabin);
        add("Ferry terminal glass", "box", [0, .34, .005], [.61, .28, .035], glass);
        add("Ferry terminal roof", "box", [0, .58, -.22], [.82, .09, .52], accent);
        add("Ferry terminal entrance", "box", [0, .2, .025], [.16, .27, .035], blue);
        add("Ferry terminal sign", "box", [0, .7, -.2], [.45, .08, .07], white);
        if (riverDirection) {
          const pierPosition = [dx * .58, .12, dz * .58];
          const pierSize = Math.abs(dx) ? [.86, .09, .2] : [.2, .09, .86];
          add("Ferry gangway", "box", pierPosition, pierSize, wood);
          const dockPosition = [dx * .97, .12, dz * .97];
          add("Ferry dock platform", "box", dockPosition, [.4, .11, .4], wood);
          const sideX = Math.abs(dx) ? 0 : .16;
          const sideZ = Math.abs(dx) ? .16 : 0;
          for (const side of [-1, 1]) {
            add("Ferry mooring bollard", "cylinder",
              [dockPosition[0] + side * sideX, .22, dockPosition[2] + side * sideZ],
              [.065, .16, .065], dark);
          }
          const boatX = dx * 1.28, boatZ = dz * 1.28;
          const alongX = Boolean(dz);
          add("Ferry boat hull", "box", [boatX, .14, boatZ],
            alongX ? [.82, .15, .34] : [.34, .15, .82], hull);
          add("Ferry boat deck", "box", [boatX, .225, boatZ],
            alongX ? [.62, .035, .29] : [.29, .035, .62], wood);
          add("Ferry boat cabin", "box", [boatX, .39, boatZ],
            alongX ? [.34, .3, .27] : [.27, .3, .34], white);
          add("Ferry boat windows", "box", [boatX, .42, boatZ + (alongX ? 0 : .18)],
            alongX ? [.28, .14, .025] : [.19, .14, .025], blue);
          add("Ferry boat roof", "box", [boatX, .56, boatZ],
            alongX ? [.4, .06, .33] : [.33, .06, .4], accent);
          add("Ferry boat bow", "cone", [boatX + (alongX ? .43 : 0), .18,
            boatZ + (alongX ? 0 : .43)], alongX ? [.2, .14, .34] : [.34, .14, .2], hull,
          alongX ? [0, 0, 90] : [90, 0, 0]);
          add("Ferry boat mast", "cylinder", [boatX, .69, boatZ - .05], [.025, .24, .025], dark);
        } else {
          add("Ferry terminal pier", "box", [0, .12, .42], [.2, .08, .7], wood);
        }
      } else {
        throw new Error(`Unknown transport network building type: ${type}`);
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
        const bridgeDeck = this.createMaterial("bridge-deck", "#6f5842");
        this.addScenePrimitive(group, "Bridge deck", "box", [0, .14, 0], [1.38, .15, .55], wood);
        this.addScenePrimitive(group, "Bridge structural girder", "box", [0, .055, 0], [1.3, .09, .64], bridgeDeck);
        this.addScenePrimitive(group, "Bridge center lane marking", "box", [0, .225, 0], [1.12, .012, .028], gold);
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
        this.addHealthcareModel(group, type, { stone, dark, wood, glass, white, red, gold, blue, leaf });
      } else if (type === "hall") {
        this.addScenePrimitive(group, "Hall base", "box", [0, .37, 0], [.95, .68, .82], stone);
        this.addScenePrimitive(group, "Hall roof", "box", [0, .75, 0], [1.02, .13, .9], roof);
        this.addScenePrimitive(group, "Hall dome", "sphere", [0, .91, -.04], [.44, .36, .44], gold);
        this.addScenePrimitive(group, "Hall entry", "box", [0, .25, .42], [.25, .45, .045], wood);
        this.addScenePrimitive(group, "Hall window left", "box", [-.29, .48, .42], [.15, .2, .035], glass);
        this.addScenePrimitive(group, "Hall window right", "box", [.29, .48, .42], [.15, .2, .035], glass);
      } else if (type === "school") {
        this.addEducationModel(group, type, { stone, dark, wood, glass, white, red, gold, blue, leaf });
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
          this.addWorshipModel(group, type, { stone, dark, roof, wood, glass, white, red, gold, blue });
        } else if (category === "culture_recreation") {
          this.addCultureRecreationModel(group, type, {
            stone, dark, wood, glass, white, red, gold, blue, leaf, accent
          });
        } else if (category === "public_transit") {
          this.addPublicTransitModel(group, type, {
            stone, dark, wood, glass, white, red, gold, blue, accent
          });
        } else if (category === "healthcare") {
          this.addHealthcareModel(group, type, {
            stone, dark, wood, glass, white, red, gold, blue, leaf, accent
          });
        } else if (category === "education") {
          this.addEducationModel(group, type, {
            stone, dark, wood, glass, white, red, gold, blue, leaf, accent
          });
        } else if (category === "emergency_response") {
          this.addEmergencyResponseModel(group, type, {
            stone, dark, wood, glass, white, red, gold, blue, accent
          });
        } else if (category === "transport_networks" && type !== "bridge") {
          this.addTransportNetworkModel(group, type, {
            stone, dark, roof, wood, glass, white, red, gold, blue, accent
          }, x, y);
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
