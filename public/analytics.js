/**
 * Eudapolis client-side analytics.
 *
 * This module intentionally logs events to the browser console only. It does not
 * send analytics to a third-party endpoint. The anonymous user ID is persisted
 * locally; the session ID is regenerated each page load.
 */

const DEFAULT_AGE_GROUP = "unknown";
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
    // Private browsing / restrictive storage settings should not break the app.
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
  if (explicitTheme === "dark" || explicitTheme === "light")
    return explicitTheme;

  try {
    return globalThis.matchMedia?.("(prefers-color-scheme: dark)").matches
      ? "dark"
      : "light";
  } catch {
    return "light";
  }
}

/**
 * Create a fresh analytics context for this browser tab/session.
 *
 * Every event emitted by track() includes:
 * user_id, session_id, timestamp, attempt_no and age_group.
 */
export function createAnalytics(options = {}) {
  const storageKey = options.storageKey || "eudapolis.anonymous_user_id";
  const userId = getOrCreateAnonymousUserId(storageKey);
  const sessionId = createRandomId();
  const sessionStartedAt = Date.now();

  const storedAgeGroup = readStorage("eudapolis.analytics.age_group");
  let ageGroup = VALID_AGE_GROUPS.has(storedAgeGroup)
    ? storedAgeGroup
    : DEFAULT_AGE_GROUP;
  let attemptNo = 1;

  function setAgeGroup(nextAgeGroup) {
    ageGroup = VALID_AGE_GROUPS.has(nextAgeGroup)
      ? nextAgeGroup
      : DEFAULT_AGE_GROUP;
    writeStorage("eudapolis.analytics.age_group", ageGroup);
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
      event_name: eventName.trim(),
      ...properties,
      // Common properties are written last so callers cannot override them.
      user_id: userId,
      session_id: sessionId,
      timestamp: new Date().toISOString(),
      attempt_no: attemptNo,
      age_group: ageGroup,
    };

    console.log(`[Eudapolis Analytics] ${event.event_name}`, event);
    return event;
  }

  return Object.freeze({
    userId,
    sessionId,
    track,
    setAgeGroup,
    setAttemptNo,
    getAgeGroup: () => ageGroup,
    getAttemptNo: () => attemptNo,
    getDurationSeconds: () =>
      Math.max(0, Math.round((Date.now() - sessionStartedAt) / 1000)),
    getDevice: resolveDeviceClass,
    getTheme: resolveTheme,
  });
}

export default createAnalytics;
