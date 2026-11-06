const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const source = readFileSync(path.join(__dirname, "../public/app.js"), "utf8");
const start = source.indexOf("    function renderBuildingDetails(");
const end = source.indexOf("    const countBuildings =", start);
const functions = source.slice(start, end);

function harness(requestCityMetrics = () => Promise.resolve({ pop: 128, ha: 73, we: 64, wb: 81 })) {
  const elements = new Map();
  const dialog = { open: false, showModal() { this.open = true; }, close() { this.open = false; } };
  const getElement = selector => {
    if (!elements.has(selector)) elements.set(selector, { textContent: "", innerHTML: "", hidden: false });
    return elements.get(selector);
  };
  const context = {
    BUILDING_DEFINITIONS: {
      home: {
        name: "Home", icon: "🏠", category: "housing", cost: 2, capacity: 0,
        residentMultiplier: 1, impactScores: { wellbeing: -1, wealth: 4, happiness: 0 }
      }
    },
    BUILDING_CATEGORIES: { housing: "Housing" },
    cityMetrics: null,
    selectedBuildingDetails: null,
    buildingDetailsRequest: 0,
    sel: "home",
    run: false,
    progressReady: true,
    currentLanguage: () => "en",
    escapeHTML: value => String(value).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;"),
    translate: (key, values = {}) => ({
      buildingCategory: "Building type",
      buildingCost: "Energy cost",
      buildingCapacity: "Capacity",
      buildingResidentMultiplier: "Resident multiplier",
      population: "Population",
      happiness: "Happiness",
      wealth: "Wealth",
      wellbeing: "Wellbeing",
      buildingRemovalWarning: `Refund ${values.energy} energy`
    }[key] || key),
    requestCityMetrics,
    renderCityStats() {},
    setStatusMessage() {},
    $: selector => {
      const element = selector === "#building-details-dialog" ? dialog : getElement(selector);
      return {
        0: element,
        text(value) { element.textContent = value; return this; },
        html(value) { element.innerHTML = value; return this; },
        prop(name, value) { element[name] = value; return this; }
      };
    },
    console
  };
  vm.createContext(context);
  vm.runInContext(`${functions}\nglobalThis.renderBuildingDetails = renderBuildingDetails;\nglobalThis.showBuildingDetails = showBuildingDetails;`, context);
  return { context, elements, dialog };
}

test("building details show city outcomes and the selected building's impact scores", () => {
  const { context, elements } = harness();
  context.renderBuildingDetails("home", 2, 3, { pop: 128, ha: 73, we: 64, wb: 81 });

  assert.equal(elements.get("#building-details-name").textContent, "Home");
  assert.equal(elements.get("#building-details-category").textContent, "Housing");
  assert.match(elements.get("#building-details-location").textContent, /3, 4/);
  assert.match(elements.get("#building-details-facts").innerHTML, /Energy cost.*2/);
  assert.match(elements.get("#building-details-metrics").innerHTML, /population.*128/);
  assert.match(elements.get("#building-details-metrics").innerHTML, /happiness.*73/);
  assert.match(elements.get("#building-details-metrics").innerHTML, /wealth.*64/);
  assert.match(elements.get("#building-details-metrics").innerHTML, /wellbeing.*81/);
  assert.match(elements.get("#building-details-impacts").innerHTML, /wellbeing.*-1/);
  assert.match(elements.get("#building-details-impacts").innerHTML, /wealth.*\+4/);
  assert.equal(elements.get("#building-details-remove-warning").textContent, "Refund 1 energy");
});

test("opening a building refreshes metrics and presents the modal", async () => {
  let resolveMetrics;
  const { context, elements, dialog } = harness(() => new Promise(resolve => { resolveMetrics = resolve; }));
  context.showBuildingDetails(2, 3, "home");

  assert.equal(dialog.open, true);
  assert.equal(elements.get("#building-details-remove").hidden, false);
  assert.equal(elements.get("#building-details-remove").disabled, false);
  assert.equal(elements.get("#building-details-remove-warning").textContent, "Refund 1 energy");
  assert.equal(elements.get("#building-details-status").textContent, "buildingMetricsLoading");
  resolveMetrics({ pop: 256, ha: 75, we: 68, wb: 82 });
  await new Promise(resolve => setImmediate(resolve));

  assert.equal(elements.get("#building-details-status").textContent, "");
  assert.match(elements.get("#building-details-metrics").innerHTML, /population.*256/);
});

test("localized activities and sourced history are escaped and hidden when absent", () => {
  const { context, elements } = harness();
  context.BUILDING_DEFINITIONS.home.activities = ["Read <books>"];
  context.BUILDING_DEFINITIONS.home.history = [{ date: "1900", description: "<Opened>", source: "<Archive>" }];
  context.renderBuildingDetails("home", 0, 0, null);
  assert.equal(elements.get("#building-details-activities-section").hidden, false);
  assert.match(elements.get("#building-details-activities").innerHTML, /Read &lt;books&gt;/);
  assert.match(elements.get("#building-details-history").innerHTML, /1900.*&lt;Opened&gt;.*&lt;Archive&gt;/);
  context.BUILDING_DEFINITIONS.home.activities = [];
  context.BUILDING_DEFINITIONS.home.history = [];
  context.renderBuildingDetails("home", 0, 0, null);
  assert.equal(elements.get("#building-details-activities-section").hidden, true);
  assert.equal(elements.get("#building-details-history-section").hidden, true);
});
