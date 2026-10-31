const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const root = path.join(__dirname, "..");
const source = readFileSync(path.join(root, "public/admin.js"), "utf8");
const html = readFileSync(path.join(root, "public/admin.html"), "utf8");
const templates = new Map(
  Array.from(html.matchAll(/<script\b(?=[^>]*type="text\/x-handlebars-template")[^>]*>([\s\S]*?)<\/script>/g), match => {
    const openingTag = match[0].slice(0, match[0].indexOf(">"));
    return [openingTag.match(/\bid="([^"]+)"/)[1], match[1].trim()];
  })
);
const helperCode = source.slice(
  source.indexOf("    function buildingImpactMarkup("),
  source.indexOf("    async function apiRequest(")
);
const queryBuilderCode = source.slice(
  source.indexOf("    function lessonQuery()"),
  source.indexOf("    function renderLessons(")
);
const rendererCode = source.slice(
  source.indexOf("    function renderLessons("),
  source.indexOf("    async function loadLessons(")
);

function createHarness() {
  const elements = new Map();
  function element(selector) {
    if (!elements.has(selector)) {
      elements.set(selector, { value: "", innerHTML: "", textContent: "", props: {}, attrs: {} });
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
      attr(name, value) {
        target.attrs[name] = value;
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
    URLSearchParams,
    renderTemplate: (templateId, data = {}) => JSON.stringify({ templateId, data }),
    lessonsById: new Map(),
    lessonPage: 1,
    lessonPages: 1,
  };
  vm.createContext(state);
  vm.runInContext(`const lessonPageSize = 12;\n${helperCode}\n${queryBuilderCode}\n${rendererCode}`, state);
  return { state, element };
}

test("lesson rows format language, difficulty, and creator as distinct badges", () => {
  const { state, element } = createHarness();
  element("#lessonLanguageFilter").value = "en";
  state.renderLessons({
    items: [{
      id: 1,
      key: "housing-easy-001",
      title: "Homes Near the Town Center",
      language_code: "en",
      difficulty: "easy",
      creator_type: "ai",
      status: "published",
      sort_order: 1,
    }],
    page: 1,
    pages: 1,
    total: 1,
  });

  const rendered = JSON.parse(element("#lessonsTableBody").innerHTML);
  const item = rendered.data.items[0];
  assert.deepEqual(JSON.parse(item.languageMarkup.value), {
    templateId: "admin-template-language-badge",
    data: { code: "EN", name: "English" },
  });
  assert.deepEqual(JSON.parse(item.difficultyMarkup.value), {
    templateId: "admin-template-lesson-difficulty",
    data: { label: "Easy", style: "bg-emerald-50 text-emerald-700 ring-emerald-200" },
  });
  assert.deepEqual(JSON.parse(item.creatorMarkup.value), {
    templateId: "admin-template-creator-badge",
    data: { label: "AI", icon: "bi-stars", style: "bg-violet-50 text-violet-700 ring-violet-200" },
  });
  assert.match(templates.get("admin-template-lessons-table"), /{{{languageMarkup}}}/);
  assert.match(templates.get("admin-template-lessons-table"), /{{{difficultyMarkup}}}/);
  assert.match(templates.get("admin-template-lessons-table"), /{{{creatorMarkup}}}/);
  assert.equal(element("#lessonsTableBody").attrs["aria-busy"], "false");
});

test("lesson badges preserve unfamiliar language and creator values with neutral styling", () => {
  const { state } = createHarness();
  const language = JSON.parse(String(state.languageBadge("fr")));
  const difficulty = JSON.parse(String(state.lessonDifficultyBadge("custom")));
  const creator = JSON.parse(String(state.creatorBadge("imported")));

  assert.deepEqual(language.data, { code: "FR", name: "FR" });
  assert.deepEqual(difficulty.data, {
    label: "custom",
    style: "bg-slate-100 text-slate-600 ring-slate-200",
  });
  assert.deepEqual(creator.data, {
    label: "imported",
    icon: "bi-person-badge",
    style: "bg-slate-100 text-slate-600 ring-slate-200",
  });
});

test("lesson pagination requests twelve items and keeps filters in the page query", () => {
  const { state, element } = createHarness();
  state.lessonPage = 3;
  element("#lessonStatusFilter").value = "published";
  element("#lessonDifficultyFilter").value = "hard";
  element("#lessonLanguageFilter").value = "vi";
  element("#globalSearch").value = "parks";

  const query = state.lessonQuery();
  assert.equal(query.get("page"), "3");
  assert.equal(query.get("page_size"), "12");
  assert.equal(query.get("status"), "published");
  assert.equal(query.get("difficulty"), "hard");
  assert.equal(query.get("language_code"), "vi");
  assert.equal(query.get("search"), "parks");
  assert.match(source, /const lessonPageSize = 12/);
});
