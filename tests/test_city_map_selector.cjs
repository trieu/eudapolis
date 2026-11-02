const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const source = readFileSync(path.join(__dirname, "../public/app.js"), "utf8");
const selector = source.slice(source.indexOf("    function cityMapPreview("), source.indexOf("    async function historyJSON("));
const caption = source.slice(source.indexOf("    const cityMapDisplayName ="), source.indexOf("\n\n    function configureGrid"));

function harness() {
  const messages = [];
  const dialog = { closed: false, close() { this.closed = true; } };
  const context = {
    URL, console: { error() {} },
    selectedMapId: "first", cityMapPage: 1, cityMapRequest: 0, cityMapPageCount: 1,
    CITY_MAP_PAGE_SIZE: 6,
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

test("map selection shows six choices and paginates without gaps", async () => {
  const { context } = harness();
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
  };
  context.defaultGrid = grid;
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
  context.fetch = async url => {
    requests.push(new URL(url, "https://example.test"));
    const page = requests.length;
    const items = page === 1
      ? Array.from({ length: 5 }, (_, index) => ({ id: `map-${index}`, name: `Map ${index}`, metadata: { grid } }))
      : page === 2
        ? Array.from({ length: 6 }, (_, index) => ({ id: `map-${index + 5}`, name: `Map ${index + 5}`, metadata: { grid } }))
        : [{ id: "map-11", name: "Map 11", metadata: { grid } }];
    return { ok: true, json: async () => ({ items, total: 12 }) };
  };

  await context.loadCityMaps(1);
  assert.equal(requests[0].searchParams.get("page_size"), "5");
  assert.equal(requests[0].searchParams.get("offset"), "0");
  assert.equal(list.children.length, 6);
  assert.equal(values["#city-map-page"], "Page 1 of 3");
  assert.equal(elements["#city-map-next"].disabled, false);
  assert.equal(list.children[0].children[1].textContent, "Default map");
  assert.equal(list.children[0].focused, true);

  await context.loadCityMaps(2);
  assert.equal(requests[1].searchParams.get("page_size"), "6");
  assert.equal(requests[1].searchParams.get("offset"), "5");
  assert.equal(list.children.length, 6);
  assert.equal(values["#city-map-page"], "Page 2 of 3");

  await context.loadCityMaps(3);
  assert.equal(requests[2].searchParams.get("offset"), "11");
  assert.equal(list.children.length, 1);
  assert.equal(elements["#city-map-next"].disabled, true);
});
