const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const source = readFileSync(path.join(__dirname, "../public/app.js"), "utf8");
const selector = source.slice(source.indexOf("    function cityMapPreview("), source.indexOf("    async function historyJSON("));

function harness() {
  const messages = [];
  const dialog = { closed: false, close() { this.closed = true; } };
  const context = {
    URL, console: { error() {} },
    selectedMapId: "first", cityMapPage: 1, cityMapHasNext: false,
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
