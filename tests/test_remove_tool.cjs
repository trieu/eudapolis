const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const { createJQueryMock } = require("./dom_jquery_mock.cjs");

const source = readFileSync(path.join(__dirname, "../public/app.js"), "utf8");
const menuCode = source.slice(
  source.indexOf("    function renderBuildingMenu()"),
  source.indexOf("    function openLessonBook(")
);
const placementCode = source.slice(
  source.indexOf("    function handleTilePlacement("),
  source.indexOf("    // ── Learning, assessment and interface")
);
const roadCode = source.slice(
  source.indexOf("    function isRoadTile("),
  source.indexOf("    function pickGridCellFromPointer(")
);

function createHarness() {
  const elements = new Map();
  function makeElement() {
    return {
      attributes: {}, dataset: {}, children: [], hidden: false,
      setAttribute(name, value) { this.attributes[name] = value; },
      replaceChildren(...children) { this.children = children; },
      append(...children) { this.children.push(...children); },
    };
  }
  function getElementById(id) {
    if (!elements.has(id)) elements.set(id, makeElement());
    return elements.get(id);
  }
  const events = [];
  const state = {
    sel: "home", previousBuilding: "home", buildingCategory: "commerce",
    BUILDING_DEFINITIONS: {
      home: { name: "Home", icon: "H", cost: 3, category: "housing" },
      market: { name: "Market", icon: "M", cost: 4, category: "commerce" },
      bridge: { name: "Bridge", icon: "B", cost: 2, category: "transport" },
    },
    BUILDING_CATEGORIES: { housing: "housing", commerce: "commerce" },
    BUILDING_CATEGORY_ICONS: { housing: "bi-house", commerce: "bi-shop", other: "bi-grid" },
    categoryForBuilding: building => building.category,
    isBuildingUnlocked: type => type === "home",
    $: createJQueryMock(getElementById),
    document: { createElement: makeElement },
    translate: (key, values) => values ? `${key}:${values.building}` : key,
    trackEvent: (name, data) => events.push({ name, data }),
    setStatusMessage: message => { state.message = message; },
    renderMapMode() {},
    renderInterface: () => state.renderBuildingMenu(),
    run: false, progressReady: true, stress: 0, collapsed: 0,
    lessonPath: [], LESSONS: [], NATURAL_AREAS: new Map(),
    map: { "0,0": "home" }, energy: 2, RX: [5, 5, 5], W: 15, H: 12,
    roadTileNotification: { show(message, title) { state.notification = { message, title }; } },
    recordCityEditAfterSimulation() {}, renderCityScene() {}, trackCityMetricsChanged() {},
    getBuildingMasteryMultiplier: () => 1,
  };
  vm.createContext(state);
  vm.runInContext(roadCode + menuCode + placementCode, state);
  return { state, getElementById, events };
}

test("remove mode is separate from categories and toggles back to the prior building", () => {
  const { state, getElementById } = createHarness();
  state.renderBuildingMenu();
  assert.equal(getElementById("pal").children.length, 1);
  assert.equal(getElementById("remove-building-mode").attributes["aria-pressed"], "false");
  assert.equal(getElementById("remove-mode-notice").hidden, true);
  state.selectBuildingTool("erase");
  assert.equal(state.sel, "erase");
  assert.equal(getElementById("remove-building-mode").attributes["aria-pressed"], "true");
  assert.equal(getElementById("remove-mode-notice").hidden, false);
  assert.equal(getElementById("remove-tool-help").textContent, "removeToolActiveHelp");
  state.selectBuildingTool("erase");
  assert.equal(state.sel, "home");
  assert.equal(state.buildingCategory, "housing");
  assert.equal(getElementById("remove-mode-notice").hidden, true);
});

test("selecting a building exits removal mode", () => {
  const { state } = createHarness();
  state.selectBuildingTool("erase");
  state.selectBuildingTool("home");
  assert.equal(state.sel, "home");
  assert.equal(state.previousBuilding, "home");
  assert.equal(state.message, "selectedBuilding:Home");
});

test("selecting a palette building below two energy opens low-energy guidance", () => {
  const { state } = createHarness();
  const shown = [];
  state.energy = 1;
  state.showLowEnergyGuidance = force => shown.push(force);

  state.selectPaletteBuilding("market");

  assert.equal(state.sel, "market");
  assert.deepEqual(shown, [true]);
});

test("selecting a palette building with two or more energy does not open guidance", () => {
  const { state } = createHarness();
  const shown = [];
  state.showLowEnergyGuidance = force => shown.push(force);

  state.selectPaletteBuilding("market");

  assert.equal(state.sel, "market");
  assert.deepEqual(shown, []);
});

test("removing a building retains the rounded-down energy refund", () => {
  const { state, events } = createHarness();
  state.selectBuildingTool("erase");
  state.handleTilePlacement(0, 0);
  assert.equal(state.energy, 3);
  assert.equal(state.map["0,0"], undefined);
  assert.equal(events.find(event => event.name === "building_removed").data.refund, 1);
  state.handleTilePlacement(0, 0);
  assert.equal(state.energy, 3);
  assert.equal(state.message, "noBuildingHere");
});

test("road cells reject new building placement", () => {
  const { state, events } = createHarness();
  state.handleTilePlacement(2, 2);
  assert.equal(state.map["2,2"], undefined);
  assert.equal(state.message, "roadTile");
  assert.equal(events.at(-1).data.reason, "road_reserved");
});

test("protected natural areas reject construction without consuming energy", () => {
  const { state, events } = createHarness();
  for (const kind of ["forest", "mountain", "water", "wetland", "desert", "grassland"]) {
    state.NATURAL_AREAS.set("1,0", kind);
    state.handleTilePlacement(1, 0);
    assert.equal(state.map["1,0"], undefined);
    assert.equal(state.energy, 2);
    assert.equal(state.message, "protectedNature");
    assert.deepEqual(state.notification, { message: "protectedNature", title: "protectedNatureTitle" });
    assert.equal(events.at(-1).data.reason, "protected_nature");
  }
});

test("non-bridge buildings on river cells show a localized notification", () => {
  const { state, events } = createHarness();
  state.handleTilePlacement(5, 0);
  assert.equal(state.map["5,0"], undefined);
  assert.deepEqual(state.notification, {
    message: "terrainMismatch",
    title: "terrainMismatchTitle"
  });
  assert.equal(state.message, "terrainMismatch");
  assert.equal(events.at(-1).data.reason, "wrong_terrain");
});

test("bridges remain placeable on river cells without a terrain warning", () => {
  const { state, events } = createHarness();
  state.sel = "bridge";
  state.handleTilePlacement(5, 0);
  assert.equal(state.map["5,0"], "bridge");
  assert.equal(state.notification, undefined);
  assert.equal(events.at(-1).name, "building_placed");
});

test("insufficient energy opens the notification modal message", () => {
  const { state, events } = createHarness();
  state.energy = 0;
  state.map = {};
  state.handleTilePlacement(0, 1);
  assert.deepEqual(state.notification, {
    message: "notEnoughEnergy:Home",
    title: "notEnoughEnergyTitle"
  });
  assert.equal(events.at(-1).data.reason, "no_energy");
});
