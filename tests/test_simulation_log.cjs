const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const appSource = readFileSync(path.join(__dirname, "../public/app.js"), "utf8");
const indexSource = readFileSync(path.join(__dirname, "../public/index.html"), "utf8");
const scenarioNameStart = appSource.indexOf("    function localizedSimulationScenarioName(name)");
const scenarioNameEnd = appSource.indexOf("    function renderSimulationInputs(", scenarioNameStart);
const scenarioNameCode = appSource.slice(
  scenarioNameStart,
  scenarioNameEnd
);
const eventDescriptionCode = appSource.slice(
  appSource.indexOf("    function getSimulationEventDescription(state)"),
  appSource.indexOf("    let simulationLogLayout =")
);
const logCode = appSource.slice(
  appSource.indexOf("    let simulationLogLayout ="),
  appSource.indexOf("    function renderSimulationLog(")
);
const template = indexSource.match(
  /<script id="simulation-log-template" type="text\/x-handlebars-template">([\s\S]*?)<\/script>/
)?.[1];
const templates = Object.fromEntries(
  ["simulation-log", "simulation-metric", "simulation-summary", "simulation-inputs"].map(id => [
    id,
    indexSource.match(new RegExp(
      `<script id="${id}-template" type="text/x-handlebars-template">([\\s\\S]*?)</script>`
    ))?.[1],
  ])
);

function createHarness() {
  const state = {
    window: {
      Handlebars: {
        compile(source) {
          assert.ok(Object.values(templates).some(item => item?.trim() === source.trim()));
          return data => JSON.stringify(data);
        },
      },
    },
    document: {
      getElementById: id => {
        const source = templates[id.replace("-template", "")];
        return source ? { textContent: source } : null;
      },
    },
    currentLanguage: () => "en",
    translate: (key, values = {}) => ({
      simulationYear: `Year ${values.year}`,
      simulationLogTitle: "Progress by stage",
      simulationLogSubtitle: "(100-year simulation)",
      simulationLogViewLabel: "Simulation log view",
      simulationLogCards: "Cards",
      simulationLogTimeline: "Timeline",
      people: "people",
      weakest: "Weakest:",
      wellbeing: "Wellbeing",
      wealth: "Wealth",
      happiness: "Happiness",
      resilience: "Resilience",
      cityCollapsed: "The city collapsed.",
    })[key] ?? key,
    getSimulationEventDescription: state => state.eventDescription,
  };
  vm.createContext(state);
  vm.runInContext(
    `const Handlebars = window.Handlebars;\n${scenarioNameCode}\n${eventDescriptionCode}\n${logCode}`,
    state
  );
  return state;
}

test("simulation log template provides the card layout and accessible view controls", () => {
  assert.ok(template);
  assert.match(template, /md:grid-cols-2/);
  assert.match(template, /data-simulation-log-layout="cards"/);
  assert.match(template, /data-simulation-log-layout="timeline"/);
  assert.match(template, /role="listitem"/);
  assert.doesNotMatch(template, /\{\{\{/);
});

test("historical economic scenarios are described without a duplicate recession", () => {
  const state = {
    currentLanguage: () => "en",
    translate: (key, values = {}) => key === "historicalScenarioEvent"
      ? `${key}:${values.name || ""}` : key,
  };
  vm.createContext(state);
  vm.runInContext(`${scenarioNameCode}\n${eventDescriptionCode}`, state);

  assert.equal(state.getSimulationEventDescription({
    events: [{
      type: "historical",
      outcome: "historical_event_active",
      historical_event: { name: "economic_boom" },
    }],
  }), "historicalScenarioEvent:Economic Boom");
});

test("weather events between checkpoints show their actual year", () => {
  const state = {
    translate: (key, values = {}) => key === "weatherEventDated"
      ? `${values.year}:${values.event}`
      : key,
  };
  vm.createContext(state);
  vm.runInContext(eventDescriptionCode, state);
  assert.equal(state.getSimulationEventDescription({
    yr: 20,
    events: [{ type: "weather", event_year: 12, weather: { weather_type: "river_flood" } }],
  }), "12:weatherEvent");
});

test("simulation log maps events and scores into localized card data", () => {
  const state = createHarness();
  state.timeline = [
    { yr: 10, pop: 1234, eventDescription: "No major shock.", w: ["wellbeing", 56], wb: 56, we: 59, ha: 78, R: 96 },
    { yr: 40, pop: 13, eventType: "weather", eventOutcome: "protective_infrastructure_reduced_impact",
      events: [{ type: "weather", weather: {
        weather_type: "severe_thunderstorm", effective_impacts: { wellbeing: -8 },
      } }],
      eventDescription: "Weather scenario.", w: ["wealth", 53], wb: 56, we: 53, ha: 78, R: 68 },
    { yr: 50, pop: 13, eventType: "unrest", eventOutcome: "unrest_after_low_happiness",
      events: [{ type: "unrest", outcome: "unrest_after_low_happiness" }],
      eventDescription: "Unrest test.", w: ["wellbeing", 19], wb: 19, we: 53, ha: 78, R: 28 },
    { yr: 80, pop: 16, dead: 80, eventDescription: "No major shock.", w: ["wealth", 46], wb: 56, we: 46, ha: 78, R: 0 },
  ];

  const cards = JSON.parse(vm.runInContext(
    "simulationLogMarkup(timeline, { showHeader: true })",
    state
  ));
  assert.equal(cards.title, "Progress by stage");
  assert.equal(cards.showHeader, true);
  assert.equal(cards.isCards, true);
  assert.deepEqual(cards.entries.map(entry => entry.icon), [
    "bi-tree-fill",
    "bi-cloud-lightning-rain-fill",
    "bi-megaphone-fill",
    "bi-flag-fill",
  ]);
  assert.equal(cards.entries[0].year, "Year 10");
  assert.equal(cards.entries[0].metrics.length, 4);
  assert.equal(cards.entries[1].metrics[0].changeText, "0");
  assert.equal(cards.entries[1].metrics[1].changeText, "-6");
  assert.equal(cards.entries[3].eventDescription, "The city collapsed.");

  vm.runInContext('simulationLogLayout = "timeline"', state);
  const timeline = JSON.parse(vm.runInContext(
    "simulationLogMarkup([], { showHeader: true })",
    state
  ));
  assert.equal(timeline.isTimeline, true);
  assert.equal(timeline.isCards, false);
});

test("each overlapping weather, economic and demographic event has its own icon", () => {
  const state = createHarness();
  state.timeline = [{
    yr: 20, pop: 100, w: ["wealth", 50], wb: 70, we: 50, ha: 65, R: 80,
    events: [
      { type: "weather", event_year: 12, weather: { weather_type: "heatwave", severity: 25.6 } },
      { type: "historical", historical_event: { event_id: "economic:crisis", name: "crisis" } },
      { type: "historical", historical_event: { event_id: "demographic:aging", name: "aging" } },
    ],
  }];
  const cards = JSON.parse(vm.runInContext("simulationLogMarkup(timeline)", state));
  assert.deepEqual(cards.entries[0].eventDetails.map(event => event.icon), [
    "bi-thermometer-sun", "bi-graph-up-arrow", "bi-people-fill",
  ]);
  assert.equal(cards.entries[0].eventDetails.length, 3);
  assert.match(template, /{{#each eventDetails}}/);
  assert.match(template, /{{changeLabel}}/);
});

test("a calm society checkpoint is not styled as unrest", () => {
  const state = createHarness();
  const details = state.simulationEventDetails({
    events: [{ type: "unrest", outcome: "city_remained_calm" }],
  });
  assert.equal(details[0].icon, "bi-emoji-smile-fill");
  assert.match(details[0].tone, /emerald/);
});
