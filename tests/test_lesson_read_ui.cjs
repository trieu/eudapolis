const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const source = readFileSync(path.join(__dirname, "../public/app.js"), "utf8");
const indexSource = readFileSync(path.join(__dirname, "../public/index.html"), "utf8");
const lessonTemplateIds = [
  "lesson-reading-template", "lesson-quiz-template",
  "lesson-feedback-template", "lesson-result-template"
];
const questionRenderer = source.slice(
  source.indexOf("    function renderQuizQuestion("),
  source.indexOf("    async function requestQuizAnswer(")
);
const feedbackRenderer = source.slice(
  source.indexOf("    function renderQuizFeedback("),
  source.indexOf("    function advanceQuiz(")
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
});

function createQuizRenderer() {
  const output = {};
  const lesson = {
    title: "Plan for changing demand",
    questions: [{
      id: "question-1",
      prompt: "What should planners check first?",
      options: [
        { id: "option-a", text: "Current and future demand" },
        { id: "option-b", text: "Only the city name" }
      ]
    }]
  };
  lesson.questions[0].options.push(
    { id: "option-c", text: "Only the current layout" },
    { id: "option-d", text: "Nothing beyond the site" }
  );
  const context = {
    LESSONS: [lesson],
    tq: {
      b: 0, i: 0, lock: 0, selectedOptionIndex: null,
      answerPending: false, answerResult: null
    },
    currentQuestionStartedAt: 0,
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
    $: selector => ({
      html: value => { output[selector] = value; }
    })
  };
  vm.createContext(context);
  vm.runInContext(
    `${questionRenderer}\n${feedbackRenderer}\n` +
    "globalThis.renderQuizQuestion = renderQuizQuestion;",
    context
  );
  return { context, output };
}

test("quiz question renders accessible progress and answer icons", () => {
  const { context, output } = createQuizRenderer();
  context.renderQuizQuestion(false);

  assert.match(output["#rd"], /bi-list-ol/);
  assert.match(output["#rd"], /role="progressbar"/);
  assert.match(output["#rd"], /aria-valuenow="1"/);
  assert.match(output["#rd"], /width:100%/);
  assert.match(output["#rd"], /bi-question-circle-fill/);
  assert.match(output["#rd"], /bi-circle/);
  assert.match(output["#rd"], /aria-pressed="false"/);
});

test("answer selection reports checking, correct and incorrect states", () => {
  const { context, output } = createQuizRenderer();
  context.tq.lock = 1;
  context.tq.answerPending = true;
  context.tq.selectedOptionIndex = 0;
  context.renderQuizQuestion(false);

  assert.match(output["#rd"], /bi-hourglass-split/);
  assert.match(output["#rd"], /Checking your answer/);
  assert.match(output["#rd"], /role="status"/);

  context.tq.answerPending = false;
  context.tq.selectedOptionIndex = 1;
  context.tq.answerResult = {
    is_correct: false,
    correct_option_id: "option-a",
    feedback: "Compare how demand may change."
  };
  context.renderQuizQuestion(false);

  assert.match(output["#rd"], /lesson-answer-correct/);
  assert.match(output["#rd"], /bi-check-circle-fill/);
  assert.match(output["#rd"], /lesson-answer-incorrect/);
  assert.match(output["#rd"], /bi-x-circle-fill/);
  assert.match(output["#fb"], /bi-exclamation-circle-fill/);
  assert.match(output["#fb"], /bi-arrow-right-circle-fill/);
});
