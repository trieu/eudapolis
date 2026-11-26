const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const source = readFileSync(path.join(__dirname, "../public/app.js"), "utf8");
const indexSource = readFileSync(path.join(__dirname, "../public/index.html"), "utf8");
const lessonTemplateIds = [
  "lesson-reading-template", "lesson-quiz-template",
  "lesson-feedback-template", "lesson-result-template",
  "lesson-note-composer-template", "lesson-quiz-start-template"
];
const questionRenderer = source.slice(
  source.indexOf("    function renderQuizQuestion("),
  source.indexOf("    async function requestQuizAnswer(")
);
const feedbackRenderer = source.slice(
  source.indexOf("    function renderQuizFeedback("),
  source.indexOf("    function advanceQuiz(")
);
const advanceRenderer = source.slice(
  source.indexOf("    function advanceQuiz("),
  source.indexOf("    function renderQuizResult(")
);
const lessonTabController = source.slice(
  source.indexOf("    function activateLessonDialogTab("),
  source.indexOf("    function openLessonDialog(")
);
const lessonContentRenderer = source.slice(
  source.indexOf("    function renderLessonContent("),
  source.indexOf("    function renderQuizQuestion(")
);
const progressRestoreRenderer = source.slice(
  source.indexOf("    function restorePlayerProgress("),
  source.indexOf("    async function readServerProgress(")
);

test("lesson rendering uses Handlebars templates instead of inline HTML", () => {
  const lessonRenderer = source.slice(
    source.indexOf("    function renderLessonContent("),
    source.indexOf("    function renderQuizQuestion(")
  );
  assert.doesNotMatch(lessonRenderer, /`[\s\S]*<(?:div|section|button|textarea|ul|li)\b/);
  for (const id of lessonTemplateIds) {
    assert.match(indexSource, new RegExp(`<script id="${id}" type="text/x-handlebars-template">`));
  }
  assert.match(indexSource, /class="lesson-media-visual"[^>]+src="\{\{primaryMediaUrl\}\}"/);
  assert.match(lessonRenderer, /primaryMediaUrl: lessonMediaUrl\(lesson\.primaryMediaUrl\)/);
  assert.match(indexSource, /<youtube-video id="youtube_tag" src="\{\{primaryVideoUrl\}\}"><\/youtube-video>/);
  assert.match(lessonRenderer, /primaryVideoUrl: lessonVideoUrl\(lesson\.primaryVideoUrl\)/);
});

test("lesson content renderer parses after moving note and quiz controls into the dialog", () => {
  assert.doesNotThrow(() => new Function(lessonContentRenderer));
  assert.match(source, /function lessonVideoUrl\(value\)[\s\S]*new Set\(\[/);
});

test("restoring saved progress does not open the lesson dialog automatically", () => {
  assert.doesNotMatch(progressRestoreRenderer, /lessonDialog\.showModal\(\)/);
});

test("lesson, notes and quiz are accessible tabs inside the lesson dialog", () => {
  const dialogStart = indexSource.indexOf('<dialog id="lesson-dialog"');
  const dialogEnd = indexSource.indexOf("</dialog>", dialogStart);
  const dialogMarkup = indexSource.slice(dialogStart, dialogEnd);

  assert.notEqual(dialogStart, -1);
  assert.match(dialogMarkup, /role="tablist"/);
  for (const [tab, panel] of [
    ["lesson", "lesson-tab-panel"],
    ["notes", "notes-tab-panel"],
    ["quiz", "quiz-tab-panel"]
  ]) {
    assert.match(dialogMarkup, new RegExp(`role="tab"[^>]*aria-controls="${panel}"[^>]*data-lesson-tab="${tab}"`));
  }
  assert.match(dialogMarkup, /id="lesson-note-composer"/);
  assert.match(dialogMarkup, /id="nt"/);
  assert.match(dialogMarkup, /id="quiz-content"/);
  assert.doesNotMatch(indexSource, /id="lesson-section"|id="notebook-section"/);
});

test("switching lesson tabs updates selection and panel visibility", () => {
  const tabs = ["lesson", "notes", "quiz"].map((name, index) => {
    const attributes = { "aria-controls": `${name}-tab-panel` };
    return {
      dataset: { lessonTab: name },
      tabIndex: index === 0 ? 0 : -1,
      setAttribute: (key, value) => { attributes[key] = value; },
      getAttribute: key => attributes[key],
      attributes
    };
  });
  const panels = ["lesson", "notes", "quiz"].map((name, index) => ({
    id: `${name}-tab-panel`,
    hidden: index !== 0
  }));
  const context = {
    document: {
      querySelectorAll: selector => selector === ".lesson-dialog-tab" ? tabs : panels
    }
  };
  vm.createContext(context);
  vm.runInContext(
    `${lessonTabController}\nglobalThis.activateLessonDialogTab = activateLessonDialogTab;`,
    context
  );

  context.activateLessonDialogTab("quiz");

  assert.deepEqual(tabs.map(tab => tab.attributes["aria-selected"]), ["false", "false", "true"]);
  assert.deepEqual(tabs.map(tab => tab.tabIndex), [-1, -1, 0]);
  assert.deepEqual(panels.map(panel => panel.hidden), [true, true, false]);
});

function createQuizRenderer() {
  const output = {};
  const lesson = {
    title: "Plan for changing demand",
    questions: [
      {
        id: "question-1",
        prompt: "What should planners check first?",
        options: [
          { id: "option-a", text: "Current and future demand" },
          { id: "option-b", text: "Only the city name" }
        ]
      },
      {
        id: "question-2",
        prompt: "What should planners check next?",
        options: [
          { id: "option-a", text: "Current and future demand" },
          { id: "option-b", text: "Only the city name" }
        ]
      }
    ]
  };
  lesson.questions[0].options.push(
    { id: "option-c", text: "Only the current layout" },
    { id: "option-d", text: "Nothing beyond the site" }
  );
  const context = {
    LESSONS: [lesson],
    tq: {
      lessonIndex: 0, i: 0, lock: 0, selectedOptionIndex: null,
      answerPending: false, answerResult: null
    },
    currentQuestionStartedAt: 0,
    analytics: { events: { questionViewed() {} } },
    scheduleProgressSave() {},
    escapeHTML: value => String(value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;"),
    translate: (key, values = {}) => key === "questionProgress"
      ? `Question ${values.current} of ${values.total}`
      : ({
        checkingAnswer: "Checking your answer…",
        mostAccurate: "Most accurate: +3",
        notAccurate: "Not accurate: +0",
        nextQuestion: "Next question",
        seeResult: "See result"
      }[key] || key),
    renderTemplate: (id, data) => {
      if (id === "lesson-quiz-template") {
        return `<div class="lesson-quiz"><i class="bi bi-journal-check"></i><span class="lesson-question-progress"><i class="bi bi-list-ol"></i>${data.progressLabel}</span><div class="lesson-quiz-progress" role="progressbar" aria-valuenow="${data.questionNumber}"><span style="width:${data.progressPercent}%"></span></div><div class="lesson-question-prompt"><i class="bi bi-question-circle-fill"></i><p id="lesson-question-prompt">${data.prompt}</p></div><div class="lesson-answer-list" id="ans">${data.options.map(option => `<button class="ui-btn lesson-answer-option${option.stateClass}" aria-pressed="${option.selected}"><i class="bi ${option.icon}"></i><span>${option.text}</span></button>`).join("")}</div><div id="fb">${data.pending ? '<div role="status"><i class="bi bi-hourglass-split"></i>Checking your answer</div>' : ""}</div></div>`;
      }
      if (id === "lesson-feedback-template") {
        return `<div class="lesson-feedback-card${data.correct ? " lesson-feedback-correct" : " lesson-feedback-incorrect"}"><h3><i class="bi ${data.icon}"></i>${data.heading}</h3><p>${data.feedback}</p><button class="lesson-next-question"><i class="bi bi-arrow-right-circle-fill"></i>${data.nextLabel}</button></div>`;
      }
      throw new Error(`Unexpected template: ${id}`);
    },
    $: selector => {
      const element = {
        empty() {
          output[selector] = "";
          return element;
        },
        html(value) {
          output[selector] = value;
          return element;
        },
        prop(name, value) {
          output[`${selector}.${name}`] = value;
          return element;
        }
      };
      return element;
    }
  };
  vm.createContext(context);
  vm.runInContext(
    `${questionRenderer}\n${feedbackRenderer}\n${advanceRenderer}\n` +
    "globalThis.renderQuizQuestion = renderQuizQuestion;\n" +
    "globalThis.advanceQuiz = advanceQuiz;",
    context
  );
  return { context, output };
}

test("quiz question renders accessible progress and answer icons", () => {
  const { context, output } = createQuizRenderer();
  context.renderQuizQuestion(false);

  assert.match(output["#quiz-content"], /bi-list-ol/);
  assert.match(output["#quiz-content"], /role="progressbar"/);
  assert.match(output["#quiz-content"], /aria-valuenow="1"/);
  assert.match(output["#quiz-content"], /width:50%/);
  assert.match(output["#quiz-content"], /bi-question-circle-fill/);
  assert.match(output["#quiz-content"], /bi-circle/);
  assert.match(output["#quiz-content"], /aria-pressed="false"/);
});

test("answer selection reports checking, correct and incorrect states", () => {
  const { context, output } = createQuizRenderer();
  context.tq.lock = 1;
  context.tq.answerPending = true;
  context.tq.selectedOptionIndex = 0;
  context.renderQuizQuestion(false);

  assert.match(output["#quiz-content"], /bi-hourglass-split/);
  assert.match(output["#quiz-content"], /Checking your answer/);
  assert.match(output["#quiz-content"], /role="status"/);

  context.tq.answerPending = false;
  context.tq.selectedOptionIndex = 1;
  context.tq.answerResult = {
    is_correct: false,
    correct_option_id: "option-a",
    feedback: "Compare how demand may change."
  };
  context.renderQuizQuestion(false);

  assert.match(output["#quiz-content"], /lesson-answer-correct/);
  assert.match(output["#quiz-content"], /bi-check-circle-fill/);
  assert.match(output["#quiz-content"], /lesson-answer-incorrect/);
  assert.match(output["#quiz-content"], /bi-x-circle-fill/);
  assert.match(output["#fb"], /bi-exclamation-circle-fill/);
  assert.match(output["#fb"], /bi-arrow-right-circle-fill/);
});

test("advancing to a new question clears the previous answer state", () => {
  const { context, output } = createQuizRenderer();
  context.tq.lock = 1;
  context.tq.selectedOptionIndex = 0;
  context.tq.answerResult = {
    is_correct: true,
    correct_option_id: "option-a",
    feedback: "Good answer."
  };

  context.advanceQuiz();

  assert.match(output["#quiz-content"], /What should planners check next\?/);
  assert.doesNotMatch(output["#quiz-content"], /lesson-answer-correct|lesson-answer-incorrect/);
  assert.match(output["#quiz-content"], /aria-pressed="false"/);
  assert.match(output["#quiz-content"], /bi-circle/);
});
