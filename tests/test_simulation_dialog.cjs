const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const { createJQueryMock } = require("./dom_jquery_mock.cjs");

const source = readFileSync(path.join(__dirname, "../public/app.js"), "utf8");
const chartCode = source.slice(
  source.indexOf("    let simulationChartPointCount = 0;"),
  source.indexOf("    function getSimulationEventDescription")
);
const simulationCode = source.slice(
  source.indexOf("    async function startCitySimulation()"),
  source.indexOf("    function completeCitySimulation()")
);
const restoreCode = source.slice(
  source.indexOf("    async function restoreLastRun()"),
  source.indexOf("    async function loadGameProgress(")
);

function createHarness({ residences = 1, result, error } = {}) {
  const calls = [];
  const context2d = {};
  for (const method of ["setTransform", "clearRect", "beginPath", "moveTo", "lineTo", "stroke", "fillText", "setLineDash"]) {
    context2d[method] = (...args) => calls.push([method, ...args]);
  }
  const elements = new Map();
  function element(id) {
    if (!elements.has(id)) elements.set(id, { hidden: false, disabled: false, textContent: "", innerHTML: "" });
    return elements.get(id);
  }
  const chart = element("tl");
  chart.clientWidth = 320;
  chart.getContext = () => context2d;
  const dialog = element("simulation-dialog");
  dialog.open = false;
  dialog.showModal = () => { dialog.open = true; };
  element("sm").hidden = true;
  const state = {
    $: createJQueryMock(element),
    window: { devicePixelRatio: 2 },
    document: { body: { classList: { add() {} } } },
    translate: (key, values) => values ? `${key}:${values.error || values.year}` : key,
    TL: [], simulationSummary: null, hasCompletedSimulation: false, run: false,
    stress: 0, collapsed: 0, lastRunId: null, simulationAttemptCount: 0, previousSimulationScore: null,
    energy: 6, done: {}, countResidences: () => residences,
    trackEvent() {}, setStatusMessage() {}, lockAccountActions() {},
    cityInput: () => ({}), postCity: async () => {
      if (error) throw error;
      return result;
    },
    analytics: { setAttemptNo() {} }, getCitySnapshot: () => ({}),
    scheduleProgressSave() {}, renderSimulationLog() {}, renderSimulationSummary() {},
    historyJSON: async () => result,
    setInterval: callback => { state.tick = callback; return 1; },
    clearInterval() {}, completeCitySimulation: () => { state.completed = true; },
    console: { error() {} },
  };
  vm.createContext(state);
  vm.runInContext(chartCode + simulationCode + restoreCode, state);
  return { state, element, chart, dialog, calls };
}

test("chart uses dialog width and device pixel ratio, including after resize", () => {
  const { state, chart, calls } = createHarness();
  state.TL = [{ wb: 50, we: 60, ha: 70, R: 80 }];
  state.drawSimulationChart(1);
  assert.equal(chart.width, 640);
  assert.equal(chart.height, 400);
  assert.ok(calls.some(call => call[0] === "setTransform" && call[1] === 2));
  chart.clientWidth = 800;
  state.drawSimulationChart(1);
  assert.equal(chart.width, 1600);
  assert.equal(chart.height, 640);
});

test("a valid simulation opens the dialog, reports progress, and can be reopened", async () => {
  const timeline = [{ yr: 10, wb: 50, we: 60, ha: 70, R: 80 }];
  const { state, element, dialog } = createHarness({
    result: { timeline, summary: { score: 50 }, run_id: "run-1", initial_metrics: {} },
  });
  await state.startCitySimulation();
  assert.equal(dialog.open, true);
  assert.equal(element("sm").hidden, false);
  assert.equal(element("simulation-results-open").hidden, false);
  assert.equal(element("simulation-dialog-status").textContent, "simulationRunning");
  dialog.open = false;
  state.openSimulationResults();
  assert.equal(dialog.open, true);
  state.tick();
  assert.equal(element("simulation-dialog-status").textContent, "currentYear:10");
  assert.equal(state.completed, true);
});

test("blocked and failed simulations surface their errors", async () => {
  const blocked = createHarness({ residences: 0 });
  await blocked.state.startCitySimulation();
  assert.equal(blocked.dialog.open, false);
  assert.equal(blocked.element("simulation-status").textContent, "simulationBlocked");
  const failed = createHarness({ error: new Error("offline") });
  await failed.state.startCitySimulation();
  assert.equal(failed.dialog.open, true);
  assert.equal(failed.element("simulation-dialog-status").textContent, "simulationError:offline");
  assert.equal(failed.state.run, false);
  assert.equal(failed.element("fin").disabled, false);
});

test("a restored run is available without opening the dialog automatically", async () => {
  const { state, element, dialog, chart } = createHarness({
    result: { timeline: [{ yr: 10, wb: 50, we: 60, ha: 70, R: 80, dead: 0 }], summary: { score: 50 } },
  });
  state.lastRunId = "run-1";
  chart.clientWidth = 0;
  await state.restoreLastRun();
  assert.equal(dialog.open, false);
  assert.equal(element("simulation-results-open").hidden, false);
  chart.clientWidth = 320;
  state.openSimulationResults();
  assert.equal(chart.width, 640);
  assert.equal(dialog.open, true);
});
