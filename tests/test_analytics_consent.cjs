const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const source = readFileSync(path.join(__dirname, "../public/analytics-consent.js"), "utf8")
  .replace("export class AnalyticsConsentController", "class AnalyticsConsentController")
  .concat("\nglobalThis.AnalyticsConsentController = AnalyticsConsentController;");

function createHarness(initialChoice = null) {
  const element = () => ({
    hidden: true,
    checked: false,
    listeners: {},
    addEventListener(name, callback) { this.listeners[name] = callback; },
    click() { this.listeners.click?.(); },
    change() { this.listeners.change?.(); },
  });
  const analytics = {
    choice: initialChoice,
    granted: initialChoice === "granted",
    listeners: [],
    subscribeConsent(listener) { this.listeners.push(listener); },
    setConsent(granted) {
      this.granted = granted;
      this.choice = granted ? "granted" : "denied";
      this.listeners.forEach(listener => listener(granted));
    },
    getConsent() { return this.granted; },
    getConsentChoice() { return this.choice; },
  };
  const banner = element();
  banner.ownerDocument = { activeElement: null };
  banner.contains = target => target === banner.ownerDocument.activeElement && target !== null;
  const checkbox = element();
  const allowButton = element();
  const declineButton = element();
  const focusTarget = { focus() { this.focused = true; } };
  const changes = [];
  const context = { analytics, banner, checkbox, allowButton, declineButton, changes };
  vm.createContext(context);
  vm.runInContext(source, context);
  const controller = new context.AnalyticsConsentController({
    analytics,
    banner,
    checkbox,
    allowButton,
    declineButton,
    focusTarget,
    onChange: granted => changes.push(granted),
  });
  return { analytics, banner, checkbox, allowButton, declineButton, focusTarget, controller, changes, context };
}

test("first-visit prompt stays visible until the player explicitly chooses", () => {
  const { banner, checkbox, allowButton, focusTarget, changes } = createHarness();
  assert.equal(banner.hidden, false);
  assert.equal(checkbox.checked, false);

  banner.ownerDocument.activeElement = allowButton;
  allowButton.click();
  assert.equal(banner.hidden, true);
  assert.equal(checkbox.checked, true);
  assert.equal(focusTarget.focused, true);
  assert.deepEqual(changes, [true]);

  const declined = createHarness();
  declined.declineButton.click();
  assert.equal(declined.banner.hidden, true);
  assert.equal(declined.checkbox.checked, false);
  assert.deepEqual(declined.changes, [false]);
});

test("saved choices hide the first-visit prompt and account preference can change consent", () => {
  const { analytics, banner, checkbox, declineButton } = createHarness("granted");
  assert.equal(banner.hidden, true);
  assert.equal(checkbox.checked, true);

  checkbox.checked = false;
  checkbox.change();
  assert.equal(analytics.getConsentChoice(), "denied");
  assert.equal(banner.hidden, true);
  assert.equal(checkbox.checked, false);

  declineButton.click();
  assert.equal(analytics.getConsent(), false);
});

test("changes from another tab update the account checkbox and notify the application", () => {
  const { analytics, banner, checkbox, changes } = createHarness("granted");
  analytics.setConsent(false);
  assert.equal(checkbox.checked, false);
  assert.equal(banner.hidden, true);
  assert.deepEqual(changes, [false]);
});

test("consent UI works without an application tracking callback", () => {
  const { analytics, banner, checkbox, allowButton, declineButton, focusTarget, context } = createHarness();
  assert.doesNotThrow(() => new context.AnalyticsConsentController({
    analytics,
    banner,
    checkbox,
    allowButton,
    declineButton,
    focusTarget,
  }));
});

test("controller validates dependencies and explicit consent values", () => {
  const { controller, analytics, banner, checkbox, allowButton, declineButton, focusTarget, context } = createHarness();
  assert.throws(
    () => new context.AnalyticsConsentController({ analytics }),
    /missing a required dependency/
  );
  assert.throws(() => controller.setConsent("yes"), /must be a boolean/);
  assert.equal(analytics.getConsent(), false);
  assert.equal(banner.hidden, false);
  assert.equal(checkbox.checked, false);
  assert.ok(allowButton && declineButton && focusTarget);
});
