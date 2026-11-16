const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const { createJQueryMock } = require("./helpers/dom_jquery_mock.cjs");

const source = readFileSync(path.join(__dirname, "../public/app.js"), "utf8");
const simulationMapSource = readFileSync(path.join(__dirname, "../public/simulation-map.js"), "utf8")
  .replace("export function effectiveSimulationInputs", "function effectiveSimulationInputs")
  .replace("export class SimulationMapOverlay", "class SimulationMapOverlay");
const indexSource = readFileSync(path.join(__dirname, "../public/index.html"), "utf8");
const stylesheetSource = readFileSync(path.join(__dirname, "../public/app.css"), "utf8");
const englishLocale = JSON.parse(readFileSync(path.join(__dirname, "../data/locales/en.json"), "utf8"));
const vietnameseLocale = JSON.parse(readFileSync(path.join(__dirname, "../data/locales/vi.json"), "utf8"));
const demographicSeed = JSON.parse(readFileSync(path.join(__dirname, "../data/seed/demographics.json"), "utf8"));
const economicSeed = JSON.parse(readFileSync(path.join(__dirname, "../data/seed/economics.json"), "utf8"));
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
const historyDetailCode = source.slice(
  source.indexOf("    async function loadHistoryDetail("),
  source.indexOf("    async function startCitySimulation()")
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
const inputsTemplate = indexSource.match(
  /<script id="simulation-inputs-template" type="text\/x-handlebars-template">([\s\S]*?)<\/script>/
)?.[1];

function createHarness({ residences = 1, result, error } = {}) {
  const chartInstances = [];
  function createNode() {
    return {
      className: "",
      textContent: "",
      style: {},
      children: [],
      append(...children) { this.children.push(...children); },
      setAttribute() {},
    };
  }
  const tooltipElement = {
    hidden: true,
    style: {},
    offsetWidth: 180,
    offsetHeight: 88,
    children: [],
    append(...children) { this.children.push(...children); },
    replaceChildren(...children) { this.children = children; },
  };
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
    if (!elements.has(id)) {
      elements.set(id, {
        hidden: false, disabled: false, textContent: "", innerHTML: "", dataset: {},
        children: [],
        replaceChildren(...children) { this.children = children; this.innerHTML = ""; },
        details: { open: false, querySelector() { return null; } },
        querySelector(selector) { return selector === "details" ? this.details : null; }
      });
    }
    return elements.get(id);
  }
  const chart = element("tl");
  chart.clientWidth = 320;
  chart.offsetLeft = 0;
  chart.offsetTop = 0;
  chart.parentElement = {
    clientWidth: 320,
    clientHeight: 340,
    querySelector: selector => selector === ".simulation-chart-tooltip" ? tooltipElement : null,
  };
  const dialog = element("simulation-dialog");
  dialog.open = false;
  dialog.showModal = () => { dialog.open = true; };
  element("sm").hidden = true;
  class SafeString {
    constructor(value) { this.value = value; }
  }
  const state = {
    $: createJQueryMock(element),
    window: { devicePixelRatio: 2, Chart: FakeChart },
    document: { body: { classList: { add() {} } }, createElement: createNode },
    translate: (key, values) => values
      ? `${key}:${values.error || values.year || values.index || values.score || values.count}`
      : ({ simulationInputHours: "h", simulationInputDays: "d" })[key] || key,
    simulationEventDetails: () => [
      { label: "Weather", icon: "bi-cloud-sun", description: "Cyclone · severity 57/100" },
      { label: "Demographics", icon: "bi-people", tooltipDescription: "Recovery: Great famine" },
    ],
    TL: [], simulationSummary: null, simulationInputs: null, simulationForecast: null, simulationInputYear: null,
    hasCompletedSimulation: false, run: false,
    stress: 0, collapsed: 0, lastRunId: null, simulationAttemptCount: 0, previousSimulationScore: null,
    energy: 6, done: {}, countResidences: () => residences,
    setStatusMessage() {}, lockAccountActions() {},
    cityInput: () => ({}), postCity: async () => {
      if (error) throw error;
      return result;
    },
    analytics: {
      setAttemptNo() {},
      events: new Proxy({}, { get: () => () => {} }),
    },
    getCitySnapshot: () => ({}),
    scheduleProgressSave() {}, renderSimulationLog() {}, renderSimulationSummary() {},
    currentLanguage: () => "en", escapeHTML: value => String(value),
    localizedSimulationScenarioName: value => `scenario:${value}`,
    Handlebars: { SafeString },
    renderTemplate: (id, data) => JSON.stringify({ id, data }),
    simulationInputsTemplate: data => JSON.stringify(data),
    historyJSON: async () => result,
    setInterval: callback => { state.tick = callback; return 1; },
    clearInterval() {}, completeCitySimulation: () => { state.completed = true; },
    console: { error() {} },
  };
  state.simulationMapOverlay = {
    setTimeline(_timeline, _inputs, _forecast, options = {}) {
      if (Number.isInteger(options.selectedIndex)) this.setIndex(options.selectedIndex);
    },
    setIndex(index) {
      const stateAtIndex = state.TL[index];
      if (!stateAtIndex) return;
      state.simulationInputYear = stateAtIndex.yr;
      state.renderSimulationInputs(state.simulationInputs, state.simulationForecast, state.simulationInputYear);
    },
    setPlaying() {},
    clear() {},
  };
  vm.createContext(state);
  vm.runInContext(simulationMapSource + chartCode + simulationCode + restoreCode, state);
  return { state, element, chart, dialog, chartInstances, tooltipElement };
}

test("Chart.js line chart has localized metrics, a goal guide, and responsive updates", () => {
  const { state, chart, chartInstances, tooltipElement } = createHarness();
  state.TL = [{ yr: 10, wb: 50, we: 60, ha: 70, R: 80, w: ["wb", 50], eventType: "weather" }];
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
  assert.equal(instance.options.plugins.tooltip.enabled, false);
  assert.equal(typeof instance.options.plugins.tooltip.external, "function");
  instance.options.plugins.tooltip.external({
    chart: { canvas: chart, $simulationTimeline: state.TL },
    tooltip: {
      opacity: 1,
      title: ["Year 10"],
      dataPoints: [{
        parsed: { x: 10, y: 50 },
        dataset: { label: "Wellbeing", borderColor: "#14b8a6" },
      }],
      labelColors: [{ backgroundColor: "#14b8a6" }],
      caretX: 120,
      caretY: 140,
    },
  });
  assert.equal(tooltipElement.hidden, false);
  assert.equal(tooltipElement.style.left, "120px");
  assert.equal(tooltipElement.children[0].textContent, "Year 10");
  assert.equal(tooltipElement.children[1].children[1].textContent, "Wellbeing");
  assert.equal(tooltipElement.children[1].children[2].textContent, "50");
  assert.equal(tooltipElement.children[1].children[0].style.backgroundColor, "#14b8a6");
  assert.equal(tooltipElement.children[2].textContent, "chartTooltipEvents:2");
  assert.equal(tooltipElement.children[3].children[0].children[1].textContent, "Weather");
  assert.equal(tooltipElement.children[4].children[1].textContent, "Recovery: Great famine");
  tooltipElement.offsetHeight = 420;
  instance.options.plugins.tooltip.external({
    chart: { canvas: chart, $simulationTimeline: state.TL },
    tooltip: {
      opacity: 1,
      title: ["Year 10"],
      dataPoints: [{
        parsed: { x: 10, y: 50 },
        dataset: { label: "Wellbeing", borderColor: "#14b8a6" },
      }],
      labelColors: [{ backgroundColor: "#14b8a6" }],
      caretX: 120,
      caretY: 140,
    },
  });
  assert.equal(tooltipElement.style.top, "8px");
  assert.equal(tooltipElement.style.transform, "translate(-50%, 0)");
  instance.options.plugins.tooltip.external({
    chart: { canvas: chart },
    tooltip: { opacity: 0 },
  });
  assert.equal(tooltipElement.hidden, true);
  assert.match(stylesheetSource, /width:\s*max-content;[\s\S]*?max-width:\s*min\(18rem,\s*calc\(100% - 1rem\)\)/);
  const tooltipStyles = stylesheetSource.match(/\.simulation-chart-tooltip\s*\{([^}]*)\}/)?.[1];
  assert.match(tooltipStyles, /overflow:\s*visible/);
  assert.doesNotMatch(tooltipStyles, /max-height|overflow:\s*auto/);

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
  assert.ok(drawCalls.some(call => call[0] === "fillText" && call[1] === "resilienceGoal"));
  assert.ok(drawCalls.some(call => call[0] === "moveTo" && call[2] === 20));
  assert.ok(drawCalls.some(call => call[0] === "moveTo" && call[2] === 24));

  chart.clientWidth = 800;
  state.drawSimulationChart(1);
  assert.equal(chartInstances.length, 1);
  assert.equal(instance.updates.at(-1), "none");
});

test("simulation input catalog names and values are localized for Vietnamese", () => {
  const { state } = createHarness();
  const translateLocale = (locale, key, values) => {
    const template = locale.ui[key] ?? key;
    return values
      ? template.replace(/\{([^}]+)\}/g, (_match, name) => String(values[name] ?? ""))
      : template;
  };
  state.currentLanguage = () => "vi";
  state.translate = (key, values) => translateLocale(vietnameseLocale, key, values);

  const inputs = {
    engine_type: "deterministic",
    recession_year: 5,
    weather_year: 5,
    weather_years: [5, 10],
    demographics: {
      id: 1, name: "baseline_historical", growth_per_decade: 0.06, people_per_home: 2.6,
      metadata: { data_kind: "historically_informed_synthetic", description: "English description" },
    },
    economics: {
      id: 2, name: "food_security_crisis", recession_severity: 75,
      metadata: { data_kind: "historically_informed_synthetic", description: "English description" },
    },
    weather: {
      id: 3, name: "flash_flood_moderate", weather_type: "flash_flood", severity: 55,
      duration_hours: 4, recovery_days: 14, metadata: { data_kind: "historically_informed_synthetic" },
    },
    demographic_plan: [{ year: 5, profile: { name: "great_famine" } }],
    economic_plan: [{ year: 5, profile: { name: "food_security_crisis" } }],
    weather_plan: [
      { year: 5, profile: { name: "flash_flood_moderate", weather_type: "flash_flood" } },
      { year: 10, profile: { name: "dense_fog_mild", weather_type: "dense_fog" } },
    ],
  };
  const details = JSON.parse(state.simulationInputMarkup(inputs, null, null));
  assert.equal(details.rows[0].name, "Kịch bản dân số cơ sở lịch sử");
  assert.match(details.rows[0].schedule[0].value, /Nạn đói lớn/);
  assert.equal(details.rows[1].name, "Khủng hoảng an ninh lương thực");
  assert.match(details.rows[1].schedule[0].value, /Khủng hoảng an ninh lương thực/);
  assert.equal(details.rows[2].name, "Lũ quét · Trung bình");
  assert.equal(details.rows[2].highlights[1].value, "4 giờ");
  assert.equal(details.rows[2].highlights[2].value, "14 ngày");
  assert.match(details.rows[2].schedule[1].value, /Sương mù dày đặc · Nhẹ/);
  assert.doesNotMatch(JSON.stringify(details), /English description/);
});

test("every seeded demographic and economic scenario has English and Vietnamese labels", () => {
  const names = new Set([
    ...demographicSeed.map(record => record.name),
    ...economicSeed.map(record => record.name),
  ]);
  for (const name of names) {
    const key = `simulationScenario_${name}`;
    assert.ok(englishLocale.ui[key], `English locale missing ${key}`);
    assert.ok(vietnameseLocale.ui[key], `Vietnamese locale missing ${key}`);
  }
  for (const tier of ["minimal", "mild", "moderate", "significant", "severe", "extreme"]) {
    assert.ok(englishLocale.ui[`weatherProfileTier_${tier}`]);
    assert.ok(vietnameseLocale.ui[`weatherProfileTier_${tier}`]);
  }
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
  state.simulationSummary = {
    score: 61, outcome: "fragile", planning_suggestion: "wealth",
    resilience_impacts: [
      { type: "economic", name: "market_shock", year: 5, penalty: 5 },
      { type: "weather", name: "heatwave", year: 10, penalty: 5 },
    ],
  };
  state.renderSimulationSummary();
  let summary = JSON.parse(element("rs").innerHTML);
  assert.equal(summary.outcomeLabel, "outcomeFragile");
  assert.equal(summary.tone, "amber");
  assert.equal(summary.score, 61);
  assert.equal(summary.adviceLabel, "simulationNextStep");
  assert.equal(summary.adviceFocus, "simulationAdviceFocus:wealth");
  assert.equal(summary.adviceIcon, "bi-coin");
  assert.equal(summary.adviceScore, 42);
  assert.equal(summary.adviceText, "adviceWealth");
  assert.equal(summary.adviceHint, "simulationAdvice");
  assert.equal(summary.scoreExplanation, "simulationScoreExplanation");
  assert.equal(summary.impacts.length, 2);
  assert.equal(summary.impacts[0].label, "simulationImpactEconomic");
  assert.equal(summary.impacts[0].detail, "simulationImpactDetail:5");

  state.TL = [{ dead: 0, w: ["wellbeing", 85], wb: 85, we: 88, ha: 84, R: 75 }];
  state.simulationSummary = {
    score: 80, outcome: "fragile", planning_suggestion: "resilience",
  };
  state.renderSimulationSummary();
  summary = JSON.parse(element("rs").innerHTML);
  assert.equal(summary.adviceText, "adviceResilience");
  assert.equal(summary.adviceIcon, "bi-shield-check");
  assert.equal(summary.adviceScore, 75);

  state.TL = [{ dead: 0, w: ["wellbeing", 70], wb: 70, we: 75, ha: 78, R: 20 }];
  state.simulationSummary = {
    score: 50, outcome: "fragile", planning_suggestion: "resilience",
  };
  state.renderSimulationSummary();
  summary = JSON.parse(element("rs").innerHTML);
  assert.equal(summary.adviceFocus, "simulationAdviceFocus:resilience");
  assert.equal(summary.adviceScore, 20);
  assert.equal(summary.adviceText, "adviceResilience");

  state.TL = [{ dead: 50, w: ["wellbeing", 18], wb: 18, we: 53, ha: 78, R: 0 }];
  state.simulationSummary = { score: 24, outcome: "collapsed" };
  state.renderSimulationSummary();
  summary = JSON.parse(element("rs").innerHTML);
  assert.equal(summary.tone, "rose");
  assert.equal(summary.icon, "bi-flag-fill");
  assert.equal(summary.headline, "collapseAt:50");
  assert.equal(summary.failedText, "failedFirst:wellbeing");
  assert.equal(summary.adviceIcon, "bi-heart-pulse-fill");
  assert.equal(summary.adviceScore, 18);
  assert.equal(summary.scoreExplanation, "simulationScoreExplanationCollapsed");

  state.TL = [{ dead: 0, w: ["happiness", 0], wb: 60, we: 62, ha: 0, R: 20 }];
  state.simulationSummary = { score: 30, outcome: "fragile", planning_suggestion: "happiness" };
  state.renderSimulationSummary();
  summary = JSON.parse(element("rs").innerHTML);
  assert.equal(summary.adviceFocus, "simulationAdviceFocus:happiness");
  assert.equal(summary.adviceIcon, "bi-emoji-smile-fill");
  assert.equal(summary.adviceScore, 0);

  state.TL = [{ dead: 0, w: ["wellbeing", 82], wb: 82, we: 77, ha: 79, R: 85 }];
  state.simulationSummary = { score: 82, outcome: "flourishing" };
  state.renderSimulationSummary();
  summary = JSON.parse(element("rs").innerHTML);
  assert.equal(summary.tone, "emerald");
  assert.equal(summary.adviceText, "");
  assert.equal(summary.adviceFocus, "");

  state.simulationSummary = { score: 61, outcome: "fragile", planning_suggestion: "unknown" };
  assert.throws(() => state.renderSimulationSummary(), /Unsupported planning suggestion: unknown/);

  assert.match(summaryTemplate, /simulation-summary-score/);
  assert.match(summaryTemplate, /{{#if adviceText}}/);
  assert.match(summaryTemplate, /{{#each impacts}}/);
  assert.match(summaryTemplate, /{{adviceFocus}}/);
  assert.match(summaryTemplate, /{{adviceScore}} \/ 100/);
  assert.match(summaryTemplate, /bi {{adviceIcon}}" aria-hidden="true"/);
  assert.match(summaryTemplate, /bi-arrow-repeat" aria-hidden="true"/);
  assert.doesNotMatch(summaryTemplate, /\{\{\{/);
  for (const locale of [englishLocale, vietnameseLocale]) {
    for (const key of ["simulationAdviceFocus", "adviceWellbeing", "adviceWealth", "adviceHappiness", "adviceResilience", "simulationAdvice", "simulationImpactTitle", "simulationImpactDetail", "simulationScoreExplanation"]) {
      assert.equal(typeof locale.ui[key], "string");
      assert.ok(locale.ui[key].trim());
    }
    assert.match(locale.ui.simulationAdviceFocus, /\{index\}/);
  }
});

test("a valid simulation opens the dialog, reports progress, and can be reopened", async () => {
  const timeline = [{ yr: 10, wb: 50, we: 60, ha: 70, R: 80 }];
  const inputs = {
    engine_type: "deterministic", recession_year: 30, weather_year: 50,
    demographics: { id: 1, name: "growth", growth_per_decade: .06, people_per_home: 10, metadata: { source: "seed" } },
    economics: { id: 2, name: "economy", recession_severity: 30, metadata: {} },
    weather: { id: 3, name: "river_flood", weather_type: "river_flood", severity: 35,
      duration_hours: 8, recovery_days: 1, metadata: {} },
  };
  const { state, element, dialog } = createHarness({
    result: { timeline, summary: { score: 50 }, run_id: "run-1", initial_metrics: {}, inputs },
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
  assert.equal(element("simulation-inputs").hidden, false);
  const details = JSON.parse(element("simulation-dialog-inputs").innerHTML);
  assert.equal(details.rows[0].name, "Growth");
  assert.equal(details.rows[1].name, "Economy");
  assert.equal(details.rows[2].name, "River Flood");
  assert.match(details.rows[0].summaryValue, /Growth/);
  assert.deepEqual(Array.from(details.rows[0].highlights, item => item.value), ["6%", "10"]);
  assert.deepEqual(Array.from(details.rows[1].highlights, item => item.value), ["30/100", "30"]);
  assert.deepEqual(Array.from(details.rows[2].highlights, item => item.value), [
    "35/100", "8 h", "1 d",
  ]);
  assert.equal(details.rows[2].schedule[0].year, "50");
  assert.equal(details.rows[2].schedule[0].value, "River Flood");
  assert.equal(details.effective, "simulationInputsEffective:10");
  assert.equal(element("simulation-dialog-inputs").details.open, false);
  element("simulation-dialog-inputs").details.open = true;
  state.simulationInputYear = 20;
  state.renderSimulationInputs(state.simulationInputs, state.simulationForecast, state.simulationInputYear);
  assert.equal(element("simulation-dialog-inputs").details.open, true);
  assert.equal(state.completed, true);
});

test("each completed run replaces the displayed simulation inputs", async () => {
  const createInputs = (id, name) => ({
    engine_type: "deterministic", recession_year: 30, weather_year: 50,
    demographics: { id, name, growth_per_decade: .06, people_per_home: 10, metadata: {} },
    economics: { id: id + 1, name: "economy", recession_severity: 30, metadata: {} },
    weather: { id: id + 2, name: "river_flood", weather_type: "river_flood", severity: 35,
      duration_hours: 8, recovery_days: 1, metadata: {} },
  });
  const first = {
    timeline: [{ yr: 10, wb: 50, we: 60, ha: 70, R: 80 }],
    summary: { score: 50 }, run_id: "run-1", initial_metrics: {}, inputs: createInputs(1, "first"),
  };
  const second = {
    timeline: [{ yr: 10, wb: 50, we: 60, ha: 70, R: 80 }],
    summary: { score: 50 }, run_id: "run-2", initial_metrics: {}, inputs: createInputs(4, "second"),
  };
  const { state } = createHarness({ result: first });
  const renderedInputs = [];
  state.renderSimulationInputs = (inputs, _forecast, _year, force) => {
    renderedInputs.push({ inputs, force });
  };
  state.postCity = async () => state.lastRunId === "run-1" ? second : first;

  await state.startCitySimulation();
  state.run = false;
  await state.startCitySimulation();

  assert.equal(state.simulationInputs, second.inputs);
  assert.ok(renderedInputs.some(({ inputs, force }) => inputs === second.inputs && force === true));
});

test("saved-city validation uses localized text and other simulation errors remain visible", async () => {
  const blocked = createHarness({
    residences: 0,
    error: new Error("A residential building is required to run the simulation"),
  });
  await blocked.state.startCitySimulation();
  assert.equal(blocked.dialog.open, true);
  assert.equal(blocked.element("simulation-dialog-status").textContent, "simulationError:simulationBlocked");
  assert.ok(englishLocale.ui.simulationBlocked);
  assert.ok(vietnameseLocale.ui.simulationBlocked);
  assert.notEqual(vietnameseLocale.ui.simulationBlocked, englishLocale.ui.simulationBlocked);
  const failed = createHarness({ error: new Error("offline") });
  await failed.state.startCitySimulation();
  assert.equal(failed.dialog.open, true);
  assert.equal(failed.element("simulation-dialog-status").textContent, "simulationError:offline");
  assert.equal(failed.state.run, false);
  assert.equal(failed.element("fin").disabled, false);
  const incomplete = createHarness({ result: { timeline: [{ yr: 10 }], summary: { score: 0 } } });
  await incomplete.state.startCitySimulation();
  assert.equal(incomplete.element("simulation-status").textContent, "simulationError:Simulation returned incomplete results.");
});

test("input details show selected values and effective hybrid forecasts", () => {
  const { state } = createHarness();
  state.translate = (key, values = {}) => {
    if (/^(simulationScenario_|weatherType_|weatherProfileTier_)/.test(key)) return key;
    return `${key}:${JSON.stringify(values)}`;
  };
  const inputs = {
    engine_type: "hybrid", recession_year: 30, weather_year: 50,
    demographics: { id: 1, name: "decline", growth_per_decade: -.05, people_per_home: 8,
      metadata: { source: "seed", data_kind: "synthetic", description: "<example>" } },
    economics: { id: 2, name: "mild", recession_severity: 15, metadata: {} },
    weather: { id: 3, name: "moderate", weather_type: "heatwave", severity: 45,
      duration_hours: 120, recovery_days: 3, metadata: {} },
  };
  const forecast = { steps: [{ year: 10, growth_per_decade: { p50: -.03 },
    recession_severity: { p50: 18.5 }, weather_severity: { p50: 42.25 } }] };
  const details = JSON.parse(state.simulationInputMarkup(inputs, forecast, 10));
  assert.ok(details.rows[0].highlights.some(item => item.value.includes("-5")));
  assert.equal(details.rows[0].icon, "bi-people-fill");
  assert.equal(details.rows[1].icon, "bi-graph-up-arrow");
  assert.equal(details.rows[2].icon, "bi-clouds-fill");
  assert.equal(details.mode, "simulationInputsHybrid:{}");
  assert.equal(details.caveat, "simulationInputMetadata:{}");
  assert.doesNotMatch(details.caveat, /<example>|seed|synthetic/i);
  assert.ok(details.rows.every(row => !("metadata" in row) && !("explanation" in row)));
  assert.match(details.effective, /"growth":"-3"/);
  assert.match(details.effective, /"recession":"18.5"/);
  assert.match(details.effective, /"weatherSeverity":"42.25"/);
  const recurring = JSON.parse(state.simulationInputMarkup(
    { ...inputs, weather_year: 12, weather_years: [12, 23, 53] }, forecast, 10
  ));
  assert.deepEqual(Array.from(recurring.rows[2].schedule, item => item.year), ["12", "23", "53"]);
  const noWeatherPlan = JSON.parse(state.simulationInputMarkup({
    ...inputs, weather_plan: [], weather_years: [12, 23],
  }, forecast, 10));
  assert.equal(noWeatherPlan.rows[2].scheduleLabel, "simulationInputWeatherYears:{}");
  assert.deepEqual(Array.from(noWeatherPlan.rows[2].schedule, item => item.year), ["12", "23"]);
  const planned = JSON.parse(state.simulationInputMarkup({
    ...inputs, weather_year: 12, weather_years: [12, 23],
    weather_plan: [
      { year: 12, profile: { weather_type: "heatwave" } },
      { year: 23, profile: { weather_type: "drought" } },
    ],
  }, forecast, 10));
  assert.deepEqual(Array.from(planned.rows[2].schedule, item => [item.year, item.value]), [
    ["12", "Heatwave"], ["23", "Drought"],
  ]);
  const scenarios = JSON.parse(state.simulationInputMarkup({
    ...inputs,
    demographic_plan: [{ year: 5, profile: { name: "refugee_influx" } }],
    economic_plan: [{ year: 5, profile: { name: "economic_boom" } }],
  }, forecast, 10));
  assert.deepEqual(Array.from(scenarios.rows[0].schedule, item => [item.year, item.value]), [
    ["5", "Refugee Influx"],
  ]);
  assert.deepEqual(Array.from(scenarios.rows[1].schedule, item => [item.year, item.value]), [
    ["5", "Economic Boom"],
  ]);
  assert.throws(() => state.simulationInputMarkup(
    { ...inputs, weather_years: [12, "23"] }, forecast, 10
  ), /Invalid simulation weather schedule/);
  assert.throws(() => state.simulationInputMarkup(inputs, { steps: [] }, 10), /Invalid effective simulation inputs/);
  assert.match(inputsTemplate, /{{caveat}}/);
  assert.match(inputsTemplate, /{{#if unavailable}}/);
  assert.match(inputsTemplate, /<details class="simulation-inputs-details"/);
  assert.match(inputsTemplate, /<summary class="simulation-inputs-summary"/);
  assert.match(inputsTemplate, /<i class="bi \{\{icon\}\}"/);
  assert.match(inputsTemplate, /simulation-inputs-mode/);
  assert.match(inputsTemplate, /<ul class="simulation-input-values">/);
  assert.match(inputsTemplate, /class="simulation-input-schedule"/);
  assert.doesNotMatch(inputsTemplate, /simulation-input-explanation|simulation-input-metadata/);
  assert.doesNotMatch(inputsTemplate, /\{\{\{/);
  assert.match(stylesheetSource, /\.simulation-inputs-grid\s*\{[^}]*list-style:\s*none/s);
  assert.match(stylesheetSource, /\.simulation-input-schedule\s+summary/);
  assert.match(stylesheetSource, /@container\s+\(max-width:\s*600px\)/);
});

test("unavailable simulation inputs render through the Handlebars template", () => {
  const { state } = createHarness();
  const unavailable = JSON.parse(state.simulationInputMarkup(null, null, null));
  assert.equal(unavailable.unavailable, true);
  assert.equal(unavailable.unavailableMessage, "simulationInputsUnavailable");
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

test("saved inputs are shown in restored and historical run details", async () => {
  const inputs = {
    engine_type: "deterministic", recession_year: 30, weather_year: 50,
    demographics: { id: 1, name: "saved-growth", growth_per_decade: .03, people_per_home: 8, metadata: {} },
    economics: { id: 2, name: "saved-economy", recession_severity: 15, metadata: {} },
    weather: { id: 3, name: "saved-weather", weather_type: "heatwave", severity: 45,
      duration_hours: 120, recovery_days: 3, metadata: {} },
  };
  const result = { timeline: [{ yr: 10, wb: 50, we: 60, ha: 70, R: 80, dead: 0 }],
    summary: { score: 50, outcome: "fragile" }, inputs, forecast: null,
    created_at: "2026-01-01T00:00:00Z", rule_id: 1, rule_version: 1 };
  const { state, element } = createHarness({ result });
  state.lastRunId = "run-1";
  await state.restoreLastRun();
  assert.equal(element("simulation-dialog-inputs").hidden, false);
  assert.equal(JSON.parse(element("simulation-dialog-inputs").innerHTML).rows[0].name, "Saved-Growth");

  element("history-dialog").open = true;
  element("history-detail").scrollIntoView = () => {};
  state.historyRequest = 0;
  state.historyDate = () => "date";
  state.historyOutcome = () => "outcome";
  state.metricMarkup = () => "metrics";
  state.simulationSummaryMarkup = () => "summary";
  state.simulationLogMarkup = () => "timeline";
  vm.runInContext(historyDetailCode, state);
  await state.loadHistoryDetail("run-1");
  assert.equal(element("history-detail").hidden, false);
  assert.match(element("history-detail-content").innerHTML, /Saved-Growth/);
  assert.match(element("history-detail-content").innerHTML, /Saved-Weather/);
});
