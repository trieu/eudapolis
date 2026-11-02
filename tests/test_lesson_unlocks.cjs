const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const root = path.join(__dirname, "..");
const source = readFileSync(path.join(root, "public/app.js"), "utf8");
const unlockCode = source.slice(
  source.indexOf("    function lessonUnlockMarkup("),
  source.indexOf("    function renderInterface()")
);
const locales = Object.fromEntries(["en", "vi"].map(language => [
  language, JSON.parse(readFileSync(path.join(root, `data/locales/${language}.json`), "utf8")).ui,
]));
const state = {
  BUILDING_DEFINITIONS: {
    factory: { unlockLesson: 0, icon: "🏭", name: "Factory" },
    market: { unlockLesson: 0, icon: "🏪", name: "Market" },
    park: { unlockLesson: 1, icon: "🌳", name: "Park" },
    unavailable: { unlockLesson: -2, icon: "🔒", name: "Unavailable" },
  },
  lessonPath: [],
  LESSONS: [],
  done: {},
  language: "en",
  translate: key => locales[state.language][key],
  escapeHTML: value => String(value).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;"),
};
vm.createContext(state);
vm.runInContext(unlockCode, state);

test("pending lesson shows every specific building icon and name", () => {
  state.done = {};
  const html = state.lessonUnlockMarkup(0);
  assert.match(html, /Buildings unlocked at 3\/6:/);
  assert.match(html, /🏭/);
  assert.match(html, /Factory/);
  assert.match(html, /🏪/);
  assert.match(html, /Market/);
  assert.doesNotMatch(html, /Park|Unavailable|lesson-unlock-earned/);
});

test("passed and failed lessons show accurate unlock states", () => {
  state.done = { 0: 3 };
  assert.match(state.lessonUnlockMarkup(0), /Buildings unlocked:/);
  assert.match(state.lessonUnlockMarkup(0), /lesson-unlock-earned/);
  state.done = { 0: 0 };
  assert.match(state.lessonUnlockMarkup(0), /Not unlocked \(score below 3\/6\):/);
  assert.match(state.lessonUnlockMarkup(0), /lesson-unlock-missed/);
  assert.doesNotMatch(state.lessonUnlockMarkup(0), /Buildings unlocked at 3\/6/);
});

test("lessons without buildings and Vietnamese labels are accurate", () => {
  state.language = "vi";
  state.done = {};
  assert.match(state.lessonUnlockMarkup(2), /Bài học này không mở khóa công trình/);
  assert.match(state.lessonUnlockMarkup(0), /Công trình mở khóa khi đạt 3\/6:/);
  state.done = { 0: 2 };
  assert.match(state.lessonUnlockMarkup(0), /Chưa mở khóa \(điểm dưới 3\/6\):/);
  state.done = { 0: 6 };
  assert.match(state.lessonUnlockMarkup(0), /Công trình đã mở khóa:/);
  state.language = "en";
});

test("building names and icons are escaped", () => {
  state.done = {};
  state.BUILDING_DEFINITIONS.unsafe = { unlockLesson: 3, icon: "<img>", name: "<script>" };
  const html = state.lessonUnlockMarkup(3);
  assert.ok(html.includes("&lt;img&gt;"));
  assert.ok(html.includes("&lt;script&gt;"));
  assert.doesNotMatch(html, /<img>|<script>/);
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
  const pending = state.lessonUnlockMarkup(0);
  assert.match(pending, /Townhouse/);
  assert.match(pending, /Student housing/);
  assert.doesNotMatch(pending, />Home</);
  state.done = { 0: 3 };
  assert.match(state.lessonUnlockMarkup(0), /Buildings unlocked:/);
  state.BUILDING_DEFINITIONS = previous;
  state.lessonPath = [];
  state.LESSONS = [];
  state.done = {};
});
