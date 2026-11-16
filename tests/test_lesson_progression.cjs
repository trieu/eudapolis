const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const source = readFileSync(path.join(__dirname, "../public/app.js"), "utf8");
const helpers = source.slice(source.indexOf("    const isEasyCategoryStarter ="), source.indexOf("    class LocaleService"));
const advance = source.slice(source.indexOf("    function advanceQuiz()"), source.indexOf("    function renderQuizResult()"));
const actions = source.slice(source.indexOf("    function handleGameAction("), source.indexOf("    function drawSimulationChart("));

function harness() {
  const LESSONS = Array.from({ length: 21 }, (_, index) => ({
    id: `category-${index}-easy-001`, unlockCategoryId: `category-${index}`,
    difficulty: "easy",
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
    progressReady: true, quizAttemptCounts: {}, notes: [],
    analytics: {
      setAttemptNo() {},
      events: {
        energyEarned() {},
        testCompleted() {},
        buildingUnlocked() {},
        testStarted() {},
      },
    },
    currentQuizStartedAt: Date.now(), run: false,
    pageForLesson: id => {
      const position = LESSONS.findIndex(lesson => lesson.id === id);
      return position >= 0 && position % 7 === 6 ? 1 : 0;
    },
    loadLessonPage: () => Promise.resolve(),
    syncAnalyticsPlayerContext() {},
    renderQuizResult() {}, renderInterface() {}, renderQuizQuestion() {}, scheduleProgressSave() {},
    activateLessonDialogTab() {},
    $: () => ({ prop() {}, val() {} })
  };
  vm.createContext(context);
  vm.runInContext(`${helpers}\n${advance}\n${actions}\nglobalThis.isBuildingUnlocked = isBuildingUnlocked;
    globalThis.getBuildingMasteryMultiplier = getBuildingMasteryMultiplier;
    globalThis.isValidEasyLessonPath = isValidEasyLessonPath;
    globalThis.advanceQuiz = advanceQuiz; globalThis.handleGameAction = handleGameAction;`, context);
  return context;
}

test("all 21 first-easy category lessons unlock in path order", () => {
  const state = harness();
  assert.equal(state.isValidEasyLessonPath(state.LESSONS.map(lesson => lesson.id)), true);
  assert.equal(state.isValidEasyLessonPath([]), false);
  state.LESSONS[0].difficulty = "medium";
  assert.equal(state.isValidEasyLessonPath(state.LESSONS.map(lesson => lesson.id)), false);
  state.LESSONS[0].difficulty = "easy";
  assert.equal(state.isBuildingUnlocked("home"), true);
  assert.equal(state.isBuildingUnlocked("building-0"), false);
  state.done[1] = 6;
  assert.equal(state.isBuildingUnlocked("building-1"), false);
  delete state.done[1];
  for (let index = 0; index < 21; index++) {
    state.tq = { lessonIndex: index, i: 1, pts: 3 };
    state.advanceQuiz();
    assert.equal(state.isBuildingUnlocked(`building-${index}`), true);
    assert.equal(state.getBuildingMasteryMultiplier(`building-${index}`), 1);
    if (index < 20) assert.equal(state.isBuildingUnlocked(`building-${index + 1}`), false);
    assert.equal(state.lessonLevel, "easy");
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
  state.tq = { lessonIndex: 0, i: 1, pts: 0 };
  state.advanceQuiz();
  assert.equal(state.energy, 6);
  assert.equal(state.isBuildingUnlocked("building-0"), false);
  state.handleGameAction({ target: { closest: () => ({ id: "tt", dataset: {} }) } });
  assert.equal(state.tq.lessonIndex, 0);
  state.tq = { lessonIndex: 0, i: 1, pts: 3 };
  state.advanceQuiz();
  assert.equal(state.energy, 9);
  assert.equal(state.isBuildingUnlocked("building-0"), true);
  assert.equal(state.quizResult.energyEarned, 3);
  state.handleGameAction({ target: { closest: () => ({ id: "tt", dataset: {} }) } });
  assert.equal(state.tq, null);
});

test("a non-path lesson earns energy without unlocking buildings or changing pages", () => {
  const state = harness();
  state.LESSONS.push({
    id: "category-0-medium-001", unlockCategoryId: "category-0",
    difficulty: "medium", questions: [{}, {}]
  });
  state.LESSON_INDEX_BY_ID.set(state.LESSONS[21].id, 21);
  state.lessonLevel = "medium";
  state.lessonPage = 2;
  state.tq = { lessonIndex: 21, i: 1, pts: 6 };
  state.advanceQuiz();
  assert.equal(state.energy, 12);
  assert.equal(state.quizResult.energyEarned, 6);
  assert.equal(state.quizResult.unlockedBuildings.length, 0);
  assert.equal(state.isBuildingUnlocked("building-0"), false);
  assert.equal(state.lessonLevel, "medium");
  assert.equal(state.lessonPage, 2);
});
