const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const { createJQueryMock } = require("./helpers/dom_jquery_mock.cjs");

const source = readFileSync(path.join(__dirname, "../public/app.js"), "utf8");
const menuCode = source.slice(
  source.indexOf("    function renderBuildingMenu()"),
  source.indexOf("    function openLessonBook(")
);
const removalCode = source.slice(
  source.indexOf("    function removeBuildingAt("),
  source.indexOf("    function handleTilePlacement(")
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
      attributes: {}, dataset: {}, children: [], hidden: false, open: true, style: {},
      setAttribute(name, value) { this.attributes[name] = value; },
      replaceChildren(...children) { this.children = children; },
      append(...children) { this.children.push(...children); },
      focus(options) { this.focusOptions = options; },
      close() { this.open = false; },
    };
  }
  function getElementById(id) {
    if (!elements.has(id)) elements.set(id, makeElement());
    return elements.get(id);
  }
  const events = [];
  const state = {
    sel: "home", buildingCategory: "commerce",
    BUILDING_DEFINITIONS: {
      home: { name: "Home", icon: "H", cost: 3, category: "housing",
        impactScores: { wellbeing: 0, wealth: 1, happiness: -2 } },
      market: { name: "Market", icon: "M", cost: 4, category: "commerce",
        impactScores: { wellbeing: 2, wealth: 0, happiness: 1 }, unlockLesson: 0 },
      bridge: { name: "Bridge", icon: "B", cost: 2, category: "transport" },
      port: { name: "Port", icon: "P", cost: 7, category: "transport_networks" },
      ferry_terminal: { name: "Ferry terminal", icon: "F", cost: 7, category: "transport_networks" },
      flood_barrier: { name: "Flood barrier", icon: "B", cost: 7, category: "flood_protection" },
      flood_pumping_station: { name: "Flood pumping station", icon: "P", cost: 7, category: "flood_protection" },
    },
    BUILDING_CATEGORIES: { housing: "housing", commerce: "commerce" },
    BUILDING_CATEGORY_ICONS: { housing: "bi-house", commerce: "bi-shop", other: "bi-grid" },
    categoryForBuilding: building => building.category,
    isBuildingUnlocked: type => type === "home",
    $: createJQueryMock(getElementById),
    document: { createElement: makeElement },
    translate: (key, values) => key === "confirmBuildingRemoval"
      ? `${key}:${values.building}:${values.energy}`
      : values?.number != null ? `${key}:${values.number}`
        : values ? `${key}:${values.building}` : key,
    trackEvent: (name, data) => events.push({ name, data }),
    setStatusMessage: message => { state.message = message; },
    renderMapMode() {},
    renderInterface: () => state.renderBuildingMenu(),
    scheduleProgressSave: () => { state.progressSaved = true; },
    run: false, progressReady: true, stress: 0, collapsed: 0,
    mapView: {
      isAdjacentToRiver: (x, y) => y === 1 && [4, 6].includes(x),
      isRoadTile: (x, y) => x !== state.RX[y] &&
        !state.NATURAL_AREAS.has(`${x},${y}`) &&
        ([2, 5, 8, 10].includes(y) || [2, 6, 10, 13].includes(x)),
    },
    lessonPath: [], LESSONS: [], NATURAL_AREAS: new Map(),
    map: { "0,0": "home" }, energy: 2, RX: [5, 5, 5], W: 15, H: 12,
    roadTileNotification: { show(message, title) { state.notification = { message, title }; } },
    selectedBuildingDetails: null,
    window: { confirm(message) { state.confirmation = message; return state.confirmRemoval; } },
    confirmRemoval: false,
    recordCityEditAfterSimulation() {}, renderCityScene() {}, trackCityMetricsChanged() {},
    getBuildingMasteryMultiplier: () => 1,
  };
  vm.createContext(state);
  vm.runInContext(roadCode + menuCode + removalCode + placementCode, state);
  return { state, getElementById, events };
}

test("building selection does not enable a separate removal mode", () => {
  const { state, getElementById } = createHarness();
  state.buildingCategory = "housing";
  state.renderBuildingMenu();
  assert.equal(getElementById("pal").children.length, 1);
  assert.equal(state.sel, "home");
  assert.match(getElementById("pal").children[0].className, /building-choice/);
  assert.equal(getElementById("pal").children[0].attributes["aria-pressed"], "true");
  assert.equal(getElementById("pal").children[0].children[2].children[1], "3");
  assert.deepEqual(
    getElementById("pal").children[0].children[3].children.map(score => score.children[1].textContent),
    ["0", "+1", "-2"]
  );
  assert.equal(getElementById("build-place-hint").textContent, "buildPlaceHint");
  assert.throws(() => state.selectBuildingTool("erase"), /Unknown building type/);
  assert.equal(state.sel, "home");
});

test("locked building previews keep their energy cost and configured impact scores visible", () => {
  const { state, getElementById } = createHarness();
  state.buildingCategory = "commerce";
  state.renderBuildingMenu();
  const market = getElementById("pal").children[0];
  assert.equal(market.disabled, true);
  assert.equal(market.children[2].children[1], "4");
  assert.deepEqual(market.children[3].children.map(score => score.children[1].textContent), ["+2", "0", "+1"]);
  assert.equal(market.children[4].textContent, "lessonNumber:1");
});

test("placement guidance matches the selected building's terrain", () => {
  const { state, getElementById } = createHarness();
  state.BUILDING_DEFINITIONS.street_lighting = {
    name: "Street lighting", icon: "L", cost: 3, category: "public_safety"
  };
  for (const [type, message] of [
    ["home", "buildPlaceHint"], ["bridge", "buildPlaceBridgeHint"],
    ["port", "buildPlaceWaterfrontHint"], ["ferry_terminal", "buildPlaceWaterfrontHint"],
    ["flood_barrier", "buildPlaceWaterfrontHint"], ["flood_pumping_station", "buildPlaceWaterfrontHint"],
    ["street_lighting", "buildPlaceStreetLightingHint"],
  ]) {
    state.sel = type;
    state.renderBuildingMenu();
    assert.equal(getElementById("build-place-hint").textContent, message);
  }
});

test("unlocked category summary shows progress and category shortcuts select the palette", () => {
  const { state, getElementById } = createHarness();
  state.BUILDING_CATEGORIES = {
    housing: "Housing",
    commerce: "Commerce",
    transport: "Transport",
    transport_networks: "Transport networks",
  };
  state.renderBuildingMenu();

  assert.equal(getElementById("building-category-summary").textContent, "unlockedCategoriesSummary:undefined");
  assert.equal(getElementById("building-category-progress").attributes["aria-valuenow"], "1");
  assert.equal(getElementById("building-category-progress").attributes["aria-valuemax"], "5");
  assert.equal(getElementById("building-category-progress-bar").style.width, "20%");
  assert.equal(getElementById("building-category-badges").children.length, 1);
  const housingBadge = getElementById("building-category-badges").children[0];
  assert.equal(housingBadge.children[0].className, "building-category-badge-icon");
  assert.match(housingBadge.children[0].children[0].className, /^bi bi-house/);
  assert.equal(housingBadge.children[2].className, "building-category-badge-count");
  assert.match(housingBadge.children[2].children[0].className, /bi-building-fill/);
  assert.match(housingBadge.children[3].className, /bi-check-circle-fill/);
  assert.equal(housingBadge.children[3].hidden, true);

  state.selectUnlockedBuildingCategory("housing");
  assert.equal(state.buildingCategory, "housing");
  assert.equal(getElementById("building-category").value, "housing");
  assert.equal(state.progressSaved, true);
  assert.equal(getElementById("building-category-badges").children[0].children[3].hidden, false);

  state.selectUnlockedBuildingCategory("commerce");
  assert.equal(state.buildingCategory, "housing");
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
  assert.equal(state.removeBuildingAt(0, 0, "home"), true);
  assert.equal(state.energy, 3);
  assert.equal(state.map["0,0"], undefined);
  assert.equal(events.find(event => event.name === "building_removed").data.refund, 1);
  assert.equal(state.removeBuildingAt(0, 0, "home"), false);
  assert.equal(state.energy, 3);
  assert.equal(state.message, "noBuildingHere");
});

test("removal requires confirmation and explains the energy refund", () => {
  const { state, getElementById, events } = createHarness();
  state.selectedBuildingDetails = { x: 0, y: 0, type: "home" };
  state.confirmRemoval = false;
  state.confirmBuildingRemoval();
  assert.equal(state.confirmation, "confirmBuildingRemoval:Home:1");
  assert.equal(state.map["0,0"], "home");
  assert.equal(state.energy, 2);

  state.confirmRemoval = true;
  state.confirmBuildingRemoval();
  assert.equal(getElementById("building-details-dialog").open, false);
  assert.equal(state.map["0,0"], undefined);
  assert.equal(state.energy, 3);
  assert.equal(events.find(event => event.name === "building_removed").data.refund, 1);
});

test("road cells reject new building placement", () => {
  const { state, events } = createHarness();
  state.handleTilePlacement(2, 2);
  assert.equal(state.map["2,2"], undefined);
  assert.equal(state.message, "roadTile");
  assert.equal(events.at(-1).data.reason, "road_reserved");
});

test("street lighting can only be placed on empty road cells", () => {
  const { state, events } = createHarness();
  state.BUILDING_DEFINITIONS.street_lighting = {
    name: "Street lighting", cost: 3, category: "public_safety"
  };
  state.sel = "street_lighting";
  state.energy = 10;
  for (const [x, y] of [[1, 1], [5, 2]]) {
    state.handleTilePlacement(x, y);
    assert.equal(state.map[`${x},${y}`], undefined);
    assert.equal(state.energy, 10);
    assert.equal(state.message, "streetLightingRoadRequired");
    assert.equal(events.at(-1).data.reason, "street_lighting_requires_road");
  }
  state.handleTilePlacement(2, 1);
  assert.equal(state.map["2,1"], "street_lighting");
  assert.equal(state.energy, 7);
  state.handleTilePlacement(2, 1);
  assert.equal(state.message, "tileOccupied");
  assert.equal(state.energy, 7);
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

test("waterfront buildings require a river-adjacent land tile", () => {
  const { state, events } = createHarness();
  state.energy = 10;
  for (const type of ["port", "ferry_terminal", "flood_barrier", "flood_pumping_station"]) {
    state.sel = type;
    state.handleTilePlacement(1, 1);
    assert.equal(state.map["1,1"], undefined);
    assert.equal(state.energy, 10);
    assert.deepEqual(state.notification, {
      message: `waterfrontBuildingRiverRequired:${state.BUILDING_DEFINITIONS[type].name}`,
      title: "waterfrontBuildingRiverRequiredTitle"
    });
    assert.equal(events.at(-1).data.reason, "waterfront_requires_riverbank");

    state.handleTilePlacement(4, 1);
    assert.equal(state.map["4,1"], type);
    assert.equal(state.energy, 3);
    assert.equal(events.at(-1).name, "building_placed");
    delete state.map["4,1"];
    state.energy = 10;
  }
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
