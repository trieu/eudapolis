const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const source = readFileSync(path.join(__dirname, "../public/app.js"), "utf8");
const footprintSource = readFileSync(path.join(__dirname, "../public/building-models/footprints.js"), "utf8")
  .replace(/^export\s+/gm, "");
const configuration = source.slice(
  source.indexOf("    function configureGrid("),
  source.indexOf("    async function loadLanguage(")
);
const picking = source.slice(
  source.indexOf("    function pickGridCellFromPointer("),
  source.indexOf("    mapView = new CityMapView(")
);
const roadCode = source.slice(
  source.indexOf("    function isRoadTile("),
  source.indexOf("    function pickGridCellFromPointer(")
);
const snapshots = source.slice(
  source.indexOf("    function validateStoredPlacement("),
  source.indexOf("    async function readServerProgress(")
);
const hostPersistence = source.slice(
  source.indexOf("    function persistPlayerProgress("),
  source.indexOf("    async function accountRequest(")
);
const placement = source.slice(
  source.indexOf("    function handleTilePlacement("),
  source.indexOf("    // ── Learning, assessment and interface", source.indexOf("    function handleTilePlacement("))
);
const lessonHelpers = source.slice(
  source.indexOf("    const isEasyCategoryStarter ="),
  source.indexOf("    const categoryStarterIndex =")
);
const lessonPath = Array.from({ length: 21 }, (_, index) => `category-${index}-easy-001`);
const context = {
  mapPoint: () => context.hit,
  LESSONS: lessonPath.map((id, index) => ({ id, difficulty: "easy", unlockCategoryId: `category-${index}` })),
  LESSON_INDEX_BY_ID: new Map(lessonPath.map((id, index) => [id, index])),
  BUILDING_DEFINITIONS: { home: {}, bridge: {}, stadium: {}, port: {} }, CATALOG_VERSION: "scenarios-v1",
  map: { "1,0": "home" },
  mapView: null,
  selectedMapId: null,
};
vm.createContext(context);
vm.runInContext(`${footprintSource}
globalThis.getBuildingFootprint = getBuildingFootprint;
globalThis.getBuildingFootprintTiles = getBuildingFootprintTiles;
globalThis.findBuildingAnchorAt = findBuildingAnchorAt;`, context);
vm.runInContext(`let W, H, CELL, RX, NATURAL_AREAS = new Map();\n${lessonHelpers}\n${configuration}\n${roadCode}\n${picking}\n${snapshots}\n${hostPersistence}
${placement}
globalThis.getGrid = () => ({ W, H, CELL, RX });`, context);

function grid(width, height) {
  return {
    width, height, cell_size: 1.18,
    river: [5, 5, 6, 6, 5, 4, 4, 5, 5, 5, 5, 5, ...Array(height - 12).fill(5)],
  };
}

test("configured dimensions drive pointer picking including new edges", () => {
  for (const [width, height] of [[15, 12], [19, 14], [30, 30]]) {
    context.configureGrid(grid(width, height));
    const { W, H, CELL, RX } = context.getGrid();
    assert.equal(W, width);
    assert.equal(H, height);
    assert.equal(RX.length, height);
    const point = (x, y) => ({
      x: (x - (W - 1) / 2) * CELL,
      z: (y - (H - 1) / 2) * CELL,
    });
    for (const [x, y] of [[0, 0], [11, 8], [width - 1, height - 1], [5, height - 1]]) {
      context.hit = point(x, y);
      assert.deepEqual(Array.from(context.pickGridCellFromPointer({})), [x, y]);
    }
    for (const [x, y] of [[-1, 0], [width, height - 1], [width - 1, height]]) {
      context.hit = point(x, y);
      assert.equal(context.pickGridCellFromPointer({}), null);
    }
  }
});

test("rejects malformed configuration and preserves the previous grid", () => {
  context.configureGrid(grid(15, 12));
  assert.throws(() => context.configureGrid({ ...grid(19, 14), river: [5] }), /Invalid grid configuration/);
  assert.equal(context.getGrid().W, 15);
});

test("saved buildings cannot occupy protected areas while river bridges remain valid", () => {
  context.configureGrid({ ...grid(15, 12), natural_areas: [{ x: 0, y: 0, type: "forest" }] });
  context.mapView = {
    isRoadTile: (x, y) => x !== context.getGrid().RX[y] &&
      !(x === 0 && y === 0) && ([2, 5, 8, 10].includes(y) || [2, 6, 10, 13].includes(x)),
    isAdjacentToRiver: (x, y) => [y - 1, y, y + 1].some(row =>
      row >= 0 && row < context.getGrid().H &&
      [x - 1, x, x + 1].includes(context.getGrid().RX[row]) &&
      Math.abs(context.getGrid().RX[row] - x) + Math.abs(row - y) === 1)
  };
  assert.throws(() => context.validateStoredPlacement(0, 0, "home"), /incompatible/);
  assert.doesNotThrow(() => context.validateStoredPlacement(5, 0, "bridge"));
  assert.doesNotThrow(() => context.validateStoredPlacement(1, 0, "home"));
  assert.doesNotThrow(() => context.validateStoredPlacement(4, 0, "ferry_terminal"));
  assert.throws(() => context.validateStoredPlacement(1, 0, "ferry_terminal"), /incompatible/);
  assert.doesNotThrow(() => context.validateStoredPlacement(4, 0, "port"));
  assert.throws(() => context.validateStoredPlacement(4, 11, "port"), /incompatible/);
  assert.throws(() => context.validateStoredPlacement(1, 0, "port"), /incompatible/);
  for (const type of ["flood_barrier", "flood_pumping_station"]) {
    assert.doesNotThrow(() => context.validateStoredPlacement(4, 0, type));
    assert.throws(() => context.validateStoredPlacement(1, 0, type), /incompatible/);
    assert.throws(() => context.validateStoredPlacement(5, 0, type), /incompatible/);
  }
  assert.doesNotThrow(() => context.validateStoredPlacement(2, 1, "street_lighting"));
  assert.throws(() => context.validateStoredPlacement(1, 1, "street_lighting"), /incompatible/);
  assert.throws(() => context.validateStoredPlacement(6, 2, "street_lighting"), /incompatible/);
  assert.doesNotThrow(() => context.validateStoredPlacement(3, 0, "stadium"));
  assert.throws(() => context.validateStoredPlacement(4, 0, "stadium"), /incompatible/);
  assert.throws(() => context.validateStoredPlacement(3, 1, "stadium"), /incompatible/);
  assert.throws(() => context.validateStoredPlacement(14, 0, "stadium"), /incompatible/);
  context.mapView = null;
});

test("saved language overrides the configured default", () => {
  const languages = [{ code: "en" }, { code: "vi" }];
  assert.equal(context.selectInitialLanguage(languages, null, "vi").code, "vi");
  assert.equal(context.selectInitialLanguage(languages, "en", "vi").code, "en");
  assert.equal(context.selectInitialLanguage(languages, "missing", "vi").code, "vi");
  assert.throws(() => context.selectInitialLanguage(languages, "en", "vn"), /unavailable/);
});

test("incompatible saved cities fail before the current map is modified", () => {
  context.configureGrid(grid(15, 12));
  const state = {
    schemaVersion: 1, catalogVersion: "scenarios-v1",
    lessonPath,
    placements: [{ x: 18, y: 13, type: "home" }],
    notes: [], mastery: {}, drafts: {}, selectedBuilding: "home",
  };
  assert.throws(() => context.applyGameSnapshot(state), /incompatible with the configured grid/);
  assert.deepEqual(context.map, { "1,0": "home" });
  assert.throws(() => context.applyGameSnapshot({
    ...state, placements: [], camera: { targetX: 20, targetZ: 0 },
  }), /outside the configured grid/);
  assert.deepEqual(context.map, { "1,0": "home" });
});

test("saved cities reject buildings overlapping any reserved stadium cell", () => {
  context.configureGrid(grid(15, 12));
  const state = {
    schemaVersion: 1, catalogVersion: "scenarios-v1",
    lessonPath,
    placements: [{ x: 3, y: 0, type: "stadium" }, { x: 4, y: 1, type: "home" }],
    notes: [], mastery: {}, drafts: {}, selectedBuilding: "home",
  };
  assert.throws(() => context.applyGameSnapshot(state), /overlapping buildings/);
  assert.deepEqual(context.map, { "1,0": "home" });
});

test("saved cities reject buildings overlapping port land or river cells", () => {
  context.configureGrid(grid(15, 12));
  const state = {
    schemaVersion: 1, catalogVersion: "scenarios-v1",
    lessonPath,
    placements: [{ x: 4, y: 0, type: "port" }, { x: 4, y: 1, type: "home" }],
    notes: [], mastery: {}, drafts: {}, selectedBuilding: "home",
  };
  assert.throws(() => context.applyGameSnapshot(state), /overlapping buildings/);
  assert.deepEqual(context.map, { "1,0": "home" });
});

test("stadium placement reserves its 2x2 cells and rejects incomplete footprints", () => {
  context.configureGrid(grid(15, 12));
  context.BUILDING_DEFINITIONS.stadium = { name: "Stadium", cost: 1 };
  context.BUILDING_DEFINITIONS.home = { name: "Home", cost: 1 };
  context.map = {};
  context.energy = 10;
  context.sel = "stadium";
  context.run = false;
  context.progressReady = true;
  context.translate = key => key;
  context.analytics = { events: new Proxy({}, { get: () => () => {} }) };
  context.setStatusMessage = message => { context.message = message; };
  context.getBuildingMasteryMultiplier = () => 1;
  context.recordCityEditAfterSimulation = () => {};
  context.renderCityScene = () => {};
  context.renderInterface = () => {};
  context.trackCityMetricsChanged = () => {};

  context.handleTilePlacement(3, 0);
  assert.deepEqual(context.map, { "3,0": "stadium" });
  assert.equal(context.energy, 9);

  context.sel = "home";
  context.handleTilePlacement(4, 1);
  assert.deepEqual(context.map, { "3,0": "stadium" });
  assert.equal(context.message, "tileOccupied");

  context.sel = "stadium";
  context.handleTilePlacement(14, 0);
  assert.equal(context.message, "placementSpaceUnavailable");
  context.map = {};
  context.handleTilePlacement(4, 0);
  assert.equal(context.message, "terrainMismatch");
});

test("incompatible host progress cannot enable host overwrites", async () => {
  context.configureGrid(grid(15, 12));
  let writes = 0;
  const database = {
    doc: () => ({
      get: async () => ({
        exists: true,
        data: () => ({ catalogVersion: "scenarios-v1", consent: true, map: [[18, 13, "home"]] }),
      }),
      set: async () => { writes += 1; },
    }),
  };
  context.window = { claude: { use: async key => key === "user" ? { id: async () => "guest" } : database } };
  context.cons = false;
  context.DB = null;
  context.UID = null;
  context.hadSavedProgress = false;
  context.currentLocale = () => true;
  context.translate = key => key;
  context.setStatusMessage = message => { context.message = message; };
  context.console = { warn() {} };
  await context.initializeHostAccount();
  assert.equal(context.cons, false);
  assert.equal(context.message, "progressRestoreFailed");
  context.persistPlayerProgress();
  assert.equal(writes, 0);
});
