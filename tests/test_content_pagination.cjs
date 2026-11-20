const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const source = readFileSync(path.join(__dirname, "../public/app.js"), "utf8");
const html = readFileSync(path.join(__dirname, "../public/index.html"), "utf8");
const start = source.indexOf("    class LocaleService");
const end = source.indexOf("    const localeService", start);
const localeServiceSource = source.slice(start, end);

function lesson(index, difficulty = "easy") {
  return {
    id: `lesson-${index}`,
    difficulty,
    lessonIndex: index,
    title: `Lesson ${index}`,
    subject: "Planning",
    facts: [],
    questions: [],
  };
}

function contentPage(pageNumber, lessons, { difficulty = "easy", total = 12 } = {}) {
  return {
    language: { code: "en" },
    ui: {},
    buildingCategories: [],
    buildings: {},
    lessons,
    difficulty,
    page: pageNumber,
    page_size: 6,
    total,
  };
}

function createLocaleService(responses) {
  const requests = [];
  const loading = [];
  const elements = {
    map: () => ({ get: () => [] }),
    each: () => elements,
    attr: () => elements,
    prop: () => elements,
    val: () => elements,
    empty: () => elements,
    append: () => elements,
  };
  const $ = () => elements;
  $.ajax = ({ url }) => {
    requests.push(url);
    const response = responses(new URL(url, "http://localhost"));
    return Promise.resolve(response);
  };
  const context = {
    $,
    URLSearchParams,
    LESSON_PAGE_SIZE: 6,
    setContentLoading: value => loading.push(value),
    renderMapMode() {},
    lessonPath: [],
    done: {},
    visitedLessons: new Set(),
    cur: -1,
    tq: null,
    quizResult: null,
    LESSONS: [],
    localStorage: { setItem() {} },
  };
  vm.createContext(context);
  vm.runInContext(
    `${localeServiceSource}\nglobalThis.localeService = new LocaleService({ val() {} });`,
    context
  );
  return { service: context.localeService, requests, loading };
}

test("locale loader fetches only the requested six-lesson page", async () => {
  const lessons = Array.from({ length: 12 }, (_, index) => lesson(index));
  const { service, requests, loading } = createLocaleService(url => {
    if (url.pathname === "/api/content/index") {
      return { items: lessons.map((item, index) => ({
        id: item.id,
        lessonIndex: index,
        difficulty: "easy",
        difficultyPage: Math.floor(index / 6) + 1,
      })), total: 12 };
    }
    const pageNumber = Number(url.searchParams.get("page"));
    return contentPage(
      pageNumber,
      lessons.slice((pageNumber - 1) * 6, pageNumber * 6),
      { total: 12 }
    );
  });

  const content = await service.load("en", "easy", 1);
  assert.equal(content.lessons.length, 6);
  assert.equal(content.total, 12);
  assert.equal(content.lessonIndex.length, 12);
  assert.equal(service.hasActiveLessonPage("easy", 1), true);
  assert.equal(requests.filter(url => new URL(url, "http://localhost").pathname === "/api/content").length, 1);
  assert.deepEqual(loading, [true, false]);

  await service.loadPage("easy", 1);
  assert.equal(requests.filter(url => new URL(url, "http://localhost").pathname === "/api/content").length, 1);

  const nextPage = await service.loadPage("easy", 2);
  assert.deepEqual(Array.from(nextPage.lessons, item => item.id), [
    "lesson-6", "lesson-7", "lesson-8", "lesson-9", "lesson-10", "lesson-11",
  ]);
  assert.equal(new URL(requests.at(-1), "http://localhost").searchParams.get("page"), "2");
});

test("locale loader coalesces concurrent requests for the same lesson page", async () => {
  const lessons = Array.from({ length: 6 }, (_, index) => lesson(index));
  let resolveResponse;
  const pendingResponse = new Promise(resolve => {
    resolveResponse = resolve;
  });
  const { service, requests } = createLocaleService(url => {
    if (url.pathname === "/api/content/index") {
      return { items: lessons.map((item, index) => ({
        id: item.id,
        lessonIndex: index,
        difficulty: "easy",
        difficultyPage: 1,
      })), total: lessons.length };
    }
    return pendingResponse;
  });

  const first = service.fetchLessonPage("en", "easy", 1);
  const second = service.fetchLessonPage("en", "easy", 1);
  resolveResponse(contentPage(1, lessons, { total: lessons.length }));

  const [firstContent, secondContent] = await Promise.all([first, second]);
  assert.equal(firstContent, secondContent);
  assert.equal(requests.filter(url => new URL(url, "http://localhost").pathname === "/api/content").length, 1);
});

test("locale loader caches concurrent lesson index requests", async () => {
  const lessons = [lesson(0)];
  const { service, requests } = createLocaleService(url => {
    if (url.pathname === "/api/content/index") {
      return {
        items: lessons.map((item, index) => ({
          id: item.id,
          lessonIndex: index,
          difficulty: "easy",
          difficultyPage: 1,
        })),
        total: lessons.length,
      };
    }
    return contentPage(1, lessons, { total: lessons.length });
  });

  await Promise.all([
    service.fetchLessonIndex("en"),
    service.fetchLessonIndex("en"),
  ]);
  assert.equal(
    requests.filter(url => new URL(url, "http://localhost").pathname === "/api/content/index").length,
    1
  );
});

test("lesson page requests include difficulty and the active lesson path", async () => {
  const pathIds = Array.from({ length: 21 }, (_, index) => `lesson-${index}`);
  const { service, requests } = createLocaleService(url => {
    if (url.pathname === "/api/content/index") {
      return { items: pathIds.map((id, index) => ({
        id, lessonIndex: index,
        difficulty: index < 7 ? "easy" : index < 14 ? "medium" : "hard",
        difficultyPage: 1,
      })), total: 21 };
    }
    if (url.searchParams.has("lesson_path")) {
      return contentPage(Number(url.searchParams.get("page")), [lesson(6)], { total: 630 });
    }
    return contentPage(1, Array.from({ length: 6 }, (_, index) => lesson(index)), { total: 630 });
  });

  await service.load("en", "easy", 1, pathIds);
  const contentRequestCount = requests.filter(
    url => new URL(url, "http://localhost").pathname === "/api/content"
  ).length;
  await service.loadPage("easy", 1, pathIds);
  assert.equal(
    requests.filter(url => new URL(url, "http://localhost").pathname === "/api/content").length,
    contentRequestCount
  );
  const page = await service.loadPage("easy", 2, pathIds);
  assert.equal(page.total, 630);

  const request = new URL(requests.at(-1), "http://localhost");
  assert.equal(request.searchParams.get("difficulty"), "easy");
  assert.equal(request.searchParams.get("page"), "2");
  assert.equal(request.searchParams.getAll("lesson_path").length, 21);
});

test("path lessons lead the easy library and other difficulties remain accessible", () => {
  const start = source.indexOf("    function orderedLessonIds(");
  const end = source.indexOf("    let gameRulesRequest", start);
  const LESSONS = [
    { id: "extra-easy", difficulty: "easy", difficultyPage: 1 },
    ...Array.from({ length: 21 }, (_, index) => ({
      id: `starter-${index}`, difficulty: "easy", difficultyPage: Math.floor((index + 1) / 6) + 1
    })),
    { id: "extra-medium", difficulty: "medium", difficultyPage: 1 },
    { id: "extra-hard", difficulty: "hard", difficultyPage: 1 },
  ];
  const lessonPath = LESSONS.slice(1, 22).reverse().map(lesson => lesson.id);
  const context = {
    LESSONS, lessonPath, LESSON_PAGE_SIZE: 6,
    LESSON_INDEX_BY_ID: new Map(LESSONS.map((lesson, index) => [lesson.id, index])),
  };
  vm.createContext(context);
  vm.runInContext(source.slice(start, end), context);
  assert.equal(context.lessonPageCount("easy"), 4);
  assert.equal(context.lessonPageCount("medium"), 1);
  assert.equal(context.pageForLesson(lessonPath[0]), 0);
  assert.equal(context.pageForLesson("extra-easy"), 3);
  assert.equal(context.pageForLesson("extra-hard"), 0);
});

test("energy-only lessons appear as enabled cards after the first 21", () => {
  const start = source.indexOf("      const pathPosition = lessonPath.findIndex(");
  const end = source.indexOf('      $("#bk").html(', start);
  const LESSONS = Array.from({ length: 21 }, (_, index) => ({
    id: `starter-${index}`, difficulty: "easy", lessonIndex: index, title: "Starter", subject: "Planning"
  }));
  LESSONS.push({ id: "extra-easy", difficulty: "easy", lessonIndex: 21, title: "Extra", subject: "Planning" });
  const context = {
    LESSONS, LESSON_INDEX_BY_ID: new Map(LESSONS.map((lesson, index) => [lesson.id, index])),
    lessonPath: LESSONS.slice(0, 21).map(lesson => lesson.id), done: {},
    lessonPageItems: LESSONS.slice(18), lessonLevel: "easy", lessonPage: 3,
    lessonPageTotal: 22, LESSON_PAGE_SIZE: 6, translate: key => key, lessonUnlockData: () => ({}),
  };
  vm.createContext(context);
  vm.runInContext(`${source.slice(start, end)}\nglobalThis.cards = lessonCards;`, context);
  assert.equal(context.cards.length, 4);
  assert.equal(context.cards[0].disabled, true);
  assert.equal(context.cards[3].number, 22);
  assert.equal(context.cards[3].disabled, false);
});

test("locale loader rejects inconsistent page metadata", async () => {
  const { service } = createLocaleService(url => {
    if (url.pathname === "/api/content/index") {
      return { items: [0].map(index => ({
        id: `lesson-${index}`, lessonIndex: index, difficulty: "easy", difficultyPage: 1,
      })), total: 1 };
    }
    return contentPage(2, [lesson(0)], { total: 1 });
  });

  await assert.rejects(service.load("en", "easy", 1), /invalid lesson pagination/);
});

test("lesson difficulty selector and paging buttons request the selected page", () => {
  const start = source.indexOf('        $("#lesson-level").on("change"');
  const end = source.indexOf("\n      }\n    }\n\n    // -------- code for game progress component UI", start);
  const handlersSource = source.slice(start, end);
  const handlers = {};
  const requests = [];
  const $ = selector => ({
    on(eventName, handler) {
      handlers[`${selector}:${eventName}`] = handler;
    },
  });
  let lessonLevel = "easy";
  let lessonPage = 0;
  const context = {
    $,
    loadLessonPage: null,
    lessonLevel,
    lessonPage,
    console,
    setStatusMessage() {},
  };
  context.loadLessonPage = () => {
    requests.push({ difficulty: context.lessonLevel, page: context.lessonPage });
    return Promise.resolve();
  };
  vm.createContext(context);
  vm.runInContext(handlersSource, context);

  handlers["#lesson-level:change"]({ currentTarget: { value: "hard" } });
  assert.equal(context.lessonLevel, "hard");
  assert.equal(context.lessonPage, 0);
  handlers["#lesson-next:click"]();
  assert.equal(context.lessonPage, 1);
  handlers["#lesson-prev:click"]();
  assert.equal(context.lessonPage, 0);
  assert.deepEqual(requests.map(({ difficulty, page }) => [difficulty, page]), [
    ["hard", 0], ["hard", 1], ["hard", 0],
  ]);
  assert.match(html, /id="lesson-prev"/);
  assert.match(html, /id="lesson-next"/);
});
