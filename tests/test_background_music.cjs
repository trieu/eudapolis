const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const source = readFileSync(path.join(__dirname, "../public/background-music.js"), "utf8")
  .replace("export class BackgroundMusic", "class BackgroundMusic");
const logs = [];
const context = vm.createContext({ console: {
  warn: (...args) => logs.push(args), error: (...args) => logs.push(args),
} });
vm.runInContext(`${source}\nglobalThis.BackgroundMusic = BackgroundMusic;`, context);

class EventTarget {
  constructor() { this.listeners = {}; }
  addEventListener(type, handler) { (this.listeners[type] ||= []).push(handler); }
  dispatch(type, event = {}) { for (const handler of this.listeners[type] || []) handler(event); }
}

function harness(savedPreference = null) {
  const document = new EventTarget();
  document.hidden = false;
  const audio = new EventTarget();
  audio.paused = true;
  audio.playCalls = 0;
  audio.play = () => { audio.playCalls++; audio.paused = false; return Promise.resolve(); };
  audio.pause = () => { audio.paused = true; };
  const button = new EventTarget();
  button.attributes = {};
  button.icon = {};
  button.setAttribute = (name, value) => { button.attributes[name] = value; };
  button.contains = target => target === button;
  button.querySelector = () => button.icon;
  const status = {};
  const values = new Map(savedPreference ? [["eudapolis.music", savedPreference]] : []);
  const storage = {
    getItem: key => values.get(key) ?? null,
    setItem: (key, value) => values.set(key, value),
  };
  const music = new context.BackgroundMusic({
    audio, button, status, document, storage: () => storage, translate: key => key,
  });
  return { music, audio, button, status, document, values };
}

const flush = () => new Promise(resolve => setImmediate(resolve));

test("music starts automatically only after the map is ready", async () => {
  const { music, audio, button, status, document } = harness();
  assert.equal(audio.volume, 0.25);
  assert.equal(audio.playCalls, 0);
  assert.equal(status.textContent, "musicWaiting");
  assert.equal(button.attributes["aria-pressed"], "true");
  document.dispatch("pointerdown", { target: {} });
  await flush();
  assert.equal(audio.playCalls, 0);
  music.setReady();
  await flush();
  assert.equal(audio.playCalls, 1);
  assert.equal(status.textContent, "musicOn");
  music.setReady();
  document.dispatch("keydown", { target: {} });
  await flush();
  assert.equal(audio.playCalls, 1);

  const html = readFileSync(path.join(__dirname, "../public/index.html"), "utf8");
  assert.match(html, /<audio id="background-music" src="\/media\/default-map\.mp3" preload="none" loop>/);
});

test("music toggle persists the preference and respects it when the map is ready", async () => {
  const { music, audio, button, status, document, values } = harness();
  document.dispatch("pointerdown", { target: button });
  assert.equal(audio.playCalls, 0);
  button.dispatch("click");
  assert.equal(values.get("eudapolis.music"), "off");
  assert.equal(status.textContent, "musicOff");
  assert.equal(button.attributes["aria-pressed"], "false");
  music.setReady();
  document.dispatch("pointerdown", { target: {} });
  await flush();
  assert.equal(audio.playCalls, 0);
  button.dispatch("click");
  await flush();
  assert.equal(values.get("eudapolis.music"), "on");
  assert.equal(audio.playCalls, 1);
  assert.equal(status.textContent, "musicOn");
  const restored = harness("off");
  restored.music.setReady();
  restored.document.dispatch("keydown", { target: {} });
  await flush();
  assert.equal(restored.audio.playCalls, 0);
});

test("music pauses in the background and resumes only when enabled", async () => {
  const { music, audio, button, document } = harness();
  music.setReady();
  await flush();
  document.hidden = true;
  document.dispatch("visibilitychange");
  assert.equal(audio.paused, true);
  document.hidden = false;
  document.dispatch("visibilitychange");
  await flush();
  assert.equal(audio.playCalls, 2);
  button.dispatch("click");
  document.hidden = true;
  document.dispatch("visibilitychange");
  document.hidden = false;
  document.dispatch("visibilitychange");
  await flush();
  assert.equal(audio.playCalls, 2);
});

test("playback errors are visible and can be retried", async () => {
  const { music, audio, button, status } = harness();
  audio.play = () => Promise.reject(new Error("unsupported audio"));
  music.setReady();
  await flush();
  assert.equal(status.textContent, "musicUnavailable");
  button.dispatch("click");
  audio.play = () => { audio.paused = false; return Promise.resolve(); };
  button.dispatch("click");
  await flush();
  assert.equal(status.textContent, "musicOn");
});

test("autoplay denial lets the music button retry without muting", async () => {
  const { music, audio, button, status, values } = harness();
  audio.play = () => Promise.reject(Object.assign(new Error("blocked"), { name: "NotAllowedError" }));
  music.setReady();
  await flush();
  assert.equal(status.textContent, "musicReady");
  assert.equal(button.attributes["aria-label"], "musicStart");
  audio.play = () => { audio.paused = false; return Promise.resolve(); };
  button.dispatch("click");
  await flush();
  assert.equal(status.textContent, "musicOn");
  assert.equal(button.attributes["aria-pressed"], "true");
  assert.notEqual(values.get("eudapolis.music"), "off");
});

test("autoplay denial also retries on a later page interaction", async () => {
  const { music, audio, document, status } = harness();
  audio.play = () => Promise.reject(Object.assign(new Error("blocked"), { name: "NotAllowedError" }));
  music.setReady();
  await flush();
  audio.play = () => { audio.paused = false; return Promise.resolve(); };
  document.dispatch("keydown", { target: {} });
  await flush();
  assert.equal(status.textContent, "musicOn");
});

test("muting while playback is pending leaves music paused", async () => {
  const { music, audio, button } = harness();
  let resolvePlayback;
  audio.play = () => new Promise(resolve => { resolvePlayback = resolve; });
  music.setReady();
  const playing = music.pending;
  button.dispatch("click");
  audio.paused = false;
  resolvePlayback();
  await playing;
  await flush();
  assert.equal(audio.paused, true);
  assert.equal(button.attributes["aria-pressed"], "false");
});

test("a stale play rejection cannot override a newer unmute", async () => {
  const { music, audio, button, status } = harness();
  let rejectOldPlayback;
  audio.play = () => new Promise((_resolve, reject) => { rejectOldPlayback = reject; });
  music.setReady();
  const oldAttempt = music.pending;
  button.dispatch("click");
  audio.play = () => { audio.paused = false; return Promise.resolve(); };
  button.dispatch("click");
  await flush();
  rejectOldPlayback(Object.assign(new Error("interrupted"), { name: "AbortError" }));
  await oldAttempt.catch(() => {});
  await flush();
  assert.equal(audio.paused, false);
  assert.equal(status.textContent, "musicOn");
});

test("returning to the page restarts a play request interrupted by hiding", async () => {
  const { music, audio, document } = harness();
  let rejectOldPlayback;
  audio.play = () => new Promise((_resolve, reject) => { rejectOldPlayback = reject; });
  music.setReady();
  const oldAttempt = music.pending;
  document.hidden = true;
  document.dispatch("visibilitychange");
  audio.play = () => { audio.paused = false; return Promise.resolve(); };
  document.hidden = false;
  document.dispatch("visibilitychange");
  await flush();
  rejectOldPlayback(new Error("interrupted"));
  await oldAttempt.catch(() => {});
  await flush();
  assert.equal(audio.paused, false);
});

test("music starts on return if the map became ready in a hidden tab", async () => {
  const { music, audio, document } = harness();
  document.hidden = true;
  music.setReady();
  assert.equal(audio.playCalls, 0);
  document.hidden = false;
  document.dispatch("visibilitychange");
  await flush();
  assert.equal(audio.playCalls, 1);
});

test("application starts music only after a successfully initialized map", async () => {
  const appSource = readFileSync(path.join(__dirname, "../public/app.js"), "utf8");
  const start = appSource.indexOf("      async initialize() {");
  const end = appSource.indexOf("\n    }\n\n    function configureResponsiveBuildMenuOrder", start);
  assert.ok(start >= 0 && end > start);
  const initialize = appSource.slice(start, end);

  async function runStartup({ mapFailure = false, restoreFailure = false } = {}) {
    const calls = [];
    const ui = { prop() { return this; }, text() { return this; } };
    const scope = {
      URL, console: { error() {}, warn() {} },
      window: { location: { href: "http://localhost/" }, EUDAPOLIS_AUTH_CONFIG: {} },
      localStorage: { getItem: () => null },
      fetch: async url => ({
        ok: true, json: async () => url === "/api/config"
          ? { grid: {}, default_language: "en" } : {},
      }),
      $: () => ui, defaultGrid: null, selectedMapId: null, selectedMap: null,
      GOOGLE_CONFIG: {},
      configureGrid() {}, profileState: null, mapHeaders: () => ({}),
      localeService: { loadAvailableLanguages: async () => [{ code: "en" }] },
      selectInitialLanguage: languages => languages[0],
      prepareGameProgress: async () => ({
        state: { lessonLevel: "easy", lessonPage: 0, lessonPath: [] },
        shadow: null,
      }),
      loadLanguage: async () => {}, loadGameProgress: async () => {},
      progressReady: false, setStatusMessage() {}, translate: key => key,
      currentLocale: () => ({}), progressStatus() {}, showErrorDialog() {},
      mapView: { initialize() { calls.push("map"); if (mapFailure) throw new Error("map"); } },
      restoreLastRun: async () => { if (restoreFailure) throw new Error("restore"); },
      renderInterface: () => calls.push("render"), appInitialized: false,
      backgroundMusic: { setReady: () => calls.push("music") },
      initializeHostAccount: async () => {},
      syncAnalyticsPlayerContext() {},
    };
    vm.createContext(scope);
    vm.runInContext(`class StartupHarness {
      constructor() { this.$languageSelect = { prop() {} }; }
      ${initialize}
    }\nglobalThis.startup = new StartupHarness();`, scope);
    await scope.startup.initialize();
    return calls;
  }

  assert.deepEqual(await runStartup(), ["map", "music", "render"]);
  assert.deepEqual(await runStartup({ mapFailure: true }), ["map", "render"]);
  assert.deepEqual(await runStartup({ restoreFailure: true }), ["map", "music"]);
});
