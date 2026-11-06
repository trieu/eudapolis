const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const root = path.join(__dirname, "..");
const source = readFileSync(path.join(root, "public/admin.js"), "utf8");
const html = readFileSync(path.join(root, "public/admin.html"), "utf8");
const templateSources = new Map(
  Array.from(html.matchAll(/<script\b(?=[^>]*type="text\/x-handlebars-template")[^>]*>([\s\S]*?)<\/script>/g), match => {
    const openingTag = match[0].slice(0, match[0].indexOf(">"));
    const id = openingTag.match(/\bid="([^"]+)"/)?.[1];
    assert.ok(id, "every Handlebars template must have an ID");
    return [id, match[1].trim()];
  })
);
const helperCode = source.slice(
  source.indexOf("    function buildingImpactMarkup("),
  source.indexOf("    async function apiRequest(")
);
const rendererCode = source.slice(
  source.indexOf("    function renderBuildings("),
  source.indexOf("    async function loadBuildings(")
);

function createHarness() {
  const elements = new Map();
  function element(selector) {
    if (!elements.has(selector)) {
      elements.set(selector, { value: "", innerHTML: "", textContent: "", props: {} });
    }
    return elements.get(selector);
  }
  function $(selector) {
    const target = element(selector);
    return {
      val(value) {
        if (arguments.length === 0) return target.value;
        target.value = value;
        return this;
      },
      html(value) {
        target.innerHTML = value;
        return this;
      },
      text(value) {
        target.textContent = value;
        return this;
      },
      prop(name, value) {
        target.props[name] = value;
        return this;
      },
    };
  }
  class SafeString {
    constructor(value) {
      this.value = value;
    }
    toString() {
      return this.value;
    }
  }
  const state = {
    $,
    Handlebars: { SafeString },
    renderTemplate: (templateId, data = {}) => JSON.stringify({ templateId, data }),
    buildingsById: new Map(),
    buildingLanguages: new Set(),
    tableAction: (type, id) => `<button data-action="${type}" data-id="${id}">${type}</button>`,
  };
  vm.createContext(state);
  vm.runInContext(`let buildingPages = 1;\n${helperCode}\n${rendererCode}`, state);
  return { state, element };
}

test("building impact view data is rendered through the escaped Handlebars template", () => {
  const { state } = createHarness();
  const result = JSON.parse(String(state.buildingImpactMarkup({
    wellbeing: 1.234,
    wealth: -2,
    happiness: 0,
    "<script>": "<img>",
  })));

  assert.equal(result.templateId, "admin-template-building-impact");
  assert.deepEqual(result.data.scores, [
    { metric: "wellbeing", label: "Wellbeing", style: "building-impact-wellbeing", icon: "bi-heart-pulse", value: "+1.23" },
    { metric: "wealth", label: "Wealth", style: "building-impact-wealth", icon: "bi-graph-up-arrow", value: "-2" },
    { metric: "happiness", label: "Happiness", style: "building-impact-happiness", icon: "bi-emoji-smile", value: "0" },
    { metric: "<script>", label: "<Script>", style: "building-impact-default", icon: "bi-bar-chart", value: "\"<img>\"" },
  ]);
  assert.match(templateSources.get("admin-template-building-impact"), /title="{{metric}}"/);
  assert.match(templateSources.get("admin-template-building-impact"), /{{label}}/);
  assert.match(templateSources.get("admin-template-building-impact"), /bi {{icon}}/);
  assert.match(templateSources.get("admin-template-building-impact"), /{{value}}/);
  assert.doesNotMatch(templateSources.get("admin-template-building-impact"), /{{{(?:metric|label|value)}}}/);
  assert.match(String(state.buildingImpactMarkup({})), /admin-template-building-impact/);
});

test("building rows pass catalog values and Handlebars-rendered markup to the table template", () => {
  const { state, element } = createHarness();
  state.renderBuildings({
    total: 1,
    page: 1,
    pages: 1,
    page_size: 12,
    category_purpose_codes: ["housing", "green_space"],
    items: [{
      key: "community-library",
      name: "<Library>",
      language_json: { en: { name: "<Library>" } },
      purpose: "Learning",
      creator_type: "human",
      impact_scores: { wellbeing: 1 },
    }],
  });

  const rendered = JSON.parse(element("#buildingsTableBody").innerHTML);
  const item = rendered.data.items[0];
  assert.equal(rendered.templateId, "admin-template-buildings-table");
  assert.equal(item.name, "<Library>");
  assert.equal(item.key, "community-library");
  assert.equal(item.purpose, "Learning");
  assert.equal(JSON.parse(item.languageMarkup).templateId, "admin-template-language-badge");
  assert.equal(JSON.parse(item.editAction.value).data.id, "community-library");
  assert.equal(JSON.parse(item.categoryMarkup.value).templateId, "admin-template-building-category");
  assert.equal(JSON.parse(item.creatorMarkup.value).templateId, "admin-template-creator-badge");
  assert.equal(JSON.parse(item.impactMarkup.value).templateId, "admin-template-building-impact");
  assert.match(templateSources.get("admin-template-buildings-table"), /title="{{name}}"/);
  assert.match(templateSources.get("admin-template-buildings-table"), /{{{languageMarkup}}}/);
  assert.match(templateSources.get("admin-template-buildings-table"), /{{{categoryMarkup}}}/);
  assert.match(templateSources.get("admin-template-buildings-table"), /{{{creatorMarkup}}}/);
  assert.match(templateSources.get("admin-template-buildings-table"), /{{{impactMarkup}}}/);
  assert.match(element("#buildingResultsInfo").textContent, /1 building entry in the catalog/);
  assert.equal(element("#buildingClearFilters").props.hidden, true);
  assert.equal(state.buildingsById.size, 1);
});

test("empty filtered results retain language choices and provide recovery guidance", () => {
  const { state, element } = createHarness();
  state.renderBuildings({
    total: 2,
    page: 1,
    pages: 1,
    page_size: 12,
    category_purpose_codes: ["housing", "green_space"],
    items: [{ key: "one", language_json: { en: { name: "One" } } }, { key: "two", language_json: { vi: { name: "Hai" } } }],
  });
  element("#buildingLanguageFilter").value = "en";
  element("#buildingCreatorFilter").value = "ai";
  state.renderBuildings({ total: 0, page: 1, pages: 1, page_size: 12, items: [], category_purpose_codes: ["housing", "green_space"] });

  const rows = JSON.parse(element("#buildingsTableBody").innerHTML);
  const languages = JSON.parse(element("#buildingLanguageFilter").innerHTML);
  assert.equal(rows.templateId, "admin-template-buildings-table");
  assert.equal(rows.data.hasActiveFilters, true);
  assert.deepEqual(languages.data.languages, ["en", "vi"]);
  assert.equal(element("#buildingLanguageFilter").value, "en");
  assert.equal(element("#buildingClearFilters").props.hidden, false);
  assert.match(templateSources.get("admin-template-buildings-table"), /No buildings match these filters/);
  assert.match(element("#buildingResultsInfo").textContent, /0 building entries match your filters/);
});

test("category purpose selector uses canonical codes even when the filter has no matches", () => {
  const { state, element } = createHarness();
  const categoryCodes = ["housing", "industry_logistics", "green_space"];
  state.renderBuildings({ total: 1, page: 1, pages: 1, page_size: 12, items: [{ key: "one", language_json: { en: { name: "One" } } }], category_purpose_codes: categoryCodes });
  element("#buildingCategoryPurposeCodeFilter").value = "industry_logistics";
  state.renderBuildings({ total: 0, page: 1, pages: 1, page_size: 12, items: [], category_purpose_codes: categoryCodes });

  const options = JSON.parse(element("#buildingCategoryPurposeCodeFilter").innerHTML);
  const rows = JSON.parse(element("#buildingsTableBody").innerHTML);
  assert.deepEqual(options.data.categoryCodes, categoryCodes);
  assert.equal(element("#buildingCategoryPurposeCodeFilter").value, "industry_logistics");
  assert.equal(rows.data.hasActiveFilters, true);
  assert.match(templateSources.get("admin-template-category-purpose-code-options"), /{{#each categoryCodes}}/);
});

test("empty catalog action and all dynamic HTML sinks use Handlebars templates", () => {
  const { state, element } = createHarness();
  state.renderBuildings({ total: 0, page: 1, pages: 1, page_size: 12, items: [], category_purpose_codes: ["housing"] });

  const rendered = JSON.parse(element("#buildingsTableBody").innerHTML);
  assert.equal(rendered.data.hasActiveFilters, false);
  assert.match(templateSources.get("admin-template-buildings-table"), /data-open-modal="buildingModal"/);
  assert.match(html, /src="https:\/\/cdn\.jsdelivr\.net\/npm\/handlebars@4\.7\.8\/dist\/handlebars\.min\.js" defer><\/script>/);
  assert.match(html, /<caption class="sr-only">City building catalog/);
  assert.match(html, /scope="col">Impact scores/);

  const htmlSinks = source.split("\n").filter(line => /\.html\(/.test(line));
  assert.ok(htmlSinks.length > 0);
  assert.ok(htmlSinks.every(line => /\.html\(renderTemplate\(/.test(line)));
  assert.doesNotMatch(source, /escapeHTML/);
});

test("building pagination reports total results and disables navigation at page boundaries", () => {
  const { state, element } = createHarness();
  state.renderBuildings({
    total: 25,
    page: 2,
    pages: 3,
    page_size: 12,
    items: [{ key: "thirteen", language_json: { en: { name: "Thirteen" } } }],
    category_purpose_codes: ["housing"],
  });

  assert.equal(element("#buildingPaginationInfo").textContent, "Page 2 of 3 · 25 building entries");
  assert.equal(element("#buildingPrevious").props.disabled, false);
  assert.equal(element("#buildingNext").props.disabled, false);
  assert.equal(vm.runInContext("buildingPages", state), 3);

  state.renderBuildings({
    total: 25,
    page: 1,
    pages: 3,
    page_size: 12,
    items: [],
    category_purpose_codes: ["housing"],
  });
  assert.equal(element("#buildingPrevious").props.disabled, true);
  assert.equal(element("#buildingNext").props.disabled, false);

  state.renderBuildings({
    total: 25,
    page: 3,
    pages: 3,
    page_size: 12,
    items: [],
    category_purpose_codes: ["housing"],
  });
  assert.equal(element("#buildingPrevious").props.disabled, false);
  assert.equal(element("#buildingNext").props.disabled, true);
  assert.match(source, /const buildingPageSize = 12/);
  assert.match(source, /page_size: String\(buildingPageSize\)/);
  assert.match(source, /\$\('#buildingPrevious'\)\.on\('click'/);
  assert.match(source, /\$\('#buildingNext'\)\.on\('click'/);
  assert.match(html, /id="buildingPaginationInfo"/);
});

test("impact metrics receive distinct visual classes and category code has a larger code treatment", () => {
  const { state } = createHarness();
  const impact = JSON.parse(String(state.buildingImpactMarkup({
    wellbeing: 25,
    wealth: 0,
    happiness: 30,
  })));
  const category = JSON.parse(String(state.buildingCategoryMarkup("green_space")));

  assert.deepEqual(impact.data.scores.map(score => score.style), [
    "building-impact-wellbeing",
    "building-impact-wealth",
    "building-impact-happiness",
  ]);
  assert.deepEqual(impact.data.scores.map(score => score.icon), [
    "bi-heart-pulse",
    "bi-graph-up-arrow",
    "bi-emoji-smile",
  ]);
  assert.equal(category.templateId, "admin-template-building-category");
  assert.match(templateSources.get("admin-template-building-impact"), /building-impact-value/);
  assert.match(templateSources.get("admin-template-building-impact"), /building-impact-heading/);
  assert.match(templateSources.get("admin-template-building-category"), /building-category-code/);
});
