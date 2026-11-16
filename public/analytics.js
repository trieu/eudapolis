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
const GUEST_PLAYER_STORAGE_PREFIX = "eudapolis.marketing.guest_started.";
const ACTIVATED_PLAYER_STORAGE_PREFIX = "eudapolis.marketing.activated.";
const ACTIVATION_BUILDING_THRESHOLD = 5;
const ACTIVATION_SIMULATION_THRESHOLD = 3;
const EVENT_METHODS = Object.freeze({
  sessionStart: "session_start",
  pageHidden: "page_hidden",
  pageVisible: "page_visible",
  sessionEnd: "session_end",
  lessonOpened: "lesson_opened",
  lessonClosed: "lesson_closed",
  testStarted: "test_started",
  questionViewed: "question_viewed",
  answerSelected: "answer_selected",
  testCompleted: "test_completed",
  energyEarned: "energy_earned",
  buildingUnlocked: "building_unlocked",
  noteSaved: "note_saved",
  cityMetricsChanged: "city_metrics_changed",
  cityEditedAfterRun: "city_edited_after_run",
  naturalAreaSelected: "natural_area_selected",
  buildingSelected: "building_selected",
  buildingPlaced: "building_placed",
  buildingRemoved: "building_removed",
  energySpent: "energy_spent",
  energyRefunded: "energy_refunded",
  energyInsufficient: "energy_insufficient",
  placementRejected: "placement_rejected",
  simulationStarted: "simulation_started",
  simulationEventTriggered: "simulation_event_triggered",
  simulationStageCompleted: "simulation_stage_completed",
  simulationCompleted: "simulation_completed",
  simulationRerun: "simulation_rerun",
  googleLoginSucceeded: "google_login_succeeded",
  guestPlayerStarted: "guest_player_started",
  accountAuthenticated: "account_authenticated",
  playerActivated: "player_activated",
});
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
 * The returned event API also owns session lifecycle and marketing activation
 * tracking; callers provide game and profile facts without managing dispatch.
 * `hostStorage` may provide `isEnabled()`, `getProfileId()`, and `writeBatch()`
 * callbacks for optional consented host persistence.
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
  const hostStorage = settings.hostStorage ?? null;
  if (hostStorage !== null &&
      (typeof hostStorage.isEnabled !== "function" ||
       typeof hostStorage.getProfileId !== "function" ||
       typeof hostStorage.writeBatch !== "function")) {
    throw new TypeError("Host analytics storage must implement isEnabled(), getProfileId(), and writeBatch().");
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
  let hostEvents = [];
  let hostEventsDirty = false;
  let hostWritePending = false;
  let consentGeneration = 0;
  let guestPlayerStartedThisSession = false;
  const activatedVisitorProfiles = new Set();
  let playerContext = null;
  let currentLesson = null;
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

  function canStoreHostEvents() {
    if (!consent || !hostStorage) return false;
    try {
      return hostStorage.isEnabled() === true;
    } catch (error) {
      console.warn("Host analytics storage availability check failed.", error);
      return false;
    }
  }

  function enqueueHostEvent(event) {
    if (!canStoreHostEvents()) return;
    hostEvents.push(event);
    if (hostEvents.length > 500) hostEvents.shift();
    hostEventsDirty = true;
  }

  async function flushHostEvents() {
    if (!hostEventsDirty || !hostEvents.length || hostWritePending || !canStoreHostEvents()) return false;

    let profileId;
    try {
      profileId = hostStorage.getProfileId();
    } catch (error) {
      console.warn("Host analytics profile lookup failed.", error);
      return false;
    }
    if (profileId == null || profileId === "") return false;

    const events = hostEvents.splice(0, hostEvents.length);
    const generation = consentGeneration;
    hostEventsDirty = false;
    hostWritePending = true;
    try {
      await hostStorage.writeBatch({
        profileId,
        sessionId,
        batchId: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
        events,
      });
      return true;
    } catch (error) {
      console.warn("Analytics persistence failed; retaining events for retry.", error);
      let sameProfile = false;
      if (consent && consentGeneration === generation && canStoreHostEvents()) {
        try {
          sameProfile = hostStorage.getProfileId() === profileId;
        } catch (profileError) {
          console.warn("Host analytics profile recheck failed.", profileError);
        }
      }
      if (sameProfile) {
        hostEvents.unshift(...events);
        hostEventsDirty = true;
      }
      return false;
    } finally {
      hostWritePending = false;
    }
  }

  function applyConsentChoice(choice) {
    if (choice === consentChoice) return consent;
    consentChoice = choice;
    consentGeneration += 1;
    consent = choice === "granted";
    if (consent) {
      userId ||= getOrCreateAnonymousUserId(storageKey);
    } else {
      userId = null;
      removeStorage(storageKey);
      hostEvents = [];
      hostEventsDirty = false;
      clearMarketingMarkers();
      guestPlayerStartedThisSession = false;
    }
    notifyProviders(providers, "setConsent", consent);
    for (const listener of consentListeners) {
      try {
        listener(consent);
      } catch (error) {
        console.warn("Analytics consent listener failed.", error);
      }
    }
    if (consent) {
      trackGuestPlayerStarted();
      trackPlayerActivation();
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

    if (consent) {
      notifyProviders(providers, "track", event);
      enqueueHostEvent(event);
    }
    if (settings.debug === true) {
      console.log(`[Eudapolis Analytics] ${event.event_name}`, event);
    }
    return event;
  }

  function clearMarketingMarkers() {
    try {
      const storage = globalThis.localStorage;
      if (storage) {
        const keys = [];
        for (let index = 0; index < storage.length; index += 1) {
          const key = storage.key(index);
          if (key?.startsWith(GUEST_PLAYER_STORAGE_PREFIX) ||
              key?.startsWith(ACTIVATED_PLAYER_STORAGE_PREFIX)) keys.push(key);
        }
        keys.forEach(key => storage.removeItem(key));
      }
    } catch (error) {
      console.warn("Could not clear marketing tracking state.", error);
    }
    activatedVisitorProfiles.clear();
  }

  function marketingMarkerExists(key) {
    try {
      return globalThis.localStorage?.getItem(key) === "1";
    } catch (error) {
      console.warn("Could not read marketing tracking state.", error);
      return false;
    }
  }

  function saveMarketingMarker(key) {
    try {
      globalThis.localStorage?.setItem(key, "1");
    } catch (error) {
      console.warn("Could not save marketing tracking state.", error);
    }
  }

  function hasContactInformation(profile) {
    const hasName = typeof profile.name === "string" && profile.name.trim().length > 0;
    const hasEmail = [profile.email, profile.local_email].some(
      email => typeof email === "string" && email.trim().length > 0
    );
    return hasName && hasEmail;
  }

  function trackGuestPlayerStarted() {
    if (!playerContext || playerContext.authenticated ||
        guestPlayerStartedThisSession || !consent) return;

    guestPlayerStartedThisSession = true;
    if (userId) saveMarketingMarker(`${GUEST_PLAYER_STORAGE_PREFIX}${userId}`);
    track(EVENT_METHODS.guestPlayerStarted);
  }

  function hasGuestPlayerStarted() {
    if (guestPlayerStartedThisSession) return true;
    return consent && userId &&
      marketingMarkerExists(`${GUEST_PLAYER_STORAGE_PREFIX}${userId}`);
  }

  function trackPlayerActivation() {
    if (!playerContext || !playerContext.authenticated ||
        !playerContext.contactInfoComplete || !consent ||
        !hasGuestPlayerStarted() || !playerContext.profileId ||
        playerContext.unlockedBuildingCount < ACTIVATION_BUILDING_THRESHOLD ||
        playerContext.simulationRunCount < ACTIVATION_SIMULATION_THRESHOLD) return false;

    const identity = `${userId}:${playerContext.profileId}`;
    if (activatedVisitorProfiles.has(identity)) return false;
    const markerKey = `${ACTIVATED_PLAYER_STORAGE_PREFIX}${identity}`;
    if (marketingMarkerExists(markerKey)) {
      activatedVisitorProfiles.add(identity);
      return false;
    }

    track(EVENT_METHODS.playerActivated, {
      contact_info_complete: true,
      unlocked_building_count: playerContext.unlockedBuildingCount,
      simulation_run_count: playerContext.simulationRunCount,
    });
    activatedVisitorProfiles.add(identity);
    saveMarketingMarker(markerKey);
    return true;
  }

  /** Update profile/progression facts used for consented guest and activation tracking. */
  function updatePlayerContext(context, options = {}) {
    if (!context || typeof context !== "object" || Array.isArray(context) ||
        !options || typeof options !== "object" || Array.isArray(options)) {
      throw new TypeError("Player analytics context is invalid.");
    }
    const { profile, unlockedBuildingTypes, simulationRunCount } = context;
    const { evaluateActivation = true } = options;
    if (typeof evaluateActivation !== "boolean") {
      throw new TypeError("Player analytics activation option must be a boolean.");
    }
    if (!profile || typeof profile !== "object" || Array.isArray(profile) ||
        typeof profile.authenticated !== "boolean" ||
        (profile.id != null && typeof profile.id !== "string") ||
        !Array.isArray(unlockedBuildingTypes) ||
        unlockedBuildingTypes.some(type => typeof type !== "string" || !type.trim()) ||
        !Number.isFinite(simulationRunCount) || simulationRunCount < 0) {
      throw new TypeError("Player analytics context is invalid.");
    }

    playerContext = {
      profileId: profile.id || null,
      authenticated: profile.authenticated,
      contactInfoComplete: hasContactInformation(profile),
      unlockedBuildingCount: new Set(unlockedBuildingTypes).size,
      simulationRunCount,
    };
    trackGuestPlayerStarted();
    return evaluateActivation ? trackPlayerActivation() : false;
  }

  /** Record an authenticated account action without sending profile identifiers or contact values. */
  function recordAccountAuthenticated(details) {
    if (!details || typeof details !== "object" || Array.isArray(details)) {
      throw new TypeError("Account authentication analytics details are invalid.");
    }
    const { provider, action, profile, unlockedBuildingTypes, simulationRunCount } = details;
    if (!["local", "google"].includes(provider) ||
        !["register", "sign_in", "link"].includes(action)) {
      throw new TypeError("Account authentication analytics details are invalid.");
    }
    if (profile?.authenticated !== true) {
      throw new TypeError("Account authentication analytics requires an authenticated profile.");
    }
    updatePlayerContext({
      profile,
      unlockedBuildingTypes,
      simulationRunCount,
    }, { evaluateActivation: false });
    track(EVENT_METHODS.accountAuthenticated, {
      provider,
      action,
      contact_info_complete: playerContext.contactInfoComplete,
    });
    return trackPlayerActivation();
  }

  function closeCurrentLesson(clear = false) {
    if (!currentLesson) return null;
    let event = null;
    if (currentLesson.openedAt !== null) {
      event = track(EVENT_METHODS.lessonClosed, {
        ...currentLesson.properties,
        dwell_s: Math.max(0, Math.round((Date.now() - currentLesson.openedAt) / 1000)),
      });
      currentLesson.openedAt = null;
    }
    if (clear) currentLesson = null;
    return event;
  }

  /** Flatten stable lesson metadata into each learning event for provider compatibility. */
  function getLessonEventProperties(lesson, properties = {}) {
    if (!lesson || typeof lesson !== "object" || Array.isArray(lesson) ||
        typeof lesson.id !== "string" || !lesson.id.trim() ||
        typeof lesson.title !== "string" || !lesson.title.trim() ||
        typeof lesson.difficulty !== "string" || !lesson.difficulty.trim() ||
        (lesson.primaryMediaUrl != null && typeof lesson.primaryMediaUrl !== "string") ||
        !properties || typeof properties !== "object" || Array.isArray(properties)) {
      throw new TypeError("Lesson analytics data is invalid.");
    }

    return {
      ...properties,
      lesson_id: lesson.id,
      lesson_title: lesson.title,
      difficulty: lesson.difficulty,
      primary_media_url: lesson.primaryMediaUrl ?? null,
    };
  }

  function trackLessonEvent(method, lesson, properties = {}) {
    return track(EVENT_METHODS[method], getLessonEventProperties(lesson, properties));
  }

  const internallyManagedEvents = new Set([
    "sessionStart",
    "pageHidden",
    "pageVisible",
    "sessionEnd",
    "guestPlayerStarted",
    "accountAuthenticated",
    "playerActivated",
  ]);
  const events = Object.fromEntries(
    Object.entries(EVENT_METHODS)
      .filter(([method]) => !internallyManagedEvents.has(method))
      .map(([method, eventName]) => [
        method,
        (properties = {}) => track(eventName, properties),
      ])
  );
  events.lessonOpened = (lesson, properties = {}) => {
    const lessonProperties = getLessonEventProperties(lesson, properties);
    closeCurrentLesson();
    currentLesson = {
      properties: lessonProperties,
      openedAt: Date.now(),
    };
    return track(EVENT_METHODS.lessonOpened, lessonProperties);
  };
  events.lessonClosed = () => closeCurrentLesson(true);
  events.testStarted = (lesson, properties = {}) =>
    trackLessonEvent("testStarted", lesson, properties);
  events.questionViewed = (lesson, properties = {}) =>
    trackLessonEvent("questionViewed", lesson, properties);
  events.answerSelected = (lesson, properties = {}) =>
    trackLessonEvent("answerSelected", lesson, properties);
  events.testCompleted = (lesson, properties = {}) =>
    trackLessonEvent("testCompleted", lesson, properties);
  events.energyEarned = (lesson, properties = {}) =>
    trackLessonEvent("energyEarned", lesson, properties);
  events.buildingUnlocked = (lesson, properties = {}) =>
    trackLessonEvent("buildingUnlocked", lesson, properties);
  events.noteSaved = (lesson, properties = {}) =>
    trackLessonEvent("noteSaved", lesson, properties);

  function reopenCurrentLesson() {
    if (!currentLesson || currentLesson.openedAt !== null) return;
    currentLesson.openedAt = Date.now();
    track(EVENT_METHODS.lessonOpened, {
      ...currentLesson.properties,
      is_reopen: true,
    });
  }

  let sessionEnded = false;
  function endSession() {
    if (sessionEnded) return;
    sessionEnded = true;
    closeCurrentLesson();
    track(EVENT_METHODS.sessionEnd, { duration_s: getDurationSeconds() });
    void flushHostEvents();
  }

  document?.addEventListener?.("visibilitychange", () => {
    if (document.hidden) {
      track(EVENT_METHODS.pageHidden);
      closeCurrentLesson();
      void flushHostEvents();
      return;
    }
    track(EVENT_METHODS.pageVisible);
    reopenCurrentLesson();
  });
  browserWindow?.addEventListener?.("pagehide", endSession);
  browserWindow?.addEventListener?.("beforeunload", () => { void flushHostEvents(); });
  if (typeof browserWindow?.setInterval === "function") {
    browserWindow.setInterval(() => { void flushHostEvents(); }, 8000);
  }

  const getDurationSeconds = () =>
    Math.max(0, Math.round((Date.now() - sessionStartedAt) / 1000));
  track(EVENT_METHODS.sessionStart, {
    device: resolveDeviceClass(),
    theme: resolveTheme(),
  });

  return Object.freeze({
    get userId() { return userId; },
    sessionId,
    track,
    events: Object.freeze(events),
    setPlayerContext: updatePlayerContext,
    recordAccountAuthenticated,
    flush: flushHostEvents,
    setAgeGroup,
    setAttemptNo,
    setConsent,
    subscribeConsent,
    getConsent: () => consent,
    getConsentChoice: () => consentChoice,
    getAgeGroup: () => ageGroup,
    getAttemptNo: () => attemptNo,
    getDurationSeconds,
    getDevice: resolveDeviceClass,
    getTheme: resolveTheme,
  });
}

export default createAnalytics;
