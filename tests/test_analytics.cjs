const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const appSource = readFileSync(path.join(__dirname, "../public/app.js"), "utf8");
const indexSource = readFileSync(path.join(__dirname, "../public/index.html"), "utf8");
const providerSource = readFileSync(path.join(__dirname, "../public/analytics-providers.js"), "utf8")
  .replace("export function createAnalyticsProviders", "function createAnalyticsProviders");
const source = providerSource + readFileSync(path.join(__dirname, "../public/analytics.js"), "utf8")
  .replace('import { createAnalyticsProviders } from "./analytics-providers.js";', "")
  .replace("export function createAnalytics", "function createAnalytics")
  .replace("export default createAnalytics;", "")
  .concat("\nglobalThis.createAnalytics = createAnalytics;");

function createHarness({ consent, window = {}, document = {} } = {}) {
  const stored = new Map();
  if (consent) stored.set("eudapolis.analytics.consent", consent);
  const warnings = [];
  const errors = [];
  const context = {
    window,
    document,
    URL,
    URLSearchParams,
    localStorage: {
      getItem: key => stored.get(key) ?? null,
      setItem: (key, value) => stored.set(key, value),
      removeItem: key => stored.delete(key),
      key: index => [...stored.keys()][index] ?? null,
      get length() { return stored.size; },
    },
    console: {
      log() {},
      warn: (...args) => warnings.push(args),
      error: (...args) => errors.push(args),
    },
  };
  vm.createContext(context);
  vm.runInContext(source, context);
  return { context, stored, warnings, errors };
}

function createMarketingTrackingHarness({ consent = false } = {}) {
  const { context, stored } = createHarness({
    consent: consent ? "granted" : undefined,
  });
  const events = [];
  const analytics = context.createAnalytics({
    providers: [{ track: event => events.push(event) }],
  });
  return { analytics, context, stored, events };
}

function createGoogleBrowser() {
  const calls = [];
  const scripts = [];
  const body = {
    children: scripts,
    appendChild(script) {
      scripts.push(script);
      return script;
    },
  };
  const window = {
    dataLayer: [],
    location: { origin: "https://game.example" },
  };
  const document = {
    body,
    getElementById: () => null,
    createElement: tag => ({
      tag,
      listeners: {},
      addEventListener(name, callback) { this.listeners[name] = callback; },
    }),
  };
  window.gtag = (...args) => calls.push(args);
  return { window, document, body, calls, scripts };
}

function createLeoBrowser() {
  const scripts = [];
  const body = {
    children: scripts,
    appendChild(script) {
      scripts.push(script);
      return script;
    },
  };
  const pageViews = [];
  const actions = [];
  const consentUpdates = [];
  const link = { href: "https://docs.example/lesson?ref=city" };
  const script = {
    listeners: {},
    addEventListener(name, callback) { this.listeners[name] = callback; },
  };
  const window = {
    location: {
      href: "http://localhost:8686/?utm_source=classroom&utm_campaign=planning&email=private",
      protocol: "http:",
      host: "localhost:8686",
      search: "?utm_source=classroom&utm_campaign=planning&email=private",
    },
    LeoObserverProxy: {
      isReady: false,
      setConsent: granted => consentUpdates.push(granted),
      recordActionEvent: (name, data) => {
        actions.push({ name, data });
        return true;
      },
      synchLeoVisitorId: callback => callback("leo-visitor-123"),
    },
    LeoObserver: {
      recordEventPageView: data => pageViews.push(data),
    },
  };
  const document = {
    title: "Eudapolis City Lab",
    body,
    createElement: () => script,
    querySelectorAll: selector => selector === "a[href]" ? [link] : [],
  };
  return { window, document, body, scripts, pageViews, actions, consentUpdates, link, script };
}

test("events remain local until consent is granted, and revocation stops dispatch", () => {
  const sent = [];
  const provider = {
    setConsent() {},
    track: event => sent.push(event),
  };
  const { context, stored } = createHarness();
  const analytics = context.createAnalytics({ providers: [provider] });

  assert.equal(analytics.getConsentChoice(), null);
  assert.equal(analytics.userId, null);
  assert.equal(stored.has("eudapolis.anonymous_user_id"), false);
  const event = analytics.track("lesson_opened", { lesson_id: 3 });
  assert.equal(event.event_name, "lesson_opened");
  assert.equal(event.lesson_id, 3);
  assert.equal(analytics.getConsent(), false);
  assert.equal(sent.length, 0);

  analytics.setConsent(true);
  assert.equal(analytics.getConsentChoice(), "granted");
  assert.ok(analytics.userId);
  assert.ok(stored.has("eudapolis.anonymous_user_id"));
  analytics.track("test_started");
  assert.equal(stored.get("eudapolis.analytics.consent"), "granted");
  assert.equal(sent.length, 1);
  analytics.setConsent(false);
  assert.equal(analytics.getConsentChoice(), "denied");
  assert.equal(analytics.userId, null);
  assert.equal(stored.has("eudapolis.anonymous_user_id"), false);
  analytics.track("test_completed");
  assert.equal(stored.get("eudapolis.analytics.consent"), "denied");
  assert.equal(sent.length, 1);
});

test("analytics owns session and lesson visibility tracking", () => {
  const windowListeners = new Map();
  const documentListeners = new Map();
  const window = {
    addEventListener: (name, listener) => windowListeners.set(name, listener),
    setInterval: (listener, delay) => {
      window.interval = { listener, delay };
      return 1;
    },
  };
  const document = {
    hidden: false,
    addEventListener: (name, listener) => documentListeners.set(name, listener),
  };
  const { context } = createHarness({ consent: "granted", window, document });
  const events = [];
  const analytics = context.createAnalytics({
    providers: [{ track: event => events.push(event) }],
  });

  const lesson = {
    id: "lesson-4",
    title: "Planning",
    difficulty: "easy",
    primaryMediaUrl: "https://media.example/lesson-4",
    subject: "planning",
  };
  analytics.events.lessonOpened(lesson, { subject: "planning" });
  document.hidden = true;
  documentListeners.get("visibilitychange")();
  document.hidden = false;
  documentListeners.get("visibilitychange")();
  analytics.events.lessonClosed();
  windowListeners.get("pagehide")();

  const eventNames = events.map(event => event.event_name);
  assert.deepEqual(eventNames, [
    "session_start",
    "lesson_opened",
    "page_hidden",
    "lesson_closed",
    "page_visible",
    "lesson_opened",
    "lesson_closed",
    "session_end",
  ]);
  assert.equal(events[1].lesson_id, "lesson-4");
  assert.equal(events[1].lesson_title, "Planning");
  assert.equal(events[1].difficulty, "easy");
  assert.equal(events[1].primary_media_url, "https://media.example/lesson-4");
  assert.equal(events[3].primary_media_url, "https://media.example/lesson-4");
  assert.equal(events[5].is_reopen, true);
  assert.ok(window.interval.delay === 8000);
});

test("guest-player tracking waits for consent and records one guest start per session", () => {
  const { analytics, stored, events } = createMarketingTrackingHarness();
  const guest = {
    profile: { id: "guest-profile", authenticated: false },
    unlockedBuildingTypes: [],
    simulationRunCount: 0,
  };
  analytics.setPlayerContext(guest);
  assert.equal(events.some(event => event.event_name === "guest_player_started"), false);

  analytics.setConsent(true);
  analytics.setPlayerContext(guest);
  assert.equal(events.filter(event => event.event_name === "guest_player_started").length, 1);
  assert.equal(
    stored.get(`eudapolis.marketing.guest_started.${analytics.userId}`),
    "1"
  );
});

test("activation requires a guest start, complete contact details, five unlocks and three runs", () => {
  const { analytics, events } = createMarketingTrackingHarness({ consent: true });
  analytics.setPlayerContext({
    profile: { id: "guest-profile", authenticated: false },
    unlockedBuildingTypes: [],
    simulationRunCount: 0,
  });

  const player = {
    profile: {
      id: "profile-1",
      authenticated: true,
      name: "Player",
      email: "player@example.test",
    },
    unlockedBuildingTypes: ["school", "clinic", "market", "park"],
    simulationRunCount: 3,
  };
  analytics.setPlayerContext(player);
  assert.equal(events.some(event => event.event_name === "player_activated"), false);

  analytics.setPlayerContext({
    ...player,
    unlockedBuildingTypes: [...player.unlockedBuildingTypes, "library"],
    simulationRunCount: 2,
  });
  assert.equal(events.some(event => event.event_name === "player_activated"), false);

  analytics.setPlayerContext({
    ...player,
    unlockedBuildingTypes: [...player.unlockedBuildingTypes, "library"],
  });
  analytics.setPlayerContext({
    ...player,
    unlockedBuildingTypes: [...player.unlockedBuildingTypes, "library"],
  });
  const activations = events.filter(event => event.event_name === "player_activated");
  assert.equal(activations.length, 1);
  assert.deepEqual({
    contact_info_complete: activations[0].contact_info_complete,
    unlocked_building_count: activations[0].unlocked_building_count,
    simulation_run_count: activations[0].simulation_run_count,
  }, {
    contact_info_complete: true,
    unlocked_building_count: 5,
    simulation_run_count: 3,
  });
});

test("account authentication emits only non-identifying marketing properties", () => {
  const { analytics, events } = createMarketingTrackingHarness({ consent: true });
  analytics.setPlayerContext({
    profile: { id: "guest-profile", authenticated: false },
    unlockedBuildingTypes: [],
    simulationRunCount: 0,
  });
  analytics.recordAccountAuthenticated({
    provider: "local",
    action: "register",
    profile: {
      id: "profile-1",
      authenticated: true,
      name: "Player",
      email: "private@example.test",
    },
    unlockedBuildingTypes: [],
    simulationRunCount: 0,
  });

  const event = events.find(item => item.event_name === "account_authenticated");
  assert.deepEqual({
    provider: event.provider,
    action: event.action,
    contact_info_complete: event.contact_info_complete,
  }, {
    provider: "local",
    action: "register",
    contact_info_complete: true,
  });
  assert.equal(JSON.stringify(event).includes("private@example.test"), false);
  assert.equal(JSON.stringify(event).includes("profile-1"), false);
});

test("consent withdrawal clears browser-local marketing identity markers", () => {
  const { analytics, stored } = createMarketingTrackingHarness({ consent: true });
  const visitorId = analytics.userId;
  const guestKey = `eudapolis.marketing.guest_started.${visitorId}`;
  const activationKey = `eudapolis.marketing.activated.${visitorId}:profile-1`;
  stored.set(guestKey, "1");
  stored.set(activationKey, "1");
  stored.set("unrelated.preference", "dark");

  analytics.setConsent(false);

  assert.equal(stored.has(guestKey), false);
  assert.equal(stored.has(activationKey), false);
  assert.equal(stored.get("unrelated.preference"), "dark");
});

test("app delegates event emission to the analytics module", () => {
  assert.doesNotMatch(appSource, /trackEvent\(|analytics\.track\(/);
  assert.match(appSource, /analytics\.events\.simulationCompleted/);
  assert.match(appSource, /analytics\.recordAccountAuthenticated/);
});

test("stored analytics refusal remains a choice without enabling tracking", () => {
  const { context } = createHarness({ consent: "denied" });
  const analytics = context.createAnalytics();
  assert.equal(analytics.getConsentChoice(), "denied");
  assert.equal(analytics.getConsent(), false);
});

test("API-loaded analytics configuration is read by createAnalytics", () => {
  const configScriptTag = '<script src="/script_tags/analytics_config.js"></script>';
  assert.ok(indexSource.includes(configScriptTag));
  assert.ok(indexSource.indexOf(configScriptTag) < indexSource.indexOf('src="app.js"'));
  const { window, document, scripts } = createGoogleBrowser();
  const { context } = createHarness({ window, document });
  vm.runInContext(`window.EUDAPOLIS_ANALYTICS_CONFIG = {
    storageKey: "eudapolis.anonymous_user_id",
    googleMeasurementId: "G-SFFKV4FNLS",
    leoCdpEnabled: true,
    debug: false
  };`, context);
  const analytics = context.createAnalytics();
  assert.equal(analytics.getConsent(), false);
  assert.equal(scripts.length, 0);
  assert.equal(window.EUDAPOLIS_ANALYTICS_CONFIG.googleMeasurementId, "G-SFFKV4FNLS");
  assert.equal(window.EUDAPOLIS_ANALYTICS_CONFIG.leoCdpEnabled, true);
  assert.doesNotMatch(indexSource, /<script[^>]+src=["']\/script_tags\/leocdp\.js/);
  assert.doesNotMatch(appSource, /EUDAPOLIS_ANALYTICS_CONFIG|googleMeasurementId|leoC360SourceId/);
});

test("consent revocation from another tab disables providers and notifies listeners", () => {
  const listeners = new Map();
  const window = { addEventListener: (name, handler) => listeners.set(name, handler) };
  const { context, stored } = createHarness({ consent: "granted", window });
  const changes = [];
  const provider = {
    setConsent: granted => changes.push(["provider", granted]),
    track() {},
  };
  const analytics = context.createAnalytics({ providers: [provider] });
  const unsubscribe = analytics.subscribeConsent(granted => changes.push(["listener", granted]));
  stored.set("eudapolis.analytics.consent", "denied");
  listeners.get("storage")({ key: "eudapolis.analytics.consent" });
  assert.equal(analytics.getConsent(), false);
  assert.equal(analytics.getConsentChoice(), "denied");
  assert.equal(stored.has("eudapolis.anonymous_user_id"), false);
  assert.deepEqual(changes, [["provider", true], ["provider", false], ["listener", false]]);
  unsubscribe();
  stored.delete("eudapolis.analytics.consent");
  listeners.get("storage")({ key: null });
  assert.equal(analytics.getConsentChoice(), null);
  assert.deepEqual(changes, [["provider", true], ["provider", false], ["listener", false], ["provider", false]]);
});

test("host analytics persistence requires both host and analytics consent", async () => {
  for (const [analyticsConsent, hostConsent, expectedCount] of [
    [false, true, 0],
    [true, false, 0],
    [true, true, 1],
  ]) {
    const writes = [];
    const { context } = createHarness();
    const analytics = context.createAnalytics({
      hostStorage: {
        isEnabled: () => hostConsent,
        getProfileId: () => "host-user",
        writeBatch: batch => writes.push(batch),
      },
    });
    if (analyticsConsent) analytics.setConsent(true);
    analytics.track("lesson_opened", { lesson_id: 3 });
    await analytics.flush();
    assert.equal(writes.length, expectedCount);
    if (expectedCount) {
      assert.equal(writes[0].profileId, "host-user");
      assert.equal(writes[0].events[0].event_name, "lesson_opened");
    }
  }
});

test("a failed host write is not retried after consent is withdrawn and granted again", async () => {
  let rejectWrite;
  let writeAttempts = 0;
  const pendingWrite = new Promise((resolve, reject) => { rejectWrite = reject; });
  const { context } = createHarness();
  const analytics = context.createAnalytics({
    hostStorage: {
      isEnabled: () => true,
      getProfileId: () => "host-user",
      writeBatch: () => {
        writeAttempts += 1;
        return pendingWrite;
      },
    },
  });
  analytics.setConsent(true);
  analytics.track("lesson_opened", { lesson_id: 3 });
  const flush = analytics.flush();
  analytics.setConsent(false);
  analytics.setConsent(true);
  rejectWrite(new Error("offline"));
  await flush;
  await analytics.flush();
  assert.equal(writeAttempts, 1);
});

test("Google tag loads lazily and sends only bounded non-identity parameters", () => {
  const { window, document, body, calls, scripts } = createGoogleBrowser();
  const { context } = createHarness({ window, document });
  const analytics = context.createAnalytics({ googleMeasurementId: "G-SFFKV4FNLS" });
  assert.equal(scripts.length, 0);

  analytics.setConsent(true);
  assert.equal(scripts.length, 1);
  assert.equal(body.children.at(-1), scripts[0]);
  assert.equal(scripts[0].src, "https://www.googletagmanager.com/gtag/js?id=G-SFFKV4FNLS");
  assert.deepEqual(JSON.parse(JSON.stringify(calls[0])), ["consent", "default", {
    analytics_storage: "denied",
    ad_storage: "denied",
    ad_user_data: "denied",
    ad_personalization: "denied",
  }]);
  assert.deepEqual(JSON.parse(JSON.stringify(calls.find(call => call[0] === "config"))), [
    "config", "G-SFFKV4FNLS", { send_page_view: true },
  ]);

  analytics.setAgeGroup("under_18");
  analytics.track("building_placed", {
    type: "home",
    x: 2,
    city_snapshot: { population: 10 },
    user_id: "caller-override",
    age_group: "caller-override",
    session_id: "caller-override",
    displayName: "Unshared Name",
    emailAddress: "private@example.com",
    userId: "caller-generated-id",
    comment: "x".repeat(120),
  });
  const eventCall = calls.find(call => call[0] === "event");
  assert.equal(eventCall[1], "building_placed");
  assert.deepEqual(JSON.parse(JSON.stringify(eventCall[2])), {
    type: "home",
    x: 2,
    attempt_no: 1,
    comment: "x".repeat(100),
  });

  analytics.events.lessonOpened({
    id: "lesson-4",
    title: "Planning",
    difficulty: "easy",
    primaryMediaUrl: "https://media.example/lesson-4",
  });
  const lessonCall = calls.find(call => call[0] === "event" && call[1] === "lesson_opened");
  assert.deepEqual(JSON.parse(JSON.stringify(lessonCall[2])), {
    lesson_id: "lesson-4",
    lesson_title: "Planning",
    difficulty: "easy",
    primary_media_url: "https://media.example/lesson-4",
    attempt_no: 1,
  });

  analytics.setConsent(false);
  assert.deepEqual(JSON.parse(JSON.stringify(calls.at(-1))), ["consent", "update", {
    analytics_storage: "denied",
    ad_storage: "denied",
    ad_user_data: "denied",
    ad_personalization: "denied",
  }]);
  const eventCount = calls.filter(call => call[0] === "event").length;
  analytics.track("building_removed");
  assert.equal(calls.filter(call => call[0] === "event").length, eventCount);
});

test("event properties cannot replace the event name or common envelope fields", () => {
  const { context } = createHarness();
  const analytics = context.createAnalytics();
  const event = analytics.track("safe_event", {
    event_name: "replaced",
    user_id: "replaced",
    session_id: "replaced",
    age_group: "replaced",
  });
  assert.equal(event.event_name, "safe_event");
  assert.notEqual(event.user_id, "replaced");
  assert.notEqual(event.session_id, "replaced");
  assert.equal(event.age_group, "unknown");
});

test("LEO C360 loads the documented SDK only after consent and sends pageviews and actions", () => {
  const browser = createLeoBrowser();
  const { context } = createHarness({ window: browser.window, document: browser.document });
  const analytics = context.createAnalytics({
    leoCdpEnabled: true,
  });
  assert.equal(browser.scripts.length, 0);
  assert.equal(browser.window.leoTrackingConsent, false);

  analytics.setConsent(true);
  assert.equal(browser.window.leoTrackingConsent, true);
  assert.equal(browser.body.children.at(-1), browser.script);
  assert.equal(browser.scripts[0].src, "/script_tags/leocdp.js");

  analytics.track("building_placed", { type: "home", x: 2, age_group: "under_18" });
  assert.equal(browser.actions.length, 0);
  browser.window.leoObserverProxyReady();
  assert.deepEqual(JSON.parse(JSON.stringify(browser.pageViews[0])), {
    utm_source: "classroom",
    utm_campaign: "planning",
  });
  assert.equal(browser.link.href, "https://docs.example/lesson?ref=city&leosyn=leo-visitor-123");
  assert.equal(browser.actions.length, 1);
  assert.equal(browser.actions[0].name, "building_placed");
  assert.deepEqual(JSON.parse(JSON.stringify(browser.actions[0].data)), {
    type: "home",
    x: 2,
    attempt_no: 1,
  });

  analytics.setConsent(false);
  assert.equal(browser.window.leoTrackingConsent, false);
  assert.deepEqual(browser.consentUpdates, [true, false]);
  assert.equal(browser.link.href, "https://docs.example/lesson?ref=city");
  const actionCount = browser.actions.length;
  analytics.track("building_removed");
  assert.equal(browser.actions.length, actionCount);
});

test("a LEO visitor callback from before consent withdrawal cannot decorate links after regrant", () => {
  const browser = createLeoBrowser();
  const visitorCallbacks = [];
  browser.window.LeoObserverProxy.synchLeoVisitorId = callback => visitorCallbacks.push(callback);
  const { context } = createHarness({ window: browser.window, document: browser.document });
  const analytics = context.createAnalytics({ leoCdpEnabled: true });
  analytics.setConsent(true);
  browser.window.leoObserverProxyReady();
  analytics.setConsent(false);
  browser.window.LeoObserverProxy.isReady = true;
  analytics.setConsent(true);
  visitorCallbacks[0]("stale-visitor");
  assert.equal(browser.link.href, "https://docs.example/lesson?ref=city");
  visitorCallbacks[1]("new-visitor");
  assert.equal(browser.link.href, "https://docs.example/lesson?ref=city&leosyn=new-visitor");
});

test("LEO can retry SDK loading after the API reports missing configuration", () => {
  const browser = createLeoBrowser();
  const { context, warnings } = createHarness({ window: browser.window, document: browser.document });
  const analytics = context.createAnalytics({ leoCdpEnabled: true });

  analytics.setConsent(true);
  browser.window.leoObserverProxyUnavailable();
  analytics.setConsent(false);
  analytics.setConsent(true);

  assert.equal(browser.scripts.length, 2);
  assert.deepEqual(warnings, []);
});

test("invalid Google configuration and malformed event payloads are rejected", () => {
  const { context, errors } = createHarness();
  const analytics = context.createAnalytics({
    googleMeasurementId: "not-a-measurement-id",
  });
  assert.equal(analytics.getConsent(), false);
  assert.equal(errors.length, 1);
  assert.match(errors[0][0], /Google Analytics is disabled/);
  const validAnalytics = context.createAnalytics();
  assert.throws(() => validAnalytics.track("", {}), /non-empty string/);
  assert.throws(() => validAnalytics.track("valid", []), /must be an object/);
});
