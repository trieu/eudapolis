const EXCLUDED_PROVIDER_FIELDS = new Set([
  "account_id",
  "account_name",
  "address",
  "anonymous_id",
  "age_group",
  "auth_token",
  "credential",
  "customer_id",
  "date_of_birth",
  "display_name",
  "email",
  "email_address",
  "event_name",
  "first_name",
  "full_name",
  "ip_address",
  "last_name",
  "local_email",
  "login_email",
  "name",
  "password",
  "phone",
  "phone_number",
  "profile_id",
  "session_id",
  "timestamp",
  "token",
  "user_id",
  "user_name",
  "username",
  "visitor_id",
]);
const MAX_PROVIDER_PARAMETERS = 25;
const LEO_LOG_DOMAIN = "beta.leocdp.com";
const LEO_TRACKING_URI = "/data/api/v1/tracking/logs";
const LEO_CDN_HOST = "gcore.jsdelivr.net/gh/LEO-CDP/leo-customer360@main";
const LEO_PROXY_PATH = "/customer360-event-api/static/c360-web-sdk/observer/leo.proxy.js";
const LEO_PENDING_EVENT_LIMIT = 100;
const UTM_PARAMETERS = ["utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content"];

function providerParameters(event) {
  const parameters = {};
  for (const [key, value] of Object.entries(event)) {
    const providerKey = key.replace(/([a-z0-9])([A-Z])/g, "$1_$2").toLowerCase();
    if (EXCLUDED_PROVIDER_FIELDS.has(providerKey) ||
        !/^[a-zA-Z][a-zA-Z0-9_]{0,39}$/.test(providerKey) ||
        (typeof value !== "string" && typeof value !== "number" && typeof value !== "boolean") ||
        (typeof value === "number" && !Number.isFinite(value))) {
      continue;
    }

    parameters[providerKey] = typeof value === "string"
      ? value.slice(0, 100)
      : typeof value === "boolean" ? Number(value) : value;
    if (Object.keys(parameters).length === MAX_PROVIDER_PARAMETERS) break;
  }
  return parameters;
}

function createGoogleAnalyticsProvider(measurementId, browserWindow, document) {
  if (!measurementId) return null;
  if (typeof measurementId !== "string" || !/^G-[A-Z0-9]+$/.test(measurementId)) {
    throw new TypeError("Google Analytics measurement ID must use the G-XXXXXXXX format.");
  }
  if (!browserWindow || !document) {
    throw new Error("Google Analytics requires a browser window and document.");
  }

  let configured = false;

  function initialize() {
    const shouldLoadScript = !document.getElementById("eudapolis-google-analytics");
    if (shouldLoadScript && (!document.body || typeof document.body.appendChild !== "function")) {
      throw new Error("Google Analytics requires a document body to load its tag.");
    }

    browserWindow.dataLayer ||= [];
    if (typeof browserWindow.gtag !== "function") {
      browserWindow.gtag = function gtag() {
        browserWindow.dataLayer.push(arguments);
      };
    }

    const gtag = browserWindow.gtag;
    if (!configured) {
      gtag("consent", "default", {
        analytics_storage: "denied",
        ad_storage: "denied",
        ad_user_data: "denied",
        ad_personalization: "denied",
      });
      gtag("js", new Date());
      gtag("consent", "update", {
        analytics_storage: "granted",
        ad_storage: "denied",
        ad_user_data: "denied",
        ad_personalization: "denied",
      });
      gtag("config", measurementId, { send_page_view: true });
      configured = true;

      if (shouldLoadScript) {
        const script = document.createElement("script");
        script.id = "eudapolis-google-analytics";
        script.async = true;
        script.src = `https://www.googletagmanager.com/gtag/js?id=${encodeURIComponent(measurementId)}`;
        script.addEventListener("error", () => {
          console.warn("Google Analytics tag could not be loaded.");
        }, { once: true });
        document.body.appendChild(script);
      }
      return;
    }

    gtag("consent", "update", {
      analytics_storage: "granted",
      ad_storage: "denied",
      ad_user_data: "denied",
      ad_personalization: "denied",
    });
  }

  return {
    name: "Google Analytics",
    setConsent(granted) {
      if (granted) {
        initialize();
      } else if (configured) {
        browserWindow.gtag("consent", "update", {
          analytics_storage: "denied",
          ad_storage: "denied",
          ad_user_data: "denied",
          ad_personalization: "denied",
        });
      }
    },
    track(event) {
      if (configured) {
        browserWindow.gtag("event", event.event_name, providerParameters(event));
      }
    },
  };
}

function createLeoCdpProvider(options, browserWindow, document) {
  if (!browserWindow || !document) {
    throw new Error("LEO CDP requires a browser window and document.");
  }
  const sourceId = options.leoC360SourceId;
  const logDomain = options.leoObserverLogDomain || LEO_LOG_DOMAIN;
  const cdnHost = options.leoObserverCdnJS || LEO_CDN_HOST;
  if (typeof sourceId !== "string" ||
      !/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(sourceId)) {
    throw new TypeError("LEO CDP source ID must be a UUID.");
  }
  if (/[/?#@]/.test(logDomain) || /^(https?:)?\/\//i.test(cdnHost) || /[?#]/.test(cdnHost)) {
    throw new TypeError("LEO CDP log domain or CDN path is invalid.");
  }

  let ready = false;
  let loading = false;
  let loaded = false;
  let consent = false;
  let pendingEvents = [];
  let previousReadyCallback = null;
  let pageViewRecorded = false;
  let consentGeneration = 0;
  const synchronizedLinks = new Map();
  browserWindow.leoTrackingConsent = false;

  function parseDataUTM() {
    const search = new URLSearchParams(browserWindow.location.search);
    return Object.fromEntries(UTM_PARAMETERS.flatMap(parameter => {
      const value = search.get(parameter);
      return value ? [[parameter, value.slice(0, 100)]] : [];
    }));
  }

  function sendEvent(event) {
    const proxy = browserWindow.LeoObserverProxy;
    if (!consent || typeof proxy?.recordActionEvent !== "function") return false;
    try {
      return proxy.recordActionEvent(event.event_name, providerParameters(event)) !== false;
    } catch (error) {
      console.warn("LEO CDP action tracking failed.", error);
      return false;
    }
  }

  function flushPendingEvents() {
    const events = pendingEvents;
    pendingEvents = [];
    for (const event of events) {
      if (!sendEvent(event)) {
        console.warn("LEO CDP could not accept an Eudapolis gameplay event.");
      }
    }
  }

  function recordPageView() {
    const observer = browserWindow.LeoObserver;
    if (typeof observer?.recordEventPageView !== "function") {
      console.warn("LEO CDP proxy is ready but page-view tracking is unavailable.");
      return;
    }
    try {
      observer.recordEventPageView(parseDataUTM());
      pageViewRecorded = true;
    } catch (error) {
      console.warn("LEO CDP page-view tracking failed.", error);
    }
  }

  function decorateOutboundLinks(visitorId) {
    if (!consent || visitorId == null || typeof document.querySelectorAll !== "function") return;
    for (const link of document.querySelectorAll("a[href]")) {
      try {
        const url = new URL(link.href, browserWindow.location.href);
        if (!["http:", "https:"].includes(url.protocol) || url.host === browserWindow.location.host) continue;

        const previous = synchronizedLinks.get(link);
        const originalHref = previous?.originalHref ?? link.href;
        url.searchParams.set("leosyn", String(visitorId));
        link.href = url.href;
        synchronizedLinks.set(link, { originalHref, synchronizedHref: link.href });
      } catch (error) {
        console.warn("LEO CDP could not synchronize an outbound link.", error);
      }
    }
  }

  function restoreOutboundLinks() {
    for (const [link, hrefs] of synchronizedLinks) {
      if (link.href === hrefs.synchronizedHref) link.href = hrefs.originalHref;
    }
    synchronizedLinks.clear();
  }

  function synchronizeVisitorId() {
    const proxy = browserWindow.LeoObserverProxy;
    if (typeof proxy?.synchLeoVisitorId !== "function") return;
    const generation = consentGeneration;
    try {
      proxy.synchLeoVisitorId(visitorId => {
        if (!consent || generation !== consentGeneration || visitorId == null) return;
        decorateOutboundLinks(visitorId);
        if (typeof browserWindow.synchLeoCdpToGA4 === "function") {
          browserWindow.synchLeoCdpToGA4(visitorId);
        }
      });
    } catch (error) {
      console.warn("LEO CDP visitor synchronization failed.", error);
    }
  }

  function setSdkConsent(granted) {
    const proxy = browserWindow.LeoObserverProxy;
    if (typeof proxy?.setConsent !== "function") return;
    try {
      proxy.setConsent(granted);
    } catch (error) {
      console.warn("LEO CDP could not update SDK consent.", error);
    }
  }

  function onProxyReady(session) {
    if (!consent) return;
    if (typeof previousReadyCallback === "function" && previousReadyCallback !== onProxyReady) {
      try {
        previousReadyCallback(session);
      } catch (error) {
        console.warn("Previous LEO CDP ready callback failed.", error);
      }
    }
    ready = true;
    if (!pageViewRecorded) recordPageView();
    synchronizeVisitorId();
    flushPendingEvents();
  }

  function loadProxy() {
    if (loading || loaded) return;
    loading = true;
    browserWindow.leoC360SourceId = sourceId;
    browserWindow.leoObserverBatchSize = 10;
    browserWindow.leoObserverLogDomain = logDomain;
    browserWindow.leoObserverTrackingUri = LEO_TRACKING_URI;
    browserWindow.leoObserverTrackingEndpoint = `https://${logDomain}${LEO_TRACKING_URI}`;
    browserWindow.leoObserverCdnJS = cdnHost;
    browserWindow.srcTouchpointName = encodeURIComponent(document.title);
    browserWindow.srcTouchpointUrl = encodeURIComponent(browserWindow.location.href);
    browserWindow.leoTrackingConsent = consent;

    let src = `https://${cdnHost}${LEO_PROXY_PATH}`;
    if (src === "" || !/^(https?:)?\/\//i.test(src)) {
      src = `https://${logDomain}/data/cdp-sdk/observer/leo.proxy.js`;
    }
    previousReadyCallback = browserWindow.leoObserverProxyReady;
    browserWindow.leoObserverProxyReady = onProxyReady;

    const script = document.createElement("script");
    script.async = true;
    script.defer = true;
    script.src = src;
    script.addEventListener("load", () => {
      loading = false;
      loaded = true;
    }, { once: true });
    script.addEventListener("error", () => {
      loading = false;
      loaded = false;
      console.warn("LEO CDP observer script could not be loaded.");
    }, { once: true });

    if (!document.body || typeof document.body.appendChild !== "function") {
      loading = false;
      throw new Error("LEO CDP requires a document body to load its observer script.");
    }
    document.body.appendChild(script);
  }

  return {
    name: "LEO CDP",
    setConsent(granted) {
      consent = granted === true;
      browserWindow.leoTrackingConsent = consent;
      if (!granted) {
        consentGeneration += 1;
        ready = false;
        pageViewRecorded = false;
        pendingEvents = [];
        restoreOutboundLinks();
        setSdkConsent(false);
        return;
      }
      setSdkConsent(true);
      if (ready) {
        if (!pageViewRecorded) recordPageView();
        flushPendingEvents();
        synchronizeVisitorId();
        return;
      }
      if (browserWindow.LeoObserverProxy?.isReady) {
        onProxyReady();
        return;
      }
      loadProxy();
    },
    track(event) {
      if (!consent) return;
      if (ready) {
        if (!sendEvent(event)) {
          console.warn("LEO CDP could not accept an Eudapolis gameplay event.");
        }
        return;
      }
      if (pendingEvents.length === LEO_PENDING_EVENT_LIMIT) {
        pendingEvents.shift();
        console.warn("LEO CDP analytics queue is full; dropping the oldest event.");
      }
      pendingEvents.push(event);
    },
  };
}

/** Create the configured third-party event providers. */
export function createAnalyticsProviders(options = {}, browserWindow = globalThis.window, document = globalThis.document) {
  const providers = [];
  const factories = [["Google Analytics", () =>
    createGoogleAnalyticsProvider(options.googleMeasurementId, browserWindow, document)]];
  if (options.leoC360SourceId) {
    factories.push(["LEO CDP", () => createLeoCdpProvider(options, browserWindow, document)]);
  }
  for (const [name, create] of factories) {
    try {
      const provider = create();
      if (provider) providers.push(provider);
    } catch (error) {
      console.error(`${name} is disabled because its configuration is invalid.`, error);
    }
  }
  return providers;
}
