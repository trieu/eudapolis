const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const { createJQueryMock } = require("./helpers/dom_jquery_mock.cjs");

const root = path.join(__dirname, "..");
const source = readFileSync(path.join(root, "public/app.js"), "utf8");
const downloadCode = source.slice(
  source.indexOf("    async function downloadCityScreenshot()"),
  source.indexOf("    function downloadProgress()")
);
const html = readFileSync(path.join(root, "public/index.html"), "utf8");

function createHarness(captureScreenshot) {
  const elements = new Map([
    ["city-screenshot-download", { disabled: false }],
    ["map-help", { textContent: "" }],
  ]);
  const downloads = [];
  const revoked = [];
  const errors = [];
  const state = {
    $: createJQueryMock(selector => elements.get(selector)),
    mapView: { captureScreenshot },
    URL: {
      createObjectURL(blob) {
        assert.equal(blob.type, "image/png");
        return "blob:city-image";
      },
      revokeObjectURL(url) { revoked.push(url); },
    },
    document: {
      createElement(tag) {
        assert.equal(tag, "a");
        return {
          click() { downloads.push({ href: this.href, filename: this.download }); },
        };
      },
    },
    translate: (key, values) => values ? `${key}:${values.error}` : key,
    console: { error: (...args) => errors.push(args) },
    setTimeout(callback) { callback(); return 1; },
  };
  vm.createContext(state);
  vm.runInContext(downloadCode, state);
  return { state, elements, downloads, revoked, errors };
}

test("city screenshot button downloads a PNG with a shareable filename", async () => {
  const image = { type: "image/png" };
  const harness = createHarness(async () => image);

  await harness.state.downloadCityScreenshot();

  assert.equal(harness.downloads.length, 1);
  assert.equal(harness.downloads[0].href, "blob:city-image");
  assert.match(harness.downloads[0].filename, /^eudapolis-city-\d{4}-\d{2}-\d{2}\.png$/);
  assert.deepEqual(harness.revoked, ["blob:city-image"]);
  assert.equal(harness.elements.get("map-help").textContent, "cityScreenshotSuccess");
  assert.equal(harness.elements.get("city-screenshot-download").disabled, false);
  assert.equal(harness.errors.length, 0);
});

test("city screenshot failure is reported and restores the control", async () => {
  const harness = createHarness(async () => { throw new Error("capture failed"); });

  await harness.state.downloadCityScreenshot();

  assert.equal(harness.downloads.length, 0);
  assert.equal(harness.elements.get("map-help").textContent, "cityScreenshotFailure:capture failed");
  assert.equal(harness.elements.get("city-screenshot-download").disabled, false);
  assert.equal(harness.errors.length, 1);
});

test("screenshot button is localized and the unlocked category panel is collapsible", () => {
  assert.match(html, /id="city-screenshot-download"[^>]*data-i18n-aria-label="cityScreenshot"/);
  assert.match(html, /<details id="building-category-unlocks"/);
  assert.match(html, /<summary class="building-category-summary"/);
  assert.match(html, /id="building-category-progress"[^>]*role="progressbar"/);
});
