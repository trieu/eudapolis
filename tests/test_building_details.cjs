const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const root = path.join(__dirname, "..");
const source = readFileSync(path.join(root, "public/app.js"), "utf8");
const indexSource = readFileSync(path.join(root, "public/index.html"), "utf8");
const start = source.indexOf("    function renderBuildingDetails(");
const end = source.indexOf("    const countBuildings =", start);
const functions = source.slice(start, end);
const templates = new Map(
  Array.from(indexSource.matchAll(/<script\b(?=[^>]*type="text\/x-handlebars-template")[^>]*>([\s\S]*?)<\/script>/g), match => {
    const openingTag = match[0].slice(0, match[0].indexOf(">"));
    return [openingTag.match(/\bid="([^"]+)"/)[1], match[1]];
  })
);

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
    renderTemplate: (id, data) => JSON.stringify({ id, data }),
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
  const facts = JSON.parse(elements.get("#building-details-facts").innerHTML);
  const metrics = JSON.parse(elements.get("#building-details-metrics").innerHTML);
  const impacts = JSON.parse(elements.get("#building-details-impacts").innerHTML);

  assert.equal(elements.get("#building-details-name").textContent, "Home");
  assert.equal(elements.get("#building-details-category").textContent, "Housing");
  assert.match(elements.get("#building-details-location").textContent, /3, 4/);
  assert.ok(facts.data.facts.some(fact => fact.label === "Energy cost" && fact.value === "2"));
  assert.deepEqual(Array.from(metrics.data.metrics, metric => [metric.label, metric.value]), [
    ["Population", "128"], ["Happiness", "73"], ["Wealth", "64"], ["Wellbeing", "81"]
  ]);
  assert.deepEqual(Array.from(impacts.data.impacts, impact => [impact.label, impact.value]), [
    ["Wellbeing", "-1"], ["Wealth", "+4"], ["Happiness", "0"]
  ]);
  assert.equal(facts.id, "building-details-facts-template");
  assert.equal(metrics.id, "building-details-metrics-template");
  assert.equal(impacts.id, "building-details-impacts-template");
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
  const metrics = JSON.parse(elements.get("#building-details-metrics").innerHTML);
  assert.equal(metrics.data.metrics[0].value, "256");
});

test("building activities and sourced history use escaped templates and hide when absent", () => {
  const { context, elements } = harness();
  context.BUILDING_DEFINITIONS.home.activities = ["Read <books>"];
  context.BUILDING_DEFINITIONS.home.history = [{ date: "1900", description: "<Opened>", source: "<Archive>" }];
  context.renderBuildingDetails("home", 0, 0, null);
  const activities = JSON.parse(elements.get("#building-details-activities").innerHTML);
  const history = JSON.parse(elements.get("#building-details-history").innerHTML);
  assert.equal(elements.get("#building-details-activities-section").hidden, false);
  assert.deepEqual(activities.data.activities, ["Read <books>"]);
  assert.deepEqual(history.data.history, [{ date: "1900", description: "<Opened>", source: "<Archive>" }]);
  assert.match(templates.get("building-details-activities-template"), /{{this}}/);
  assert.match(templates.get("building-details-history-template"), /{{description}}/);
  assert.doesNotMatch(templates.get("building-details-history-template"), /{{{[\s\S]*?}}}/);
  context.BUILDING_DEFINITIONS.home.activities = [];
  context.BUILDING_DEFINITIONS.home.history = [];
  context.renderBuildingDetails("home", 0, 0, null);
  assert.equal(elements.get("#building-details-activities-section").hidden, true);
  assert.equal(elements.get("#building-details-history-section").hidden, true);
});
