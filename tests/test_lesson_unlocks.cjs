const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const root = path.join(__dirname, "..");
const source = readFileSync(path.join(root, "public/app.js"), "utf8");
const html = readFileSync(path.join(root, "public/index.html"), "utf8");
const unlockHelpers = source.slice(
  source.indexOf("    const isEasyCategoryStarter ="),
  source.indexOf("    class LocaleService")
);
const unlockCode = source.slice(
  source.indexOf("    function lessonUnlockData("),
  source.indexOf("    function renderInterface()")
);
const lessonCardTemplate = html.match(
  /<script id="lesson-cards-template" type="text\/x-handlebars-template">([\s\S]*?)<\/script>/
)?.[1];
const locales = Object.fromEntries(["en", "vi"].map(language => [
  language, JSON.parse(readFileSync(path.join(root, `data/locales/${language}.json`), "utf8")).ui,
]));
const state = {
  BUILDING_DEFINITIONS: {
    factory: { category: "housing", unlockLesson: 0, icon: "🏭", name: "Factory" },
    market: { category: "housing", unlockLesson: 0, icon: "🏪", name: "Market" },
    park: { category: "green_space", unlockLesson: 1, icon: "🌳", name: "Park" },
    unavailable: { category: "unavailable", unlockLesson: -2, icon: "🔒", name: "Unavailable" },
  },
  lessonPath: [],
  LESSONS: [
    { id: "housing-easy-001", unlockCategoryId: "housing", difficulty: "easy" },
    { id: "green_space-easy-001", unlockCategoryId: "green_space", difficulty: "easy" },
    { id: "housing-easy-002", unlockCategoryId: "housing", difficulty: "easy" },
    { id: "custom-easy-001", unlockCategoryId: "custom", difficulty: "easy" },
  ],
  done: {},
  language: "en",
  translate: key => locales[state.language][key],
};
vm.createContext(state);
vm.runInContext(`${unlockHelpers}\n${unlockCode}`, state);

test("pending lesson shows every specific building icon and name", () => {
  state.done = {};
  const unlock = state.lessonUnlockData(0);
  assert.equal(unlock.empty, false);
  assert.equal(unlock.passed, false);
  assert.equal(unlock.failed, false);
  assert.match(unlock.label, /Buildings unlocked at 3\/6:/);
  assert.deepEqual(Array.from(unlock.buildings, building => [building.icon, building.name]), [
    ["🏭", "Factory"], ["🏪", "Market"]
  ]);
  assert.ok(lessonCardTemplate);
  assert.match(lessonCardTemplate, /lesson-unlock-buildings/);
  assert.match(lessonCardTemplate, /{{icon}}/);
  assert.match(lessonCardTemplate, /{{name}}/);
  assert.doesNotMatch(lessonCardTemplate, /{{{[\s\S]*?}}}/);
});

test("passed and failed lessons show accurate unlock states", () => {
  state.done = { 0: 3 };
  const passed = state.lessonUnlockData(0);
  assert.equal(passed.passed, true);
  assert.equal(passed.failed, false);
  assert.equal(passed.icon, "bi-unlock-fill");
  assert.match(passed.label, /Buildings unlocked:/);
  state.done = { 0: 0 };
  const failed = state.lessonUnlockData(0);
  assert.equal(failed.passed, false);
  assert.equal(failed.failed, true);
  assert.equal(failed.icon, "bi-lock");
  assert.match(failed.label, /Not unlocked \(score below 3\/6\):/);
});

test("lessons without buildings and Vietnamese labels are accurate", () => {
  state.language = "vi";
  state.done = {};
  assert.match(state.lessonUnlockData(2).label, /Bài học này không mở khóa công trình/);
  assert.match(state.lessonUnlockData(0).label, /Công trình mở khóa khi đạt 3\/6:/);
  state.done = { 0: 2 };
  assert.match(state.lessonUnlockData(0).label, /Chưa mở khóa \(điểm dưới 3\/6\):/);
  state.done = { 0: 6 };
  assert.match(state.lessonUnlockData(0).label, /Công trình đã mở khóa:/);
  state.language = "en";
});

test("building names and icons are escaped", () => {
  state.done = {};
  state.BUILDING_DEFINITIONS.unsafe = { category: "custom", unlockLesson: 3, icon: "<img>", name: "<script>" };
  const unlock = state.lessonUnlockData(3);
  assert.deepEqual(Array.from(unlock.buildings, building => [building.icon, building.name]), [["<img>", "<script>"]]);
  assert.match(lessonCardTemplate, /{{icon}}/);
  assert.match(lessonCardTemplate, /{{name}}/);
  assert.doesNotMatch(lessonCardTemplate, /{{{[\s\S]*?}}}/);
  delete state.BUILDING_DEFINITIONS.unsafe;
});

test("category path shows all new housing buildings as locked or unlocked together", () => {
  const catalog = JSON.parse(readFileSync(path.join(root, "data/seed/catalog.json"), "utf8"));
  const previous = state.BUILDING_DEFINITIONS;
  state.BUILDING_DEFINITIONS = Object.fromEntries(catalog.buildings.map(building => [
    building.id, { ...building, name: building.en, unlockLesson: building.unlock }
  ]));
  state.lessonPath = ["housing-easy-001"];
  state.LESSONS = [{ id: "housing-easy-001", unlockCategoryId: "housing" }];
  state.done = {};
  const pending = state.lessonUnlockData(0);
  assert.ok(pending.buildings.some(building => building.name === "Townhouse"));
  assert.ok(pending.buildings.some(building => building.name === "Student housing"));
  assert.ok(pending.buildings.every(building => building.name !== "Home"));
  state.done = { 0: 3 };
  assert.match(state.lessonUnlockData(0).label, /Buildings unlocked:/);
  state.BUILDING_DEFINITIONS = previous;
  state.lessonPath = [];
  state.LESSONS = [];
  state.done = {};
});
