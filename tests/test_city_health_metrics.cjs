const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const source = readFileSync(path.join(__dirname, "../public/app.js"), "utf8");
const start = source.indexOf("    function renderCityStats()");
const end = source.indexOf("    function lessonUnlockMarkup(", start);
const renderCode = `${source.slice(start, end)}\nglobalThis.renderCityStats = renderCityStats;`;

test("city health indicators include decorative icons for all four metrics", () => {
  let markup = "";
  const context = {
    cityMetrics: { wb: 72, we: 64, ha: 81, pop: 1234 },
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
    ["bi-emoji-smile-fill", "happiness"],
    ["bi-people-fill", "population"]
  ]) {
    assert.match(markup, new RegExp(`<i class="bi ${icon} city-health-metric-icon"[^>]*aria-hidden="true"></i>${label}`));
  }
  assert.match(markup, /1,234/);
});

test("mobile population indicator is centered and matches the other metric typography", () => {
  const styles = readFileSync(path.join(__dirname, "../public/app.css"), "utf8");
  const populationRule = styles.match(/\.city-overview #st > div:last-child \{([^}]*)\}/)?.[1];
  const populationLabelRule = styles.match(/\.city-overview #st > div:last-child span \{([^}]*)\}/)?.[1];
  const populationValueRule = styles.match(/\.city-overview #st > div:last-child b \{([^}]*)\}/)?.[1];

  assert.ok(populationRule);
  assert.match(populationRule, /justify-content:\s*center/);
  assert.match(populationLabelRule, /font-size:\s*0\.59rem/);
  assert.match(populationValueRule, /font-size:\s*1\.15rem/);
});

test("mobile energy balance centers the number above a compact learning shortcut", () => {
  const markup = readFileSync(path.join(__dirname, "../public/index.html"), "utf8");
  const styles = readFileSync(path.join(__dirname, "../public/app.css"), "utf8");
  const balanceStart = markup.indexOf('<div class="energy-card-balance">');
  const balanceEnd = markup.indexOf("</div>", balanceStart);
  const shortcutStart = markup.indexOf('class="energy-shortcut"');

  assert.ok(balanceStart >= 0);
  assert.ok(shortcutStart > balanceEnd);
  const shortcutMarkup = markup.slice(shortcutStart, markup.indexOf("</a>", shortcutStart));
  assert.match(shortcutMarkup, /bi bi-plus-lg/);
  assert.doesNotMatch(shortcutMarkup, /data-i18n="lowEnergyGoToLessons"/);
  const balanceRule = styles.match(/\.energy-card-balance \{([^}]*)\}/g)?.at(-1);
  const shortcutRule = styles.match(/\.energy-shortcut \{([^}]*)\}/g)?.at(-1);
  const cardRule = styles.match(/\.city-overview \.energy-card \{([^}]*)\}/)?.[1];

  assert.ok(cardRule);
  assert.ok(balanceRule);
  assert.ok(shortcutRule);
  assert.match(cardRule, /align-items:\s*stretch/);
  assert.match(cardRule, /min-height:\s*9\.5rem/);
  assert.match(balanceRule, /justify-content:\s*center/);
  assert.match(balanceRule, /padding:\s*0/);
  assert.match(shortcutRule, /position:\s*static/);
  assert.match(shortcutRule, /width:\s*70%/);
  assert.match(shortcutRule, /margin:\s*0 auto/);
  assert.match(styles, /background:\s*linear-gradient\(135deg/);
  assert.match(styles, /#f59e0b 0%.*#f5a293 55%/i);
  assert.match(styles, /font-size:\s*1\.45rem/);
});
