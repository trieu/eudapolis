const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const appSource = readFileSync(path.join(__dirname, "../public/app.js"), "utf8");
const indexSource = readFileSync(path.join(__dirname, "../public/index.html"), "utf8");
const trackEventCode = appSource.slice(
  appSource.indexOf("    function trackEvent(eventName"),
  appSource.indexOf("    function flushAnalyticsQueue()")
);
const flushEventCode = appSource.slice(
  appSource.indexOf("    function flushAnalyticsQueue()"),
  appSource.indexOf("    function getBuildingCounts()")
);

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
  const event = analytics.track("lesson_opened", { book_id: 3 });
  assert.equal(event.event_name, "lesson_opened");
  assert.equal(event.book_id, 3);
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

test("stored analytics refusal remains a choice without enabling tracking", () => {
  const { context } = createHarness({ consent: "denied" });
  const analytics = context.createAnalytics();
  assert.equal(analytics.getConsentChoice(), "denied");
  assert.equal(analytics.getConsent(), false);
});

test("HTML analytics configuration is read by createAnalytics without app.js defaults", () => {
  const configScript = indexSource.match(/<script>\s*(window\.EUDAPOLIS_ANALYTICS_CONFIG\s*=\s*\{[\s\S]*?\};)\s*<\/script>/)?.[1];
  assert.ok(configScript);
  const { window, document, scripts } = createGoogleBrowser();
  const { context } = createHarness({ window, document });
  vm.runInContext(configScript, context);
  const analytics = context.createAnalytics();
  assert.equal(analytics.getConsent(), false);
  assert.equal(scripts.length, 0);
  assert.equal(window.EUDAPOLIS_ANALYTICS_CONFIG.googleMeasurementId, "G-SFFKV4FNLS");
  assert.equal(window.EUDAPOLIS_ANALYTICS_CONFIG.leoC360SourceId, "3724274e-290e-456a-a87c-519c48ffbb5a");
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

test("host analytics persistence requires both host and analytics consent", () => {
  for (const [analyticsConsent, hostConsent, expectedCount] of [
    [false, true, 0],
    [true, false, 0],
    [true, true, 1],
  ]) {
    const writes = [];
    const state = {
      analytics: {
        getConsent: () => analyticsConsent,
        track: eventName => ({ event_name: eventName }),
      },
      cons: hostConsent,
      DB: { doc: () => ({ set: payload => writes.push(payload) }) },
      UID: "host-user",
      analyticsQueue: [],
      analyticsDirty: false,
    };
    vm.createContext(state);
    vm.runInContext(`${trackEventCode}\nglobalThis.runTrackEvent = trackEvent;`, state);
    state.runTrackEvent("lesson_opened");
    assert.equal(state.analyticsQueue.length, expectedCount);
    assert.equal(state.analyticsDirty, expectedCount === 1);
    assert.equal(writes.length, 0);
  }
});

test("a failed host write is not retried after consent is withdrawn and granted again", async () => {
  let rejectWrite;
  const pendingWrite = new Promise((resolve, reject) => { rejectWrite = reject; });
  const state = {
    analytics: { getConsent: () => true, sessionId: "session" },
    cons: true,
    DB: { doc: () => ({ set: () => pendingWrite }) },
    UID: "host-user",
    analyticsQueue: [{ event_name: "book_opened" }],
    analyticsDirty: true,
    analyticsConsentGeneration: 0,
    console: { warn() {} },
  };
  vm.createContext(state);
  vm.runInContext(`${flushEventCode}\nglobalThis.flush = flushAnalyticsQueue;`, state);
  state.flush();
  state.analyticsConsentGeneration += 1;
  rejectWrite(new Error("offline"));
  await pendingWrite.catch(() => {});
  assert.equal(state.analyticsQueue.length, 0);
  assert.equal(state.analyticsDirty, false);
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
    leoC360SourceId: "3724274e-290e-456a-a87c-519c48ffbb5a",
  });
  assert.equal(browser.scripts.length, 0);
  assert.equal(browser.window.leoTrackingConsent, false);

  analytics.setConsent(true);
  assert.equal(browser.window.leoTrackingConsent, true);
  assert.equal(browser.window.leoC360SourceId, "3724274e-290e-456a-a87c-519c48ffbb5a");
  assert.equal(browser.window.leoObserverBatchSize, 10);
  assert.equal(browser.window.leoObserverTrackingUri, "/data/api/v1/tracking/logs");
  assert.equal(browser.window.leoObserverTrackingEndpoint, "https://beta.leocdp.com/data/api/v1/tracking/logs");
  assert.equal(browser.window.leoObserverCdnJS, "gcore.jsdelivr.net/gh/LEO-CDP/leo-customer360@main");
  assert.equal(browser.window.srcTouchpointName, "Eudapolis%20City%20Lab");
  assert.equal(browser.window.srcTouchpointUrl, encodeURIComponent(browser.window.location.href));
  assert.equal(browser.body.children.at(-1), browser.script);
  assert.equal(browser.scripts[0].src,
    "https://gcore.jsdelivr.net/gh/LEO-CDP/leo-customer360@main/customer360-event-api/static/c360-web-sdk/observer/leo.proxy.js");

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
  const analytics = context.createAnalytics({ leoC360SourceId: "3724274e-290e-456a-a87c-519c48ffbb5a" });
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

test("invalid provider configuration and malformed event payloads are rejected", () => {
  const { context, errors } = createHarness();
  const analytics = context.createAnalytics({
    googleMeasurementId: "not-a-measurement-id",
    leoC360SourceId: "not-a-uuid",
  });
  assert.equal(analytics.getConsent(), false);
  assert.equal(errors.length, 2);
  assert.match(errors[0][0], /Google Analytics is disabled/);
  assert.match(errors[1][0], /LEO CDP is disabled/);
  const validAnalytics = context.createAnalytics();
  assert.throws(() => validAnalytics.track("", {}), /non-empty string/);
  assert.throws(() => validAnalytics.track("valid", []), /must be an object/);
});
