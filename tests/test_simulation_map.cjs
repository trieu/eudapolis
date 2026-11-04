const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const readPublicFile = file => readFileSync(path.join(__dirname, "../public", file), "utf8");
const source = readPublicFile("simulation-map.js")
  .replace("export function effectiveSimulationInputs", "function effectiveSimulationInputs")
  .replace("export class SimulationMapOverlay", "class SimulationMapOverlay")
  .concat("\nglobalThis.effectiveSimulationInputs = effectiveSimulationInputs;\n" +
    "globalThis.SimulationMapOverlay = SimulationMapOverlay;");

function createHarness() {
  const elements = new Map();
  const element = () => ({
    textContent: "",
    value: "",
    min: "",
    max: "",
    disabled: false,
    hidden: false,
    style: {},
    attributes: {},
    listeners: {},
    focus() { this.focused = true; },
    addEventListener(name, handler) { this.listeners[name] = handler; },
    setAttribute(name, value) { this.attributes[name] = value; },
    querySelector(selector) {
      if (selector !== "span") return null;
      this.bar ??= { style: {} };
      return this.bar;
    },
  });
  const selectors = [
    "[data-simulation-map-year]",
    "[data-simulation-map-close]",
    "[data-simulation-map-slider]",
    "[data-simulation-map-weather]",
    "[data-simulation-map-weather-context]",
    "[data-simulation-map-weather-meter]",
    "[data-simulation-map-population]",
    "[data-simulation-map-population-context]",
    "[data-simulation-map-population-meter]",
    "[data-simulation-map-economy]",
    "[data-simulation-map-economy-context]",
    "[data-simulation-map-economy-meter]",
  ];
  selectors.forEach(selector => elements.set(selector, element()));
  const root = {
    hidden: true,
    querySelector: selector => elements.get(selector) ?? null,
  };
  const openButton = element();
  openButton.hidden = true;
  const changes = [];
  const context = {
    translate: (key, values = {}) => ({
      simulationYear: `Year ${values.year}`,
      simulationMapWeatherYear: `Weather: year ${values.year}`,
      simulationMapWeatherYears: `Weather: years ${values.years}`,
      simulationMapWeatherLatest: `Latest: year ${values.year}`,
      simulationMapGrowth: `Growth ${values.growth}%`,
      simulationMapRecession: `Recession ${values.severity}/100, year ${values.year}`,
      simulationMapPopulationPeak: `${values.percentage}% of peak`,
      simulationInputsUnavailable: "Inputs unavailable",
    })[key] ?? key,
    formatNumber: value => String(Math.round(value * 100) / 100),
    onIndexChange: index => changes.push(index),
  };
  vm.createContext(context);
  vm.runInContext(source, context);
  const overlay = new context.SimulationMapOverlay({ root, openButton, ...context });
  return { context, overlay, root, openButton, elements, changes };
}

const timeline = [
  { yr: 10, pop: 100, we: 82 },
  { yr: 20, pop: 125, we: 67 },
];
const deterministicInputs = {
  engine_type: "deterministic",
  demographics: { growth_per_decade: 0.06 },
  economics: { recession_severity: 30 },
  weather: { weather_type: "river_flood", severity: 45 },
  recession_year: 50,
  weather_year: 40,
};

test("effective inputs select fixed values for deterministic simulations", () => {
  const { context } = createHarness();
  assert.deepEqual(
    JSON.parse(JSON.stringify(context.effectiveSimulationInputs(deterministicInputs, null, 10))),
    { growth: 0.06, recession: 30, weatherSeverity: 45 }
  );
});

test("effective inputs select the matching hybrid forecast decade", () => {
  const { context } = createHarness();
  const forecast = {
    steps: [{
      year: 20,
      growth_per_decade: { p50: 0.08 },
      recession_severity: { p50: 55 },
      weather_severity: { p50: 65 },
    }],
  };
  assert.deepEqual(
    JSON.parse(JSON.stringify(context.effectiveSimulationInputs(
      { ...deterministicInputs, engine_type: "hybrid" }, forecast, 20
    ))),
    { growth: 0.08, recession: 55, weatherSeverity: 65 }
  );
  assert.throws(
    () => context.effectiveSimulationInputs({ ...deterministicInputs, engine_type: "hybrid" }, forecast, 10),
    /Invalid effective simulation inputs/
  );
});

test("effective inputs select a five-year forecast stage", () => {
  const { context } = createHarness();
  const forecast = { steps: [{
    year: 5, growth_per_decade: { p50: 0.04 },
    recession_severity: { p50: 31 }, weather_severity: { p50: 42 },
  }] };
  assert.deepEqual(JSON.parse(JSON.stringify(context.effectiveSimulationInputs(
    { ...deterministicInputs, engine_type: "hybrid" }, forecast, 5
  ))), { growth: 0.04, recession: 31, weatherSeverity: 42 });
});

test("map overlay renders synchronized city-wide indicators and timeline controls", () => {
  const { overlay, root, openButton, elements, changes } = createHarness();
  const slider = elements.get("[data-simulation-map-slider]");
  assert.equal(slider.disabled, true);
  overlay.setTimeline(timeline, deterministicInputs, null, { selectedIndex: 0, playing: true });

  assert.equal(root.hidden, false);
  assert.equal(openButton.hidden, true);
  assert.equal(elements.get("[data-simulation-map-year]").textContent, "Year 10");
  assert.equal(slider.attributes["aria-valuetext"], "Year 10");
  assert.equal(elements.get("[data-simulation-map-weather]").textContent, "river flood · 45/100");
  assert.equal(elements.get("[data-simulation-map-population]").textContent, "100");
  assert.equal(elements.get("[data-simulation-map-economy]").textContent, "82/100");
  assert.equal(elements.get("[data-simulation-map-population-meter]").bar.style.width, "80%");
  assert.equal(slider.disabled, true);
  assert.deepEqual(changes, [0]);

  overlay.setPlaying(false);
  assert.equal(slider.disabled, false);
  slider.value = "1";
  slider.listeners.input();
  assert.equal(elements.get("[data-simulation-map-year]").textContent, "Year 20");
  assert.equal(slider.attributes["aria-valuetext"], "Year 20");
  assert.equal(elements.get("[data-simulation-map-population-meter]").bar.style.width, "100%");
  assert.deepEqual(changes, [0, 1]);
});

test("map overlay hides when cleared and rejects malformed timelines", () => {
  const { overlay, root, openButton, elements } = createHarness();
  overlay.setTimeline(timeline, deterministicInputs, null);
  overlay.clear();
  assert.equal(root.hidden, true);
  assert.equal(openButton.hidden, true);
  assert.equal(elements.get("[data-simulation-map-slider]").disabled, true);
  assert.equal(elements.get("[data-simulation-map-slider]").max, "0");
  assert.equal(elements.get("[data-simulation-map-year]").textContent, "");
  assert.equal(elements.get("[data-simulation-map-weather]").textContent, "");
  assert.equal(
    elements.get("[data-simulation-map-weather-meter]").attributes["aria-valuetext"],
    ""
  );
  assert.throws(() => overlay.setTimeline([], deterministicInputs, null), /Invalid simulation timeline/);
  assert.throws(() => overlay.setTimeline(null, deterministicInputs, null), /Invalid simulation timeline/);
});

test("map overlay displays all planned weather years", () => {
  const { overlay, elements } = createHarness();
  overlay.setTimeline(timeline, {
    ...deterministicInputs, weather_year: 12, weather_years: [12, 23, 53],
  }, null);
  assert.equal(
    elements.get("[data-simulation-map-weather-context]").textContent,
    "Weather: years 12, 23, 53"
  );
});

test("map overlay shows the latest actual weather type and severity", () => {
  const { overlay, elements } = createHarness();
  const states = [
    { ...timeline[0], events: [{ type: "weather", event_year: 8,
      weather: { weather_type: "heatwave", severity: 55 } }] },
    { ...timeline[1], events: [{ type: "weather", event_year: 17,
      weather: { weather_type: "drought", severity: 70 } }] },
  ];
  overlay.setTimeline(states, deterministicInputs, null, { selectedIndex: 1 });
  assert.equal(elements.get("[data-simulation-map-weather]").textContent, "drought · 70/100");
  assert.equal(elements.get("[data-simulation-map-weather-context]").textContent, "Latest: year 17");
});

test("map overlay close and reopen buttons preserve the selected run", () => {
  const { overlay, root, openButton, elements } = createHarness();
  overlay.setTimeline(timeline, deterministicInputs, null, { selectedIndex: 1 });
  assert.equal(elements.get("[data-simulation-map-year]").textContent, "Year 20");
  assert.equal(root.hidden, false);
  assert.equal(openButton.hidden, true);

  elements.get("[data-simulation-map-close]").listeners.click();
  assert.equal(root.hidden, true);
  assert.equal(openButton.hidden, false);
  assert.equal(openButton.focused, true);
  assert.equal(overlay.timeline, timeline);
  assert.equal(overlay.index, 1);

  openButton.listeners.click();
  assert.equal(root.hidden, false);
  assert.equal(openButton.hidden, true);
  assert.equal(elements.get("[data-simulation-map-close]").focused, true);
  assert.equal(elements.get("[data-simulation-map-year]").textContent, "Year 20");
});

test("map overlay rejects unusable inputs without replacing the active run", () => {
  const { overlay, root, elements, changes } = createHarness();
  overlay.setTimeline(timeline, deterministicInputs, null, { selectedIndex: 0 });

  assert.throws(() => overlay.setTimeline(timeline, {
    ...deterministicInputs,
    weather: { weather_type: "river_flood", severity: Number.NaN },
  }, null), /Invalid simulation inputs/);
  assert.equal(root.hidden, false);
  assert.equal(overlay.timeline, timeline);
  assert.equal(overlay.index, 0);
  assert.equal(elements.get("[data-simulation-map-year]").textContent, "Year 10");
  assert.deepEqual(changes, [0]);
});

test("map overlay has a responsive touch target and announces the selected year", () => {
  const markup = readPublicFile("index.html");
  const styles = readPublicFile("app.css");

  assert.match(markup, /<output[^>]*data-simulation-map-year[^>]*aria-live="polite"/);
  assert.match(markup, /data-simulation-map-close[^>]*aria-label="Close simulation indicators"/);
  assert.match(markup, /id="simulation-map-reopen"[^>]*aria-label="Show simulation indicators"/);
  assert.match(markup, /data-simulation-map-slider[^>]*aria-valuetext="" disabled/);
  assert.match(styles, /@media \(max-width: 767px\)[\s\S]*?\.simulation-map-overlay[\s\S]*?bottom: 0\.5rem/);
  assert.match(styles, /\.simulation-map-overlay input\[type="range"\]\s*\{[^}]*min-height: 44px/s);
});
