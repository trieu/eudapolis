const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const source = readFileSync(path.join(__dirname, "../public/app.js"), "utf8");
const start = source.indexOf("    function renderCityStats()");
const end = source.indexOf("    function lessonUnlockMarkup(", start);
const renderCode = `${source.slice(start, end)}\nglobalThis.renderCityStats = renderCityStats;`;

test("city health scores use accessible meters and supporting indicators have clear labels", () => {
  let markup = "";
  const context = {
    cityMetrics: {
      wb: 72, we: 64, ha: 81, pop: 1234,
      housing: { housing_occupancy_rate: 0.95, average_people_per_occupied_home: 3.4 }
    },
    currentLanguage: () => "en",
    translate: key => key,
    escapeHTML: value => String(value),
    $: () => ({ html: value => { markup = value; } })
  };
  vm.createContext(context);
  vm.runInContext(renderCode, context);
  context.renderCityStats();

  for (const [icon, label] of [
    ["bi-heart-pulse-fill", "wellbeing"],
    ["bi-coin", "wealth"],
    ["bi-emoji-smile-fill", "happiness"]
  ]) {
    assert.match(markup, new RegExp(`<i class="bi ${icon} city-health-metric-icon"[^>]*aria-hidden="true"></i>${label}`));
  }
  assert.match(markup, /<div class="city-health-scores">/);
  assert.match(markup, /role="meter" aria-label="wellbeing" aria-valuemin="0" aria-valuemax="100" aria-valuenow="72"/);
  assert.match(markup, /<i class="bi bi-house-fill city-health-detail-icon" aria-hidden="true"><\/i>.*housingOccupancy/s);
  assert.match(markup, /<i class="bi bi-people-fill city-health-detail-icon" aria-hidden="true"><\/i>.*population/s);
  assert.match(markup, /<b>95%<\/b>/);
  assert.match(markup, /1,234/);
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
  let markup = "";
  const context = {
    cityMetrics: { wb: -8, we: 108, ha: null },
    currentLanguage: () => "en",
    translate: key => key,
    escapeHTML: value => String(value),
    $: () => ({ html: value => { markup = value; } })
  };
  vm.createContext(context);
  vm.runInContext(renderCode, context);
  context.renderCityStats();

  assert.match(markup, /aria-valuenow="0"><span style="width:0%"><\/span>/);
  assert.match(markup, /aria-valuenow="100"><span style="width:100%"><\/span>/);
  assert.match(markup, /city-health-score-value">0<\/b>/);
  assert.match(markup, /city-health-score-value">100<\/b>/);
  assert.match(markup, /class="city-health-track" aria-hidden="true"><span style="width:0%"><\/span>/);
  assert.match(markup, /city-health-score-value">—<\/b>/);
  assert.match(markup, /city-health-detail-value"><b>—<\/b>/);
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
