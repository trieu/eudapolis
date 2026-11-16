const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const { createJQueryMock } = require("./helpers/dom_jquery_mock.cjs");

const source = readFileSync(path.join(__dirname, "../public/app.js"), "utf8");
const footprintModuleSource = readFileSync(path.join(__dirname, "../public/building-models/footprints.js"), "utf8")
  .replace(/^export\s+/gm, "");
const footprintContext = vm.createContext({});
vm.runInContext(
  `${footprintModuleSource}\nglobalThis.footprintHelpers = { getBuildingFootprint, getBuildingFootprintTiles, findBuildingAnchorAt };`,
  footprintContext
);
const menuCode = source.slice(
  source.indexOf("    function renderBuildingMenu()"),
  source.indexOf("    function openLesson(")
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
  const analyticsEvents = new Proxy({}, {
    get: (_target, method) => data => events.push({
      name: method.replace(/[A-Z]/g, letter => `_${letter.toLowerCase()}`),
      data,
    }),
  });
  const state = {
    ...footprintContext.footprintHelpers,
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
    categoryStarterIndex: category => category === "commerce" ? 0 : -1,
    isBuildingUnlocked: type => type === "home",
    $: createJQueryMock(getElementById),
    document: { createElement: makeElement },
    translate: (key, values) => key === "confirmBuildingRemoval"
      ? `${key}:${values.building}:${values.energy}`
      : values?.number != null ? `${key}:${values.number}`
        : values ? `${key}:${values.building}` : key,
    analytics: { events: analyticsEvents },
    setStatusMessage: message => { state.message = message; },
    renderMapMode() {},
    renderInterface: () => state.renderBuildingMenu(),
    scheduleProgressSave: () => { state.progressSaved = true; },
    run: false, progressReady: true, stress: 0, collapsed: 0,
    mapView: {
      isAdjacentToRiver: (x, y) => (x === 4 && [0, 1].includes(y)) || (x === 6 && y === 1),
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

test("passing all 21 first-easy lessons opens every catalog category in the summary", () => {
  const { state, getElementById } = createHarness();
  const catalog = JSON.parse(readFileSync(path.join(__dirname, "../data/seed/catalog.json"), "utf8"));
  state.BUILDING_CATEGORIES = Object.fromEntries(catalog.categories.map(category => [category.id, category.en]));
  state.BUILDING_DEFINITIONS = Object.fromEntries(catalog.buildings.map(building => [
    building.id, {
      ...building, name: building.en, unlockLesson: building.unlock,
      impactScores: { wellbeing: building.impacts[0], wealth: building.impacts[1], happiness: building.impacts[2] }
    }
  ]));
  state.LESSONS = catalog.categories.map(category => ({
    id: `${category.id}-easy-001`, difficulty: "easy", unlockCategoryId: category.id
  }));
  state.LESSON_INDEX_BY_ID = new Map(state.LESSONS.map((lesson, index) => [lesson.id, index]));
  state.lessonPath = state.LESSONS.map(lesson => lesson.id);
  state.done = {};
  const helpers = source.slice(source.indexOf("    const isEasyCategoryStarter ="), source.indexOf("    class LocaleService"));
  vm.runInContext(`${helpers}\nglobalThis.isBuildingUnlocked = isBuildingUnlocked;
    globalThis.categoryStarterIndex = categoryStarterIndex;`, state);

  state.renderBuildingMenu();
  assert.equal(getElementById("building-category-progress").attributes["aria-valuenow"], "1");
  assert.equal(getElementById("building-category-progress").attributes["aria-valuemax"], "21");
  state.LESSONS.forEach((_lesson, index) => {
    state.done[index] = 3;
    state.renderBuildingMenu();
  });
  assert.equal(getElementById("building-category-progress").attributes["aria-valuenow"], "21");
  assert.equal(getElementById("building-category-progress-bar").style.width, "100%");
  assert.equal(getElementById("building-category-badges").children.length, 21);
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

    const placementY = type === "port" ? 0 : 1;
    state.handleTilePlacement(4, placementY);
    assert.equal(state.map[`4,${placementY}`], type);
    assert.equal(state.energy, 3);
    assert.equal(events.at(-1).name, "building_placed");
    delete state.map[`4,${placementY}`];
    state.energy = 10;
  }
});

test("port reserves both shore cells and both river cells during placement", () => {
  const { state } = createHarness();
  state.map = { "4,0": "port" };
  state.energy = 20;
  for (const [type, x, y] of [
    ["home", 4, 1], ["bridge", 5, 0], ["bridge", 5, 1]
  ]) {
    state.sel = type;
    state.handleTilePlacement(x, y);
    assert.equal(state.message, "tileOccupied");
    assert.deepEqual(state.map, { "4,0": "port" });
    assert.equal(state.energy, 20);
  }
});

test("port rejects footprints extending above the map", () => {
  const { state } = createHarness();
  state.sel = "port";
  state.energy = 20;
  state.handleTilePlacement(6, 0);
  assert.equal(state.message, "placementSpaceUnavailable");
  assert.equal(state.energy, 20);
});

test("invalid port and stadium footprints open a modal with the relevant reason", () => {
  const cases = [
    { type: "port", x: 6, y: 0, message: "placementSpaceUnavailable", title: "placementUnavailableTitle" },
    { type: "stadium", x: 14, y: 0, message: "placementSpaceUnavailable", title: "placementUnavailableTitle" },
    { type: "port", x: 4, y: 0, map: { "5,1": "bridge" }, message: "footprintOccupied", title: "placementUnavailableTitle" },
    { type: "stadium", x: 3, y: 0, map: { "4,1": "home" }, message: "footprintOccupied", title: "placementUnavailableTitle" },
    { type: "port", x: 4, y: 0, protected: "4,1", message: "protectedNature", title: "protectedNatureTitle" },
    { type: "stadium", x: 3, y: 0, protected: "4,1", message: "protectedNature", title: "protectedNatureTitle" },
    { type: "port", x: 4, y: 1, message: "roadTile", title: "roadTileTitle" },
    { type: "stadium", x: 3, y: 1, message: "roadTile", title: "roadTileTitle" },
    { type: "port", x: 4, y: 1, river: [5, 5, 6], noRoads: true, message: "portFootprintRiverRequired", title: "terrainMismatchTitle" },
    { type: "stadium", x: 4, y: 0, message: "terrainMismatch", title: "terrainMismatchTitle" },
    { type: "port", x: 1, y: 1, message: "waterfrontBuildingRiverRequired:Port", title: "waterfrontBuildingRiverRequiredTitle" },
    { type: "port", x: 2, y: 0, message: "roadTile", title: "roadTileTitle" },
    { type: "stadium", x: 2, y: 0, message: "roadTile", title: "roadTileTitle" }
  ];
  for (const item of cases) {
    const { state } = createHarness();
    state.BUILDING_DEFINITIONS.stadium = { name: "Stadium", cost: 7 };
    state.sel = item.type;
    state.energy = 20;
    state.map = item.map || {};
    if (item.river) state.RX = item.river;
    if (item.protected) state.NATURAL_AREAS.set(item.protected, "forest");
    if (item.noRoads) state.mapView.isRoadTile = () => false;
    state.mapView.isAdjacentToRiver = (x, y) => [[-1, 0], [1, 0], [0, -1], [0, 1]]
      .some(([dx, dy]) => state.RX[y + dy] === x + dx);

    state.handleTilePlacement(item.x, item.y);
    assert.deepEqual(state.notification, { message: item.message, title: item.title }, JSON.stringify(item));
    assert.equal(state.energy, 20);
    assert.deepEqual(state.map, item.map || {});
  }
});

test("valid port and stadium placements do not open an alert", () => {
  for (const [type, x, y] of [["port", 4, 0], ["stadium", 3, 0]]) {
    const { state } = createHarness();
    state.BUILDING_DEFINITIONS.stadium = { name: "Stadium", cost: 7 };
    state.map = {};
    state.sel = type;
    state.energy = 20;
    state.handleTilePlacement(x, y);
    assert.equal(state.map[`${x},${y}`], type);
    assert.equal(state.notification, undefined);
  }
});

test("placement notification uses the native modal dialog", () => {
  const { state } = createHarness();
  const start = source.indexOf("    class ModalNotification {");
  const end = source.indexOf("    const showErrorDialog", start);
  vm.runInContext(`${source.slice(start, end)}\nglobalThis.ModalNotification = ModalNotification;`, state);
  const dialog = {
    open: false, addEventListener() {},
    showModal() { this.open = true; },
    close() { this.open = false; }
  };
  const title = {}, message = {};
  state.roadTileNotification = new state.ModalNotification(dialog, title, message, { addEventListener() {} });
  state.sel = "port";
  state.handleTilePlacement(6, 0);
  assert.equal(dialog.open, true);
  assert.equal(title.textContent, "placementUnavailableTitle");
  assert.equal(message.textContent, "placementSpaceUnavailable");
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
