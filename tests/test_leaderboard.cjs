const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const source = readFileSync(path.join(__dirname, "../public/app.js"), "utf8");
const html = readFileSync(path.join(__dirname, "../public/index.html"), "utf8");
const functions = source.slice(source.indexOf("    async function refreshLeaderboard("), source.indexOf("    async function refreshProfile("));

test("sharing explanation is a closed, localized native disclosure", () => {
  const sharing = html.match(/<div id="leaderboard-sharing"[\s\S]*?<\/details>/)?.[0];
  assert.ok(sharing);
  assert.match(sharing, /<label><input id="leaderboard-share-toggle" type="checkbox">/);
  assert.match(sharing, /<details class="leaderboard-sharing-details">/);
  assert.match(sharing, /<summary data-i18n="leaderboardShareDetails">/);
  assert.match(sharing, /<p data-i18n="leaderboardShareHelp">/);
  for (const language of ["en", "vi"]) {
    const locale = JSON.parse(readFileSync(path.join(__dirname, `../data/locales/${language}.json`), "utf8"));
    assert.ok(locale.ui.leaderboardShareDetails);
    assert.ok(locale.ui.leaderboardShareHelp);
  }
});

function harness() {
  const elements = new Map();
  function element(tag = "div") {
    return {
      tag, children: [], attributes: {}, textContent: "", innerHTML: "", hidden: false,
      append(...children) { this.children.push(...children); },
      replaceChildren() { this.children = []; this.textContent = ""; },
      setAttribute(key, value) { this.attributes[key] = value; },
      addEventListener(event, callback) { this[event] = callback; },
      showModal() { this.open = true; },
      close() { this.open = false; }
    };
  }
  const $ = selector => {
    if (!elements.has(selector)) elements.set(selector, element());
    const target = elements.get(selector);
    return {
      0: target,
      prop(name, value) { target[name] = value; return this; },
      text(value) { target.textContent = value; return this; }
    };
  };
  const requests = [];
  const state = {
    $, document: { createElement: element }, console,
    currentLocale: () => ({}), profileState: { authenticated: true },
    leaderboardPage: 1, leaderboardPages: 1, leaderboardRequest: 0, leaderboardResultRequest: 0,
    translate: (key, values = {}) => `${key}${values.name ? `:${values.name}` : ""}`,
    historyDate: value => value,
    BUILDING_DEFINITIONS: { home: { name: "Home", icon: "🏠" } },
    metricMarkup: () => "<safe-metrics>",
    accountRequest: async url => {
      requests.push(url);
      if (url.startsWith("/api/leaderboard?")) return {
        total_ranked: 2, total_profiles: 2, page: 1, page_size: 10, sharing_enabled: false,
        players: [{ name: "<Alice>", score: 90, result_id: "run-id", is_you: false },
          { name: "Bob", score: 10, result_id: null, is_you: true }]
      };
      return {
        name: "<Alice>", created_at: "2026-01-01", score: 45, outcome: "fragile",
        final: { yr: 50, pop: 3, wb: 1, we: 2, ha: 3, R: 4 },
        buildings: [{ type: "home", count: 2 }]
      };
    }
  };
  vm.createContext(state);
  vm.runInContext(`${functions}\nglobalThis.refreshLeaderboard = refreshLeaderboard;`, state);
  return { state, elements, requests };
}

test("leaderboard names open consented latest results or an explanatory private state", async () => {
  const { state, elements, requests } = harness();
  await state.refreshLeaderboard();
  const rows = elements.get("#lb").children;
  assert.equal(rows.length, 2);
  assert.equal(rows[0].children[1].tag, "button");
  assert.equal(rows[0].children[1].textContent, "<Alice>");
  assert.equal(rows[0].children[3].className, "bi bi-bar-chart-line text-slate-400");
  assert.equal(rows[1].children[3].className, "bi bi-lock text-slate-400");
  await rows[0].children[1].click();
  assert.equal(elements.get("#leaderboard-result-dialog").open, true);
  const content = elements.get("#leaderboard-result-content");
  assert.equal(content.children[0].children[0].textContent, "<Alice>");
  const building = content.children[3].children[1].children[0];
  assert.equal(building.children[0].textContent, "🏠");
  assert.equal(building.children[0].attributes["aria-hidden"], "true");
  assert.equal(building.children[1].textContent, "Home");
  assert.equal(building.children[2].textContent, "× 2");
  await rows[1].children[1].click();
  assert.equal(elements.get("#leaderboard-result-status").textContent, "leaderboardPrivate");
  assert.equal(content.children.length, 0);
  assert.deepEqual(requests, ["/api/leaderboard?page=1", "/api/leaderboard/results/run-id"]);
});
