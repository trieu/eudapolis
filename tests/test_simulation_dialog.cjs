const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const { createJQueryMock } = require("./dom_jquery_mock.cjs");

const source = readFileSync(path.join(__dirname, "../public/app.js"), "utf8");
const indexSource = readFileSync(path.join(__dirname, "../public/index.html"), "utf8");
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
const metricsCode = source.slice(
  source.indexOf("    function metricMarkup(state)"),
  source.indexOf("    function renderSimulationSummary()")
);
const summaryCode = source.slice(
  source.indexOf("    function renderSimulationSummary()"),
  source.indexOf("    async function historyJSON(")
);
const metricTemplate = indexSource.match(
  /<script id="simulation-metric-template" type="text\/x-handlebars-template">([\s\S]*?)<\/script>/
)?.[1];
const summaryTemplate = indexSource.match(
  /<script id="simulation-summary-template" type="text\/x-handlebars-template">([\s\S]*?)<\/script>/
)?.[1];

function createHarness({ residences = 1, result, error } = {}) {
  const chartInstances = [];
  class FakeChart {
    constructor(canvas, config) {
      this.canvas = canvas;
      this.config = config;
      this.data = config.data;
      this.options = config.options;
      this.updates = [];
      chartInstances.push(this);
    }

    update(mode) {
      this.updates.push(mode);
    }
  }
  const elements = new Map();
  function element(id) {
    if (!elements.has(id)) elements.set(id, { hidden: false, disabled: false, textContent: "", innerHTML: "" });
    return elements.get(id);
  }
  const chart = element("tl");
  chart.clientWidth = 320;
  const dialog = element("simulation-dialog");
  dialog.open = false;
  dialog.showModal = () => { dialog.open = true; };
  element("sm").hidden = true;
  const state = {
    $: createJQueryMock(element),
    window: { devicePixelRatio: 2, Chart: FakeChart },
    document: { body: { classList: { add() {} } } },
    translate: (key, values) => values ? `${key}:${values.error || values.year || values.index || values.score}` : key,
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
  return { state, element, chart, dialog, chartInstances };
}

test("Chart.js line chart has localized metrics, a goal guide, and responsive updates", () => {
  const { state, chart, chartInstances } = createHarness();
  state.TL = [{ yr: 10, wb: 50, we: 60, ha: 70, R: 80, w: ["wb", 50], eventType: "flood" }];
  state.drawSimulationChart(1);
  assert.equal(chartInstances.length, 1);
  const instance = chartInstances[0];
  assert.equal(instance.config.type, "line");
  assert.equal(instance.options.responsive, true);
  assert.equal(instance.options.maintainAspectRatio, false);
  assert.deepEqual(Array.from(instance.data.datasets, dataset => dataset.label), [
    "wellbeing", "wealth", "happiness", "resilience",
  ]);
  assert.deepEqual(Array.from(instance.data.datasets[0].data, point => [point.x, point.y]), [[10, 50]]);
  assert.equal(instance.options.scales.x.min, 0);
  assert.equal(instance.options.scales.x.max, 100);
  assert.equal(instance.options.scales.y.max, 100);
  assert.deepEqual(Array.from(instance.data.datasets[3].borderDash), [6, 4]);
  assert.equal(instance.data.datasets[0].pointRadius({ dataIndex: 0 }), 4);
  assert.equal(instance.data.datasets[1].pointRadius({ dataIndex: 0 }), 0);

  const guidePlugin = instance.config.plugins.find(plugin => plugin.id === "simulation-guides");
  const drawCalls = [];
  const context = {
    save() {}, restore() {}, beginPath() {}, setLineDash() {}, stroke() {},
    moveTo: (...args) => drawCalls.push(["moveTo", ...args]),
    lineTo: (...args) => drawCalls.push(["lineTo", ...args]),
    fillRect: (...args) => drawCalls.push(["fillRect", ...args]),
    fillText: (...args) => drawCalls.push(["fillText", ...args]),
  };
  guidePlugin.beforeDatasetsDraw({
    ctx: context,
    chartArea: { left: 0, right: 100, top: 0, bottom: 100 },
    scales: {
      x: { getPixelForValue: value => value },
      y: { getPixelForValue: value => 100 - value },
    },
    $simulationTimeline: state.TL,
  });
  assert.ok(drawCalls.some(call => call[0] === "fillRect" && call[1] === 5 && call[3] === 10));
  assert.ok(drawCalls.some(call => call[0] === "fillText" && call[1] === "chartGoal"));

  chart.clientWidth = 800;
  state.drawSimulationChart(1);
  assert.equal(chartInstances.length, 1);
  assert.equal(instance.updates.at(-1), "none");
});

test("final metrics render as accessible, color-coded dashboard cards", () => {
  const { state } = createHarness();
  state.simulationMetricTemplate = data => JSON.stringify(data);
  vm.runInContext(metricsCode, state);

  const { metrics } = JSON.parse(state.metricMarkup({ wb: 56, we: 59, ha: 78, R: 96 }));
  assert.deepEqual(Array.from(metrics, metric => metric.tone), ["teal", "amber", "pink", "indigo"]);
  assert.deepEqual(Array.from(metrics, metric => metric.icon), [
    "bi-heart-pulse-fill", "bi-coin", "bi-emoji-smile-fill", "bi-shield-check",
  ]);
  assert.deepEqual(Array.from(metrics, metric => metric.progress), [56, 59, 78, 96]);
  assert.throws(
    () => state.metricMarkup({ wb: 101, we: 59, ha: 78, R: 96 }),
    /Invalid wellbeing simulation score: 101/
  );
  assert.match(metricTemplate, /role="progressbar"/);
  assert.match(metricTemplate, /{{label}}/);
  assert.doesNotMatch(metricTemplate, /\{\{\{/);
});

test("summary template presents outcomes, scores, failures, and next-step guidance", () => {
  const { state, element } = createHarness();
  state.simulationMetricTemplate = data => JSON.stringify(data);
  state.simulationSummaryTemplate = data => JSON.stringify(data);
  vm.runInContext(metricsCode + summaryCode, state);

  state.TL = [{ dead: 0, w: ["wealth", 42], wb: 58, we: 42, ha: 70, R: 63 }];
  state.simulationSummary = { score: 61, outcome: "fragile" };
  state.renderSimulationSummary();
  let summary = JSON.parse(element("rs").innerHTML);
  assert.equal(summary.outcomeLabel, "outcomeFragile");
  assert.equal(summary.tone, "amber");
  assert.equal(summary.score, 61);
  assert.equal(summary.adviceLabel, "simulationNextStep");
  assert.equal(summary.adviceText, "adviceWealth");
  assert.equal(summary.adviceHint, "simulationAdvice");

  state.TL = [{ dead: 50, w: ["wellbeing", 18], wb: 18, we: 53, ha: 78, R: 0 }];
  state.simulationSummary = { score: 24, outcome: "collapsed" };
  state.renderSimulationSummary();
  summary = JSON.parse(element("rs").innerHTML);
  assert.equal(summary.tone, "rose");
  assert.equal(summary.icon, "bi-flag-fill");
  assert.equal(summary.headline, "collapseAt:50");
  assert.equal(summary.failedText, "failedFirst:wellbeing");

  state.TL = [{ dead: 0, w: ["wellbeing", 82], wb: 82, we: 77, ha: 79, R: 85 }];
  state.simulationSummary = { score: 82, outcome: "flourishing" };
  state.renderSimulationSummary();
  summary = JSON.parse(element("rs").innerHTML);
  assert.equal(summary.tone, "emerald");
  assert.equal(summary.adviceText, "");

  assert.match(summaryTemplate, /simulation-summary-score/);
  assert.match(summaryTemplate, /{{#if adviceText}}/);
  assert.doesNotMatch(summaryTemplate, /\{\{\{/);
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
  const { state, element, dialog, chart, chartInstances } = createHarness({
    result: { timeline: [{ yr: 10, wb: 50, we: 60, ha: 70, R: 80, dead: 0 }], summary: { score: 50 } },
  });
  state.lastRunId = "run-1";
  chart.clientWidth = 0;
  await state.restoreLastRun();
  assert.equal(dialog.open, false);
  assert.equal(element("simulation-results-open").hidden, false);
  assert.equal(chartInstances.length, 0);
  chart.clientWidth = 320;
  state.openSimulationResults();
  assert.equal(chartInstances.length, 1);
  assert.equal(dialog.open, true);
});
