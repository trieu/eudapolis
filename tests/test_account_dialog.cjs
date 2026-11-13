const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const root = path.join(__dirname, "..");
const source = readFileSync(path.join(root, "public/app.js"), "utf8");
const html = readFileSync(path.join(root, "public/index.html"), "utf8");
const rendererCode = source.slice(
  source.indexOf("    function renderProfilePerformance()"),
  source.indexOf("    async function loadProfileArchives()")
);
const template = html.match(
  /<script id="profile-performance-template" type="text\/x-handlebars-template">([\s\S]*?)<\/script>/
)?.[1];

function renderPerformance(profileState, language = "en") {
  const locale = JSON.parse(readFileSync(path.join(root, `data/locales/${language}.json`), "utf8")).ui;
  let templateCall;
  const context = {
    profileState,
    currentLanguage: () => language,
    translate: key => locale[key] ?? key,
    renderTemplate: (id, data) => {
      templateCall = { id, data: JSON.parse(JSON.stringify(data)) };
      return "rendered performance summary";
    },
    $: selector => ({
      html: value => {
        assert.equal(selector, "#profile-performance");
        assert.equal(value, "rendered performance summary");
      }
    })
  };
  vm.createContext(context);
  vm.runInContext(`${rendererCode}\nglobalThis.renderProfilePerformance = renderProfilePerformance;`, context);
  context.renderProfilePerformance();
  return templateCall;
}

test("account dialog shows a localized game performance summary above profile details", () => {
  const call = renderPerformance({ run_count: 12, best_score: 87 });
  const summaryPosition = html.indexOf('id="profile-performance"');
  const detailsPosition = html.indexOf('id="profile-details"');

  assert.equal(call.id, "profile-performance-template");
  assert.deepEqual(call.data, {
    title: "Game performance",
    runsLabel: "Simulations",
    runs: "12",
    bestLabel: "Best score",
    bestScore: "87"
  });
  assert.ok(summaryPosition >= 0 && summaryPosition < detailsPosition);
  assert.ok(template);
  assert.match(template, /aria-labelledby="profile-performance-title"/);
  assert.match(template, /bi bi-bar-chart-fill" aria-hidden="true"/);
  assert.match(template, /bi bi-trophy-fill" aria-hidden="true"/);
  assert.doesNotMatch(template, /{{{[\s\S]*?}}}/);
  assert.match(source, /renderProfilePerformance\(\);\s*const profileRoleKeys/);
  assert.match(source, /\$\("#profile-performance"\)\.prop\("hidden", mode !== "profile"\)/);
});

test("account performance summary formats zero runs and missing scores", () => {
  const call = renderPerformance({ run_count: 0, best_score: null });
  assert.equal(call.data.runs, "0");
  assert.equal(call.data.bestScore, "Not available");
});

test("game performance summary title exists in every supported locale", () => {
  for (const language of ["en", "vi"]) {
    const locale = JSON.parse(readFileSync(path.join(root, `data/locales/${language}.json`), "utf8"));
    assert.ok(locale.ui.profilePerformance);
  }
});
