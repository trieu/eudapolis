const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const source = readFileSync(path.join(__dirname, "../public/app.js"), "utf8");
const indexSource = readFileSync(path.join(__dirname, "../public/index.html"), "utf8");
const start = source.indexOf("    function renderCityStats()");
const end = source.indexOf("    function lessonUnlockData(", start);
const renderCode = `${source.slice(start, end)}\nglobalThis.renderCityStats = renderCityStats;`;
const cityStatsTemplate = indexSource.match(
  /<script id="city-stats-template" type="text\/x-handlebars-template">([\s\S]*?)<\/script>/
)?.[1];

function renderCityStats(cityMetrics) {
  let markup = "";
  let templateCall;
  const context = {
    cityMetrics,
    currentLanguage: () => "en",
    translate: key => key,
    renderTemplate: (id, data) => {
      templateCall = { id, data: JSON.parse(JSON.stringify(data)) };
      return "rendered city stats";
    },
    $: () => ({ html: value => { markup = value; } })
  };
  vm.createContext(context);
  vm.runInContext(renderCode, context);
  context.renderCityStats();
  return { markup, templateCall };
}

test("city health indicators render through an accessible Handlebars template", () => {
  const { markup, templateCall } = renderCityStats({
    wb: 72, we: 64, ha: 81, pop: 1234,
    housing: { housing_occupancy_rate: 0.95, average_people_per_occupied_home: 3.4 }
  });
  const { data } = templateCall;

  assert.equal(templateCall.id, "city-stats-template");
  assert.equal(markup, "rendered city stats");
  assert.deepEqual(data.scores, [
    { name: "wellbeing", color: "#14b8a6", icon: "bi-heart-pulse-fill", available: true, score: 72, displayValue: "72" },
    { name: "wealth", color: "#f59e0b", icon: "bi-coin", available: true, score: 64, displayValue: "64" },
    { name: "happiness", color: "#ec4899", icon: "bi-emoji-smile-fill", available: true, score: 81, displayValue: "81" }
  ]);
  assert.deepEqual(data.housing, { occupancy: "95%", peoplePerOccupiedHome: "3.4 peoplePerOccupiedHome" });
  assert.equal(data.housingOccupancyLabel, "housingOccupancy");
  assert.equal(data.population, "1,234");
  assert.equal(data.populationLabel, "population");

  assert.ok(cityStatsTemplate);
  assert.match(cityStatsTemplate, /{{#each scores}}/);
  assert.match(cityStatsTemplate, /role="meter" aria-label="{{name}}" aria-valuemin="0" aria-valuemax="100" aria-valuenow="{{score}}"/);
  assert.match(cityStatsTemplate, /aria-hidden="true"/);
  assert.match(cityStatsTemplate, /{{housing\.occupancy}}/);
  assert.match(cityStatsTemplate, /{{population}}/);
  assert.doesNotMatch(cityStatsTemplate, /{{{[\s\S]*?}}}/);
});

test("city health indicators reflow supporting stats and keep goals visible on mobile", () => {
  const styles = readFileSync(path.join(__dirname, "../public/app.css"), "utf8");
  assert.match(styles, /\.city-health-scores\s*\{[^}]*grid-template-columns:\s*repeat\(3,\s*minmax\(0,\s*1fr\)\)/s);
  assert.match(styles, /\.city-health-details\s*\{[^}]*grid-template-columns:\s*repeat\(2,\s*minmax\(0,\s*1fr\)\)/s);
  assert.match(styles, /@media \(max-width: 767px\)[\s\S]*?\.city-health-details\s*\{\s*grid-template-columns:\s*repeat\(2,\s*minmax\(0,\s*1fr\)\)/);
  assert.match(styles, /@media \(max-width: 380px\)[\s\S]*?\.city-health-details\s*\{\s*grid-template-columns:\s*repeat\(2,\s*minmax\(0,\s*1fr\)\)/);
  assert.match(styles, /@media \(max-width: 380px\)[\s\S]*?\.city-health-detail-icon\s*\{\s*display:\s*none/);
  assert.match(styles, /\.city-health-score \.city-health-metric-icon\s*\{\s*display:\s*none/);
  assert.match(styles, /@media \(min-width: 768px\) and \(max-width: 1279px\)[\s\S]*?\.city-health-score-heading\s*\{[^}]*flex-direction:\s*column/);
  assert.match(styles, /\.city-health-target\s*\{[^}]*text-align:\s*left/s);
  assert.doesNotMatch(styles, /\.city-overview \[data-i18n="target"\]\s*\{\s*display:\s*none/);
  assert.match(styles, /\.city-overview > \.stat-card:not\(\.energy-card\)\s*\{[^}]*min-height:\s*11rem/s);
});

test("city health progress bars clamp scores and handle unavailable values", () => {
  const { templateCall } = renderCityStats({ wb: -8, we: 108, ha: null });
  const { data } = templateCall;

  assert.deepEqual(data.scores.map(({ available, score, displayValue }) => ({ available, score, displayValue })), [
    { available: true, score: 0, displayValue: "0" },
    { available: true, score: 100, displayValue: "100" },
    { available: false, score: 0, displayValue: "—" }
  ]);
  assert.equal(data.housing, null);
  assert.equal(data.population, "—");
});

test("mobile dashboard stacks both overview cards and keeps the energy shortcut reachable", () => {
  const markup = readFileSync(path.join(__dirname, "../public/index.html"), "utf8");
  const styles = readFileSync(path.join(__dirname, "../public/app.css"), "utf8");
  const balanceStart = markup.indexOf('<div class="energy-card-balance">');
  const balanceEnd = markup.indexOf("</div>", balanceStart);
  const shortcutStart = markup.indexOf('class="energy-shortcut"');
  const overviewRule = styles.match(/@media \(max-width: 767px\)[\s\S]*?\.city-overview \{([^}]*)\}/)?.[1];

  assert.ok(balanceStart >= 0);
  assert.ok(shortcutStart > balanceEnd);
  assert.match(overviewRule, /grid-template-columns:\s*minmax\(0,\s*1fr\)/);
  const shortcutMarkup = markup.slice(shortcutStart, markup.indexOf("</a>", shortcutStart));
  assert.match(shortcutMarkup, /href="#learning-section"/);
  assert.match(shortcutMarkup, /bi bi-plus-lg/);
  assert.doesNotMatch(shortcutMarkup, /data-i18n="lowEnergyGoToLessons"/);
  const balanceRule = styles.match(/\.energy-card-balance \{([^}]*)\}/g)?.at(-1);
  const shortcutRule = styles.match(/\.energy-shortcut \{([^}]*)\}/g)?.at(-1);
  const cardRule = styles.match(/\.city-overview \.energy-card \{([^}]*)\}/)?.[1];

  assert.ok(cardRule);
  assert.ok(balanceRule);
  assert.ok(shortcutRule);
  assert.match(cardRule, /align-items:\s*stretch/);
  assert.match(cardRule, /display:\s*grid/);
  assert.match(cardRule, /min-height:\s*8rem/);
  assert.match(balanceRule, /justify-content:\s*flex-end/);
  assert.match(balanceRule, /align-items:\s*flex-start/);
  assert.match(balanceRule, /padding:\s*0/);
  assert.match(shortcutRule, /position:\s*static/);
  assert.match(shortcutRule, /width:\s*2\.65rem/);
  assert.match(shortcutRule, /grid-column:\s*2/);
  assert.match(styles, /url\("\.\.\/media\/eudapolis\.jpeg"\)/);
  assert.match(styles, /\.energy-card-hint\s*\{\s*display:\s*block/);
});
