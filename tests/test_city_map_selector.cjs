const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const source = readFileSync(path.join(__dirname, "../public/app.js"), "utf8");
const pageSize = Number(source.match(/const CITY_MAP_PAGE_SIZE = (\d+);/)?.[1]);
const selector = source.slice(source.indexOf("    function cityMapPreview("), source.indexOf("    async function historyJSON("));
const caption = source.slice(source.indexOf("    const cityMapDisplayName ="), source.indexOf("\n\n    function configureGrid"));

function harness() {
  const messages = [];
  const dialog = { closed: false, close() { this.closed = true; } };
  const context = {
    URL, console: { error() {} },
    selectedMapId: "first", cityMapPage: 1, cityMapRequest: 0, cityMapPageCount: 1,
    cityMapSwitching: false, profileState: { id: "profile-1" },
    CITY_MAP_PAGE_SIZE: pageSize,
    progressReady: true, run: false,
    translate: (key, values) => `${key}:${values?.error || ""}`,
    window: { location: { href: "https://example.test/?map=first&language=en", assign(url) { this.destination = url; } } },
    flushGameProgress: async () => {},
    $: () => ({ 0: dialog, prop() { return this; }, text(message) { messages.push(message); return this; } }),
  };
  vm.createContext(context);
  vm.runInContext(selector, context);
  return { context, messages, dialog };
}

test("map preview renders the configured river and rejects invalid geometry", () => {
  const { context } = harness();
  const drawn = [];
  const painter = { fillStyle: "", fillRect(x, y) { drawn.push([x, y, this.fillStyle]); } };
  const canvas = { getContext: () => painter };
  context.cityMapPreview(canvas, { width: 3, height: 2, cell_size: 1, river: [0, 2] });
  assert.equal(drawn.length, 6);
  assert.equal(drawn[0][2], "#55b7ca");
  assert.equal(drawn[5][2], "#55b7ca");
  assert.throws(() => context.cityMapPreview(canvas, { width: 3, height: 2, cell_size: 1, river: [3, 0] }), /Invalid map/);
});

test("map preview distinguishes each protected terrain type", () => {
  const { context } = harness();
  const drawn = [];
  const painter = { fillStyle: "", fillRect(x, y) { drawn.push([x, y, this.fillStyle]); } };
  const types = ["forest", "mountain", "water", "wetland", "desert", "grassland"];
  context.cityMapPreview({ getContext: () => painter }, { width: 7, height: 1, cell_size: 1, river: [6],
    natural_areas: types.map((type, x) => ({ x, y: 0, type })) });
  assert.equal(new Set(drawn.map(item => item[2])).size, 7);
});

test("map caption uses the active locale and translated default name", () => {
  const values = {};
  const context = {
    currentLanguage: () => "vi",
    selectedMap: { name: "Emerald Canopy", metadata: { names: { vi: "Tán Ngọc Lục Bảo" } } },
    translate: key => key === "mapDefault" ? "Bản đồ mặc định" : key,
    $: selector => ({ text(value) { values[selector] = value; return this; } }),
  };
  vm.createContext(context);
  vm.runInContext(`${caption}\nthis.renderCityMapCaption = renderCityMapCaption;`, context);

  context.renderCityMapCaption();
  assert.equal(values["#city-map-caption"], "Tán Ngọc Lục Bảo");

  context.selectedMap = null;
  context.renderCityMapCaption();
  assert.equal(values["#city-map-caption"], "Bản đồ mặc định");
});

test("switching maps saves first and preserves other URL parameters", async () => {
  const { context } = harness();
  let saved = false;
  context.flushGameProgress = async () => { saved = true; };
  await context.selectCityMap("second");
  assert.equal(saved, true);
  assert.equal(context.progressReady, false);
  assert.equal(context.window.location.destination, "https://example.test/?map=second&language=en");
});

test("switching to the default map removes the map parameter", async () => {
  const { context } = harness();
  await context.selectCityMap(null);
  assert.equal(context.window.location.destination, "https://example.test/?language=en");
});

test("failed saves prevent switching and report the error", async () => {
  const { context, messages } = harness();
  context.flushGameProgress = async () => { throw new Error("offline"); };
  await context.selectCityMap("second");
  assert.equal(context.window.location.destination, undefined);
  assert.equal(context.progressReady, true);
  assert.ok(messages.includes("mapSwitchError:offline"));
});

test("selecting the current map only closes the dialog", async () => {
  const { context, dialog } = harness();
  await context.selectCityMap("first");
  assert.equal(dialog.closed, true);
  assert.equal(context.window.location.destination, undefined);
});

test("map selection shows at most three choices and paginates without gaps", async () => {
  const { context } = harness();
  context.selectedMapId = "map-0";
  const grid = { width: 15, height: 12, cell_size: 1.18, river: Array(12).fill(5) };
  const list = {
    children: [],
    replaceChildren() { this.children = []; },
    append(button) { this.children.push(button); },
    querySelector() { return this.children[0]; },
  };
  const values = {};
  const elements = {
    "#city-map-dialog": { open: true },
    "#city-map-list": list,
    "#city-map-status": {},
    "#city-map-page": {},
    "#city-map-pagination": {},
    "#city-map-prev": {},
    "#city-map-next": {},
    "#city-map-retry": {},
  };
  const makeElement = type => ({
    type,
    children: [],
    attributes: {},
    setAttribute(name, value) { this.attributes[name] = value; },
    append(...children) { this.children.push(...children); },
    addEventListener() {},
    focus() { this.focused = true; },
    getContext() { return { fillRect() {} }; },
  });
  const requests = [];
  context.document = {
    activeElement: { id: "city-map-next" },
    createElement: makeElement,
    createTextNode: textContent => ({ textContent }),
  };
  context.defaultGrid = grid;
  const stateLoads = [];
  context.loadCityMapState = async (id, _container, requestId) => { stateLoads.push({ id, requestId }); };
  context.currentLanguage = () => "vi";
  context.cityMapDisplayName = item => item.name;
  context.translate = (key, data = {}) => key === "mapPage"
    ? `Page ${data.page} of ${data.pages}`
    : key === "mapDefault" ? "Default map" : key;
  context.$ = selector => {
    if (selector === "#city-map-list button, #city-map-prev, #city-map-next, #city-map-close") {
      return { prop() { return this; } };
    }
    if (selector === "#city-map-prev, #city-map-next") {
      return {
        prop(name, value) {
          elements["#city-map-prev"][name] = value;
          elements["#city-map-next"][name] = value;
          return this;
        },
      };
    }
    const element = elements[selector];
    return {
      0: element,
      prop(name, value) { element[name] = value; return this; },
      text(value) { element.textContent = value; values[selector] = value; return this; },
    };
  };
  let total = 9;
  context.fetch = async url => {
    requests.push(new URL(url, "https://example.test"));
    const request = requests.at(-1);
    const offset = Number(request.searchParams.get("offset"));
    const limit = Number(request.searchParams.get("page_size"));
    const makeMap = index => ({
      id: `map-${index}`, name: `Map ${index}`, metadata: { grid },
      base_demographics: { base_population: 12500 + index, base_housing_units: index },
    });
    const items = Array.from({ length: total }, (_, index) => makeMap(index)).slice(offset, offset + limit);
    return { ok: true, json: async () => ({ items, total }) };
  };

  assert.equal(pageSize, 3);
  await context.loadCityMaps(1);
  assert.equal(requests[0].searchParams.get("page_size"), "2");
  assert.equal(requests[0].searchParams.get("offset"), "0");
  assert.equal(list.children.length, 3);
  assert.equal(values["#city-map-page"], "Page 1 of 4");
  assert.equal(elements["#city-map-prev"].disabled, true);
  assert.equal(elements["#city-map-next"].disabled, false);
  assert.deepEqual(stateLoads.map(item => item.id), [null, "map-0", "map-1"]);
  assert.ok(stateLoads.every(item => item.requestId === 1));
  assert.equal(list.children[0].children[1].textContent, "Default map");
  assert.equal(list.children[0].children[2].children[2].textContent, "mapDefaultBaseline");
  assert.equal(list.children[1].attributes["aria-label"], undefined);
  assert.equal(list.children[1].attributes["aria-pressed"], "true");
  assert.equal(list.children[1].children[2].textContent, "mapCurrent");
  assert.equal(list.children[1].children[3].children[2].children[1].textContent, "mapStartingPopulation: 12.500");
  assert.equal(list.children[1].children[3].children[3].children[1].textContent, "mapStartingHomes: 0");
  assert.equal(list.children[0].focused, true);

  await context.loadCityMaps(2);
  assert.equal(requests[1].searchParams.get("page_size"), "3");
  assert.equal(requests[1].searchParams.get("offset"), "2");
  assert.equal(list.children.length, 3);
  assert.equal(values["#city-map-page"], "Page 2 of 4");
  assert.equal(elements["#city-map-prev"].disabled, false);
  assert.deepEqual(list.children.map(button => button.children[1].textContent), ["Map 2", "Map 3", "Map 4"]);

  await context.loadCityMaps(3);
  assert.equal(requests[2].searchParams.get("offset"), "5");
  assert.deepEqual(list.children.map(button => button.children[1].textContent), ["Map 5", "Map 6", "Map 7"]);
  await context.loadCityMaps(4);
  assert.equal(requests[3].searchParams.get("offset"), "8");
  assert.equal(list.children.length, 1);
  assert.equal(list.children[0].children[1].textContent, "Map 8");
  assert.equal(values["#city-map-page"], "Page 4 of 4");
  assert.equal(elements["#city-map-next"].disabled, true);

  await context.loadCityMaps(3);
  assert.deepEqual(list.children.map(button => button.children[1].textContent), ["Map 5", "Map 6", "Map 7"]);
  assert.equal(elements["#city-map-next"].disabled, false);

  total = 3;
  await context.loadCityMaps(1);
  assert.equal(list.children.length, 3);
  assert.equal(elements["#city-map-pagination"].hidden, false);
  assert.equal(values["#city-map-page"], "Page 1 of 2");
  total = 2;
  await context.loadCityMaps(1);
  assert.equal(list.children.length, 3);
  assert.equal(elements["#city-map-pagination"].hidden, true);
  assert.equal(values["#city-map-page"], "Page 1 of 1");
  total = 0;
  await context.loadCityMaps(1);
  assert.equal(list.children.length, 1);
  assert.equal(elements["#city-map-pagination"].hidden, true);
  assert.equal(values["#city-map-status"], "mapEmpty");
});

test("map metric labels are available in both supported locales", () => {
  for (const language of ["en", "vi"]) {
    const locale = JSON.parse(readFileSync(path.join(__dirname, `../data/locales/${language}.json`), "utf8"));
    for (const key of ["mapGridSize", "mapProtectedTiles", "mapStartingPopulation", "mapStartingHomes", "mapDefaultBaseline",
      "mapStateLoading", "mapStateCurrent", "mapStateSaved", "mapStateNotStarted", "mapStateError"]) {
      assert.equal(typeof locale.ui[key], "string");
      assert.ok(locale.ui[key].trim());
    }
  }
});

test("map city scores use live current input and other maps' saved layouts", async () => {
  const { context } = harness();
  const requests = [];
  const currentInput = { city_map_id: "first", placements: [{ x: 1, y: 1, type: "home" }], mastery: {} };
  const savedState = { cityMapId: "second", placements: [{ x: 2, y: 1, type: "home" }], mastery: {}, lessonPath: [] };
  const makeElement = () => ({
    children: [], setAttribute() {}, append(...children) { this.children.push(...children); },
    replaceChildren(...children) { this.children = children; },
  });
  const dialog = { open: true };
  context.cityMapRequest = 2;
  context.cityInput = () => currentInput;
  context.translate = key => key;
  context.$ = () => ({ 0: dialog });
  context.document = { createElement: makeElement, createTextNode: textContent => ({ textContent }) };
  context.fetch = async (url, options) => {
    requests.push({ url, options });
    if (url === "/api/game-state") {
      return { ok: true, json: async () => ({ profile_id: "profile-1", state: savedState }) };
    }
    return { ok: true, json: async () => ({ wb: 0, we: 43, ha: 78 }) };
  };
  const current = makeElement();
  await context.loadCityMapState("first", current, 2);
  assert.equal(requests.length, 1);
  assert.equal(requests[0].options.headers["X-City-Map"], "first");
  assert.deepEqual(JSON.parse(requests[0].options.body), currentInput);
  assert.equal(current.children[0].textContent, "mapStateCurrent");
  assert.equal(current.children[1].children[0].children[1].textContent, "wellbeing: 0 / 100");
  assert.equal(current.children[1].children[1].children[1].textContent, "wealth: 43 / 100");
  assert.equal(current.children[1].children[2].children[1].textContent, "happiness: 78 / 100");

  const saved = makeElement();
  await context.loadCityMapState("second", saved, 2);
  assert.equal(requests[1].url, "/api/game-state");
  assert.equal(requests[1].options.headers["X-City-Map"], "second");
  assert.equal(requests[2].options.headers["X-City-Map"], "second");
  assert.deepEqual(JSON.parse(requests[2].options.body), {
    city_map_id: "second", placements: savedState.placements, mastery: {}, lesson_path: [],
  });
  assert.equal(saved.children[0].textContent, "mapStateSaved");

  savedState.cityMapId = undefined;
  await context.loadCityMapState(null, makeElement(), 2);
  assert.equal(Object.keys(requests[3].options.headers).length, 0);
  assert.equal(JSON.parse(requests[4].options.body).city_map_id, null);
});

test("map city scores distinguish unplayed, invalid, failed, and stale requests", async () => {
  const { context } = harness();
  const dialog = { open: true };
  context.cityMapRequest = 1;
  context.translate = key => key;
  context.$ = () => ({ 0: dialog });
  let fetchCount = 0;
  context.fetch = async () => {
    fetchCount++;
    return { ok: true, json: async () => ({ profile_id: "profile-1", state: null }) };
  };
  const unplayed = {};
  await context.loadCityMapState("other", unplayed, 1);
  assert.equal(unplayed.textContent, "mapStateNotStarted");
  assert.equal(fetchCount, 1);

  context.fetch = async () => ({ ok: false, status: 503 });
  const failed = {};
  await context.loadCityMapState("other", failed, 1);
  assert.equal(failed.textContent, "mapStateError");

  context.fetch = async () => ({ ok: true, json: async () => ({ profile_id: "another-profile", state: null }) });
  const wrongProfile = {};
  await context.loadCityMapState("other", wrongProfile, 1);
  assert.equal(wrongProfile.textContent, "mapStateError");

  context.cityInput = () => ({ placements: [], mastery: {} });
  context.fetch = async () => ({ ok: true, json: async () => ({ wb: 101, we: 0, ha: 0 }) });
  const invalidMetrics = {};
  await context.loadCityMapState("first", invalidMetrics, 1);
  assert.equal(invalidMetrics.textContent, "mapStateError");

  context.fetch = async () => {
    context.cityMapRequest++;
    return { ok: true, json: async () => ({ profile_id: "profile-1", state: null }) };
  };
  const stale = {};
  await context.loadCityMapState("other", stale, 1);
  assert.equal(stale.textContent, "mapStateLoading");
});

test("map baseline details display localized numbers and reject invalid demographics", () => {
  const { context } = harness();
  context.document = {
    createElement: () => ({
      children: [], setAttribute() {}, append(...children) { this.children.push(...children); },
    }),
    createTextNode: textContent => ({ textContent }),
  };
  context.translate = key => key;
  const grid = { width: 15, height: 12, natural_areas: [{}, {}] };
  const item = { id: "map", base_demographics: { base_population: 12345, base_housing_units: 0 } };
  const details = context.cityMapDetails(item, grid, "en");
  assert.equal(details.children[0].children[1].textContent, "mapGridSize: 15 × 12");
  assert.equal(details.children[1].children[1].textContent, "mapProtectedTiles: 2");
  assert.equal(details.children[2].children[1].textContent, "mapStartingPopulation: 12,345");
  assert.equal(details.children[3].children[1].textContent, "mapStartingHomes: 0");
  assert.throws(
    () => context.cityMapDetails({ id: "map", base_demographics: {} }, grid, "en"),
    /Invalid map baseline demographics/,
  );
  assert.throws(
    () => context.cityMapDetails(item, { ...grid, natural_areas: {} }, "en"),
    /Invalid map natural areas/,
  );
});
