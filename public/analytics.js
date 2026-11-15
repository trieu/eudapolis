/**
 * Consent-gated analytics event creation and provider integrations.
 *
 * Events are sent to configured providers only after explicit analytics consent.
 * The Google tag and LEO C360 Web SDK are loaded lazily after consent is granted.
 */

import { createAnalyticsProviders } from "./analytics-providers.js";

const DEFAULT_AGE_GROUP = "unknown";
const CONSENT_STORAGE_KEY = "eudapolis.analytics.consent";
const AGE_GROUP_STORAGE_KEY = "eudapolis.analytics.age_group";
const VALID_AGE_GROUPS = new Set([
  "unknown",
  "under_18",
  "18_24",
  "25_34",
  "35_44",
  "45_54",
  "55_plus",
]);
function createRandomId() {
  if (globalThis.crypto?.randomUUID) return globalThis.crypto.randomUUID();
  const random = Math.random().toString(36).slice(2);
  return `eudapolis-${Date.now().toString(36)}-${random}`;
}

function readStorage(key) {
  try {
    return globalThis.localStorage?.getItem(key) ?? null;
  } catch {
    return null;
  }
}

function writeStorage(key, value) {
  try {
    globalThis.localStorage?.setItem(key, value);
  } catch {
    // Restrictive storage settings should not prevent a session-only consent choice.
  }
}

function removeStorage(key) {
  try {
    globalThis.localStorage?.removeItem(key);
  } catch {
    // Restrictive storage settings should not prevent consent withdrawal.
  }
}

function getOrCreateAnonymousUserId(storageKey) {
  const existingId = readStorage(storageKey);
  if (existingId) return existingId;

  const anonymousId = createRandomId();
  writeStorage(storageKey, anonymousId);
  return anonymousId;
}

function resolveDeviceClass() {
  const viewportWidth = Number(globalThis.innerWidth) || 1024;
  if (viewportWidth < 768) return "mobile";
  if (viewportWidth < 1100) return "tablet";
  return "desktop";
}

function resolveTheme() {
  const explicitTheme = globalThis.document?.documentElement?.dataset?.theme;
  if (explicitTheme === "dark" || explicitTheme === "light") return explicitTheme;

  try {
    return globalThis.matchMedia?.("(prefers-color-scheme: dark)").matches
      ? "dark"
      : "light";
  } catch {
    return "light";
  }
}

function notifyProviders(providers, method, ...args) {
  providers.forEach((provider, index) => {
    try {
      provider[method]?.(...args);
    } catch (error) {
      console.warn(`Analytics provider ${provider.name || index + 1} failed during ${method}.`, error);
    }
  });
}

/**
 * Create an analytics context for this browser tab.
 *
 * The event envelope contains user_id, session_id, timestamp, attempt_no and
 * age_group. Built-in providers omit the identity fields and age group.
 * The persistent anonymous user ID is created only after consent is granted.
 */
export function createAnalytics(options = {}) {
  const browserWindow = options.window ?? globalThis.window;
  const config = browserWindow?.EUDAPOLIS_ANALYTICS_CONFIG ?? {};
  const settings = { ...config, ...options };
  const storageKey = settings.storageKey || "eudapolis.anonymous_user_id";
  const document = options.document ?? globalThis.document;
  const injectedProviders = settings.providers ?? [];
  if (!Array.isArray(injectedProviders) ||
      injectedProviders.some(provider => !provider || typeof provider.track !== "function")) {
    throw new TypeError("Analytics providers must implement track(event).");
  }
  const providerSettings = {
    googleMeasurementId: settings.googleMeasurementId,
    leoCdpEnabled: settings.leoCdpEnabled === true,
  };
  const providers = [
    ...createAnalyticsProviders(providerSettings, browserWindow, document),
    ...injectedProviders,
  ];

  const sessionId = createRandomId();
  const sessionStartedAt = Date.now();
  const storedAgeGroup = readStorage(AGE_GROUP_STORAGE_KEY);
  let ageGroup = VALID_AGE_GROUPS.has(storedAgeGroup)
    ? storedAgeGroup
    : DEFAULT_AGE_GROUP;
  const storedConsent = readStorage(CONSENT_STORAGE_KEY);
  let consentChoice = storedConsent === "granted" || storedConsent === "denied"
    ? storedConsent
    : null;
  let consent = consentChoice === "granted";
  let userId = consent ? getOrCreateAnonymousUserId(storageKey) : null;
  let attemptNo = 1;
  const consentListeners = new Set();
  if (!consent) removeStorage(storageKey);

  if (consent) notifyProviders(providers, "setConsent", true);

  function setAgeGroup(nextAgeGroup) {
    ageGroup = VALID_AGE_GROUPS.has(nextAgeGroup)
      ? nextAgeGroup
      : DEFAULT_AGE_GROUP;
    writeStorage(AGE_GROUP_STORAGE_KEY, ageGroup);
    return ageGroup;
  }

  function setAttemptNo(nextAttemptNo) {
    const parsedAttempt = Number(nextAttemptNo);
    attemptNo =
      Number.isFinite(parsedAttempt) && parsedAttempt > 0
        ? Math.floor(parsedAttempt)
        : 1;
    return attemptNo;
  }

  function applyConsentChoice(choice) {
    if (choice === consentChoice) return consent;
    consentChoice = choice;
    consent = choice === "granted";
    if (consent) {
      userId ||= getOrCreateAnonymousUserId(storageKey);
    } else {
      userId = null;
      removeStorage(storageKey);
    }
    notifyProviders(providers, "setConsent", consent);
    for (const listener of consentListeners) {
      try {
        listener(consent);
      } catch (error) {
        console.warn("Analytics consent listener failed.", error);
      }
    }
    return consent;
  }

  function setConsent(nextConsent) {
    if (typeof nextConsent !== "boolean") {
      throw new TypeError("Analytics consent must be a boolean.");
    }
    const choice = nextConsent ? "granted" : "denied";
    writeStorage(CONSENT_STORAGE_KEY, choice);
    return applyConsentChoice(choice);
  }

  function subscribeConsent(listener) {
    if (typeof listener !== "function") {
      throw new TypeError("Analytics consent listener must be a function.");
    }
    consentListeners.add(listener);
    return () => consentListeners.delete(listener);
  }

  browserWindow?.addEventListener?.("storage", event => {
    if (event.key !== CONSENT_STORAGE_KEY && event.key !== null) return;
    const savedChoice = readStorage(CONSENT_STORAGE_KEY);
    applyConsentChoice(savedChoice === "granted" || savedChoice === "denied" ? savedChoice : null);
  });

  function track(eventName, properties = {}) {
    if (typeof eventName !== "string" || !eventName.trim()) {
      throw new TypeError("Analytics event name must be a non-empty string.");
    }
    if (
      properties === null ||
      typeof properties !== "object" ||
      Array.isArray(properties)
    ) {
      throw new TypeError("Analytics event properties must be an object.");
    }

    const event = {
      ...properties,
      event_name: eventName.trim(),
      user_id: userId,
      session_id: sessionId,
      timestamp: new Date().toISOString(),
      attempt_no: attemptNo,
      age_group: ageGroup,
    };

    if (consent) notifyProviders(providers, "track", event);
    if (settings.debug === true) {
      console.log(`[Eudapolis Analytics] ${event.event_name}`, event);
    }
    return event;
  }

  return Object.freeze({
    get userId() { return userId; },
    sessionId,
    track,
    setAgeGroup,
    setAttemptNo,
    setConsent,
    subscribeConsent,
    getConsent: () => consent,
    getConsentChoice: () => consentChoice,
    getAgeGroup: () => ageGroup,
    getAttemptNo: () => attemptNo,
    getDurationSeconds: () =>
      Math.max(0, Math.round((Date.now() - sessionStartedAt) / 1000)),
    getDevice: resolveDeviceClass,
    getTheme: resolveTheme,
  });
}

export default createAnalytics;
