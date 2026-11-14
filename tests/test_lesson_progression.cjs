const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const source = readFileSync(path.join(__dirname, "../public/app.js"), "utf8");
const helpers = source.slice(source.indexOf("    const categoryLesson ="), source.indexOf("    class LocaleService"));
const advance = source.slice(source.indexOf("    function advanceQuiz()"), source.indexOf("    function renderQuizResult()"));
const actions = source.slice(source.indexOf("    function handleGameAction("), source.indexOf("    function drawSimulationChart("));

function harness() {
  const LESSONS = Array.from({ length: 21 }, (_, index) => ({
    id: `lesson-${index}`, unlockCategoryId: `category-${index}`,
    difficulty: index < 7 ? "easy" : index < 14 ? "medium" : "hard",
    questions: [{}, {}]
  }));
  const BUILDING_DEFINITIONS = Object.fromEntries(LESSONS.map((lesson, index) => [
    `building-${index}`, { category: lesson.unlockCategoryId, unlockLesson: index }
  ]));
  BUILDING_DEFINITIONS.home = { category: "category-0", unlockLesson: -1 };
  const context = {
    LESSONS, LESSON_INDEX_BY_ID: new Map(LESSONS.map((lesson, index) => [lesson.id, index])),
    BUILDING_DEFINITIONS, lessonPath: LESSONS.map(lesson => lesson.id), done: {},
    energy: 6, lessonLevel: "easy", lessonPage: 0, tq: null, quizResult: null, cur: 0,
    progressReady: true, quizAttemptCounts: {}, notes: [], analytics: { setAttemptNo() {} },
    currentQuizStartedAt: Date.now(), run: false,
    pageForLesson: id => {
      const position = LESSONS.findIndex(lesson => lesson.id === id);
      return position >= 0 && position % 7 === 6 ? 1 : 0;
    },
    loadLessonPage: () => Promise.resolve(),
    trackEvent() {}, renderQuizResult() {}, renderInterface() {}, renderQuizQuestion() {}, scheduleProgressSave() {},
    activateLessonDialogTab() {},
    $: () => ({ prop() {}, val() {} })
  };
  vm.createContext(context);
  vm.runInContext(`${helpers}\n${advance}\n${actions}\nglobalThis.isBuildingUnlocked = isBuildingUnlocked;
    globalThis.getBuildingMasteryMultiplier = getBuildingMasteryMultiplier;
    globalThis.advanceQuiz = advanceQuiz; globalThis.handleGameAction = handleGameAction;`, context);
  return context;
}

test("category unlocks follow the assigned 21-lesson path", () => {
  const state = harness();
  assert.equal(state.isBuildingUnlocked("home"), true);
  assert.equal(state.isBuildingUnlocked("building-0"), false);
  state.done[1] = 6;
  assert.equal(state.isBuildingUnlocked("building-1"), false);
  delete state.done[1];
  for (let index = 0; index < 21; index++) {
    state.tq = { b: index, i: 1, pts: 3 };
    state.advanceQuiz();
    assert.equal(state.isBuildingUnlocked(`building-${index}`), true);
    assert.equal(state.getBuildingMasteryMultiplier(`building-${index}`), 1);
    if (index < 20) assert.equal(state.isBuildingUnlocked(`building-${index + 1}`), false);
    if (index === 6) assert.equal(state.lessonLevel, "medium");
    if (index === 13) assert.equal(state.lessonLevel, "hard");
  }
});

test("full library mastery unlocks build tools in every category", () => {
  const state = harness();
  state.lessonPath = [];
  state.done = Object.fromEntries(state.LESSONS.map((_lesson, index) => [index, 6]));

  const categories = new Set(Object.entries(state.BUILDING_DEFINITIONS)
    .filter(([type]) => state.isBuildingUnlocked(type))
    .map(([, building]) => building.category));

  assert.equal(categories.size, state.LESSONS.length);
  assert.ok(Object.keys(state.BUILDING_DEFINITIONS).every(type => state.isBuildingUnlocked(type)));
});

test("a failed lesson remains locked and may be passed on retry", () => {
  const state = harness();
  state.tq = { b: 0, i: 1, pts: 0 };
  state.advanceQuiz();
  assert.equal(state.energy, 6);
  assert.equal(state.isBuildingUnlocked("building-0"), false);
  state.handleGameAction({ target: { closest: () => ({ id: "tt", dataset: {} }) } });
  assert.equal(state.tq.b, 0);
  state.tq = { b: 0, i: 1, pts: 3 };
  state.advanceQuiz();
  assert.equal(state.energy, 9);
  assert.equal(state.isBuildingUnlocked("building-0"), true);
  assert.equal(state.quizResult.energyEarned, 3);
  state.handleGameAction({ target: { closest: () => ({ id: "tt", dataset: {} }) } });
  assert.equal(state.tq, null);
});
