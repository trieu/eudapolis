// Eudapolis application main script

    import { CityMapView } from './mapview.js';
    import { SimulationMapOverlay, effectiveSimulationInputs } from './simulation-map.js';
    import { AnalyticsConsentController } from './analytics-consent.js';
    import { createAnalytics } from './analytics.js';
    import { BackgroundMusic } from './background-music.js';
    import { findBuildingAnchorAt, getBuildingFootprint, getBuildingFootprintTiles } from './building-models/footprints.js';

    const $ = window.jQuery;
    if (!$) throw new Error("jQuery must load before the Eudapolis application.");
    const Handlebars = window.Handlebars;
    if (!Handlebars) throw new Error("Handlebars must load before the Eudapolis application.");
    const templateCache = new Map();
    const renderTemplate = (id, data) => {
      let template = templateCache.get(id);
      if (!template) {
        const element = document.getElementById(id);
        if (!element) throw new Error(`Missing Handlebars template: ${id}`);
        template = Handlebars.compile(element.textContent.trim());
        templateCache.set(id, template);
      }
      return template(data);
    };

    let analytics;
    let W, H, CELL, RX, NATURAL_AREAS = new Map();
    let selectedMapId = new URL(window.location.href).searchParams.get("map");
    let selectedMap = null, defaultGrid = null, cityMapPage = 1, cityMapRequest = 0, cityMapPageCount = 1, cityMapSwitching = false;
    const mapHeaders = () => selectedMapId ? { "X-City-Map": selectedMapId } : {};
    let BUILDING_DEFINITIONS = {};
    let LESSONS = [];
    let LESSON_INDEX_BY_ID = new Map();
    let lessonPageItems = [];
    let lessonPageTotal = 0;
    let lessonPageRequest = 0;
    const CATALOG_VERSION = "scenarios-v1", LESSON_PAGE_SIZE = 6;
    const CITY_MAP_PAGE_SIZE = 3;
    let lessonLevel = "easy", lessonPage = 0;
    let lessonPath = [];
    let buildingCategory = "housing";
    const BUILDING_CATEGORIES = { other: "Other" };
    const BUILDING_CATEGORY_ICONS = {
      housing: "bi-house", local_business: "bi-shop", industry_logistics: "bi-building-gear",
      transport_networks: "bi-signpost-2", public_transit: "bi-bus-front",
      green_space: "bi-tree", healthcare: "bi-heart-pulse", education: "bi-mortarboard",
      community_services: "bi-people", culture_recreation: "bi-palette",
      water_supply: "bi-droplet", sanitation_waste: "bi-recycle",
      energy_utilities: "bi-lightning-charge", emergency_response: "bi-life-preserver",
      public_safety: "bi-shield-check", food_systems: "bi-basket",
      flood_protection: "bi-water", climate_adaptation: "bi-tree-fill",
      digital_connectivity: "bi-wifi", civic_governance: "bi-building", religion: "bi-buildings",
      other: "bi-grid"
    };
    const categoryForBuilding = building =>
      Object.hasOwn(BUILDING_CATEGORIES, building.category) ? building.category : "other";
    function configureBuildingCategories(categories) {
      Object.keys(BUILDING_CATEGORIES).forEach(category => {
        if (category !== "other") delete BUILDING_CATEGORIES[category];
      });
      categories.forEach(category => {
        BUILDING_CATEGORIES[category.id] = category.label;
      });
    }
    let appInitialized = false;
    const updateViewportHeight = () => {
      const viewportHeight = window.visualViewport?.height || window.innerHeight;
      document.documentElement.style.setProperty("--viewport-height", `${Math.round(viewportHeight)}px`);
    };
    updateViewportHeight();
    window.visualViewport?.addEventListener("resize", updateViewportHeight, { passive: true });
    window.addEventListener("resize", updateViewportHeight, { passive: true });

    let map = {}, energy = 6, sel = "home", hv = null, done = {}, notes = [], noteDrafts = {}, cur = -1, tq = null, quizResult = null;
    let stress = 0, run = false, collapsed = 0, TL = [], simulationSummary = null;
    let simulationInputs = null, simulationForecast = null, simulationInputYear = null;
    let simulationMedia = null, simulationMediaRequest = 0;
    let lowEnergyDialogShown = false;
    let DB = null, USR = null, UID = null, cons = false, saveTimer = 0;
    let currentQuizStartedAt = 0, currentQuestionStartedAt = 0;
    const visitedLessons = new Set(), quizAttemptCounts = {},
      css = name => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
    let simulationAttemptCount = 0, previousSimulationScore = null, cityChangesSinceRun = 0, hasCompletedSimulation = false;
    let googleIdentityInitialized = false, googleIntent = "login", googleBusy = false, profileState = null, accountMode = "profile";
    let GOOGLE_CONFIG = window.EUDAPOLIS_AUTH_CONFIG || {
      googleClientId: "YOUR_GOOGLE_CLIENT_ID.apps.googleusercontent.com",
      googleAuthEndpoint: "/api/auth/google"
    };
    let cityMetrics = null, lastMetricsRequest = "", metricsRequestNumber = 0;
    let selectedBuildingDetails = null, buildingDetailsRequest = 0;
    let historyPage = 1, historyPages = 1, historyRequest = 0;
    let leaderboardPage = 1, leaderboardPages = 1, leaderboardRequest = 0, leaderboardResultRequest = 0;
    let lastRunId = null, progressReady = false, progressRevision = 0, progressOwner = null;
    let progressSaved = "", progressPromise = null, progressPaused = false, progressConflict = false, progressSaveTimer = 0;
    let progressLastAttempt = null, progressStorageAvailable = true, hadSavedProgress = false;
    let progressStatusState = null;
    let progressTabId;
    try {
      progressTabId = sessionStorage.getItem("eudapolis.progress.tab");
      const navigation = performance.getEntriesByType("navigation")[0];
      if (!progressTabId || (window.opener && navigation?.type === "navigate")) {
        progressTabId = crypto.randomUUID();
        sessionStorage.setItem("eudapolis.progress.tab", progressTabId);
      }
    } catch (error) {
      console.warn("Progress recovery storage unavailable:", error);
      progressTabId = null;
      progressStorageAvailable = false;
    }
    const setStatusMessage = message => { $("#msg").text(message); };
    let roadTileNotification;
    analytics = createAnalytics({
      hostStorage: {
        isEnabled: () => Boolean(cons && DB && UID),
        getProfileId: () => UID,
        writeBatch: ({ profileId, sessionId, batchId, events }) =>
          DB.doc(`ev/${profileId}/s/${sessionId}/batches/${batchId}`).set({
            uid: profileId,
            sid: sessionId,
            events,
          }),
      },
    });

    // -------- code for reusable notification component UI
    class ModalNotification {
      constructor(dialog, titleElement, messageElement, closeButton) {
        if (!dialog || !titleElement || !messageElement || !closeButton) {
          throw new Error("Notification modal is missing a required element.");
        }
        this.dialog = dialog;
        this.titleElement = titleElement;
        this.messageElement = messageElement;
        closeButton.addEventListener("click", () => this.close());
        dialog.addEventListener("cancel", () => this.close());
      }

      show(message, title) {
        this.titleElement.textContent = title;
        this.messageElement.textContent = message;
        if (!this.dialog.open) this.dialog.showModal();
      }

      close() {
        if (this.dialog.open) this.dialog.close();
      }
    }

    const showErrorDialog = message => {
      $("#error-dialog-message").text(message);
      const dialog = $("#error-dialog")[0];
      if (!dialog.open) dialog.showModal();
    };
    const setContentLoading = visible => {
      const dialog = $("#content-loading-dialog")[0];
      if (!dialog) return;
      if (visible && !dialog.open) {
        dialog.showModal();
      } else if (!visible && dialog.open) {
        dialog.close();
      }
    };
    function showLowEnergyGuidance(force = false) {
      const dialog = $("#low-energy-dialog")[0];
      if (!dialog) return;
      if (energy >= 2) {
        lowEnergyDialogShown = false;
        if (dialog.open) dialog.close();
        return;
      }
      if (lowEnergyDialogShown && !force) return;
      lowEnergyDialogShown = true;
      $("#low-energy-value").text(energy);
      if (!dialog.open) dialog.showModal();
    }
    const isEasyCategoryStarter = lesson =>
      lesson?.difficulty === "easy" && typeof lesson.unlockCategoryId === "string" &&
      lesson.id === `${lesson.unlockCategoryId}-easy-001`;
    const isValidEasyLessonPath = path => {
      if (!Array.isArray(path) || path.length !== 21 || new Set(path).size !== 21) return false;
      const pathLessons = path.map(id => LESSONS[LESSON_INDEX_BY_ID.get(id)]);
      return pathLessons.every(isEasyCategoryStarter) &&
        new Set(pathLessons.map(lesson => lesson.unlockCategoryId)).size === 21;
    };
    const categoryStarterIndex = category => LESSONS.findIndex(lesson =>
      lesson.unlockCategoryId === category && isEasyCategoryStarter(lesson));
    const categoryLesson = category => {
      if (!lessonPath.length) {
        const index = categoryStarterIndex(category);
        return index >= 0 && (done[index] ?? -1) >= 3 ? index : -1;
      }
      for (const id of lessonPath) {
        const index = LESSON_INDEX_BY_ID.get(id);
        if (index === undefined || (done[index] ?? -1) < 3) break;
        if (LESSONS[index].unlockCategoryId === category) return index;
      }
      return -1;
    };
    const lessonUnlockBuildings = lessonIndex => {
      const lesson = LESSONS[lessonIndex];
      if (!lesson || (lessonPath.length
        ? !lessonPath.includes(lesson.id)
        : !isEasyCategoryStarter(lesson))) return [];
      return Object.entries(BUILDING_DEFINITIONS).filter(([, building]) =>
        building.category === lesson.unlockCategoryId && building.unlockLesson !== -1);
    };
    const isBuildingUnlocked = type => {
      const building = BUILDING_DEFINITIONS[type];
      return building.unlockLesson === -1 || categoryLesson(building.category) >= 0;
    };
    const getBuildingMasteryMultiplier = type => {
      const building = BUILDING_DEFINITIONS[type];
      if (building.unlockLesson === -1) return 1;
      const index = lessonPath.length
        ? categoryLesson(building.category)
        : categoryStarterIndex(building.category);
      return .5 + (done[index] || 0) / 6;
    };

    class LocaleService {
      constructor($languageSelect) {
        this.$languageSelect = $languageSelect;
        this.content = null;
        this.languageCode = null;
        this.lessonIndex = null;
        this.pageCache = new Map();
        this.indexCache = new Map();
        this.languagesRequest = null;
        this.activePageKey = null;
      }

      requestJSON(url, options = {}) {
        return $.ajax({
          url,
          dataType: "json",
          cache: false,
          headers: { Accept: "application/json" },
          ...options
        }).then(
          payload => payload,
          response => {
            throw new Error(response.responseJSON?.detail || response.responseJSON?.error ||
              `${response.status} ${response.statusText}`);
          }
        );
      }

      cachedRequest(cache, key, requestFactory) {
        const cached = cache.get(key);
        if (cached) return cached;
        const request = Promise.resolve()
          .then(requestFactory)
          .catch(error => {
            if (cache.get(key) === request) cache.delete(key);
            throw error;
          });
        cache.set(key, request);
        return request;
      }

      lessonPageKey(languageCode, difficulty, page, lessonPath = []) {
        return `${languageCode}:${difficulty}:${page}:${lessonPath.join(",")}`;
      }

      translate(key, values = {}) {
        const template = this.content?.ui?.[key];
        if (typeof template !== "string") throw new Error(`Missing translation: ${key}`);
        return template.replace(/\{(\w+)\}/g, (_match, name) => String(values[name] ?? ""));
      }

      applyTranslations() {
        $("[data-i18n]").each((_, element) => {
          const values = element.dataset.i18n === "grid" ? { width: W, height: H } : {};
          $(element).text(this.translate(element.dataset.i18n, values));
        });
        $("[data-i18n-aria-label]").each((_, element) => {
          $(element).attr("aria-label", this.translate(element.dataset.i18nAriaLabel));
        });
        $("[data-i18n-title]").each((_, element) => {
          $(element).attr("title", this.translate(element.dataset.i18nTitle));
        });
        $("[data-i18n-content]").each((_, element) => {
          $(element).attr("content", this.translate(element.dataset.i18nContent));
        });
        $("html").attr("lang", this.languageCode);
      }

      validateContent(content, languageCode) {
        if (
          content.language?.code !== languageCode ||
          !content.ui ||
          !Array.isArray(content.buildingCategories) ||
          content.buildingCategories.some(category =>
            !category || typeof category.id !== "string" || !category.id ||
            typeof category.label !== "string" || !category.label
          ) ||
          !content.buildings ||
          !Array.isArray(content.lessons) ||
          content.lessons.some(lesson => !lesson.id || !Array.isArray(lesson.facts) || !Array.isArray(lesson.questions))
        ) {
          throw new Error("The server returned invalid game content.");
        }

        const translationKeys = [
          ...$("[data-i18n]").map((_, element) => element.dataset.i18n).get(),
          ...$("[data-i18n-aria-label]").map((_, element) => element.dataset.i18nAriaLabel).get(),
          ...$("[data-i18n-title]").map((_, element) => element.dataset.i18nTitle).get(),
          ...$("[data-i18n-content]").map((_, element) => element.dataset.i18nContent).get()
        ];
        const missingKey = translationKeys.find(key => typeof content.ui[key] !== "string");
        if (missingKey) throw new Error(`The ${languageCode} locale is missing UI text: ${missingKey}`);
      }

      validateLessonPage(content, languageCode, difficulty, page) {
        if (content.language?.code !== languageCode ||
            content.difficulty !== difficulty ||
            content.page !== page ||
            content.page_size !== LESSON_PAGE_SIZE ||
            !Number.isSafeInteger(content.total) || content.total < 1 ||
            !Array.isArray(content.lessons) || content.lessons.length > LESSON_PAGE_SIZE ||
            content.lessons.some(lesson =>
              lesson.difficulty !== difficulty ||
              !Number.isInteger(lesson.lessonIndex) || lesson.lessonIndex < 0
            ) ||
            new Set(content.lessons.map(lesson => lesson.id)).size !== content.lessons.length) {
          throw new Error("The server returned invalid lesson pagination.");
        }
      }

      async fetchLessonPage(languageCode, difficulty, page, lessonPath = []) {
        const params = new URLSearchParams({
          language: languageCode,
          difficulty,
          page: String(page),
          page_size: String(LESSON_PAGE_SIZE)
        });
        lessonPath.forEach(id => params.append("lesson_path", id));
        const cacheKey = this.lessonPageKey(languageCode, difficulty, page, lessonPath);
        return this.cachedRequest(
          this.pageCache,
          cacheKey,
          async () => {
            const content = await this.requestJSON(`/api/content?${params}`);
            this.validateLessonPage(content, languageCode, difficulty, page);
            return content;
          }
        );
      }

      async fetchLessonIndex(languageCode) {
        return this.cachedRequest(
          this.indexCache,
          languageCode,
          async () => {
            const index = await this.requestJSON(
              `/api/content/index?language=${encodeURIComponent(languageCode)}`
            );
            if (!Array.isArray(index.items) || !Number.isSafeInteger(index.total) ||
                index.total !== index.items.length ||
                index.items.some((item, index) =>
                  item.lessonIndex !== index ||
                  typeof item.id !== "string" || !item.id ||
                  !["easy", "medium", "hard"].includes(item.difficulty) ||
                  !Number.isInteger(item.difficultyPage) || item.difficultyPage < 1
                ) ||
                new Set(index.items.map(item => item.id)).size !== index.total) {
              throw new Error("The server returned an invalid lesson index.");
            }
            return index;
          }
        );
      }

      async loadAvailableLanguages() {
        if (!this.languagesRequest) {
          this.languagesRequest = this.requestJSON("/api/languages")
            .then(languages => {
              if (!Array.isArray(languages) || !languages.some(language => language.code === "en")) {
                throw new Error("The server did not provide a valid language list.");
              }
              return languages;
            })
            .catch(error => {
              this.languagesRequest = null;
              throw error;
            });
        }
        const languages = await this.languagesRequest;
        const options = languages.map(language =>
          $("<option>").val(language.code).text(language.name));
        this.$languageSelect.empty().append(options);
        return languages;
      }

      // load game content for the specified language
      async load(languageCode, difficulty = lessonLevel, page = lessonPage + 1, path = lessonPath) {
        setContentLoading(true);
        try {
          const [content, index] = await Promise.all([
            this.fetchLessonPage(languageCode, difficulty, page, path),
            this.languageCode === languageCode && this.lessonIndex
              ? Promise.resolve(this.lessonIndex)
              : this.fetchLessonIndex(languageCode)
          ]);
          this.validateContent(content, languageCode);
          if (this.lessonIndex && (index.items.length !== this.lessonIndex.items.length ||
              index.items.some((lesson, position) => lesson.id !== this.lessonIndex.items[position].id))) {
            const available = new Set(index.items.map(lesson => lesson.id));
            const referenced = [...lessonPath, ...Object.keys(done).map(index => LESSONS[index]?.id),
              ...[...visitedLessons].map(index => LESSONS[index]?.id),
              ...(cur >= 0 ? [LESSONS[cur]?.id] : []),
              ...(tq ? [LESSONS[tq.lessonIndex]?.id] : []),
              ...(quizResult ? [LESSONS[quizResult.lessonIndex]?.id] : [])];
            if (!lessonPath.length || referenced.some(id => !available.has(id))) {
              throw new Error(this.translate("languageContentMismatch"));
            }
          }
          this.lessonIndex = index;
          this.content = content;
          this.languageCode = languageCode;
          this.activePageKey = this.lessonPageKey(languageCode, difficulty, page, path);
          try {
            localStorage.setItem("eudapolis.language", languageCode);
          } catch {
            // Language selection still works when browser storage is unavailable.
          }
          this.$languageSelect.val(languageCode);
          this.applyTranslations();
          $("#game-rules-open").prop("disabled", false);
          renderMapMode();
          return { ...content, lessonIndex: index.items };
        } finally {
          setContentLoading(false);
        }
      }

      async loadPage(difficulty, page, path = lessonPath) {
        if (!this.languageCode) throw new Error("A language must be loaded before lessons.");
        const content = await this.fetchLessonPage(this.languageCode, difficulty, page, path);
        this.content = { ...this.content, ...content };
        this.activePageKey = this.lessonPageKey(this.languageCode, difficulty, page, path);
        return content;
      }

      hasActiveLessonPage(difficulty, page, path = lessonPath) {
        return this.activePageKey === this.lessonPageKey(this.languageCode, difficulty, page, path);
      }
    }

    const localeService = new LocaleService($("#language-select"));
    const translate = (...args) => localeService.translate(...args);
    const currentLocale = () => localeService.content;
    const currentLanguage = () => localeService.languageCode;
    const musicFallback = {
      musicTurnOn: "Turn music on", musicTurnOff: "Turn music off",
      musicStart: "Play music", musicWaiting: "Music starts when the map is ready",
      musicOn: "Music on", musicOff: "Music off", musicReady: "Tap to play music",
      musicUnavailable: "Music unavailable"
    };
    const backgroundMusic = new BackgroundMusic({
      audio: document.getElementById("background-music"),
      button: document.getElementById("music-toggle"),
      status: document.getElementById("music-status"),
      document,
      storage: () => localStorage,
      translate: key => currentLocale() ? translate(key) : musicFallback[key]
    });
    const cityMapDisplayName = cityMap => {
      if (!cityMap) return translate("mapDefault");
      const localizedName = cityMap?.metadata?.names?.[currentLanguage()];
      return typeof localizedName === "string" && localizedName.trim() ? localizedName : cityMap?.name;
    };
    function renderCityMapCaption() {
      $("#city-map-caption").text(cityMapDisplayName(selectedMap));
    }

    function configureGrid(grid) {
      if (!grid || !Number.isInteger(grid.width) || grid.width < 1 ||
          !Number.isInteger(grid.height) || grid.height < 1 ||
          !Number.isFinite(grid.cell_size) || grid.cell_size <= 0 ||
          !Array.isArray(grid.river) || grid.river.length !== grid.height ||
          grid.river.some(x => !Number.isInteger(x) || x < 0 || x >= grid.width)) {
        throw new Error("Invalid grid configuration.");
      }
      if (grid.natural_areas !== undefined && !Array.isArray(grid.natural_areas)) {
        throw new Error("Invalid grid natural areas.");
      }
      const naturalAreas = new Map();
      for (const area of grid.natural_areas || []) {
        const key = `${area?.x},${area?.y}`;
        if (!area || !Number.isInteger(area.x) || !Number.isInteger(area.y) ||
            area.x < 0 || area.x >= grid.width || area.y < 0 || area.y >= grid.height ||
            !["forest", "mountain", "water", "wetland", "desert", "grassland"].includes(area.type) ||
            area.x === grid.river[area.y] || naturalAreas.has(key)) {
          throw new Error("Invalid grid natural areas.");
        }
        naturalAreas.set(key, area.type);
      }
      W = grid.width; H = grid.height; CELL = grid.cell_size; RX = grid.river.slice();
      NATURAL_AREAS = naturalAreas;
      if (typeof mapView !== "undefined") mapView?.setGrid(grid);
    }

    function selectInitialLanguage(languages, savedLanguage, defaultCode) {
      const defaultLanguage = languages.find(language => language.code === defaultCode);
      if (!defaultLanguage) throw new Error("The configured default language is unavailable.");
      return languages.find(language => language.code === savedLanguage) ?? defaultLanguage;
    }

    async function loadLanguage(languageCode, {
      difficulty = lessonLevel, page = lessonPage + 1, path = lessonPath
    } = {}) {
      const content = await localeService.load(languageCode, difficulty, page, path);
      backgroundMusic.render();
      renderCityMapCaption();
      if (selectedMap) $("#city-map-name").text(cityMapDisplayName(selectedMap));
      configureBuildingCategories(content.buildingCategories);
      BUILDING_DEFINITIONS = content.buildings;
      if (LESSONS.length && lessonPath.length) {
        const indexById = new Map(content.lessonIndex.map(lesson => [lesson.id, lesson.lessonIndex]));
        const remap = index => indexById.get(LESSONS[index]?.id);
        done = Object.fromEntries(Object.entries(done).map(([index, score]) => [remap(Number(index)), score]));
        const visited = [...visitedLessons].map(remap);
        visitedLessons.clear(); visited.forEach(index => visitedLessons.add(index));
        if (cur >= 0) cur = remap(cur);
        if (tq) tq.lessonIndex = remap(tq.lessonIndex);
        if (quizResult) quizResult.lessonIndex = remap(quizResult.lessonIndex);
        const attempts = Object.entries(quizAttemptCounts).map(([index, count]) => [remap(Number(index)), count]);
        Object.keys(quizAttemptCounts).forEach(index => delete quizAttemptCounts[index]);
        attempts.forEach(([index, count]) => { quizAttemptCounts[index] = count; });
      }
      LESSONS = content.lessonIndex.map(lesson => ({ ...lesson }));
      LESSON_INDEX_BY_ID = new Map(LESSONS.map(lesson => [lesson.id, lesson.lessonIndex]));
      mergeLessonPage(content);

      renderAccount();
      refreshLeaderboard();
      if (progressStatusState) progressStatus(progressStatusState.key, progressStatusState.values, progressStatusState.options);

      if (appInitialized) {
        renderInterface();
        if (cur >= 0) renderLessonContent(cur);
        if (tq) renderQuizQuestion(false);
        else if (quizResult) renderQuizResult();
        if (TL.length && !run) {
          drawSimulationChart(simulationChartPointCount);
          renderSimulationLog();
          renderSimulationSummary();
          renderSimulationInputs(simulationInputs, simulationForecast, simulationInputYear);
        }
      }
      if ($("#game-rules-dialog").prop("open")) void loadGameRules();
    }

    function mergeLessonPage(content) {
      for (const lesson of content.lessons) {
        const index = lesson.lessonIndex;
        if (LESSONS[index]?.id !== lesson.id) {
          throw new Error("The server returned a lesson outside the loaded lesson index.");
        }
        LESSONS[index] = lesson;
      }
      lessonPageItems = content.lessons;
      lessonPageTotal = content.total;
    }

    async function loadLessonPage({ page = lessonPage + 1, difficulty = lessonLevel, path = lessonPath,
      render = true } = {}) {
      const request = ++lessonPageRequest;
      const content = await localeService.loadPage(difficulty, page, path);
      if (request !== lessonPageRequest) return;
      lessonPage = page - 1;
      mergeLessonPage(content);
      if (render && appInitialized) renderInterface();
    }

    async function loadLessonDetails(ids, path = []) {
      const pages = new Map();
      for (const id of ids.filter(Boolean)) {
        const index = LESSON_INDEX_BY_ID.get(id);
        if (index === undefined) throw new Error(`Unknown lesson: ${id}`);
        const lesson = LESSONS[index];
        if (Array.isArray(lesson.questions)) continue;
        const key = `${lesson.difficulty}:${lesson.difficultyPage}`;
        pages.set(key, { difficulty: lesson.difficulty, page: lesson.difficultyPage });
      }
      await Promise.all([...pages.values()].map(async ({ difficulty, page }) => {
        const content = await localeService.loadPage(difficulty, page, path);
        for (const lesson of content.lessons) {
          LESSONS[lesson.lessonIndex] = lesson;
        }
      }));
    }

    function orderedLessonIds(difficulty, path = lessonPath) {
      const lessons = LESSONS.filter(lesson => lesson.difficulty === difficulty).map(lesson => lesson.id);
      const available = new Set(lessons);
      const starters = path.filter(id => available.has(id));
      const starterIds = new Set(starters);
      return [...starters, ...lessons.filter(id => !starterIds.has(id))];
    }

    function lessonPageCount(difficulty, path = lessonPath) {
      const count = orderedLessonIds(difficulty, path).length;
      return Math.max(1, Math.ceil(count / LESSON_PAGE_SIZE));
    }

    function pageForLesson(id, path = lessonPath) {
      const lessonIndex = LESSON_INDEX_BY_ID.get(id);
      if (lessonIndex === undefined) return 0;
      const difficulty = LESSONS[lessonIndex].difficulty;
      const sameDifficulty = orderedLessonIds(difficulty, path);
      const position = sameDifficulty.indexOf(id);
      return position < 0 ? LESSONS[lessonIndex].difficultyPage - 1
        : Math.floor(position / LESSON_PAGE_SIZE);
    }

    let gameRulesRequest = 0;
    const GAME_RULES_ALLOWED_TAGS = new Set([
      "p", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "li",
      "strong", "em", "del", "blockquote", "pre", "code", "br", "hr", "a",
      "table", "thead", "tbody", "tr", "th", "td", "img"
    ]);
    const GAME_RULES_HEADING_TAGS = Object.freeze({
      h1: "h3", h2: "h3", h3: "h4", h4: "h5", h5: "h6", h6: "h6"
    });

    function renderGameRules(markdown) {
      if (typeof window.marked?.parse !== "function") throw new Error("Markdown parser is unavailable.");
      const template = document.createElement("template");
      template.innerHTML = window.marked.parse(markdown);
      function createSafeNode(node) {
        if (node.nodeType === Node.TEXT_NODE) {
          return document.createTextNode(node.textContent);
        }
        if (node.nodeType !== Node.ELEMENT_NODE) return null;
        const tag = node.tagName.toLowerCase();
        if (!GAME_RULES_ALLOWED_TAGS.has(tag)) return null;
        const $element = $(document.createElement(GAME_RULES_HEADING_TAGS[tag] || tag));
        if (tag === "img") {
          const source = node.getAttribute("src") || "";
          const match = /^screenshots\/([A-Za-z0-9][A-Za-z0-9._-]*\.(?:png|jpe?g|webp|gif))$/i.exec(source);
          if (!match) {
            console.warn("Unsupported image source in game rules:", source);
            return null;
          }
          $element.attr("src", `/api/game-rules-assets/${encodeURIComponent(match[1])}`);
          $element.attr("alt", node.getAttribute("alt") || "");
          $element.attr("loading", "lazy");
          $element.attr("decoding", "async");
        }
        if (tag === "a" && node.hasAttribute("href")) {
          const href = node.getAttribute("href");
          try {
            const url = new URL(href, window.location.href);
            if (["http:", "https:", "mailto:"].includes(url.protocol)) $element.attr("href", href);
            else console.warn("Unsupported link protocol in game rules:", url.protocol);
          } catch (error) {
            if (!(error instanceof TypeError)) throw error;
            console.warn("Invalid link in game rules:", href);
          }
        }
        if (tag === "ol" && /^[1-9]\d*$/.test(node.getAttribute("start") || "")) {
          $element.attr("start", node.getAttribute("start"));
        }
        for (const child of node.childNodes) {
          const safeChild = createSafeNode(child);
          if (safeChild) $element.append(safeChild);
        }
        return $element[0];
      }
      const safeNodes = Array.from(template.content.childNodes, createSafeNode).filter(Boolean);
      $("#game-rules-content").empty().append(...safeNodes);
    }

    async function loadGameRules() {
      const dialog = $("#game-rules-dialog")[0];
      const requestId = ++gameRulesRequest, language = currentLanguage();
      const $status = $("#game-rules-status");
      const $retry = $("#game-rules-retry");
      $("#game-rules-content")[0].replaceChildren();
      $status.text(translate("rulesLoading"));
      $retry.prop("hidden", true);
      try {
        const response = await fetch(`/api/game-rules?language=${encodeURIComponent(language)}`, { cache: "no-store" });
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const markdown = await response.text();
        if (!markdown.trim()) throw new Error("Game rules are empty.");
        if (!dialog.open || requestId !== gameRulesRequest || language !== currentLanguage()) return;
        renderGameRules(markdown);
        $status.text("");
      } catch (error) {
        if (!dialog.open || requestId !== gameRulesRequest || language !== currentLanguage()) return;
        console.error("Could not load game rules:", error);
        $status.text(translate("rulesLoadError", { error: error.message }));
        $retry.prop("hidden", false);
      }
    }

    // ── City map view ─────────────────────────────────────────────────────────
    const canvas = $("#city3d")[0];
    const buildingMarkersRoot = $("#city-building-markers")[0];
    let mapView;

    function renderMapMode() { mapView?.renderMapMode(); }
    function renderCityScene() { mapView?.render(); }
    function isRoadTile(x, y) {
      if (typeof mapView !== "undefined" && mapView) return mapView.isRoadTile(x, y);
      if (!Number.isInteger(x) || !Number.isInteger(y) || x < 0 || y < 0 || y >= H || x >= W) return false;
      if (x === RX[y] || NATURAL_AREAS.has(`${x},${y}`)) return false;
      return [2, 5, 8, 10].includes(y) || [2, 6, 10, 13].includes(x);
    }
    function isAdjacentToRiver(x, y) {
      if (typeof mapView !== "undefined" && mapView) return mapView.isAdjacentToRiver(x, y);
      return [[-1, 0], [1, 0], [0, -1], [0, 1]].some(([dx, dy]) => {
        const riverX = x + dx, riverY = y + dy;
        return riverX >= 0 && riverX < W && riverY >= 0 && riverY < H &&
          RX[riverY] === riverX;
      });
    }
    // Kept as a small adapter for grid tests; production pointer picking lives in CityMapView.
    function pickGridCellFromPointer(event) {
      if (mapView) return mapView.pickGridCellFromPointer(event);
      const hit = mapPoint(event.clientX, event.clientY);
      if (!hit) return null;
      const x = Math.floor(hit.x / CELL + W / 2), y = Math.floor(hit.z / CELL + H / 2);
      return x >= 0 && x < W && y >= 0 && y < H ? [x, y] : null;
    }

    mapView = new CityMapView({
      canvas,
      buildingMarkersRoot,
      query: $,
      translate,
      isLocaleReady: currentLocale,
      getSelectedBuilding: () => sel,
      getMap: () => map,
      getBuildingAt: (x, y) => findBuildingAnchorAt(x, y, map, RX),
      getBuildingDefinitions: () => BUILDING_DEFINITIONS,
      getRunState: () => run,
      onTileSelected: (x, y) => handleTilePlacement(x, y),
      onBuildingSelected: (x, y, type) => showBuildingDetails(x, y, type),
      onNaturalAreaSelected: (_x, _y, type) => showNaturalAreaDetails(type),
      onScheduleSave: delay => scheduleProgressSave(delay)
    });
    const simulationMapOverlay = new SimulationMapOverlay({
      root: document.getElementById("simulation-map-overlay"),
      openButton: document.getElementById("simulation-map-reopen"),
      translate,
      formatNumber: value => new Intl.NumberFormat(currentLanguage(), { maximumFractionDigits: 2 }).format(value),
      onIndexChange: index => {
        const state = TL[index];
        if (!state) return;
        simulationInputYear = state.yr;
        renderSimulationInputs(simulationInputs, simulationForecast, simulationInputYear, true);
      }
    });
    function getUnlockedBuildingTypes() {
      const unlocked = new Set();
      Object.entries(done).forEach(([lessonIndex, score]) => {
        const mastery = Number(score);
        if (!Number.isFinite(mastery) || mastery < 3) return;
        lessonUnlockBuildings(Number(lessonIndex)).forEach(([type]) => unlocked.add(type));
      });
      return unlocked;
    }

    function getAnalyticsPlayerContext(profile = profileState) {
      const simulationRunCount = Number(profile?.run_count);
      return {
        profile,
        unlockedBuildingTypes: [...getUnlockedBuildingTypes()],
        simulationRunCount: Number.isFinite(simulationRunCount) && simulationRunCount >= 0
          ? simulationRunCount
          : 0
      };
    }

    function syncAnalyticsPlayerContext() {
      if (!profileState) return;
      analytics.setPlayerContext(getAnalyticsPlayerContext());
    }

    function getBuildingCounts() {
      return Object.fromEntries(Object.keys(BUILDING_DEFINITIONS).map(type => [
        type, Object.values(map).filter(value => value === type).length
      ]));
    }

    function getCitySnapshot(metrics) {
      return {
        homes: countResidences(),
        pop: metrics.pop,
        wellbeing: metrics.wb,
        wealth: metrics.we,
        happiness: metrics.ha,
        building_counts: getBuildingCounts()
      };
    }

    async function trackCityMetricsChanged() {
      try {
        const metrics = await requestCityMetrics();
        analytics.events.cityMetricsChanged(getCitySnapshot(metrics));
      } catch (error) {
        console.error("City metrics request failed:", error);
        setStatusMessage(translate("contentLoadFailed", { error: error.message }));
      }
    }

    function recordCityEditAfterSimulation() {
      if (!hasCompletedSimulation) return;
      cityChangesSinceRun += 1;
      analytics.events.cityEditedAfterRun({ changes_count: cityChangesSinceRun });
    }

    // ── City model ────────────────────────────────────────────────────────────
    function cityInput() {
      return {
        ...(selectedMapId ? { city_map_id: selectedMapId } : {}),
        placements: Object.entries(map).map(([key, type]) => {
          const [x, y] = key.split(",").map(Number);
          return { x, y, type };
        }),
        mastery: Object.fromEntries(Object.entries(done).map(([index, score]) => [LESSONS[index].id, score])),
        ...(lessonPath.length ? { lesson_path: lessonPath } : {})
      };
    }

    function gameSnapshot() {
      const input = cityInput();
      return {
        schemaVersion: 1, catalogVersion: CATALOG_VERSION,
        ...(selectedMapId ? { cityMapId: selectedMapId } : {}),
        placements: input.placements, mastery: input.mastery, lessonPath: [...lessonPath], energy,
        notes: notes.map(note => ({ lessonId: note.lessonId, x: note.x })),
        drafts: { ...noteDrafts }, selectedBuilding: sel,
        currentLesson: cur < 0 ? null : LESSONS[cur].id,
        quiz: tq ? { lessonId: LESSONS[tq.lessonIndex].id, question: tq.i, points: tq.pts,
          locked: !!tq.lock, selectedOption: tq.selectedOptionIndex ?? null } : null,
        quizResult: quizResult ? { lessonId: LESSONS[quizResult.lessonIndex].id,
          score: quizResult.score, energyEarned: quizResult.energyEarned ?? quizResult.score,
          unlockedBuildings: quizResult.unlockedBuildings } : null,
        lessonLevel, lessonPage, buildingCategory, lastRunId,
        camera: mapView?.getCameraState() ?? null,
        previousSimulationScore, cityChangesSinceRun, simulationAttemptCount
      };
    }

    function stateFingerprint(state) {
      return JSON.stringify(state, (_key, value) => {
        if (!value || typeof value !== "object" || Array.isArray(value)) return value;
        return Object.fromEntries(Object.keys(value).sort().map(key => [key, value[key]]));
      });
    }

    function progressKey() {
      return progressTabId && progressOwner
        ? `eudapolis.progress.${progressOwner}.${selectedMapId ? `${selectedMapId}.` : ""}${progressTabId}` : null;
    }

    function progressStatus(key, values = {}, options = {}) {
      progressStatusState = { key, values, options };
      if (!currentLocale()) return;
      $("#progress-status").text(translate(key, values));
      $("#progress-retry").prop("hidden", !options.retry);
      $("#progress-download").prop("hidden", !options.conflict);
      $("#progress-use-saved").prop("hidden", !options.conflict);
    }

    function writeProgressShadow(state, sent = progressLastAttempt) {
      const key = progressKey();
      if (!key) {
        progressStorageAvailable = false;
        return;
      }
      try {
        localStorage.setItem(key, JSON.stringify({ revision: progressRevision, state, sent }));
      } catch (error) {
        progressStorageAvailable = false;
        console.warn("Could not keep a local recovery copy of progress:", error);
      }
    }

    function clearProgressShadow() {
      const key = progressKey();
      if (!key) return;
      try {
        localStorage.removeItem(key);
      } catch (error) {
        progressStorageAvailable = false;
        console.warn("Could not clear the local recovery copy:", error);
      }
    }

    function readProgressShadow() {
      const key = progressKey();
      if (!key) return null;
      let raw;
      try {
        raw = localStorage.getItem(key);
      } catch (error) {
        progressStorageAvailable = false;
        console.warn("Could not read the local recovery copy:", error);
        return null;
      }
      if (!raw) return null;
      const shadow = JSON.parse(raw);
      if (!Number.isInteger(shadow.revision) || !shadow.state) throw new Error("Invalid local recovery copy");
      return shadow;
    }

    function validateStoredPlacement(x, y, type) {
      if (!Number.isInteger(x) || !Number.isInteger(y) || x < 0 || y < 0) {
        throw new Error("Saved city contains a placement incompatible with the configured grid.");
      }
      const cells = getBuildingFootprintTiles(x, y, type, RX);
      if (cells.some(cell => cell.x < 0 || cell.y < 0 || cell.x >= W || cell.y >= H)) {
        throw new Error("Saved city contains a placement incompatible with the configured grid.");
      }
      const { width, height } = getBuildingFootprint(type);
      for (const [index, cell] of cells.entries()) {
        const key = `${cell.x},${cell.y}`;
        const onRiver = cell.x === RX[cell.y];
        const expectedRiver = type === "port" ? index >= 2 : type === "bridge";
        if (NATURAL_AREAS.has(key) || onRiver !== expectedRiver ||
            (type === "port" && index < 2 && !isAdjacentToRiver(cell.x, cell.y)) ||
            (type === "street_lighting" && !isRoadTile(cell.x, cell.y)) ||
            ((width > 1 || height > 1) && isRoadTile(cell.x, cell.y))) {
          throw new Error("Saved city contains a placement incompatible with the configured grid.");
        }
      }
      if (["port", "ferry_terminal", "flood_barrier", "flood_pumping_station"].includes(type) &&
          !isAdjacentToRiver(x, y)) {
        throw new Error("Saved city contains a placement incompatible with the configured grid.");
      }
    }

    function applyGameSnapshot(state) {
      const indexById = new Map(LESSONS.map((lesson, index) => [lesson.id, index]));
      const indexOf = id => {
        if (!indexById.has(id)) throw new Error(`Unknown lesson: ${id}`);
        return indexById.get(id);
      };
      if (state.schemaVersion !== 1 || state.catalogVersion !== CATALOG_VERSION ||
          !Array.isArray(state.placements) || !Array.isArray(state.notes) || !state.mastery || !state.drafts) {
        throw new Error("Unsupported saved game format");
      }
      const nextDone = {};
      Object.entries(state.mastery).forEach(([id, score]) => { nextDone[indexOf(id)] = score; });
      const nextPath = state.lessonPath || [];
      if (!isValidEasyLessonPath(nextPath)) throw new Error("Saved lesson path must contain each category's first easy lesson");
      nextPath.forEach(indexOf);
      const nextMap = {};
      const occupied = new Set();
      state.placements.forEach(item => {
        if (!BUILDING_DEFINITIONS[item.type]) throw new Error(`Unknown building: ${item.type}`);
        validateStoredPlacement(item.x, item.y, item.type);
        const key = `${item.x},${item.y}`;
        const cells = getBuildingFootprintTiles(item.x, item.y, item.type, RX);
        if (cells.some(cell => occupied.has(`${cell.x},${cell.y}`))) {
          throw new Error("Saved city contains overlapping buildings.");
        }
        cells.forEach(cell => occupied.add(`${cell.x},${cell.y}`));
        if (Object.hasOwn(nextMap, key)) throw new Error("Saved city contains overlapping buildings.");
        nextMap[key] = item.type;
      });
      if (state.camera && (!Number.isFinite(state.camera.targetX) || !Number.isFinite(state.camera.targetZ) ||
          Math.abs(state.camera.targetX) > W * CELL / 2 || Math.abs(state.camera.targetZ) > H * CELL / 2)) {
        throw new Error("Saved camera position is outside the configured grid.");
      }
      state.notes.forEach(note => indexOf(note.lessonId));
      Object.keys(state.drafts).forEach(indexOf);
      // Older saves may still select the removed erase tool; resume with Home instead.
      const selectedBuilding = state.selectedBuilding === "erase" ? "home" : state.selectedBuilding;
      if (!BUILDING_DEFINITIONS[selectedBuilding]) {
        throw new Error(`Unknown building: ${state.selectedBuilding}`);
      }
      const nextCur = state.currentLesson ? indexOf(state.currentLesson) : -1;
      let nextQuiz = null;
      if (state.quiz) {
        const index = indexOf(state.quiz.lessonId), question = LESSONS[index].questions[state.quiz.question];
        if (!question || (state.quiz.locked && !question.options[state.quiz.selectedOption])) {
          throw new Error("Invalid saved quiz");
        }
        nextQuiz = { lessonIndex: index, i: state.quiz.question, pts: state.quiz.points,
          lock: state.quiz.locked ? 1 : 0, selectedOptionIndex: state.quiz.selectedOption };
      }
      const nextResult = state.quizResult ? {
        lessonIndex: indexOf(state.quizResult.lessonId), score: state.quizResult.score,
        energyEarned: state.quizResult.energyEarned ?? state.quizResult.score,
        unlockedBuildings: state.quizResult.unlockedBuildings
      } : null;
      if (nextResult && nextResult.unlockedBuildings.some(type => !BUILDING_DEFINITIONS[type])) {
        throw new Error("Invalid saved quiz result");
      }
      map = nextMap; energy = state.energy; done = nextDone; notes = state.notes; lessonPath = nextPath.slice();
      noteDrafts = state.drafts; sel = selectedBuilding; cur = nextCur; tq = nextQuiz; quizResult = nextResult;
      visitedLessons.clear();
      notes.forEach(note => { visitedLessons.add(indexOf(note.lessonId)); });
      Object.keys(done).forEach(key => visitedLessons.add(Number(key)));
      lessonLevel = state.lessonLevel; lessonPage = state.lessonPage; buildingCategory = state.buildingCategory;
      mapView?.setCameraState(state.camera);
      renderMapMode();
      lastRunId = state.lastRunId; previousSimulationScore = state.previousSimulationScore;
      cityChangesSinceRun = state.cityChangesSinceRun; simulationAttemptCount = state.simulationAttemptCount;
      currentQuizStartedAt = currentQuestionStartedAt = Date.now();
      stress = collapsed = 0; TL = []; simulationSummary = null; hasCompletedSimulation = false;
      simulationInputs = simulationForecast = simulationInputYear = null;
      simulationMedia = null;
      simulationMediaRequest += 1;
      simulationMapOverlay.clear();
      $("#simulation-inputs, #simulation-dialog-inputs").empty().prop("hidden", true);
      $("#lesson-level").val(lessonLevel);
      const activeLessonIndex = tq?.lessonIndex ?? quizResult?.lessonIndex ?? cur;
      if (activeLessonIndex >= 0) {
        cur = activeLessonIndex;
        renderLessonContent(cur);
        if (tq) {
          renderQuizQuestion(false);
          activateLessonDialogTab("quiz");
        } else if (quizResult) {
          renderQuizResult();
          activateLessonDialogTab("quiz");
        } else {
          activateLessonDialogTab("lesson");
        }
      } else {
        $("#rd, #rd-empty").prop("hidden", true);
      }
      $("#sm").prop("hidden", true);
      $("#simulation-results-open").prop("hidden", true);
      setSimulationStatus("");
      lastMetricsRequest = "";
    }

    async function readServerProgress() {
      const response = await fetch("/api/game-state", { cache: "no-store", headers: mapHeaders() });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      return response.json();
    }

    async function restoreLastRun() {
      if (!lastRunId) return;
      const result = await historyJSON(`/api/simulation/runs/${encodeURIComponent(lastRunId)}`);
      if (!result.timeline?.length || !result.summary) throw new Error("Invalid saved simulation");
      TL = result.timeline; simulationSummary = result.summary; hasCompletedSimulation = true;
      simulationMedia = result.simulation_media ?? null;
      const last = TL[TL.length - 1];
      simulationInputs = result.inputs ?? null; simulationForecast = result.forecast ?? null;
      simulationInputYear = last.yr;
      renderSimulationInputs(simulationInputs, simulationForecast, simulationInputYear, true);
      simulationMapOverlay.setTimeline(TL, simulationInputs, simulationForecast, {
        selectedIndex: TL.length - 1
      });
      collapsed = last.dead; stress = (100 - last.R) / 100;
      previousSimulationScore = result.summary.score;
      $("#sm").prop("hidden", false);
      drawSimulationChart(TL.length);
      renderSimulationLog();
      renderSimulationSummary();
      $("#simulation-results-open").prop("hidden", false);
    }

    async function prepareGameProgress({ ignoreShadow = false } = {}) {
      progressReady = false;
      progressPaused = false;
      progressConflict = false;
      progressLastAttempt = null;
      progressOwner = profileState.id;
      const server = await readServerProgress();
      if (server.profile_id !== progressOwner) throw new Error("Profile changed while loading progress");
      const shadow = ignoreShadow ? null : readProgressShadow();
      let state = server.state;
      progressRevision = server.revision;
      progressSaved = server.state ? stateFingerprint(server.state) : "";
      hadSavedProgress = !!server.state || !!shadow;
      if (shadow) {
        const serverMatchesAttempt = shadow.sent && server.revision === shadow.revision + 1 &&
          stateFingerprint(server.state) === stateFingerprint(shadow.sent);
        if (stateFingerprint(server.state) === stateFingerprint(shadow.state)) {
          clearProgressShadow();
        } else if (server.revision === shadow.revision || serverMatchesAttempt) {
          state = shadow.state;
          progressLastAttempt = serverMatchesAttempt ? null : shadow.sent;
        } else {
          state = shadow.state;
          progressPaused = progressConflict = true;
        }
      }
      if (!state) {
        const pathResponse = await fetch("/api/lesson-path", { cache: "no-store" });
        const path = await pathResponse.json();
        if (!pathResponse.ok) throw new Error(path.detail || `Could not create lesson path: HTTP ${pathResponse.status}`);
        state = {
          schemaVersion: 1, catalogVersion: CATALOG_VERSION, placements: [], mastery: {}, lessonPath: path.lessons, energy: 6,
          notes: [], drafts: {}, selectedBuilding: "home", currentLesson: null, quiz: null, quizResult: null,
          lessonLevel: "easy", lessonPage: 0, buildingCategory: "housing", lastRunId: null,
          camera: null,
          previousSimulationScore: null, cityChangesSinceRun: 0, simulationAttemptCount: 0
        };
        progressSaved = "";
      }
      if (!Array.isArray(state.lessonPath) ||
          !["easy", "medium", "hard"].includes(state.lessonLevel) ||
          !Number.isSafeInteger(state.lessonPage) || state.lessonPage < 0) {
        throw new Error("Saved progress contains an invalid lesson page.");
      }
      return { state, shadow };
    }

    async function loadGameProgress({ ignoreShadow = false, preparedProgress = null } = {}) {
      const { state, shadow } = preparedProgress || await prepareGameProgress({ ignoreShadow });
      await loadLessonDetails([
        state.currentLesson,
        state.quiz?.lessonId,
        state.quizResult?.lessonId
      ], state.lessonPath);
      applyGameSnapshot(state);
      lessonPage = Math.min(lessonPage, lessonPageCount(lessonLevel) - 1);
      if (!localeService.hasActiveLessonPage(lessonLevel, lessonPage + 1, lessonPath)) {
        await loadLessonPage({ page: lessonPage + 1, render: false });
      }
      if (appInitialized) {
        renderCityScene();
        renderInterface();
        await restoreLastRun();
      }
      progressReady = true;
      if (progressConflict) progressStatus("progressConflict", {}, { conflict: true });
      else if (shadow && stateFingerprint(gameSnapshot()) !== progressSaved) scheduleProgressSave();
      else if (!hadSavedProgress) {
        progressStatus(progressStorageAvailable ? "progressFresh" : "progressLocalUnavailable");
        scheduleProgressSave();
      }
      else progressStatus(progressStorageAvailable ? "progressSaved" : "progressSavedNoRecovery");
    }

    async function flushGameProgress() {
      clearTimeout(progressSaveTimer);
      if (!progressReady || progressPaused) {
        if (progressPaused) throw new Error("Progress saving is paused");
        return;
      }
      if (progressPromise) {
        await progressPromise;
        if (stateFingerprint(gameSnapshot()) !== progressSaved) return flushGameProgress();
        return;
      }
      const snapshot = gameSnapshot(), encoded = stateFingerprint(snapshot);
      if (encoded === progressSaved) return;
      const revision = progressRevision, owner = progressOwner, previousAttempt = progressLastAttempt;
      progressLastAttempt = snapshot;
      writeProgressShadow(snapshot, snapshot);
      progressStatus(progressStorageAvailable ? "progressSaving" : "progressLocalUnavailable");
      const body = JSON.stringify({ revision, state: snapshot });
      progressPromise = (async () => {
        const response = await fetch("/api/game-state", {
          method: "PUT", headers: { "Content-Type": "application/json", ...mapHeaders() }, body,
          keepalive: new TextEncoder().encode(body).length < 60000
        });
        if (response.status === 409) {
          const server = await readServerProgress();
          const matches = [snapshot, previousAttempt].some(item => item && stateFingerprint(item) === stateFingerprint(server.state));
          if (server.profile_id === owner && server.revision === revision + 1 && matches) {
            progressRevision = server.revision;
            progressSaved = stateFingerprint(server.state);
            progressLastAttempt = null;
            return;
          }
          progressConflict = true;
          throw new Error("Game progress changed in another session");
        }
        if (!response.ok) {
          const result = await response.json();
          throw new Error(typeof result.detail === "string" ? result.detail : `HTTP ${response.status}`);
        }
        const result = await response.json();
        if (result.profile_id !== owner || progressOwner !== owner) throw new Error("Profile changed while saving progress");
        progressRevision = result.revision;
        progressSaved = encoded;
        progressLastAttempt = null;
      })();
      try {
        await progressPromise;
      } catch (error) {
        progressPaused = true;
        writeProgressShadow(gameSnapshot(), progressLastAttempt);
        progressStatus(progressConflict ? "progressConflict" : "progressFailed",
          { error: error.message }, { retry: !progressConflict, conflict: progressConflict });
        console.error("Progress save failed:", error);
        throw error;
      } finally {
        progressPromise = null;
      }
      if (stateFingerprint(gameSnapshot()) !== progressSaved) {
        writeProgressShadow(gameSnapshot(), progressLastAttempt);
        return flushGameProgress();
      }
      clearProgressShadow();
      progressStatus(progressStorageAvailable ? "progressSaved" : "progressSavedNoRecovery");
    }

    function scheduleProgressSave(delay = 0) {
      if (!progressReady) return;
      const state = gameSnapshot();
      if (stateFingerprint(state) === progressSaved && !progressPromise) return;
      writeProgressShadow(state);
      if (!progressPaused) {
        clearTimeout(progressSaveTimer);
        progressSaveTimer = setTimeout(() => {
          void flushGameProgress().catch(error => console.error("Progress remains unsaved:", error));
        }, delay);
      }
    }

    async function retryGameProgress() {
      try {
        const server = await readServerProgress();
        if (server.profile_id !== progressOwner) throw new Error("Profile changed while saving progress");
        if (server.revision === progressRevision + 1 && progressLastAttempt &&
            stateFingerprint(server.state) === stateFingerprint(progressLastAttempt)) {
          progressRevision = server.revision;
          progressSaved = stateFingerprint(server.state);
          progressLastAttempt = null;
        } else if (server.revision !== progressRevision) {
          progressConflict = true;
          progressStatus("progressConflict", {}, { conflict: true });
          return;
        }
        progressPaused = false;
        await flushGameProgress();
      } catch (error) {
        progressPaused = true;
        progressStatus("progressFailed", { error: error.message }, { retry: true });
        console.error("Progress retry failed:", error);
      }
    }

    function downloadState(state, filename) {
      const url = URL.createObjectURL(new Blob([JSON.stringify(state, null, 2)], { type: "application/json" }));
      const link = document.createElement("a");
      link.href = url; link.download = filename; link.click();
      URL.revokeObjectURL(url);
    }

    async function downloadCityScreenshot() {
      const button = $("#city-screenshot-download")[0];
      button.disabled = true;
      try {
        const image = await mapView.captureScreenshot();
        const url = URL.createObjectURL(image);
        const link = document.createElement("a");
        link.href = url;
        link.download = `eudapolis-city-${new Date().toISOString().slice(0, 10)}.png`;
        link.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
        $("#map-help").text(translate("cityScreenshotSuccess"));
      } catch (error) {
        console.error("Could not capture city screenshot:", error);
        $("#map-help").text(translate("cityScreenshotFailure", { error: error.message }));
      } finally {
        button.disabled = false;
      }
    }

    function downloadProgress() {
      downloadState(gameSnapshot(), "eudapolis-unsaved-progress.json");
    }

    async function useSavedProgress() {
      if (!confirm(translate("progressUseSavedConfirm"))) return;
      try {
        await loadGameProgress({ ignoreShadow: true });
        clearProgressShadow();
      } catch (error) {
        progressPaused = true;
        progressConflict = true;
        progressStatus("progressRestoreFailed", { error: error.message }, { conflict: true });
        console.error("Saved progress could not be loaded:", error);
      }
    }

    async function postCityMediaCreator(endpoint, input = cityInput()) {
      const response = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...mapHeaders() },
        body: JSON.stringify(input)
      });
      if (!response.ok) {
        const payload = await response.json();
        throw new Error(typeof payload.detail === "string" ? payload.detail : `Request failed (${response.status})`);
      }
      return response.json();
    }

    const requestCityMetrics = input => postCityMediaCreator("/api/simulation/metrics", input);

    async function refreshCityMetrics() {
      const input = cityInput(), key = JSON.stringify(input);
      if (key === lastMetricsRequest) return;
      lastMetricsRequest = key;
      const requestNumber = ++metricsRequestNumber;
      cityMetrics = null;
      renderCityStats();
      try {
        const metrics = await requestCityMetrics(input);
        if (requestNumber !== metricsRequestNumber) return;
        cityMetrics = metrics;
        renderCityStats();
      } catch (error) {
        if (requestNumber !== metricsRequestNumber) return;
        lastMetricsRequest = "";
        console.error("City metrics request failed:", error);
        setStatusMessage(translate("contentLoadFailed", { error: error.message }));
      }
    }

    function renderBuildingDetails(type, x, y, metrics) {
      const building = BUILDING_DEFINITIONS[type];
      if (!building) throw new Error(`Unknown building type: ${type}`);
      const formatValue = value => Number.isFinite(value)
        ? new Intl.NumberFormat(currentLanguage(), { maximumFractionDigits: 2 }).format(value)
        : "—";
      const category = BUILDING_CATEGORIES[building.category] || building.category;
      $("#building-details-name").text(building.name);
      $("#building-details-icon").text(building.icon || "🏙️");
      $("#building-details-category").text(category);
      $("#building-details-location").text(`${x + 1}, ${y + 1}`);

      const facts = [
        [translate("buildingCategory"), category],
        [translate("buildingCost"), formatValue(building.cost)],
        [translate("buildingCapacity"), building.capacity > 0 ? formatValue(building.capacity) : "—"],
        [translate("buildingResidentMultiplier"), formatValue(building.residentMultiplier)]
      ].map(([label, value]) => ({ label, value }));
      $("#building-details-facts").html(renderTemplate("building-details-facts-template", { facts }));
      const activities = building.activities || [];
      const history = building.history || [];
      $("#building-details-activities-section").prop("hidden", !activities.length);
      $("#building-details-activities").html(renderTemplate("building-details-activities-template", { activities }));
      $("#building-details-history-section").prop("hidden", !history.length);
      $("#building-details-history").html(renderTemplate("building-details-history-template", { history }));

      const metricItems = [
        { key: "population", value: metrics?.pop, icon: "bi-people-fill", tone: "population" },
        { key: "happiness", value: metrics?.ha, icon: "bi-emoji-smile-fill", tone: "happiness" },
        { key: "wealth", value: metrics?.we, icon: "bi-coin", tone: "wealth" },
        { key: "wellbeing", value: metrics?.wb, icon: "bi-heart-pulse-fill", tone: "wellbeing" }
      ].map(({ key, value, icon, tone }) => ({
        label: translate(key), value: formatValue(value), icon, tone
      }));
      $("#building-details-metrics").html(renderTemplate("building-details-metrics-template", { metrics: metricItems }));

      const impacts = building.impactScores || {};
      const impactItems = [
        ["wellbeing", "bi-heart-pulse", "wellbeing"],
        ["wealth", "bi-graph-up-arrow", "wealth"],
        ["happiness", "bi-emoji-smile", "happiness"]
      ].map(([metric, icon, tone]) => {
        const score = impacts[metric];
        const value = Number.isFinite(score) && score > 0 ? `+${formatValue(score)}` : formatValue(score);
        return { label: translate(metric), value, icon, tone };
      });
      $("#building-details-impacts").html(renderTemplate("building-details-impacts-template", { impacts: impactItems }));
      $("#building-details-remove-warning").text(translate("buildingRemovalWarning", {
        energy: formatValue(Math.floor(building.cost / 2))
      }));
    }

    function showBuildingDetails(x, y, type) {
      const building = BUILDING_DEFINITIONS[type];
      if (!building) throw new Error(`Unknown building type: ${type}`);
      const dialog = $("#building-details-dialog")[0];
      if (!dialog) throw new Error("Building details dialog is unavailable.");
      selectedBuildingDetails = { x, y, type };
      renderBuildingDetails(type, x, y, cityMetrics);
      $("#building-details-status").text(translate("buildingMetricsLoading"));
      $("#building-details-remove").prop("disabled", run || !progressReady);
      if (!dialog.open) dialog.showModal();

      const requestNumber = ++buildingDetailsRequest;
      void loadBuildingDetailsMetrics(requestNumber);
    }

    async function loadBuildingDetailsMetrics(requestNumber) {
      try {
        const metrics = await requestCityMetrics();
        const dialog = $("#building-details-dialog")[0];
        if (requestNumber !== buildingDetailsRequest || !dialog.open || !selectedBuildingDetails) return;
        cityMetrics = metrics;
        renderCityStats();
        const { type, x, y } = selectedBuildingDetails;
        renderBuildingDetails(type, x, y, metrics);
        $("#building-details-status").text("");
      } catch (error) {
        if (requestNumber !== buildingDetailsRequest) return;
        console.error("Building detail metrics request failed:", error);
        $("#building-details-status").text(translate("buildingMetricsUnavailable", { error: error.message }));
        setStatusMessage(translate("contentLoadFailed", { error: error.message }));
      }
    }

    const countBuildings = type => Object.values(map).filter(value => value === type).length;
    const countResidences = () => Object.values(map).filter(type => BUILDING_DEFINITIONS[type].residentMultiplier > 0).length;
    const naturalAreaTranslationKeys = Object.freeze({
      forest: "naturalAreaForest", mountain: "naturalAreaMountain", water: "naturalAreaWater",
      wetland: "naturalAreaWetland", desert: "naturalAreaDesert", grassland: "naturalAreaGrassland"
    });

    function showNaturalAreaDetails(type) {
      const translationKey = naturalAreaTranslationKeys[type];
      if (!translationKey) throw new Error(`Unknown natural area type: ${type}`);
      const area = translate(translationKey);
      const message = translate("protectedNatureNamed", { area });
      if (typeof roadTileNotification !== "undefined" && roadTileNotification) {
        roadTileNotification.show(message, translate("protectedNatureTitle"));
      }
      setStatusMessage(message);
      analytics.events.naturalAreaSelected({ type });
    }

    function removeBuildingAt(x, y, expectedType) {
      if (run || !progressReady) return false;
      const tileKey = `${x},${y}`;
      const existingType = map[tileKey];
      if (!existingType || existingType !== expectedType) {
        setStatusMessage(translate("noBuildingHere"));
        return false;
      }
      const building = BUILDING_DEFINITIONS[existingType];
      if (!building) throw new Error(`Unknown building type: ${existingType}`);
      const refund = Math.floor(building.cost / 2);
      energy += refund;
      delete map[tileKey];
      analytics.events.energyRefunded({ amount: refund, building: existingType });
      analytics.events.buildingRemoved({ type: existingType, x, y, refund });
      setStatusMessage(translate("buildingRemoved", {
        building: building.name,
        energy: refund
      }));
      recordCityEditAfterSimulation();
      renderCityScene();
      renderInterface();
      trackCityMetricsChanged();
      return true;
    }

    function confirmBuildingRemoval() {
      const selected = selectedBuildingDetails;
      if (!selected || run || !progressReady) return;
      const building = BUILDING_DEFINITIONS[selected.type];
      if (!building) throw new Error(`Unknown building type: ${selected.type}`);
      const refund = Math.floor(building.cost / 2);
      const confirmation = translate("confirmBuildingRemoval", {
        building: building.name,
        energy: refund
      });
      if (!window.confirm(confirmation)) return;
      $("#building-details-dialog")[0].close();
      removeBuildingAt(selected.x, selected.y, selected.type);
    }

    function handleTilePlacement(x, y) {
      if (run || !progressReady) return;
      stress = collapsed = 0;
      const tileKey = `${x},${y}`;
      const isRiverTile = x === RX[y];
      const footprint = getBuildingFootprint(sel);
      const footprintCells = getBuildingFootprintTiles(x, y, sel, RX);
      const isMultiCell = footprint.width > 1 || footprint.height > 1;
      const showPlacementError = (messageKey, titleKey, values, modalMessageKey = messageKey) => {
        const message = translate(messageKey, values);
        if (titleKey && typeof roadTileNotification !== "undefined" && roadTileNotification) {
          const modalMessage = modalMessageKey === messageKey ? message : translate(modalMessageKey, values);
          roadTileNotification.show(modalMessage, translate(titleKey));
        }
        return setStatusMessage(message);
      };

      if (footprintCells.some(cell => cell.x < 0 || cell.y < 0 || cell.x >= W || cell.y >= H)) {
        analytics.events.placementRejected({ reason: "footprint_out_of_bounds", building: sel });
        return showPlacementError("placementSpaceUnavailable", "placementUnavailableTitle");
      }
      if (footprintCells.some(cell => findBuildingAnchorAt(cell.x, cell.y, map, RX))) {
        analytics.events.placementRejected({ reason: "tile_taken" });
        return showPlacementError(
          "tileOccupied", isMultiCell ? "placementUnavailableTitle" : null, undefined, "footprintOccupied"
        );
      }
      const protectedCell = footprintCells.find(cell => NATURAL_AREAS.has(`${cell.x},${cell.y}`));
      if (protectedCell) {
        analytics.events.placementRejected({ reason: "protected_nature" });
        return showPlacementError("protectedNature", "protectedNatureTitle");
      }
      const isRoad = isRoadTile(x, y);
      if (sel === "street_lighting" && !isRoad) {
        analytics.events.placementRejected({ reason: "street_lighting_requires_road" });
        return showPlacementError("streetLightingRoadRequired", "roadTileTitle");
      }
      if (isRoad && sel !== "street_lighting") {
        analytics.events.placementRejected({ reason: "road_reserved" });
        return showPlacementError("roadTile", "roadTileTitle");
      }
      if (isMultiCell && (sel !== "port" || footprintCells.length > 1)) {
        if (footprintCells.some(cell => isRoadTile(cell.x, cell.y) && sel !== "street_lighting")) {
          analytics.events.placementRejected({ reason: "footprint_crosses_road", building: sel });
          return showPlacementError("roadTile", "roadTileTitle");
        }
        const crossesInvalidTerrain = footprintCells.some((cell, index) => {
          const onRiverCell = cell.x === RX[cell.y];
          const expectedRiverCell = sel === "port" ? index >= 2 : sel === "bridge";
          return onRiverCell !== expectedRiverCell ||
            (sel === "port" && index < 2 && !isAdjacentToRiver(cell.x, cell.y));
        });
        if (crossesInvalidTerrain) {
          analytics.events.placementRejected({ reason: "footprint_crosses_river", building: sel });
          const messageKey = sel === "port" ? "portFootprintRiverRequired" : "terrainMismatch";
          return showPlacementError(messageKey, "terrainMismatchTitle");
        }
      }
      if (["port", "ferry_terminal", "flood_barrier", "flood_pumping_station"].includes(sel) &&
          (isRiverTile || !isAdjacentToRiver(x, y))) {
        analytics.events.placementRejected({ reason: "waterfront_requires_riverbank", building: sel });
        return showPlacementError("waterfrontBuildingRiverRequired", "waterfrontBuildingRiverRequiredTitle", {
          building: BUILDING_DEFINITIONS[sel].name
        });
      }
      if (isRiverTile !== (sel === "bridge")) {
        analytics.events.placementRejected({ reason: "wrong_terrain" });
        return showPlacementError("terrainMismatch", "terrainMismatchTitle");
      }
      const { name: buildingName, cost } = BUILDING_DEFINITIONS[sel];
      if (energy < cost) {
        analytics.events.energyInsufficient({ building: sel, balance: energy });
        analytics.events.placementRejected({ reason: "no_energy" });
        return showPlacementError("notEnoughEnergy", "notEnoughEnergyTitle", { building: buildingName });
      }

      const masteryMultiplier = getBuildingMasteryMultiplier(sel);
      energy -= cost;
      map[tileKey] = sel;
      analytics.events.energySpent({ amount: cost, building: sel });
      analytics.events.buildingPlaced({ type: sel, x, y, cost, mastery_multiplier: masteryMultiplier });
      setStatusMessage(translate("buildingPlaced", { building: buildingName }));
      recordCityEditAfterSimulation();
      renderCityScene();
      renderInterface();
      trackCityMetricsChanged();
    }

    // ── Learning, assessment and interface ───────────────────────────────────
    function renderCityStats() {
      const metrics = cityMetrics;
      const number = new Intl.NumberFormat(currentLanguage(), { maximumFractionDigits: 1 });
      const scores = [
        { name: translate("wellbeing"), value: metrics?.wb, color: "#14b8a6", icon: "bi-heart-pulse-fill" },
        { name: translate("wealth"), value: metrics?.we, color: "#f59e0b", icon: "bi-coin" },
        { name: translate("happiness"), value: metrics?.ha, color: "#ec4899", icon: "bi-emoji-smile-fill" }
      ].map(({ name, value, color, icon }) => {
        const score = Number.isFinite(value) ? Math.min(100, Math.max(0, value)) : null;
        return {
          name,
          color,
          icon,
          available: score !== null,
          score: score ?? 0,
          displayValue: score === null ? "—" : number.format(score)
        };
      });
      const housingMetrics = metrics?.housing;
      const housing = housingMetrics
        ? {
          occupancy: Number.isFinite(housingMetrics.housing_occupancy_rate)
            ? `${number.format(housingMetrics.housing_occupancy_rate * 100)}%`
            : "—",
          peoplePerOccupiedHome: Number.isFinite(housingMetrics.average_people_per_occupied_home)
            ? `${number.format(housingMetrics.average_people_per_occupied_home)} ${translate("peoplePerOccupiedHome")}`
            : ""
        }
        : null;
      const population = Number.isFinite(metrics?.pop) ? number.format(metrics.pop) : "—";
      $("#st").html(renderTemplate("city-stats-template", {
        scores,
        housing,
        housingOccupancyLabel: translate("housingOccupancy"),
        population,
        populationLabel: translate("population")
      }));
    }

    function lessonUnlockData(lessonIndex) {
      const unlocks = lessonUnlockBuildings(lessonIndex);
      if (!unlocks.length) {
        return {
          empty: true,
          label: translate("lessonEnergyOnly"),
          passed: false,
          failed: false,
          buildings: []
        };
      }
      const completedScore = done[lessonIndex];
      const passed = completedScore != null && completedScore >= 3;
      const failed = completedScore != null && !passed;
      return {
        empty: false,
        label: translate(passed ? "lessonUnlockEarned" : failed ? "lessonUnlockMissed" : "lessonUnlockPass"),
        passed,
        failed,
        icon: passed ? "bi-unlock-fill" : "bi-lock",
        buildings: unlocks.map(([, { icon, name }]) => ({ icon, name }))
      };
    }

    function renderInterface() {
      renderCityStats();
      refreshCityMetrics();
      $("[data-i18n='learningDescription']").text(translate("learningDescription"));
      $("#en").text(energy);
      $("#energy-card").toggleClass("energy-card-low", energy < 2);
      const homes = countResidences();
      $("#gd").text(!Object.keys(done).length
        ? translate("stepStart")
        : !homes ? translate("stepPlaceHome")
          : energy < 2 ? translate("lowEnergy")
            : translate("keepBuilding"));
      renderBuildingMenu();
      const pathPosition = lessonPath.findIndex(id => {
        const index = LESSON_INDEX_BY_ID.get(id);
        return index === undefined || (done[index] ?? -1) < 3;
      });
      const visibleLessons = lessonPageItems.map(lesson => ({
        lesson, index: lesson.lessonIndex
      }))
        .filter(({ lesson }) => lesson.difficulty === lessonLevel);
      const pageCount = Math.max(1, Math.ceil(lessonPageTotal / LESSON_PAGE_SIZE));
      lessonPage = Math.min(lessonPage, pageCount - 1);
      const lessonCards = visibleLessons.map(({ lesson, index }, position) => {
        const complete = done[index] != null && done[index] >= 3;
        const pathIndex = lessonPath.indexOf(lesson.id);
        const hasScore = done[index] != null;
        return {
          index,
          complete,
          disabled: Boolean(pathIndex >= 0 && pathPosition >= 0 && pathIndex > pathPosition),
          icon: complete ? "bi-check-circle-fill" : "bi-book-half",
          number: lessonPage * LESSON_PAGE_SIZE + position + 1,
          title: lesson.title,
          subject: lesson.subject,
          hasScore,
          scoreLabel: hasScore ? translate("score", { score: done[index] }) : "",
          unlock: lessonUnlockData(index)
        };
      });
      $("#bk").html(renderTemplate("lesson-cards-template", { lessons: lessonCards }));
      $("#lesson-page").text(translate("lessonPage", { page: lessonPage + 1, total: pageCount }));
      $("#lesson-prev").prop("disabled", lessonPage === 0);
      $("#lesson-next").prop("disabled", lessonPage >= pageCount - 1);
      const noteItems = notes.map(note => {
        const lesson = LESSONS.find(item => item.id === note.lessonId);
        return { title: lesson?.title ?? note.b ?? note.lessonId, text: note.x };
      });
      $("#nt").html(renderTemplate("lesson-notes-template", {
        notes: noteItems,
        emptyLabel: translate("noNotes")
      }));
      persistPlayerProgress();
      scheduleProgressSave();
    }

    function renderBuildingMenu() {
      const definitions = Object.entries(BUILDING_DEFINITIONS);
      const availableCategories = new Set(definitions.map(([, building]) => categoryForBuilding(building)));
      if (!availableCategories.has(buildingCategory)) {
        buildingCategory = Object.keys(BUILDING_CATEGORIES).find(category => availableCategories.has(category));
      }
      const categorySelect = $("#building-category")[0];
      categorySelect.replaceChildren(...Object.entries(BUILDING_CATEGORIES)
        .filter(([category]) => availableCategories.has(category))
        .map(([category, label]) => {
          const option = document.createElement("option");
          option.value = category;
          option.textContent = label;
          return option;
        }));
      categorySelect.value = buildingCategory;
      const categoryStats = Object.entries(BUILDING_CATEGORIES)
        .filter(([category]) => availableCategories.has(category))
        .map(([category, label]) => ({
          category,
          label,
          unlocked: definitions.filter(([type, building]) =>
            categoryForBuilding(building) === category && isBuildingUnlocked(type)
          ).length
        }))
        .filter(item => item.unlocked > 0);
      const categoryBadges = $("#building-category-badges")[0];
      const unlockedCount = categoryStats.length;
      const totalCount = availableCategories.size;
      const progressText = translate("unlockedCategoriesSummary", {
        unlocked: unlockedCount, total: totalCount
      });
      $("#building-category-summary").text(progressText);
      const categoryProgress = $("#building-category-progress")[0];
      categoryProgress.setAttribute("aria-valuemax", String(totalCount));
      categoryProgress.setAttribute("aria-valuenow", String(unlockedCount));
      categoryProgress.setAttribute("aria-valuetext", progressText);
      $("#building-category-progress-bar")[0].style.width =
        `${totalCount ? unlockedCount / totalCount * 100 : 0}%`;
      categoryBadges.replaceChildren(...categoryStats.map(item => {
        const button = document.createElement("button");
        button.type = "button";
        button.className = `building-category-badge${item.category === buildingCategory ? " active" : ""}`;
        button.dataset.c = item.category;
        button.setAttribute("aria-pressed", String(item.category === buildingCategory));
        button.setAttribute("aria-label", translate("unlockedCategoryDetails", {
          category: item.label, buildings: item.unlocked
        }));
        button.title = item.label;
        const categoryIcon = document.createElement("span");
        categoryIcon.className = "building-category-badge-icon";
        const icon = document.createElement("i");
        icon.className = `bi ${BUILDING_CATEGORY_ICONS[item.category] || BUILDING_CATEGORY_ICONS.other}`;
        icon.setAttribute("aria-hidden", "true");
        categoryIcon.append(icon);
        const name = document.createElement("span");
        name.className = "building-category-badge-name";
        name.textContent = item.label;
        const count = document.createElement("span");
        count.className = "building-category-badge-count";
        const countIcon = document.createElement("i");
        countIcon.className = "bi bi-building-fill";
        countIcon.setAttribute("aria-hidden", "true");
        const countValue = document.createElement("span");
        countValue.textContent = item.unlocked;
        count.append(countIcon, countValue);
        const selectedIcon = document.createElement("i");
        selectedIcon.className = "bi bi-check-circle-fill building-category-badge-selected";
        selectedIcon.setAttribute("aria-hidden", "true");
        selectedIcon.hidden = item.category !== buildingCategory;
        button.append(categoryIcon, name, count, selectedIcon);
        return button;
      }));
      $("#building-selection").text(translate("buildingSelection", {
        building: BUILDING_DEFINITIONS[sel].name
      }));
      const placementHint = sel === "street_lighting" ? "buildPlaceStreetLightingHint"
        : sel === "bridge" ? "buildPlaceBridgeHint"
        : ["port", "ferry_terminal", "flood_barrier", "flood_pumping_station"].includes(sel)
          ? "buildPlaceWaterfrontHint" : "buildPlaceHint";
      $("#build-place-hint").text(translate(placementHint));
      renderMapMode();

      const palette = $("#pal")[0];
      const buttons = definitions.filter(([, building]) => categoryForBuilding(building) === buildingCategory)
        .map(([type, building]) => {
          const button = document.createElement("button");
          const icon = document.createElement("span");
          const name = document.createElement("span");
          const cost = document.createElement("span");
          const impacts = document.createElement("span");
          const unlocked = isBuildingUnlocked(type);
          button.className = `ui-btn building-choice${sel === type ? " on" : ""}`;
          button.disabled = !unlocked;
          if (unlocked) {
            button.dataset.t = type;
            button.setAttribute("aria-pressed", String(sel === type));
          }
          icon.className = "building-choice-icon";
          icon.textContent = unlocked ? building.icon : "🔒";
          icon.setAttribute("aria-hidden", "true");
          name.className = "building-choice-name";
          name.textContent = building.name;
          cost.className = "building-choice-cost";
          const costIcon = document.createElement("i");
          costIcon.className = "bi bi-lightning-charge-fill";
          costIcon.setAttribute("aria-hidden", "true");
          cost.append(costIcon, String(building.cost));
          cost.title = translate("buildingEnergyCost");
          impacts.className = "building-choice-impacts";
          const impactMetrics = [
            ["wellbeing", "bi-heart-pulse-fill", "wellbeing"],
            ["wealth", "bi-coin", "wealth"],
            ["happiness", "bi-emoji-smile-fill", "happiness"]
          ];
          const accessibleImpacts = [];
          impactMetrics.forEach(([metric, metricIcon, tone]) => {
            const value = building.impactScores?.[metric];
            const valueText = Number.isFinite(value)
              ? `${value > 0 ? "+" : ""}${Number.isInteger(value) ? value : Number(value.toFixed(1))}`
              : "—";
            accessibleImpacts.push(translate("buildingImpactValue", {
              metric: translate(metric), score: valueText
            }));
            const score = document.createElement("span");
            score.className = `building-choice-impact building-choice-impact-${tone}`;
            score.setAttribute("aria-label", translate("buildingImpactValue", {
              metric: translate(metric), score: valueText
            }));
            score.title = translate("buildingImpactValue", { metric: translate(metric), score: valueText });
            const scoreIcon = document.createElement("i");
            scoreIcon.className = `bi ${metricIcon}`;
            scoreIcon.setAttribute("aria-hidden", "true");
            const scoreText = document.createElement("span");
            scoreText.textContent = valueText;
            score.append(scoreIcon, scoreText);
            impacts.append(score);
          });
          button.append(icon, name, cost, impacts);
          const pathIndex = lessonPath.findIndex(id =>
            LESSONS.find(lesson => lesson.id === id)?.unlockCategoryId === building.category);
          const starterIndex = categoryStarterIndex(building.category);
          if (!unlocked) {
            const unlock = document.createElement("span");
            unlock.className = "building-choice-locked";
            const unlockIndex = lessonPath.length ? pathIndex : starterIndex;
            unlock.textContent = unlockIndex < 0 ? translate("unlockLessonUnavailable")
              : translate("lessonNumber", { number: unlockIndex + 1 });
            button.setAttribute("aria-label", [
              translate("buildingLocked", { building: building.name }),
              `${translate("buildingEnergyCost")}: ${building.cost}`,
              ...accessibleImpacts,
              unlock.textContent
            ].join(". "));
            button.append(unlock);
          }
          return button;
        });
      palette.replaceChildren(...buttons);
    }

    function selectUnlockedBuildingCategory(category) {
      if (!Object.hasOwn(BUILDING_CATEGORIES, category) ||
          category === buildingCategory ||
          !Object.entries(BUILDING_DEFINITIONS).some(([type, building]) =>
            categoryForBuilding(building) === category && isBuildingUnlocked(type))) {
        return;
      }
      buildingCategory = category;
      renderBuildingMenu();
      scheduleProgressSave();
      [...$("#building-category-badges")[0].children]
        .find(button => button.dataset.c === category)
        ?.focus?.({ preventScroll: true });
    }

    function selectBuildingTool(type) {
      if (!BUILDING_DEFINITIONS[type]) throw new Error(`Unknown building type: ${type}`);
      sel = type;
      analytics.events.buildingSelected({ type: sel });
      setStatusMessage(translate("selectedBuilding", { building: BUILDING_DEFINITIONS[sel].name }));
      renderInterface();
    }

    function selectPaletteBuilding(type) {
      selectBuildingTool(type);
      if (energy < 2) showLowEnergyGuidance(true);
    }

    function openLesson(lessonIndex) {
      cur = lessonIndex;
      tq = null;
      quizResult = null;
      const wasOpenedBefore = visitedLessons.has(lessonIndex);
      visitedLessons.add(lessonIndex);
      analytics.events.lessonOpened(LESSONS[lessonIndex], {
        subject: LESSONS[lessonIndex].subject,
        is_reopen: wasOpenedBefore
      });
      renderLessonContent(lessonIndex);
      openLessonDialog("lesson");
      scheduleProgressSave();
    }

    function activateLessonDialogTab(tabName, { focus = false } = {}) {
      const tabs = Array.from(document.querySelectorAll(".lesson-dialog-tab"));
      const activeTab = tabs.find(tab => tab.dataset.lessonTab === tabName);
      if (!activeTab) throw new Error(`Unknown lesson dialog tab: ${tabName}`);

      tabs.forEach(tab => {
        const selected = tab === activeTab;
        tab.setAttribute("aria-selected", String(selected));
        tab.tabIndex = selected ? 0 : -1;
      });
      document.querySelectorAll(".lesson-dialog-body").forEach(panel => {
        panel.hidden = panel.id !== activeTab.getAttribute("aria-controls");
      });
      if (focus) activeTab.focus();
    }

    function openLessonDialog(tabName) {
      activateLessonDialogTab(tabName);
      const lessonDialog = document.getElementById("lesson-dialog");
      if (!lessonDialog.open) lessonDialog.showModal();
    }

    function lessonMediaUrl(value) {
      if (!value) return "";
      try {
        const url = new URL(String(value), window.location.origin);
        return ["http:", "https:"].includes(url.protocol) ? url.href : "";
      } catch {
        return "";
      }
    }

    function lessonVideoUrl(value) {
      if (!value) return "";
      try {
        const url = new URL(String(value));
        const host = url.hostname.toLowerCase().replace(/\.$/, "");
        const youtubeHosts = new Set([
          "m.youtube.com",
          "music.youtube.com",
          "www.youtube.com",
          "www.youtube-nocookie.com",
          "youtube-nocookie.com",
          "youtube.com"
        ]);
        const pathParts = url.pathname.split("/").filter(Boolean);
        const videoId = host === "youtu.be" || host === "www.youtu.be"
          ? pathParts[0]
          : pathParts[0] === "watch"
            ? url.searchParams.get("v")
            : ["embed", "live", "shorts"].includes(pathParts[0])
              ? pathParts[1]
              : "";
        if (
          !["http:", "https:"].includes(url.protocol)
          || (!youtubeHosts.has(host) && host !== "youtu.be" && host !== "www.youtu.be")
          || !/^[A-Za-z0-9_-]{11}$/.test(videoId || "")
        ) {
          return "";
        }
        return `https://www.youtube.com/watch?v=${videoId}`;
      } catch {
        return "";
      }
    }

    function renderLessonContent(lessonIndex) {
      const lesson = LESSONS[lessonIndex];
      $("#rd-empty").prop("hidden", true);
      const lessonPanel = $("#rd")[0];
      lessonPanel.hidden = false;
      $("#lesson-dialog-title").text(lesson.title);
      const passed = done[lessonIndex] != null && done[lessonIndex] >= 3;
      const lessonNumber = orderedLessonIds(lesson.difficulty).indexOf(lesson.id) + 1;
      lessonPanel.innerHTML = renderTemplate("lesson-reading-template", {
        lessonTitle: translate("lessonTitle", { number: lessonNumber, title: lesson.title }),
        subject: lesson.subject,
        keyIdeasLabel: translate("lessonKeyIdeas"),
        facts: lesson.facts,
        primaryMediaUrl: lessonMediaUrl(lesson.primaryMediaUrl),
        primaryVideoUrl: lessonVideoUrl(lesson.primaryVideoUrl)
      });
      $("#lesson-note-composer").html(renderTemplate("lesson-note-composer-template", {
        thinkingLabel: translate("yourThinking"),
        notePlaceholder: translate("notePlaceholder"),
        saveNoteLabel: translate("saveNote"),
        passed,
        testIcon: passed ? "bi-check-circle-fill" : "bi-patch-question-fill",
        testLabel: translate(passed ? "testCompleted" : "takeTest"),
        hintIcon: passed ? "bi-check-circle-fill" : "bi-info-circle-fill",
        hintText: translate(passed ? "alreadyCompleted" : lessonPath.length ? "retryNoteOptional" : "noteOptional")
      }));
      $("#quiz-start").html(renderTemplate("lesson-quiz-start-template", {
        passed,
        testIcon: passed ? "bi-check-circle-fill" : "bi-patch-question-fill",
        testLabel: translate(passed ? "testCompleted" : "takeTest")
      }));
      $("#quiz-start").prop("hidden", false);
      $("#quiz-content").empty().prop("hidden", true);
      $("#ta").val(noteDrafts[lesson.id] || "");
    }

    function renderQuizQuestion(trackView = true) {
      const lesson = LESSONS[tq.lessonIndex], question = lesson.questions[tq.i];
      if (trackView) {
        currentQuestionStartedAt = Date.now();
        analytics.events.questionViewed(LESSONS[tq.lessonIndex], { q_index: tq.i });
      }
      const questionCount = lesson.questions.length;
      const progressLabel = translate("questionProgress", {
        current: tq.i + 1, total: questionCount
      });
      const progressPercent = Math.round(((tq.i + 1) / questionCount) * 100);
      const options = question.options.map((option, optionIndex) => {
        const isCorrect = tq.answerResult?.correct_option_id === option.id;
        const isSelected = tq.selectedOptionIndex === optionIndex;
        const stateClass = tq.answerResult && isCorrect
          ? " lesson-answer-correct on"
          : tq.answerResult && isSelected ? " lesson-answer-incorrect" : "";
        const icon = tq.answerPending && isSelected
          ? "bi-hourglass-split"
          : tq.answerResult && isCorrect
            ? "bi-check-circle-fill"
            : tq.answerResult && isSelected
              ? "bi-x-circle-fill"
              : "bi-circle";
        return {
          index: optionIndex,
          text: option.text,
          stateClass,
          icon,
          selected: isSelected,
          disabled: Boolean(tq.lock)
        };
      });
      $("#quiz-start").prop("hidden", true);
      $("#quiz-content").prop("hidden", false).html(renderTemplate("lesson-quiz-template", {
        title: lesson.title,
        progressLabel,
        questionCount,
        questionNumber: tq.i + 1,
        progressPercent,
        prompt: question.prompt,
        options,
        pending: Boolean(tq.lock && tq.answerPending),
        checkingAnswer: translate("checkingAnswer")
      }));
      if (tq.lock && tq.answerResult) renderQuizFeedback();
      else if (tq.lock && !tq.answerPending) void restoreQuizAnswerResult();
    }

    async function requestQuizAnswer(quiz, optionIndex) {
      const lesson = LESSONS[quiz.lessonIndex], question = lesson.questions[quiz.i];
      const option = question?.options[optionIndex];
      if (!option) throw new Error("The selected quiz answer does not exist.");
      return localeService.requestJSON(`/api/lessons/${encodeURIComponent(lesson.id)}/answer`, {
        method: "POST",
        contentType: "application/json",
        data: JSON.stringify({
          language_code: currentLanguage(),
          question_id: question.id,
          option_id: option.id
        })
      });
    }

    async function restoreQuizAnswerResult() {
      const quiz = tq;
      if (!quiz || !quiz.lock || quiz.answerPending) return;
      quiz.answerPending = true;
      try {
        quiz.answerResult = await requestQuizAnswer(quiz, quiz.selectedOptionIndex);
        if (tq === quiz) renderQuizQuestion(false);
      } catch (error) {
        if (tq === quiz) {
          quiz.lock = 0;
          quiz.selectedOptionIndex = null;
          setStatusMessage(`Could not check the saved answer: ${error.message}`);
          renderQuizQuestion(false);
          scheduleProgressSave();
        }
      } finally {
        quiz.answerPending = false;
      }
    }

    async function submitQuizAnswer(optionIndex) {
      if (tq.lock) return;
      const quiz = tq;
      const question = LESSONS[quiz.lessonIndex].questions[quiz.i];
      const selectedOption = question.options[optionIndex];
      if (!selectedOption) throw new Error("The selected quiz answer does not exist.");
      quiz.lock = 1;
      quiz.selectedOptionIndex = optionIndex;
      quiz.answerPending = true;
      renderQuizQuestion(false);
      try {
        quiz.answerResult = await requestQuizAnswer(quiz, optionIndex);
      } catch (error) {
        if (tq === quiz) {
          quiz.lock = 0;
          quiz.selectedOptionIndex = null;
          setStatusMessage(`Could not check the answer: ${error.message}`);
          renderQuizQuestion(false);
        }
        return;
      }
      if (tq !== quiz) return;
      quiz.answerPending = false;
      quiz.pts += quiz.answerResult.points;
      const timeToAnswer = Math.max(0, (Date.now() - currentQuestionStartedAt) / 1000);
      analytics.events.answerSelected(LESSONS[quiz.lessonIndex], {
        q_index: quiz.i,
        option_index: optionIndex,
        points: quiz.answerResult.points,
        is_best: quiz.answerResult.is_correct,
        time_to_answer_s: Number(timeToAnswer.toFixed(2))
      });
      renderQuizQuestion(false);
      scheduleProgressSave();
    }

    function renderQuizFeedback() {
      const feedbackKey = tq.answerResult.is_correct ? "mostAccurate" : "notAccurate";
      const feedbackIcon = tq.answerResult.is_correct
        ? "bi-check-circle-fill"
        : "bi-exclamation-circle-fill";
      $("#fb").html(renderTemplate("lesson-feedback-template", {
        correct: tq.answerResult.is_correct,
        icon: feedbackIcon,
        heading: translate(feedbackKey),
        feedback: tq.answerResult.feedback,
        nextLabel: translate(tq.i + 1 < LESSONS[tq.lessonIndex].questions.length ? "nextQuestion" : "seeResult")
      }));
    }

    function advanceQuiz() {
      tq.i += 1;
      if (tq.i < LESSONS[tq.lessonIndex].questions.length) {
        tq.lock = 0;
        tq.selectedOptionIndex = null;
        tq.answerPending = false;
        tq.answerResult = null;
        renderQuizQuestion();
        scheduleProgressSave();
        return;
      }

      const lessonIndex = tq.lessonIndex;
      const score = tq.pts;
      const durationSeconds = Math.max(0, (Date.now() - currentQuizStartedAt) / 1000);
      const energyEarned = Math.max(0, score - (done[lessonIndex] || 0));
      done[lessonIndex] = Math.max(score, done[lessonIndex] || 0);
      energy += energyEarned;
      const mastery = score / 6;
      const unlockedBuildings = score >= 3
        ? lessonUnlockBuildings(lessonIndex).map(([type]) => type)
        : [];
      analytics.events.energyEarned(LESSONS[lessonIndex], {
        amount: energyEarned,
        source_lesson: LESSONS[lessonIndex].id
      });
      analytics.events.testCompleted(LESSONS[lessonIndex], {
        score,
        max_score: 6,
        duration_s: Number(durationSeconds.toFixed(2))
      });
      unlockedBuildings.forEach(building => analytics.events.buildingUnlocked(LESSONS[lessonIndex], {
        building,
        mastery
      }));
      syncAnalyticsPlayerContext();

      tq = null;
      $("#language-select").prop("disabled", run);
      quizResult = { lessonIndex, score, energyEarned, unlockedBuildings };
      let lessonPageChanged = false;
      if (lessonPath.includes(LESSONS[lessonIndex].id) && score >= 3) {
        const nextId = lessonPath.find(id => {
          const index = LESSON_INDEX_BY_ID.get(id);
          return index === undefined || (done[index] ?? -1) < 3;
        });
        const nextIndex = LESSON_INDEX_BY_ID.get(nextId);
        const nextLesson = nextIndex === undefined ? null : LESSONS[nextIndex];
        if (nextLesson) {
          const nextPage = pageForLesson(nextId);
          lessonPageChanged = nextLesson.difficulty !== lessonLevel || nextPage !== lessonPage;
          lessonLevel = nextLesson.difficulty;
          lessonPage = nextPage;
          $("#lesson-level").val(lessonLevel);
        }
      }
      renderQuizResult();
      if (lessonPageChanged) {
        void loadLessonPage().catch(error => {
          console.error("Next lesson page could not be loaded:", error);
          setStatusMessage(`Could not load the next lesson page: ${error.message}`);
        });
      } else {
        renderInterface();
      }
    }

    function renderQuizResult() {
      if (!quizResult) return;
      const { lessonIndex, score, energyEarned, unlockedBuildings } = quizResult;
      const unlockedText = unlockedBuildings.length
        ? translate("unlockedBuildings", { buildings: unlockedBuildings.map(type => `${BUILDING_DEFINITIONS[type].icon} ${BUILDING_DEFINITIONS[type].name}`).join(", ") })
        : translate(score < 3 && lessonUnlockBuildings(lessonIndex).length ? "needThreePoints" : "noBuildingsUnlocked");
      $("#quiz-start").prop("hidden", true);
      $("#quiz-content").prop("hidden", false).html(renderTemplate("lesson-result-template", {
        resultLabel: translate("result", { score }),
        energyLabel: translate("energyEarned", { score: energyEarned ?? score }),
        unlockedText
      }));
    }

    function handleGameAction(event) {
      const button = event.target.closest("button");
      if (!button || run || !progressReady) return;
      const data = button.dataset;
      if (data.lessonIndex != null) {
        openLesson(Number(data.lessonIndex));
      } else if (data.c != null) {
        buildingCategory = data.c;
        renderBuildingMenu();
        scheduleProgressSave();
      } else if (data.t != null) {
        if (button.closest("#pal")) selectPaletteBuilding(data.t);
        else selectBuildingTool(data.t);
      } else if (button.id === "sv") {
        const value = $("#ta").val().trim();
        if (cur < 0) return;
        if (!value) {
          setStatusMessage(translate("noteMustNotBeEmpty"));
          return;
        }
        notes.push({ lessonId: LESSONS[cur].id, x: value });
        delete noteDrafts[LESSONS[cur].id];
        $("#ta").val("");
        if (done[cur] == null) {
          $("#hint")
            .addClass("lesson-note-hint-success")
            .html(renderTemplate("note-saved-template", { label: translate("noteSaved") }));
        }
        analytics.events.noteSaved(LESSONS[cur], {
          char_count: value.length,
          note_count: notes.length
        });
        renderInterface();
      } else if (button.id === "tt") {
        if (cur < 0 || (done[cur] != null && (!lessonPath.length || done[cur] >= 3))) return;
        activateLessonDialogTab("quiz");
        quizAttemptCounts[cur] = (quizAttemptCounts[cur] || 0) + 1;
        analytics.setAttemptNo(quizAttemptCounts[cur]);
        currentQuizStartedAt = Date.now();
        analytics.events.testStarted(LESSONS[cur], {
          notes_count: notes.filter(note => note.lessonId === LESSONS[cur].id).length
        });
        quizResult = null;
        tq = { lessonIndex: cur, i: 0, pts: 0, lock: 0 };
        renderQuizQuestion();
        scheduleProgressSave();
      } else if (data.a != null && tq) {
        submitQuizAnswer(Number(data.a));
      } else if (data.n != null && tq) {
        advanceQuiz();
      } else if (button.id === "fin") {
        startCitySimulation();
      }
    }

    // ── Century simulation ───────────────────────────────────────────────────
    let simulationChartPointCount = 0;
    let simulationChart = null;

    function renderSimulationChartTooltip({ chart, tooltip }) {
      const canvas = chart.canvas;
      const tooltipElement = canvas.parentElement?.querySelector(".simulation-chart-tooltip");
      if (!tooltipElement) throw new Error("Simulation chart tooltip element is missing.");

      if (!tooltip || tooltip.opacity === 0) {
        tooltipElement.hidden = true;
        return;
      }

      tooltipElement.replaceChildren();
      const appendLine = (text, className) => {
        const line = document.createElement("div");
        line.className = className;
        line.textContent = text;
        tooltipElement.append(line);
      };
      for (const title of tooltip.title ?? []) {
        appendLine(title, "simulation-chart-tooltip-title");
      }
      (tooltip.dataPoints ?? []).forEach((point, index) => {
        const row = document.createElement("div");
        row.className = "simulation-chart-tooltip-metric";
        const swatch = document.createElement("span");
        swatch.className = "simulation-chart-tooltip-swatch";
        swatch.style.backgroundColor = tooltip.labelColors?.[index]?.backgroundColor
          ?? point.dataset.borderColor
          ?? "transparent";
        const label = document.createElement("span");
        label.className = "simulation-chart-tooltip-metric-label";
        label.textContent = point.dataset.label;
        const value = document.createElement("strong");
        value.className = "simulation-chart-tooltip-metric-value";
        value.textContent = new Intl.NumberFormat(currentLanguage(), {
          maximumFractionDigits: 0,
        }).format(point.parsed.y);
        row.append(swatch, label, value);
        tooltipElement.append(row);
      });

      const state = (chart.$simulationTimeline ?? [])
        .find(item => item.yr === tooltip.dataPoints?.[0]?.parsed?.x);
      const eventDetails = state ? simulationEventDetails(state) : [];
      if (eventDetails.length) {
        appendLine(
          translate("chartTooltipEvents", {
            count: new Intl.NumberFormat(currentLanguage()).format(eventDetails.length),
          }),
          "simulation-chart-tooltip-events-title"
        );
        const groups = new Map();
        for (const detail of eventDetails) {
          if (!groups.has(detail.label)) groups.set(detail.label, []);
          groups.get(detail.label).push(detail);
        }
        for (const [label, details] of groups) {
          const section = document.createElement("section");
          section.className = "simulation-chart-tooltip-event-group";
          const heading = document.createElement("div");
          heading.className = "simulation-chart-tooltip-group-title";
          const icon = document.createElement("i");
          icon.className = `bi ${details[0].icon}`;
          icon.setAttribute("aria-hidden", "true");
          const groupLabel = document.createElement("span");
          groupLabel.textContent = label;
          heading.append(icon, groupLabel);
          section.append(heading);
          for (const detail of details) {
            const event = document.createElement("div");
            event.className = "simulation-chart-tooltip-event";
            event.textContent = detail.tooltipDescription ?? detail.description;
            section.append(event);
          }
          tooltipElement.append(section);
        }
      }

      tooltipElement.hidden = false;
      const parent = canvas.parentElement;
      const width = tooltipElement.offsetWidth;
      const height = tooltipElement.offsetHeight;
      const x = (canvas.offsetLeft ?? 0) + tooltip.caretX;
      const y = (canvas.offsetTop ?? 0) + tooltip.caretY;
      const margin = 8;
      const gap = 10;
      const exceedsChartHeight = height > parent.clientHeight - margin * 2;
      const left = Math.max(
        margin + width / 2,
        Math.min(x, parent.clientWidth - margin - width / 2)
      );
      const showBelow = y + gap + height <= parent.clientHeight - margin;
      const top = exceedsChartHeight ? margin : showBelow ? y + gap : Math.max(margin, y - gap);
      tooltipElement.style.left = `${left}px`;
      tooltipElement.style.top = `${top}px`;
      tooltipElement.style.transform = exceedsChartHeight || showBelow
        ? "translate(-50%, 0)"
        : "translate(-50%, -100%)";
    }

    function drawSimulationChart(pointCount) {
      simulationChartPointCount = pointCount;
      if (!window.Chart) throw new Error("Chart.js must load before drawing simulation results.");

      const canvas = $("#tl")[0];
      if (!canvas.clientWidth) return;

      const timeline = TL.slice(0, pointCount);
      const series = [
        { key: "wb", label: translate("wellbeing"), color: "#14b8a6" },
        { key: "we", label: translate("wealth"), color: "#f59e0b" },
        { key: "ha", label: translate("happiness"), color: "#ec4899" },
        { key: "R", label: translate("resilience"), color: "#536dfe", dash: [6, 4] }
      ];
      const datasets = series.map(({ key, label, color, dash = [] }) => ({
        label,
        data: timeline.map(state => ({ x: state.yr, y: state[key] })),
        borderColor: color,
        backgroundColor: color,
        borderDash: dash,
        borderWidth: key === "R" ? 2.5 : 2,
        pointStyle: key === "R" ? "line" : "circle",
        pointRadius: context => {
          const state = timeline[context.dataIndex];
          return state?.eventType && state.w?.[0] === key ? 4 : 0;
        },
        pointHoverRadius: 6,
        pointHitRadius: 10,
        pointBorderWidth: 2,
        pointBorderColor: "#fff",
        tension: 0,
        fill: false
      }));

      const simulationGuidePlugin = {
        id: "simulation-guides",
        beforeDatasetsDraw(chart) {
          const { ctx, chartArea, scales } = chart;
          if (!chartArea) return;

          ctx.save();
          const stages = chart.$simulationTimeline ?? [];
          const halfStage = stages[0]?.yr === 5 ? 2.5 : 5;
          for (const state of stages) {
            if (!state.eventType) continue;
            const start = scales.x.getPixelForValue(Math.max(0, state.yr - halfStage));
            const end = scales.x.getPixelForValue(Math.min(100, state.yr + halfStage));
            ctx.fillStyle = "rgba(244, 63, 94, 0.08)";
            ctx.fillRect(start, chartArea.top, end - start, chartArea.bottom - chartArea.top);
          }

          ctx.font = "600 11px ui-sans-serif, system-ui, sans-serif";
          ctx.textAlign = "right";
          for (const goal of [
            { score: 80, label: "chartGoal", color: "#6478ff", dash: [4, 3] },
            { score: 76, label: "resilienceGoal", color: "#0f766e", dash: [2, 3] }
          ]) {
            const goalY = scales.y.getPixelForValue(goal.score);
            ctx.beginPath();
            ctx.setLineDash(goal.dash);
            ctx.strokeStyle = goal.color;
            ctx.lineWidth = 1;
            ctx.moveTo(chartArea.left, goalY);
            ctx.lineTo(chartArea.right, goalY);
            ctx.stroke();
            ctx.setLineDash([]);
            ctx.fillStyle = goal.color;
            ctx.fillText(translate(goal.label), chartArea.right - 4, goalY - 5);
          }
          ctx.restore();
        }
      };

      const chartData = { datasets };
      const chartOptions = {
        responsive: true,
        maintainAspectRatio: false,
        animation: false,
        interaction: { mode: "nearest", axis: "x", intersect: false },
        layout: { padding: { top: 8, right: 8, bottom: 0, left: 0 } },
        plugins: {
          legend: {
            display: true,
            position: "bottom",
            labels: {
              color: "#1e293b",
              usePointStyle: true,
              pointStyle: "circle",
              padding: 18,
              boxWidth: 10,
              font: { size: 12, weight: "600" }
            }
          },
          tooltip: {
            enabled: false,
            external: renderSimulationChartTooltip,
            callbacks: {
              title: items => items.length
                ? translate("simulationYear", { year: items[0].parsed.x })
                : ""
            }
          }
        },
        scales: {
          x: {
            type: "linear",
            min: 0,
            max: 100,
            title: {
              display: true,
              text: translate("yearAxis"),
              color: "#334155",
              font: { size: 12, weight: "600" }
            },
            ticks: { stepSize: 10, color: "#475569", font: { size: 11 } },
            grid: { color: "rgba(148, 163, 184, 0.18)" },
            border: { color: "#cbd5e1" }
          },
          y: {
            min: 0,
            max: 100,
            ticks: { stepSize: 20, color: "#475569", font: { size: 11 } },
            grid: { color: "rgba(148, 163, 184, 0.18)" },
            border: { color: "#cbd5e1" }
          }
        }
      };

      if (!simulationChart) {
        simulationChart = new window.Chart(canvas, {
          type: "line",
          data: chartData,
          options: chartOptions,
          plugins: [simulationGuidePlugin]
        });
      } else {
        simulationChart.data = chartData;
        simulationChart.options = chartOptions;
      }

      simulationChart.$simulationTimeline = timeline;
      simulationChart.update("none");
    }

    function setSimulationStatus(message) {
      $("#simulation-status, #simulation-dialog-status").text(message);
    }

    function simulationInputMarkup(inputs, forecast, year) {
      if (!inputs) {
        return simulationInputsTemplate({
          unavailable: true,
          unavailableMessage: translate("simulationInputsUnavailable")
        });
      }
      const { demographics, economics, weather, engine_type: engineType, recession_year: recessionYear, weather_year: weatherYear } = inputs;
      if (!demographics || !economics || !weather || !["deterministic", "hybrid"].includes(engineType) ||
          ![demographics.id, demographics.growth_per_decade, demographics.people_per_home,
            economics.id, economics.recession_severity, weather.id, weather.severity,
            weather.duration_hours, weather.recovery_days, recessionYear, weatherYear].every(Number.isFinite) ||
          ![demographics.name, economics.name, weather.name, weather.weather_type]
            .every(name => typeof name === "string" && name)) {
        throw new Error("Invalid simulation input details.");
      }
      const weatherYears = inputs.weather_years === undefined ? [weatherYear] : inputs.weather_years;
      if (!Array.isArray(weatherYears) || !weatherYears.length ||
          !weatherYears.every(value => Number.isInteger(value) && value > 0)) {
        throw new Error("Invalid simulation weather schedule.");
      }
      const disasterProbability = inputs.weather_disaster_probability;
      if (disasterProbability !== undefined &&
          (!Number.isFinite(disasterProbability) || disasterProbability < 0 || disasterProbability > 1)) {
        throw new Error("Invalid weather disaster probability.");
      }
      const format = value => new Intl.NumberFormat(currentLanguage(), { maximumFractionDigits: 2 }).format(value);
      const humanize = name => name.replace(/_/g, " ").replace(/\b\w/g, character => character.toLocaleUpperCase(currentLanguage()));
      const localizedScenarioName = localizedSimulationScenarioName;
      const localizedWeatherType = type => {
        const key = `weatherType_${type}`;
        const translated = translate(key);
        return translated === key ? humanize(type) : translated;
      };
      const localizedWeatherProfile = profile => {
        const type = localizedWeatherType(profile.weather_type);
        if (!profile.name || profile.name === profile.weather_type || profile.name === "baseline") return type;
        const floodTier = profile.weather_type === "river_flood"
          ? profile.name.match(/^(minimal|mild|moderate|significant|severe|extreme)_flood$/)?.[1]
          : null;
        const typePrefix = `${profile.weather_type}_`;
        const tier = floodTier || (profile.name.startsWith(typePrefix)
          ? profile.name.slice(typePrefix.length)
          : null);
        if (!tier) return humanize(profile.name);
        const tierKey = `weatherProfileTier_${tier}`;
        const translatedTier = translate(tierKey);
        const tierName = translatedTier === tierKey ? humanize(tier) : translatedTier;
        return translate("weatherProfileLabel", { type, tier: tierName });
      };
      const weatherType = localizedWeatherType(weather.weather_type);
      const weatherName = localizedWeatherProfile(weather);
      const plan = inputs.weather_plan;
      if (plan !== undefined && (!Array.isArray(plan) || plan.some(item =>
        !Number.isInteger(item?.year) || typeof item.profile?.weather_type !== "string"
      ))) {
        throw new Error("Invalid simulation weather plan.");
      }
      const eventPlan = inputs.weather_event_plan;
      if (eventPlan !== undefined && (!Array.isArray(eventPlan) || eventPlan.some(item =>
        !Number.isInteger(item?.year) || typeof item.profile?.name !== "string" ||
        typeof item.profile?.weather_type !== "string"
      ))) {
        throw new Error("Invalid simulation weather event plan.");
      }
      const describeScenarioPlan = scenarioPlan => {
        if (scenarioPlan === undefined) return [];
        if (!Array.isArray(scenarioPlan) || scenarioPlan.some(item =>
          !Number.isInteger(item?.year) || typeof item.profile?.name !== "string"
        )) throw new Error("Invalid simulation scenario plan.");
        return scenarioPlan.map(item =>
          ({ year: format(item.year), value: localizedScenarioName(item.profile.name) })
        );
      };
      const demographicPlan = describeScenarioPlan(inputs.demographic_plan);
      const economicPlan = describeScenarioPlan(inputs.economic_plan);
      const hasWeatherPlan = Boolean(plan?.length);
      const hasWeatherEventPlan = Array.isArray(eventPlan);
      const weatherSchedule = hasWeatherEventPlan
        ? eventPlan.map(item => ({
          year: format(item.year), value: localizedWeatherProfile(item.profile)
        }))
        : hasWeatherPlan ? plan.map(item => ({
        year: format(item.year), value: localizedWeatherProfile(item.profile)
        })) : weatherYears.map(value => ({ year: format(value), value: weatherName }));
      const weatherHighlights = [
        { label: translate("simulationInputSeverity"), value: `${format(weather.severity)}/100` },
        { label: translate("simulationInputDuration"), value: `${format(weather.duration_hours)} ${translate("simulationInputHours")}` },
        { label: translate("simulationInputRecovery"), value: `${format(weather.recovery_days)} ${translate("simulationInputDays")}` }
      ];
      if (disasterProbability !== undefined) {
        weatherHighlights.push({
          label: translate("simulationInputDisasterProbability"),
          value: `${format(disasterProbability * 100)}%`
        });
      }
      let effective = "";
      if (year != null) {
        const { growth, recession, weatherSeverity } = effectiveSimulationInputs(inputs, forecast, year);
        effective = translate("simulationInputsEffective", {
          year, growth: format(growth * 100), recession: format(recession),
          weatherSeverity: format(weatherSeverity)
        });
      }
      return simulationInputsTemplate({
        title: translate("simulationInputsTitle"),
        mode: translate(engineType === "hybrid" ? "simulationInputsHybrid" : "simulationInputsDeterministic"),
        caveat: translate("simulationInputMetadata"),
        effective,
        rows: [
          { icon: "bi-people-fill", label: translate("simulationInputDemographics"), name: localizedScenarioName(demographics.name),
            summaryValue: `${localizedScenarioName(demographics.name)} · ${format(demographics.growth_per_decade * 100)}%`,
            highlights: [
              { label: translate("simulationInputGrowthRate"), value: `${format(demographics.growth_per_decade * 100)}%` },
              { label: translate("simulationInputPeoplePerHome"), value: format(demographics.people_per_home) }
            ], schedule: demographicPlan, scheduleLabel: translate("simulationInputScenarioPlan"),
            scheduleCount: demographicPlan.length },
          { icon: "bi-graph-up-arrow", label: translate("simulationInputEconomics"), name: localizedScenarioName(economics.name),
            summaryValue: `${localizedScenarioName(economics.name)} · ${format(economics.recession_severity)}/100`,
            highlights: [
              { label: translate("simulationInputSeverity"), value: `${format(economics.recession_severity)}/100` },
              { label: translate("simulationInputShockYear"), value: format(recessionYear) }
            ], schedule: economicPlan, scheduleLabel: translate("simulationInputScenarioPlan"),
            scheduleCount: economicPlan.length },
          { icon: "bi-clouds-fill", label: translate("simulationInputWeather"), name: weatherName,
            summaryValue: `${weatherType} · ${format(weather.severity)}/100`,
            highlights: weatherHighlights,
            schedule: weatherSchedule,
            scheduleLabel: translate(hasWeatherEventPlan
              ? "simulationInputWeatherDisasterPlan"
              : hasWeatherPlan ? "simulationInputWeatherPlan" : "simulationInputWeatherYears"),
            scheduleCount: weatherSchedule.length,
            scheduleMessage: hasWeatherEventPlan && !weatherSchedule.length
              ? translate("simulationInputNoWeatherDisasters")
              : "" }
        ]
      });
    }

    function localizedSimulationScenarioName(name) {
      const key = `simulationScenario_${name}`;
      const translated = translate(key);
      return translated === key
        ? name.replace(/_/g, " ").replace(/\b\w/g, character => character.toLocaleUpperCase(currentLanguage()))
        : translated;
    }

    function renderSimulationInputs(inputs, forecast, year, force = false) {
      const markup = simulationInputMarkup(inputs, forecast, year);
      for (const root of [$("#simulation-inputs")[0], $("#simulation-dialog-inputs")[0]]) {
        const previous = root.querySelector("details");
        const currentEffective = previous?.querySelector(".simulation-inputs-effective");
        if (!force && currentEffective) {
          const template = document.createElement("template");
          template.innerHTML = markup;
          const nextEffective = template.content.querySelector(".simulation-inputs-effective");
          if (nextEffective) {
            currentEffective.hidden = nextEffective.hidden;
            currentEffective.querySelector("strong").textContent =
              nextEffective.querySelector("strong").textContent;
            root.hidden = false;
            continue;
          }
        }
        const wasRendered = root.dataset.hasSimulationInputs === "true";
        const wasOpen = previous?.open ?? false;
        root.innerHTML = markup;
        const disclosure = root.querySelector("details");
        if (disclosure) disclosure.open = wasRendered ? wasOpen : false;
        root.dataset.hasSimulationInputs = "true";
        root.hidden = false;
      }
    }

    function openSimulationResults() {
      const dialog = $("#simulation-dialog")[0];
      if (!dialog.open) dialog.showModal();
      if (!$("#sm").prop("hidden")) drawSimulationChart(simulationChartPointCount);
    }

    function getSimulationEventDescription(state) {
      const descriptions = simulationEventDetails(state).map(event => event.description);
      if (descriptions.length) {
        return descriptions.length > 1
          ? translate("multipleEvents", { events: descriptions.join("; ") })
          : descriptions[0];
      }
      return translate("noMajorShock");
    }

    function simulationEventDetails(state) {
      const weatherIcons = {
        heatwave: "bi-thermometer-sun", cold_wave: "bi-snow2",
        winter_storm: "bi-snow2", drought: "bi-droplet",
        river_flood: "bi-water", flash_flood: "bi-water",
        coastal_storm_surge: "bi-water", heavy_rain: "bi-cloud-rain-heavy-fill",
        tropical_cyclone: "bi-wind", tornado: "bi-tornado",
        severe_thunderstorm: "bi-cloud-lightning-rain-fill", strong_wind: "bi-wind",
        dense_fog: "bi-cloud-fog2-fill", dust_storm: "bi-cloud-haze2-fill",
        wildfire_smoke: "bi-fire", pleasant_weather: "bi-sun-fill",
      };
      return (Array.isArray(state.events) ? state.events : []).flatMap(event => {
        if (event.type === "recession") {
          return [{
            icon: "bi-graph-down-arrow", tone: "bg-amber-50 text-amber-700",
            label: translate("simulationEventEconomy"),
            description: translate("recession") + translate(
              event.outcome === "income_loss_from_low_economic_diversity" ? "recessionLow" : "recessionVaried"
            ),
          }];
        }
        if (event.type === "weather" || event.type === "weather_recovery") {
          const type = event.weather?.weather_type;
          const typeKey = typeof type === "string" ? `weatherType_${type}` : "";
          const translatedType = typeKey ? translate(typeKey) : "";
          const weatherType = translatedType === typeKey && typeof type === "string"
            ? type.replace(/_/g, " ")
            : translatedType;
          const severity = event.weather?.severity;
          const description = Number.isFinite(severity)
            ? translate(event.type === "weather_recovery" ? "weatherRecoverySeverity" : "weatherEventSeverity", {
              type: weatherType, severity: new Intl.NumberFormat(currentLanguage(), { maximumFractionDigits: 1 }).format(severity)
            })
            : translate(event.type === "weather_recovery" ? "weatherRecoveryEvent" : "weatherEvent", {
              type: weatherType, name: event.weather?.profile_name || ""
            });
          return [{
            icon: weatherIcons[type] || "bi-cloud-sun-fill", tone: "bg-sky-50 text-sky-700",
            label: translate("simulationEventWeather"),
            description: Number.isInteger(event.event_year) && event.event_year !== state.yr
              ? translate("weatherEventDated", { year: event.event_year, event: description })
              : description,
          }];
        }
        if (event.type === "unrest") {
          const unrest = event.outcome === "unrest_after_low_happiness";
          return [{
            icon: unrest ? "bi-megaphone-fill" : "bi-emoji-smile-fill",
            tone: unrest ? "bg-rose-50 text-rose-700" : "bg-emerald-50 text-emerald-700",
            label: translate("simulationEventSociety"),
            description: translate(unrest ? "unrestLow" : "unrestGood"),
          }];
        }
        if (event.type === "historical") {
          const name = event.historical_event?.name;
          const identifier = typeof event.historical_event?.event_id === "string"
            ? event.historical_event.event_id : "";
          const economic = identifier.startsWith("economic:");
          const recovering = event.outcome === "historical_event_recovering";
          const scenarioName = typeof name === "string" ? localizedSimulationScenarioName(name) : "";
          return [{
            icon: economic ? "bi-graph-up-arrow" : "bi-people-fill",
            tone: economic ? "bg-amber-50 text-amber-700" : "bg-violet-50 text-violet-700",
            label: translate(economic ? "simulationEventEconomy" : "simulationEventDemographics"),
            description: translate(
              recovering ? "historicalScenarioRecovery" : "historicalScenarioEvent",
              { name: scenarioName }
            ),
            tooltipDescription: translate(
              recovering ? "historicalScenarioTooltipRecovery" : "historicalScenarioTooltipActive",
              { name: scenarioName }
            )
          }];
        }
        return [];
      });
    }

    let simulationLogLayout = "cards";
    const simulationLogTemplateElement = document.getElementById("simulation-log-template");
    if (!simulationLogTemplateElement) throw new Error("Simulation log template is missing.");
    const simulationLogTemplate = Handlebars.compile(simulationLogTemplateElement.textContent.trim());
    const simulationMetricTemplateElement = document.getElementById("simulation-metric-template");
    if (!simulationMetricTemplateElement) throw new Error("Simulation metric template is missing.");
    const simulationMetricTemplate = Handlebars.compile(simulationMetricTemplateElement.textContent.trim());
    const simulationSummaryTemplateElement = document.getElementById("simulation-summary-template");
    if (!simulationSummaryTemplateElement) throw new Error("Simulation summary template is missing.");
    const simulationSummaryTemplate = Handlebars.compile(simulationSummaryTemplateElement.textContent.trim());
    const simulationInputsTemplateElement = document.getElementById("simulation-inputs-template");
    if (!simulationInputsTemplateElement) throw new Error("Simulation inputs template is missing.");
    const simulationInputsTemplate = Handlebars.compile(simulationInputsTemplateElement.textContent.trim());

    function simulationLogMarkup(timeline, { showHeader = false } = {}) {
      const entries = timeline.map((state, index) => {
        const collapsed = Boolean(state.dead);
        const eventDetails = simulationEventDetails(state);
        const appearance = collapsed
          ? {
            icon: "bi-flag-fill",
            iconTone: "bg-rose-50 text-rose-600",
            cardTone: "border-rose-200 bg-rose-50/70",
            yearTone: "text-rose-700"
          }
          : {
            icon: eventDetails[0]?.icon || "bi-tree-fill",
            iconTone: eventDetails[0]?.tone || "bg-emerald-50 text-emerald-600",
            cardTone: "border-slate-200 bg-white",
            yearTone: "text-slate-900",
          };
        const previous = index > 0 ? timeline[index - 1] : null;
        const metric = (key, label, icon, tone) => {
          const change = previous && Number.isFinite(previous[key]) ? state[key] - previous[key] : null;
          const changeText = change === null ? "" : `${change > 0 ? "+" : ""}${change}`;
          return {
            label: translate(label), value: state[key], icon, tone, changeText,
            changeLabel: change === null ? "" : translate("simulationMetricChange", { change: changeText }),
            changeIcon: change > 0 ? "bi-arrow-up-short" : change < 0 ? "bi-arrow-down-short" : "bi-dash",
          };
        };
        const housing = state.housing;
        const housingSummary = housing
          ? translate("simulationHousingSummary", {
            occupancy: new Intl.NumberFormat(currentLanguage(), { maximumFractionDigits: 1 })
              .format(housing.housing_occupancy_rate * 100),
            occupied: new Intl.NumberFormat(currentLanguage(), { maximumFractionDigits: 0 })
              .format(housing.occupied_housing_units),
            units: new Intl.NumberFormat(currentLanguage(), { maximumFractionDigits: 0 })
              .format(housing.housing_units),
            ratio: new Intl.NumberFormat(currentLanguage(), { maximumFractionDigits: 2 })
              .format(housing.housing_supply_demand_ratio),
            average: new Intl.NumberFormat(currentLanguage(), { maximumFractionDigits: 1 })
              .format(housing.average_people_per_occupied_home),
          })
          : "";

        return {
          year: translate("simulationYear", { year: state.yr }),
          population: state.pop.toLocaleString(currentLanguage()),
          housingSummary,
          people: translate("people"),
          eventDescription: collapsed
            ? translate("cityCollapsed")
            : getSimulationEventDescription(state),
          weakestLabel: translate("weakest"),
          weakestMetric: translate(state.w[0]),
          weakestValue: state.w[1],
          collapsed,
          eventDetails,
          ...appearance,
          metrics: [
            metric("wb", "wellbeing", "bi-heart", "text-teal-600 bg-teal-50"),
            metric("we", "wealth", "bi-coin", "text-amber-600 bg-amber-50"),
            metric("ha", "happiness", "bi-heart-fill", "text-pink-600 bg-pink-50"),
            metric("R", "resilience", "bi-shield-fill", "text-indigo-600 bg-indigo-50")
          ]
        };
      });

      return simulationLogTemplate({
        title: translate("simulationLogTitle"),
        subtitle: translate("simulationLogSubtitle"),
        viewLabel: translate("simulationLogViewLabel"),
        cardsLabel: translate("simulationLogCards"),
        timelineLabel: translate("simulationLogTimeline"),
        entries,
        showHeader,
        isCards: simulationLogLayout === "cards",
        isTimeline: simulationLogLayout === "timeline"
      });
    }

    function renderSimulationLog(pointCount = TL.length) {
      $("#log").html(simulationLogMarkup(TL.slice(0, pointCount), { showHeader: true }));
    }

    function metricMarkup(state) {
      const metrics = [
        { label: "wellbeing", value: state.wb, icon: "bi-heart-pulse-fill", tone: "teal" },
        { label: "wealth", value: state.we, icon: "bi-coin", tone: "amber" },
        { label: "happiness", value: state.ha, icon: "bi-emoji-smile-fill", tone: "pink" },
        { label: "resilience", value: state.R, icon: "bi-shield-check", tone: "indigo" }
      ];

      const localizedMetrics = metrics.map(({ label, value, icon, tone }) => {
        if (!Number.isFinite(value) || value < 0 || value > 100) {
          throw new RangeError(`Invalid ${label} simulation score: ${value}`);
        }
        return { label: translate(label), value, progress: value, icon, tone };
      });

      return simulationMetricTemplate({ metrics: localizedMetrics });
    }

    function simulationSummaryMarkup(
      timeline,
      simulationSummary,
      media = simulationMedia,
    ) {
      if (!timeline.length) throw new Error("Simulation summary requires a timeline.");
      const last = timeline[timeline.length - 1], didCollapse = last.dead;
      const outcome = didCollapse
        ? "collapsed"
        : simulationSummary.outcome === "flourishing" ? "flourishing" : "fragile";
      const presentation = {
        collapsed: { label: "outcomeCollapsed", tone: "rose", icon: "bi-flag-fill" },
        flourishing: { label: "outcomeFlourishing", tone: "emerald", icon: "bi-stars" },
        fragile: { label: "outcomeFragile", tone: "amber", icon: "bi-exclamation-triangle-fill" }
      }[outcome];
      const headline = didCollapse
        ? translate("collapseAt", { year: didCollapse })
        : simulationSummary.outcome === "flourishing" ? translate("flourishing") : translate("fragile");
      const failedText = didCollapse ? translate("failedFirst", { index: translate(last.w[0]) }) : "";
      const suggestionMetric = simulationSummary.planning_suggestion ?? last.w?.[0];
      const advice = {
        wellbeing: { key: "adviceWellbeing", icon: "bi-heart-pulse-fill", score: last.wb },
        wealth: { key: "adviceWealth", icon: "bi-coin", score: last.we },
        happiness: { key: "adviceHappiness", icon: "bi-emoji-smile-fill", score: last.ha },
        resilience: { key: "adviceResilience", icon: "bi-shield-check", score: last.R }
      }[suggestionMetric];
      if (outcome !== "flourishing" && !advice) {
        throw new Error(`Unsupported planning suggestion: ${suggestionMetric}`);
      }
      if (!Number.isFinite(simulationSummary.score) || simulationSummary.score < 0 || simulationSummary.score > 100) {
        throw new RangeError(`Invalid final simulation score: ${simulationSummary.score}`);
      }
      const impacts = (simulationSummary.resilience_impacts || []).map(impact => {
        const typeLabel = {
          weather: "simulationImpactWeather",
          economic: "simulationImpactEconomic",
          demographic: "simulationImpactDemographic",
          unrest: "simulationImpactUnrest"
        }[impact.type];
        if (!typeLabel || typeof impact.name !== "string" ||
            !Number.isInteger(impact.year) || !Number.isFinite(impact.penalty) || impact.penalty <= 0) {
          throw new Error("Invalid resilience impact in simulation summary.");
        }
        let name;
        if (impact.type === "weather") {
          const key = `weatherType_${impact.name}`;
          const localized = translate(key);
          name = localized === key ? localizedSimulationScenarioName(impact.name) : localized;
        } else {
          name = impact.type === "unrest" ? translate(typeLabel) : localizedSimulationScenarioName(impact.name);
        }
        return {
          label: translate(typeLabel),
          detail: translate("simulationImpactDetail", {
            name, year: impact.year, penalty: impact.penalty
          })
        };
      });
      const essentialInfrastructure = simulationSummary.essential_infrastructure;
      const missingBuildings = essentialInfrastructure?.recommendations ?? [];
      if (!Array.isArray(missingBuildings)) {
        throw new Error("Invalid essential infrastructure recommendations.");
      }
      const serviceLabelKeys = {
        water: "infrastructureWater",
        food: "infrastructureFood",
        energy: "infrastructureEnergy",
        wastewater: "infrastructureWastewater",
        waste: "infrastructureWaste",
        housing: "infrastructureHousing",
        healthcare: "infrastructureHealthcare",
        emergency_response: "infrastructureEmergencyResponse",
        transportation: "infrastructureTransportation",
        education: "infrastructureEducation",
        public_safety: "infrastructurePublicSafety",
        green_space: "infrastructureGreenSpace",
        river_crossing: "infrastructureRiverCrossing",
      };
      const numberFormat = new Intl.NumberFormat(currentLanguage(), {
        maximumFractionDigits: 1,
      });
      const localizedMissingBuildings = missingBuildings.map(recommendation => {
        if (!recommendation || typeof recommendation.building_id !== "string" ||
            typeof recommendation.building_name !== "string" ||
            typeof recommendation.priority !== "string" ||
            !Number.isFinite(recommendation.demand) ||
            !Number.isFinite(recommendation.available_capacity) ||
            !Number.isFinite(recommendation.gap)) {
          throw new Error("Invalid essential building recommendation.");
        }
        const services = recommendation.services ?? [recommendation.service];
        if (!Array.isArray(services) || !services.length ||
            services.some(service => !serviceLabelKeys[service])) {
          throw new Error("Invalid essential building service.");
        }
        const priorityKey = {
          CRITICAL: "infrastructurePriorityCritical",
          HIGH: "infrastructurePriorityHigh",
          MEDIUM: "infrastructurePriorityMedium",
          LOW: "infrastructurePriorityLow",
        }[recommendation.priority];
        if (!priorityKey) throw new Error("Invalid essential building priority.");
        return {
          buildingName: BUILDING_DEFINITIONS[recommendation.building_id]?.name ||
            recommendation.building_name,
          priorityLabel: translate(priorityKey),
          serviceLabels: services.map(service => translate(serviceLabelKeys[service])).join(", "),
          capacityDetail: translate("infrastructureCapacityGap", {
            capacity: numberFormat.format(recommendation.available_capacity),
            demand: numberFormat.format(recommendation.demand),
            gap: numberFormat.format(recommendation.gap),
          }),
        };
      });
      return simulationSummaryTemplate({
        ...presentation,
        outcomeLabel: translate(presentation.label),
        headline,
        failedText,
        score: simulationSummary.score,
        scoreLabel: translate("simulationScoreLabel"),
        scoreExplanation: translate(didCollapse ? "simulationScoreExplanationCollapsed" : "simulationScoreExplanation"),
        impacts,
        showImpactPanel: impacts.length > 0 || media !== null,
        impactsLabel: translate("simulationImpactTitle"),
        impactsHint: translate("simulationImpactHint"),
        generatedImageLabel: translate("simulationGeneratedImageTitle"),
        generatedImageAlt: translate("simulationGeneratedImageAlt"),
        imagePromptLabel: translate("simulationImagePromptLabel"),
        simulationMediaUrl: media?.status !== "error"
          ? media?.url ?? ""
          : "",
        simulationMediaPrompt: media?.prompt ?? "",
        simulationMediaStatus: media?.status === "error"
          ? translate("simulationImageFailed")
          : translate("simulationImageGenerating"),
        simulationMediaGenerating: media?.status !== "error",
        essentialInfrastructureVisible: essentialInfrastructure !== null &&
          essentialInfrastructure !== undefined,
        essentialServicesSufficient: essentialInfrastructure?.survival_services_sufficient === true,
        essentialBuildingsLabel: translate("essentialBuildingsTitle"),
        essentialServicesSufficientLabel: translate("essentialServicesSufficient"),
        essentialBuildingsNoRecommendation: translate("essentialBuildingsNoRecommendation"),
        missingBuildings: localizedMissingBuildings,
        adviceLabel: translate("simulationNextStep"),
        adviceFocus: outcome === "flourishing" ? "" : translate("simulationAdviceFocus", { index: translate(suggestionMetric) }),
        adviceIcon: advice?.icon,
        adviceScore: advice?.score,
        adviceText: outcome === "flourishing" ? "" : translate(advice.key),
        adviceHint: outcome === "flourishing" ? "" : translate("simulationAdvice")
      });
    }

    function renderSimulationSummary() {
      if (!TL.length) return;
      const last = TL[TL.length - 1];
      $("#rs").html(simulationSummaryMarkup(TL, simulationSummary));
      $("#final-metrics").html(metricMarkup(last));
    }

    async function generateSimulationMedia(runId) {
      if (!runId || simulationMedia?.url) return;
      const requestNumber = ++simulationMediaRequest;
      simulationMedia = { status: "generating" };
      renderSimulationSummary();
      try {
        const media = await postCityMediaCreator(
          `/api/simulation/runs/${encodeURIComponent(runId)}/media/generate`,
        { language_code: currentLanguage() === "vi" ? "vi" : "en" },
        );
        if (requestNumber !== simulationMediaRequest || lastRunId !== runId) {
          return;
        }
        if (!media || typeof media.url !== "string" || typeof media.prompt !== "string") {
          throw new Error("Generated simulation media is invalid.");
        }
        simulationMedia = { ...media, status: "ready" };
      } catch (error) {
        if (requestNumber !== simulationMediaRequest || lastRunId !== runId) {
          return;
        }
        console.error("Simulation image generation failed:", error);
        simulationMedia = { status: "error" };
      }
      renderSimulationSummary();
    }

    function cityMapPreview(canvas, grid) {
      if (!grid || !Number.isInteger(grid.width) || grid.width < 1 ||
          !Number.isInteger(grid.height) || grid.height < 1 ||
          !Number.isFinite(grid.cell_size) || grid.cell_size <= 0 ||
          !Array.isArray(grid.river) || grid.river.length !== grid.height ||
          grid.river.some(x => !Number.isInteger(x) || x < 0 || x >= grid.width)) {
        throw new Error("Invalid map configuration");
      }
      canvas.width = grid.width;
      canvas.height = grid.height;
      const context = canvas.getContext("2d");
      if (!context) throw new Error("Map preview is unavailable");
      const colors = {
        forest: "#397b4c", mountain: "#788686", water: "#3b95b5",
        wetland: "#80a88b", desert: "#e1c18b", grassland: "#a7bd78"
      };
      const areas = new Map((grid.natural_areas || []).map(area => [`${area.x},${area.y}`, area.type]));
      for (let y = 0; y < grid.height; y++) {
        for (let x = 0; x < grid.width; x++) {
          const nature = areas.get(`${x},${y}`);
          context.fillStyle = x === grid.river[y] ? "#55b7ca" : nature ? colors[nature]
            : (x + y) % 2 ? "#9dc88f" : "#acd39c";
          context.fillRect(x, y, 1, 1);
        }
      }
    }

    function cityMapDetails(item, grid, language) {
      const details = document.createElement("span");
      details.className = "city-map-card-details";
      const number = new Intl.NumberFormat(language);
      const addMetric = (icon, label, value) => {
        const row = document.createElement("span"), symbol = document.createElement("i");
        row.className = "city-map-card-metric";
        symbol.className = `bi ${icon}`;
        symbol.setAttribute("aria-hidden", "true");
        row.append(symbol, document.createTextNode(`${label}: ${value}`));
        details.append(row);
      };
      addMetric("bi-grid-3x3", translate("mapGridSize"), `${grid.width} × ${grid.height}`);
      if (!Array.isArray(grid.natural_areas ?? [])) throw new Error("Invalid map natural areas");
      addMetric("bi-tree", translate("mapProtectedTiles"), number.format((grid.natural_areas ?? []).length));

      if (item.id === null) {
        const note = document.createElement("span");
        note.className = "city-map-card-note";
        note.textContent = translate("mapDefaultBaseline");
        details.append(note);
        return details;
      }

      const baseline = item.base_demographics;
      if (!baseline || !Number.isSafeInteger(baseline.base_population) || baseline.base_population <= 0 ||
          !Number.isSafeInteger(baseline.base_housing_units) || baseline.base_housing_units < 0) {
        throw new Error("Invalid map baseline demographics");
      }
      addMetric("bi-people", translate("mapStartingPopulation"), number.format(baseline.base_population));
      addMetric("bi-houses", translate("mapStartingHomes"), number.format(baseline.base_housing_units));
      return details;
    }

    async function loadCityMapState(id, container, requestId) {
      const owner = profileState?.id;
      const dialog = $("#city-map-dialog")[0];
      const isCurrentRequest = () => dialog.open && requestId === cityMapRequest &&
        profileState?.id === owner;
      container.textContent = translate("mapStateLoading");
      try {
        if (!owner) throw new Error("Profile is unavailable");
        const headers = id ? { "X-City-Map": id } : {};
        let input;
        if (id === selectedMapId) {
          input = cityInput();
        } else {
          const response = await fetch("/api/game-state", { cache: "no-store", headers });
          if (!response.ok) throw new Error(`HTTP ${response.status}`);
          const saved = await response.json();
          if (!isCurrentRequest()) return;
          if (saved.profile_id !== owner) throw new Error("Profile changed while loading map");
          if (saved.state === null) {
            container.textContent = translate("mapStateNotStarted");
            return;
          }
          const state = saved.state;
          if (!state || (state.cityMapId ?? null) !== id || !Array.isArray(state.placements) ||
              !state.mastery || typeof state.mastery !== "object" || Array.isArray(state.mastery)) {
            throw new Error("Invalid saved city state");
          }
          input = {
            city_map_id: id,
            placements: state.placements,
            mastery: state.mastery,
            lesson_path: state.lessonPath ?? []
          };
        }
        const response = await fetch("/api/simulation/metrics", {
          method: "POST",
          cache: "no-store",
          headers: { "Content-Type": "application/json", ...headers },
          body: JSON.stringify(input)
        });
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const metrics = await response.json();
        if (!isCurrentRequest()) return;
        const values = [
          { key: "wellbeing", score: metrics.wb, icon: "bi-heart-pulse-fill" },
          { key: "wealth", score: metrics.we, icon: "bi-coin" },
          { key: "happiness", score: metrics.ha, icon: "bi-emoji-smile-fill" }
        ];
        if (values.some(({ score }) => !Number.isInteger(score) || score < 0 || score > 100)) {
          throw new Error("Invalid city metrics");
        }
        const heading = document.createElement("span"), scores = document.createElement("span");
        heading.className = "city-map-card-state-title";
        heading.textContent = translate(id === selectedMapId ? "mapStateCurrent" : "mapStateSaved");
        scores.className = "city-map-card-scores";
        values.forEach(({ key, score, icon }) => {
          const row = document.createElement("span"), symbol = document.createElement("i");
          row.className = `city-map-card-score city-map-card-score--${key}`;
          symbol.className = `bi ${icon}`;
          symbol.setAttribute("aria-hidden", "true");
          row.append(symbol, document.createTextNode(`${translate(key)}: ${score} / 100`));
          scores.append(row);
        });
        container.replaceChildren(heading, scores);
      } catch (error) {
        if (!isCurrentRequest()) return;
        console.error("Map city metrics could not be loaded:", error);
        container.textContent = translate("mapStateError");
      }
    }

    async function selectCityMap(id) {
      if (id === selectedMapId) {
        $("#city-map-dialog")[0].close();
        return;
      }
      if (run || !progressReady) return;
      cityMapSwitching = true;
      $("#city-map-list button, #city-map-prev, #city-map-next, #city-map-close").prop("disabled", true);
      $("#city-map-status").text(translate("mapSaving"));
      try {
        await flushGameProgress();
        progressReady = false;
        const url = new URL(window.location.href);
        if (id) url.searchParams.set("map", id);
        else url.searchParams.delete("map");
        window.location.assign(url.toString());
      } catch (error) {
        cityMapSwitching = false;
        console.error("Map selection failed:", error);
        $("#city-map-status").text(translate("mapSwitchError", { error: error.message }));
        $("#city-map-list button, #city-map-close").prop("disabled", false);
        $("#city-map-prev").prop("disabled", cityMapPage <= 1);
        $("#city-map-next").prop("disabled", cityMapPage >= cityMapPageCount);
      }
    }

    async function loadCityMaps(page) {
      const dialog = $("#city-map-dialog")[0], requestId = ++cityMapRequest;
      const pageButtonHadFocus = ["city-map-prev", "city-map-next"].includes(document.activeElement?.id);
      cityMapPage = page;
      $("#city-map-status").text(translate("mapLoading"));
      $("#city-map-list")[0].replaceChildren();
      $("#city-map-prev, #city-map-next").prop("disabled", true);
      $("#city-map-pagination").prop("hidden", true);
      $("#city-map-page").text("");
      $("#city-map-retry").prop("hidden", true);
      try {
        const language = currentLanguage() || "en";
        const pageSize = page === 1 ? CITY_MAP_PAGE_SIZE - 1 : CITY_MAP_PAGE_SIZE;
        const offset = page === 1 ? 0 : CITY_MAP_PAGE_SIZE - 1 + (page - 2) * CITY_MAP_PAGE_SIZE;
        const response = await fetch(
          `/api/city-maps?page=${page}&page_size=${pageSize}&offset=${offset}&language=${encodeURIComponent(language)}`,
          { cache: "no-store" },
        );
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const result = await response.json();
        if (!dialog.open || requestId !== cityMapRequest) return;
        if (!Array.isArray(result.items) || !Number.isInteger(result.total) || result.total < 0) {
          throw new Error("Invalid map list");
        }
        const list = $("#city-map-list")[0];
        cityMapPageCount = Math.max(1, Math.ceil((result.total + 1) / CITY_MAP_PAGE_SIZE));
        const maps = page === 1
          ? [{ id: null, name: translate("mapDefault"), metadata: { grid: defaultGrid } }, ...result.items]
          : result.items;
        maps.forEach(item => {
          const button = document.createElement("button"), canvas = document.createElement("canvas");
          const name = document.createElement("strong"), status = document.createElement("span");
          const cityState = document.createElement("span");
          const grid = item.metadata?.grid;
          cityMapPreview(canvas, grid);
          button.type = "button";
          button.className = "city-map-card";
          button.setAttribute("aria-pressed", String(item.id === selectedMapId));
          canvas.setAttribute("aria-hidden", "true");
          name.textContent = cityMapDisplayName(item);
          button.append(canvas, name);
          if (item.id === selectedMapId) {
            status.className = "city-map-card-current";
            status.textContent = translate("mapCurrent");
            button.append(status);
          }
          button.append(cityMapDetails(item, grid, language));
          cityState.className = "city-map-card-state";
          button.append(cityState);
          button.addEventListener("click", () => { void selectCityMap(item.id); });
          list.append(button);
          void loadCityMapState(item.id, cityState, requestId);
        });
        $("#city-map-status").text(result.total ? "" : translate("mapEmpty"));
        $("#city-map-page").text(translate("mapPage", { page, pages: cityMapPageCount }));
        $("#city-map-pagination").prop("hidden", cityMapPageCount <= 1);
        $("#city-map-prev").prop("disabled", page <= 1);
        $("#city-map-next").prop("disabled", page >= cityMapPageCount);
        if (pageButtonHadFocus) list.querySelector(".city-map-card")?.focus();
      } catch (error) {
        if (!dialog.open || requestId !== cityMapRequest) return;
        console.error("Map loading failed:", error);
        $("#city-map-list")[0].replaceChildren();
        $("#city-map-status").text(translate("mapLoadError", { error: error.message }));
        $("#city-map-pagination").prop("hidden", cityMapPageCount <= 1);
        $("#city-map-prev").prop("disabled", page <= 1);
        $("#city-map-next").prop("disabled", page >= cityMapPageCount);
        $("#city-map-retry").prop("hidden", false);
      }
    }

    async function historyJSON(url) {
      const response = await fetch(url, { cache: "no-store", headers: mapHeaders() });
      if (!response.ok) {
        const body = await response.json();
        throw new Error(typeof body.detail === "string" ? body.detail : `HTTP ${response.status}`);
      }
      return response.json();
    }

    function historyOutcome(outcome) {
      const keys = { collapsed: "outcomeCollapsed", flourishing: "outcomeFlourishing", fragile: "outcomeFragile" };
      return translate(keys[outcome]);
    }

    function historyDate(value) {
      return new Date(value).toLocaleString(currentLanguage(), { dateStyle: "medium", timeStyle: "medium" });
    }

    async function loadHistory(page = 1) {
      const dialog = $("#history-dialog")[0], requestId = ++historyRequest;
      $("#history-status").text(translate("historyLoading"));
      $("#history-list")[0].replaceChildren();
      $("#history-detail").prop("hidden", true);
      $("#history-pagination").prop("hidden", true);
      try {
        const result = await historyJSON(`/api/simulation/runs?page=${page}`);
        if (!dialog.open || requestId !== historyRequest) return;
        historyPage = result.page;
        historyPages = Math.max(1, Math.ceil(result.total / result.page_size));
        $("#history-status").text(result.total ? "" : translate("historyEmpty"));
        const list = $("#history-list")[0];
        result.items.forEach(item => {
          const button = document.createElement("button");
          button.type = "button";
          button.className = "history-item";
          const title = document.createElement("strong"), details = document.createElement("span");
          title.textContent = `${historyDate(item.created_at)} · ${historyOutcome(item.summary.outcome)}`;
          details.textContent = `${translate("historyScore", { score: item.summary.score })} · ${translate("historyYear", { year: item.final.yr })}`;
          button.append(title, details);
          button.addEventListener("click", () => loadHistoryDetail(item.id));
          list.append(button);
        });
        if (result.total) {
          $("#history-pagination").prop("hidden", false);
          $("#history-page").text(translate("lessonPage", { page: historyPage, total: historyPages }));
          $("#history-prev").prop("disabled", historyPage <= 1);
          $("#history-next").prop("disabled", historyPage >= historyPages);
        }
      } catch (error) {
        if (!dialog.open || requestId !== historyRequest) return;
        console.error("History loading failed:", error);
        $("#history-status").text(translate("historyError", { error: error.message }));
      }
    }

    async function loadHistoryDetail(id) {
      const dialog = $("#history-dialog")[0], requestId = ++historyRequest;
      $("#history-detail").prop("hidden", true);
      $("#history-status").text(translate("historyLoading"));
      try {
        const result = await historyJSON(`/api/simulation/runs/${encodeURIComponent(id)}`);
        if (!dialog.open || requestId !== historyRequest) return;
        const last = result.timeline[result.timeline.length - 1];
        const heading = `${historyDate(result.created_at)} · ${historyOutcome(result.summary.outcome)}`;
        const metadata = `${translate("historyScore", { score: result.summary.score })} · ${translate("historyYear", { year: last.yr })} · ${translate("historyRule", { id: result.rule_id, version: result.rule_version })}`;
        $("#history-detail-content").html(renderTemplate("history-detail-template", {
          heading,
          metadata,
          summaryMarkup: new Handlebars.SafeString(
            simulationSummaryMarkup(
              result.timeline,
              result.summary,
              result.simulation_media ?? null,
            ),
          ),
          inputsMarkup: new Handlebars.SafeString(simulationInputMarkup(result.inputs ?? null, result.forecast ?? null, last.yr)),
          metricsMarkup: new Handlebars.SafeString(metricMarkup(last)),
          logMarkup: new Handlebars.SafeString(simulationLogMarkup(result.timeline))
        }));
        $("#history-status").text(translate("historyLoaded"));
        $("#history-detail").prop("hidden", false);
        $("#history-detail")[0].scrollIntoView({ behavior: "smooth", block: "nearest" });
      } catch (error) {
        if (!dialog.open || requestId !== historyRequest) return;
        console.error("History detail loading failed:", error);
        $("#history-status").text(translate("historyDetailError", { error: error.message }));
      }
    }

    async function startCitySimulation() {
      if (run) return;
      run = true;
      lockAccountActions(true);
      $("#language-select, #building-category, #history-open, #city-map-open, #fin").prop("disabled", true);
      setSimulationStatus(translate("simulationRunning"));
      $("#simulation-inputs, #simulation-dialog-inputs").prop("hidden", true);
      $("#sm").prop("hidden", true);
      openSimulationResults();
      try {
        const input = cityInput();
        const result = await postCityMediaCreator("/api/simulation/run", input);
        if (!Array.isArray(result.timeline) || !result.timeline.length || !result.summary || !result.inputs) {
          throw new Error("Simulation returned incomplete results.");
        }
        result.timeline.forEach(state => simulationInputMarkup(result.inputs, result.forecast ?? null, state.yr));
        TL = result.timeline;
        simulationSummary = result.summary;
        simulationInputs = result.inputs; simulationForecast = result.forecast ?? null; simulationInputYear = null;
        renderSimulationInputs(simulationInputs, simulationForecast, simulationInputYear, true);
        simulationMapOverlay.setTimeline(TL, simulationInputs, simulationForecast, {
          selectedIndex: 0,
          playing: true
        });
        lastRunId = result.run_id;
        simulationMedia = result.simulation_media ?? null;
        simulationAttemptCount += 1;
        analytics.setAttemptNo(simulationAttemptCount);
        analytics.events.simulationStarted({
          city_snapshot: getCitySnapshot(result.initial_metrics),
          energy_left: energy,
          lessons_completed: Object.keys(done).length,
          rule_id: result.rule_id
        });
        scheduleProgressSave();
      } catch (error) {
        console.error("Simulation failed:", error);
        const message = error.message === "A residential building is required to run the simulation"
          ? translate("simulationBlocked")
          : error.message;
        setSimulationStatus(translate("simulationError", { error: message }));
        if (hasCompletedSimulation) renderSimulationInputs(simulationInputs, simulationForecast, simulationInputYear, true);
        $("#sm").prop("hidden", !hasCompletedSimulation);
        run = false;
        lockAccountActions(false);
        $("#language-select, #building-category, #history-open, #city-map-open, #fin").prop("disabled", false);
        return;
      }
      document.body.classList.add("run");
      $("#sm").prop("hidden", false);
      $("#simulation-results-open").prop("hidden", false);
      $("#ttl").text(translate("cityOverCentury"));
      $("#log, #rs, #final-metrics").empty();
      stress = 0; collapsed = 0;
      drawSimulationChart(0);
      let pointCount = 0;
      const interval = setInterval(() => {
        const state = TL[pointCount++];
        drawSimulationChart(pointCount);
        stress = (100 - state.R) / 100;
        if (state.dead) collapsed = state.dead;
        if (state.eventType) {
          analytics.events.simulationEventTriggered({ event: state.eventType, outcome: state.eventOutcome });
        }
        analytics.events.simulationStageCompleted({
          year: state.yr,
          wellbeing: state.wb,
          wealth: state.we,
          happiness: state.ha,
          resilience: state.R
        });
        renderSimulationLog(pointCount);
        simulationMapOverlay.setIndex(pointCount - 1);
        setSimulationStatus(translate("currentYear", { year: state.yr }));
        if (pointCount >= TL.length) { clearInterval(interval); completeCitySimulation(); }
      }, 750);
    }

    function completeCitySimulation() {
      const last = TL[TL.length - 1], didCollapse = last.dead;
      run = false;
      lockAccountActions(false);
      simulationMapOverlay.setPlaying(false);
      document.body.classList.remove("run");
      $("#language-select, #building-category, #history-open, #city-map-open, #fin").prop("disabled", false);
      setSimulationStatus(translate("simulationSaved"));
      renderSimulationLog();
      renderSimulationSummary();
      generateSimulationMedia(lastRunId);
      const { score, outcome } = simulationSummary;
      analytics.events.simulationCompleted({
        outcome,
        collapse_year: last.dead || null,
        weakest_index: last.w[0],
        final_scores: { wellbeing: last.wb, wealth: last.we, happiness: last.ha, resilience: last.R },
        score
      });
      if (simulationAttemptCount > 1) {
        analytics.events.simulationRerun({
          attempt_no: simulationAttemptCount,
          score_delta: previousSimulationScore === null ? null : score - previousSimulationScore
        });
      }
      previousSimulationScore = score;
      hasCompletedSimulation = true;
      cityChangesSinceRun = 0;
      scheduleProgressSave();
      refreshProfile().then(() => syncAnalyticsPlayerContext()).catch(error => {
        console.error("Profile refresh failed:", error);
        $("#account-status").text(translate("accountFailed", { error: error.message }));
      });
    }

    // ── Optional host persistence and leaderboard bridge ─────────────────────
    function persistPlayerProgress() {
      if (!cons || !DB || !UID) return;
      clearTimeout(saveTimer);
      const hostSavePath = `data/users/${UID}/${selectedMapId ? `map-${selectedMapId}` : "save"}`;
      saveTimer = setTimeout(() => DB.doc(hostSavePath).set({
        catalogVersion: CATALOG_VERSION,
        consent: true,
        done,
        lessonPath,
        energy,
        map: Object.keys(map).map(key => [...key.split(",").map(Number), map[key]]),
        notes
      }).catch(error => console.warn("Progress save failed:", error)), 1200);
    }

    function restorePlayerProgress(state) {
      if (state.catalogVersion !== CATALOG_VERSION) return false;
      const nextDone = state.done || {};
      if (Object.keys(nextDone).some(key => !LESSONS[Number(key)])) throw new Error("A host score references an unknown lesson");
      const nextMap = state.map ? Object.fromEntries(state.map.map(([x, y, type]) => {
        if (!BUILDING_DEFINITIONS[type]) throw new Error("A host city references an unknown building");
        validateStoredPlacement(x, y, type);
        return [`${x},${y}`, type];
      })) : {};
      const nextNotes = (state.notes || []).map(note => {
        const index = LESSONS.findIndex(lesson => lesson.id === note.lessonId
          || (!note.lessonId && lesson.title === note.b));
        if (index < 0) throw new Error("A host note references an unknown lesson");
        return { lessonId: LESSONS[index].id, x: note.x };
      });
      const nextPath = state.lessonPath || [];
      if (!isValidEasyLessonPath(nextPath)) throw new Error("Host lesson path must contain each category's first easy lesson");
      done = nextDone; lessonPath = nextPath.slice(); energy = typeof state.energy === "number" ? state.energy : 6;
      map = nextMap; notes = nextNotes;
      notes.forEach(note => {
        const index = LESSONS.findIndex(lesson => lesson.id === note.lessonId);
        visitedLessons.add(index);
      });
      Object.keys(done).forEach(key => visitedLessons.add(Number(key)));
      return true;
    }

    async function initializeHostAccount() {
      try {
        const hostBridge = window.claude;
        if (!hostBridge?.use) return;
        USR = await hostBridge.use("user");
        DB = await hostBridge.use("db");
        if (!USR || !DB) return;
        UID = await USR.id();
        if (!UID) return;
        const hostSavePath = `data/users/${UID}/${selectedMapId ? `map-${selectedMapId}` : "save"}`;
        const savedProgress = await DB.doc(hostSavePath).get();
        if (savedProgress.exists) {
          const state = savedProgress.data();
          if (state.catalogVersion === CATALOG_VERSION) {
            if (!hadSavedProgress && restorePlayerProgress(state)) {
              hadSavedProgress = true;
            }
            cons = !!state.consent;
          } else {
            cons = false;
            setStatusMessage(translate("legacyProgress"));
          }
        }
        renderCityScene();
        $("#cl").prop("hidden", cons);
        $("#cx").on("change", event => {
          if (!$(event.currentTarget).prop("checked")) return;
          cons = true;
          $("#cl").prop("hidden", true);
          void analytics.flush();
          persistPlayerProgress();
        });
        renderInterface();
      } catch (error) {
        console.warn("Host account integration unavailable:", error);
        if (currentLocale()) setStatusMessage(translate("progressRestoreFailed", { error: error.message }));
      }
    }

    async function accountRequest(url, options = {}) {
      const response = await fetch(url, { cache: "no-store", ...options,
        headers: { ...mapHeaders(), ...options.headers } });
      const payload = await response.json();
      if (!response.ok) {
        const error = new Error(typeof payload.detail === "string" ? payload.detail : `HTTP ${response.status}`);
        error.status = response.status;
        throw error;
      }
      return payload;
    }

    async function accountPost(url, data = {}) {
      if (!progressReady) throw new Error("Game progress has not finished loading");
      await flushGameProgress();
      const csrf = await accountRequest("/api/auth/csrf");
      return accountRequest(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...data, csrfToken: csrf.csrfToken })
      });
    }

    function accountError(error, operation) {
      if (error.status === 429) return translate("accountRateLimited");
      if (error.status === 401) return translate(operation === "google" || operation === "linkGoogle" ? "googleAuthFailed" : "accountInvalid");
      if (error.status === 422 && operation === "register") return translate("accountInputError");
      if (error.status === 409 && operation === "register") return translate("accountDuplicate");
      if (error.status === 409 && operation.startsWith("link")) return translate("accountLinkConflict");
      return translate("accountFailed", { error: error.message });
    }

    function renderAccount() {
      if (!currentLocale() || !profileState) return;
      $("#who").text(profileState.authenticated
        ? profileState.name || translate("player") : translate("guestName"));
      $("#account-kind").text(
        translate(profileState.authenticated ? "accountSignedInHint" : "accountGuestHint")
      );
      $("#account-guest-description").prop("hidden", profileState.authenticated);
      $("#account-guest-actions").prop("hidden", profileState.authenticated);
      $("#account-user-actions").prop("hidden", !profileState.authenticated);
      $("#account-main-actions").toggleClass("is-authenticated", profileState.authenticated);
      if ($("#account-dialog").prop("open") && accountMode === "profile") renderProfileDetails();
    }

    function renderProfileDetails() {
      renderProfilePerformance();
      const profileRoleKeys = {
        1: "profileRoleNormal",
        2: "profileRoleModerator",
        3: "profileRoleAdmin"
      };
      const profileRoleKey = profileRoleKeys[profileState.profile_role];
      const profileStatusKeys = {
        0: "profileStatusPending",
        1: "profileStatusActive",
        2: "profileStatusInactive",
        3: "profileStatusBanned"
      };
      const profileStatusKey = profileStatusKeys[profileState.profile_status];
      const fields = [
        ["profileName", profileState.name, "bi-person"],
        ["profileId", profileState.id, "bi-fingerprint"],
        ["profileRole", profileRoleKey ? translate(profileRoleKey) : profileState.profile_role, "bi-person-badge"],
        ["profileStatus", profileStatusKey ? translate(profileStatusKey) : profileState.profile_status, "bi-person-check"],
        ["emailAddress", profileState.local_email || profileState.email, "bi-envelope"],
        ["profileProviders", [
          profileState.local_linked ? translate("emailAddress") : null,
          profileState.google_linked ? "Google" : null
        ].filter(Boolean).join(" · "), "bi-shield-check"],
        ["profileCreated", profileState.created_at ? historyDate(profileState.created_at) : null, "bi-calendar3"],
        ["profileUpdated", profileState.updated_at ? historyDate(profileState.updated_at) : null, "bi-calendar2-check"],
        ["profileLastLogin", profileState.last_login_at ? historyDate(profileState.last_login_at) : null, "bi-box-arrow-in-right"],
        ["profileRuns", profileState.run_count, "bi-bar-chart"],
        ["profileBest", profileState.best_score, "bi-trophy"]
      ];
      const details = $("#profile-details")[0];
      details.replaceChildren();
      fields.forEach(([key, value, iconClass]) => {
        const term = document.createElement("dt");
        const icon = document.createElement("i");
        const label = document.createElement("span");
        const description = document.createElement("dd");
        term.className = "profile-term";
        icon.className = `bi ${iconClass} profile-term-icon`;
        icon.setAttribute("aria-hidden", "true");
        label.textContent = translate(key);
        term.append(icon, label);
        description.textContent = value == null || value === "" ? translate("profileNone") : String(value);
        details.append(term, description);
      });
      $("#link-google").prop("hidden", !profileState.local_linked || profileState.google_linked);
      $("#link-local").prop("hidden", !profileState.google_linked || profileState.local_linked);
    }

    function renderProfilePerformance() {
      const number = new Intl.NumberFormat(currentLanguage());
      const unavailable = translate("profileNone");
      $("#profile-performance").html(renderTemplate("profile-performance-template", {
        title: translate("profilePerformance"),
        runsLabel: translate("profileRuns"),
        runs: Number.isFinite(profileState.run_count) ? number.format(profileState.run_count) : unavailable,
        bestLabel: translate("profileBest"),
        bestScore: Number.isFinite(profileState.best_score) ? number.format(profileState.best_score) : unavailable
      }));
    }

    async function loadProfileArchives() {
      const owner = profileState.id;
      const $section = $("#profile-archives"), list = $("#profile-archive-list")[0];
      $section.prop("hidden", true);
      list.replaceChildren();
      try {
        const result = await accountRequest("/api/game-state/archives");
        if (profileState.id !== owner || accountMode !== "profile" || !$("#account-dialog").prop("open")) return;
        if (!result.items.length) return;
        result.items.forEach(item => {
          const button = document.createElement("button");
          button.type = "button";
          button.className = "secondary-btn";
          button.textContent = translate("archiveDownload", { date: historyDate(item.created_at) });
          button.addEventListener("click", () => downloadState(item.state, `eudapolis-archive-${item.id}.json`));
          list.append(button);
        });
        $section.prop("hidden", false);
      } catch (error) {
        if (profileState.id !== owner || accountMode !== "profile" || !$("#account-dialog").prop("open")) return;
        $("#account-dialog-status").text(translate("archiveError", { error: error.message }));
        console.error("Could not load archived progress:", error);
      }
    }

    async function refreshLeaderboard(page = 1) {
      if (!currentLocale() || !profileState) return;
      const board = $("#lb")[0], total = $("#leaderboard-total")[0];
      const requestId = ++leaderboardRequest;
      board.replaceChildren();
      total.textContent = "";
      $("#leaderboard-refresh").prop("hidden", !profileState.authenticated);
      $("#leaderboard-sharing").prop("hidden", !profileState.authenticated);
      $("#leaderboard-pagination").prop("hidden", true);
      if (!profileState.authenticated) {
        board.textContent = translate("signInToLeaderboard");
        return;
      }
      board.textContent = translate("accountLoading");
      try {
        const response = await accountRequest(`/api/leaderboard?page=${page}`);
        if (requestId !== leaderboardRequest) return;
        $("#leaderboard-share-toggle").prop("checked", response.sharing_enabled);
        const lastPage = Math.max(1, Math.ceil(response.total_ranked / response.page_size));
        if (response.total_ranked && response.page > lastPage) {
          await refreshLeaderboard(lastPage);
          return;
        }
        board.replaceChildren();
        total.textContent = translate("registeredTotal", { total: response.total_profiles });
        if (!response.players.length) {
          board.textContent = translate("leaderboardEmpty");
          return;
        }
        response.players.forEach((player, index) => {
          const row = document.createElement("div"), rank = document.createElement("span"),
            name = document.createElement("button"), score = document.createElement("strong"),
            icon = document.createElement("i");
          row.className = `leaderboard-row${player.is_you ? " you" : ""}`;
          rank.className = "leaderboard-rank";
          const rankNumber = (response.page - 1) * response.page_size + index + 1;
          rank.textContent = String(rankNumber);
          if (rankNumber <= 3) {
            const medal = document.createElement("i");
            medal.className = `bi bi-award-fill leaderboard-medal leaderboard-medal-${rankNumber}`;
            medal.setAttribute("aria-hidden", "true");
            rank.append(medal);
          }
          name.className = "leaderboard-name";
          name.type = "button";
          name.textContent = player.is_you ? `${player.name} (${translate("leaderboardYou")})` : player.name;
          name.setAttribute("aria-label", translate("leaderboardViewResult", { name: player.name }));
          name.addEventListener("click", () => openLeaderboardResult(player));
          icon.className = `bi ${player.result_id ? "bi-bar-chart-line" : "bi-lock"} text-slate-400`;
          icon.setAttribute("aria-hidden", "true");
          score.className = "leaderboard-score";
          score.textContent = translate("leaderboardTotalScore", { score: player.score });
          row.append(rank, name, score, icon);
          board.append(row);
        });
        leaderboardPage = response.page;
        leaderboardPages = Math.max(1, Math.ceil(response.total_ranked / response.page_size));
        $("#leaderboard-pagination").prop("hidden", false);
        $("#leaderboard-page").text(
          translate("lessonPage", { page: leaderboardPage, total: leaderboardPages })
        );
        $("#leaderboard-prev").prop("disabled", leaderboardPage <= 1);
        $("#leaderboard-next").prop("disabled", leaderboardPage >= leaderboardPages);
      } catch (error) {
        if (requestId !== leaderboardRequest) return;
        console.error("Leaderboard loading failed:", error);
        board.textContent = translate("accountFailed", { error: error.message });
      }
    }

    async function openLeaderboardResult(player) {
      const requestId = ++leaderboardResultRequest;
      const dialog = $("#leaderboard-result-dialog")[0];
      const content = $("#leaderboard-result-content")[0];
      const status = $("#leaderboard-result-status");
      content.replaceChildren();
      status.text(player.result_id ? translate("accountLoading") : translate("leaderboardPrivate"));
      if (!dialog.open) dialog.showModal();
      if (!player.result_id) return;
      try {
        const result = await accountRequest(`/api/leaderboard/results/${encodeURIComponent(player.result_id)}`);
        if (requestId !== leaderboardResultRequest || !dialog.open) return;
        const header = document.createElement("div"), name = document.createElement("strong"),
          score = document.createElement("span"), section = document.createElement("section"),
          heading = document.createElement("h3"), list = document.createElement("ul");
        header.className = "leaderboard-result-header";
        name.textContent = result.name;
        score.textContent = translate("leaderboardTotalScore", { score: result.score });
        header.append(name, score);
        section.className = "leaderboard-result-buildings";
        heading.className = "leaderboard-result-buildings-heading";
        const headingIcon = document.createElement("i");
        headingIcon.className = "bi bi-map";
        headingIcon.setAttribute("aria-hidden", "true");
        const headingLabel = document.createElement("span");
        headingLabel.textContent = translate("leaderboardMaps");
        heading.append(headingIcon, headingLabel);
        section.append(heading);
        if (result.maps.length) {
          result.maps.forEach(map => {
            const item = document.createElement("li");
            const icon = document.createElement("span");
            const mapName = document.createElement("span");
            const count = document.createElement("span");
            item.className = "leaderboard-result-building-item";
            icon.className = "leaderboard-result-building-icon";
            icon.setAttribute("aria-hidden", "true");
            icon.textContent = "🗺️";
            mapName.className = "leaderboard-result-building-name";
            mapName.textContent = map.map_id === null ? translate("mapDefault") : map.name;
            count.className = "leaderboard-result-building-count";
            count.textContent = translate("historyScore", { score: map.score });
            item.append(icon, mapName, count);
            list.append(item);
          });
          list.className = "leaderboard-result-building-list";
          section.append(list);
        } else {
          const empty = document.createElement("p");
          empty.textContent = translate("leaderboardNoMaps");
          section.append(empty);
        }
        content.append(header, section);
        status.text("");
      } catch (error) {
        if (requestId !== leaderboardResultRequest || !dialog.open) return;
        console.error("Shared leaderboard result failed:", error);
        status.text(error.status === 404 ? translate("leaderboardUnavailable") : translate("accountFailed", { error: error.message }));
      }
    }

    async function refreshProfile({ reloadProgress = false } = {}) {
      profileState = await accountRequest("/api/profile");
      if (reloadProgress) await loadGameProgress();
      renderAccount();
      await refreshLeaderboard();
    }

    function lockAccountActions(locked) {
      $("#account-login, #account-register, #account-profile, #account-logout")
        .prop("disabled", locked);
    }

    function showAccount(mode) {
      if (run || !progressReady) return;
      if (accountMode !== mode) {
        $("#local-password, #local-confirm").val("");
      }
      accountMode = mode;
      googleIntent = mode === "linkGoogle" ? "link" : "login";
      const local = ["login", "register", "linkLocal"].includes(mode);
      const linking = mode === "linkGoogle" || mode === "linkLocal";
      const switching = ["login", "register", "google"].includes(mode);
      $("#account-mode-switch").prop("hidden", !switching);
      [["modal-login", "login"], ["modal-register", "register"], ["modal-google", "google"]].forEach(([id, target]) => {
        $("#" + $.escapeSelector(id))
          .toggleClass("active", mode === target)
          .attr("aria-pressed", String(mode === target));
      });
      $("#account-back-profile").prop("hidden", !linking);
      $("#account-dialog-title").text(translate(
        mode === "register" ? "localRegister" : mode === "login" ? "localLogin" :
          mode === "linkGoogle" ? "linkGoogle" : mode === "linkLocal" ? "linkLocal" :
            mode === "google" ? "signInGoogle" : "profileDetails"
      ));
      $("#profile-performance").prop("hidden", mode !== "profile");
      $("#profile-details").prop("hidden", mode !== "profile");
      $("#profile-archives").prop("hidden", true);
      $("#profile-links").prop("hidden", mode !== "profile" || !profileState.authenticated);
      $("#profile-preferences").prop("hidden", mode !== "profile");
      $("#local-form").prop("hidden", !local);
      $("#local-name-label").prop("hidden", mode !== "register");
      $("#local-name").prop("hidden", mode !== "register");
      $("#local-name").prop("required", mode === "register");
      $("#local-password").prop("autocomplete", mode === "register" ? "new-password" : "current-password");
      $("#local-confirm-label").prop("hidden", mode !== "register");
      $("#local-confirm").prop("hidden", mode !== "register");
      $("#local-confirm").prop("required", mode === "register");
      $("#password-hint").prop("hidden", mode !== "register");
      $("#account-switch-note").prop("hidden", mode !== "login" && mode !== "google");
      $("#local-submit").text(
        translate(mode === "register" ? "localRegister" : mode === "linkLocal" ? "linkLocal" : "localLogin")
      );
      $("#google-shell").prop("hidden", !["google", "linkGoogle"].includes(mode));
      $("#link-warning").prop("hidden", !linking);
      $("#link-confirm-label").prop("hidden", !linking);
      $("#link-confirm").prop("checked", false);
      $("#account-dialog-status").text("");
      if (mode === "profile") renderProfileDetails();
      const dialog = $("#account-dialog")[0];
      if (!dialog.open) dialog.showModal();
      if (mode === "profile") void loadProfileArchives();
      if ((mode === "google" || mode === "linkGoogle") && !initializeGoogleOneTap()) {
        $("#google-auth-status").text(translate("googleNotConfigured"));
      }
    }

    async function submitLocalAccount(event) {
      event.preventDefault();
      if (run) return;
      const mode = accountMode;
      if (mode === "register" && $("#local-password").val() !== $("#local-confirm").val()) {
        $("#account-dialog-status").text(translate("passwordMismatch"));
        return;
      }
      if (mode === "linkLocal" && !$("#link-confirm").prop("checked")) {
        $("#account-dialog-status").text(translate("accountConfirmLink"));
        return;
      }
      const $button = $("#local-submit");
      $button.prop("disabled", true);
      $("#account-dialog-status").text(translate("accountLoading"));
      try {
        const data = { email: $("#local-email").val(), password: $("#local-password").val() };
        if (mode === "register") data.name = $("#local-name").val();
        if (mode === "linkLocal") data.confirmMerge = true;
        await accountPost(mode === "register" ? "/api/auth/register" : mode === "linkLocal" ? "/api/auth/link/local" : "/api/auth/login", data);
        $("#local-password, #local-confirm").val("");
        await refreshProfile({ reloadProgress: true });
        analytics.recordAccountAuthenticated({
          provider: "local",
          action: mode === "register" ? "register" : mode === "linkLocal" ? "link" : "sign_in",
          ...getAnalyticsPlayerContext(profileState),
        });
        if ($("#account-dialog").prop("open") && accountMode === mode) {
          showAccount("profile");
          $("#account-dialog-status").text(translate("accountSuccess"));
        } else {
          $("#account-status").text(translate("accountSuccess"));
        }
      } catch (error) {
        const $status = $("#account-dialog").prop("open") && accountMode === mode
          ? $("#account-dialog-status") : $("#account-status");
        $status.text(accountError(error, mode));
      } finally {
        $button.prop("disabled", false);
      }
    }

    // ── Google One Tap and Sign in with Google fallback ───────────────────────
    async function handleGoogleCredential(credentialResponse) {
      if (googleBusy || !$("#account-dialog").prop("open") ||
          !["google", "linkGoogle"].includes(accountMode)) return;
      const credential = credentialResponse?.credential;
      if (!credential) {
        $("#google-auth-status").text(translate("googleCredentialMissing"));
        return;
      }
      if (googleIntent === "link" && !$("#link-confirm").prop("checked")) {
        $("#google-auth-status").text(translate("accountConfirmLink"));
        return;
      }
      const endpoint = GOOGLE_CONFIG.googleAuthEndpoint;
      if (!endpoint) {
        $("#google-auth-status").text(translate("googleEndpointMissing"));
        console.warn("Google credential received but no server verification endpoint is configured. The credential was not stored or logged.");
        return;
      }
      $("#google-auth-status").text(translate("verifyingGoogle"));
      googleBusy = true;
      const intent = googleIntent, mode = accountMode;
      try {
        await accountPost(intent === "link" ? "/api/auth/link/google" : endpoint,
          { credential, ...(intent === "link" ? { confirmMerge: true } : {}) });
        await refreshProfile({ reloadProgress: true });
        analytics.recordAccountAuthenticated({
          provider: "google",
          action: intent === "link" ? "link" : "sign_in",
          ...getAnalyticsPlayerContext(profileState),
        });
        if ($("#account-dialog").prop("open") && accountMode === mode) {
          showAccount("profile");
          $("#account-dialog-status").text(translate("accountSuccess"));
        } else {
          $("#account-status").text(translate("accountSuccess"));
        }
        analytics.events.googleLoginSucceeded({ provider: "google" });
      } catch (error) {
        console.error("Google sign-in failed:", error);
        const $status = $("#account-dialog").prop("open") && accountMode === mode
          ? $("#google-auth-status") : $("#account-status");
        $status.text(accountError(error, intent === "link" ? "linkGoogle" : "google"));
      } finally {
        googleBusy = false;
      }
    }

    function initializeGoogleOneTap() {
      if (googleIdentityInitialized) return true;
      if (!currentLocale()) return false;
      if (!window.google?.accounts?.id) return false;
      const clientId = GOOGLE_CONFIG.googleClientId;
      if (!clientId || clientId.startsWith("YOUR_GOOGLE_CLIENT_ID")) {
        $("#google-auth-status").text(translate("googleNeedsConfig"));
        return false;
      }
      googleIdentityInitialized = true;
      window.google.accounts.id.initialize({
        client_id: clientId,
        callback: handleGoogleCredential,
        auto_select: false,
        cancel_on_tap_outside: true,
        context: "signin"
      });
      window.google.accounts.id.renderButton($("#google-signin-button")[0], {
        type: "standard", theme: "outline", size: "large", shape: "rectangular",
        text: "signin_with", width: Math.min(320, Math.max(220, window.innerWidth - 72))
      });
      $("#google-auth-status").text(translate("googleReady"));
      return true;
    }

    // -------- code for account dialog component UI
    class AccountDialogUI {
      bindEvents() {
        $("#account-login").on("click", () => showAccount("login"));
        $("#account-register").on("click", () => showAccount("register"));
        $("#account-profile").on("click", () => showAccount("profile"));
        $("#modal-login").on("click", () => showAccount("login"));
        $("#modal-register").on("click", () => showAccount("register"));
        $("#modal-google").on("click", () => showAccount("google"));
        $("#account-back-profile").on("click", () => showAccount("profile"));
        $("#leaderboard-refresh").on("click", () => refreshLeaderboard(leaderboardPage));
        $("#leaderboard-prev").on("click", () => refreshLeaderboard(Math.max(1, leaderboardPage - 1)));
        $("#leaderboard-next").on("click", () => refreshLeaderboard(Math.min(leaderboardPages, leaderboardPage + 1)));
        $("#leaderboard-result-close").on("click", () => $("#leaderboard-result-dialog")[0].close());
        $("#leaderboard-result-dialog").on("close", () => { leaderboardResultRequest += 1; });
        $("#leaderboard-share-toggle").on("change", async event => {
          const toggle = event.currentTarget;
          const requested = toggle.checked;
          toggle.disabled = true;
          $("#leaderboard-share-status").text(translate("accountLoading"));
          try {
            await accountPost("/api/leaderboard/sharing", { enabled: requested });
            $("#leaderboard-share-status").text(translate("leaderboardShareSaved"));
            await refreshLeaderboard(leaderboardPage);
          } catch (error) {
            toggle.checked = !requested;
            $("#leaderboard-share-status").text(translate("accountFailed", { error: error.message }));
          } finally {
            toggle.disabled = false;
          }
        });
        $("#link-google").on("click", () => showAccount("linkGoogle"));
        $("#link-local").on("click", () => showAccount("linkLocal"));
        $("#local-form").on("submit", submitLocalAccount);
        $("#account-close").on("click", () => $("#account-dialog")[0].close());
        $("#account-dialog").on("keydown", event => {
          if (event.key === "Escape") {
            event.preventDefault();
            $("#account-dialog")[0].close();
          }
        });
        $("#account-dialog").on("close", () => {
          $("#local-password, #local-confirm").val("");
          googleIntent = "login";
        });
        $("#account-logout").on("click", async () => {
          if (run) return;
          $("#account-logout").prop("disabled", true);
          $("#account-status").text(translate("accountLoading"));
          try {
            await accountPost("/api/auth/logout");
            await refreshProfile({ reloadProgress: true });
            syncAnalyticsPlayerContext();
            $("#account-status").text(translate("accountSuccess"));
          } catch (error) {
            $("#account-status").text(accountError(error, "logout"));
          } finally {
            $("#account-logout").prop("disabled", false);
          }
        });
        $("#google-login-prompt").on("click", () => {
          if (!currentLocale()) return;
          if (!initializeGoogleOneTap()) {
            $("#google-auth-status").text(translate("googleNotConfigured"));
            return;
          }
          window.google.accounts.id.prompt();
        });
        $(window).on("google-identity-ready", initializeGoogleOneTap);
        $('script[src="https://accounts.google.com/gsi/client"]').one("load", () => {
          $(window).trigger("google-identity-ready");
        });
      }
    }

    // -------- code for history dialog component UI
    class HistoryDialogUI {
      bindEvents() {
        $("#history-open").on("click", () => {
          $("#history-dialog")[0].showModal();
          loadHistory(1);
        });
        $("#history-close").on("click", () => $("#history-dialog")[0].close());
        $("#history-dialog").on("keydown", event => {
          if (event.key === "Escape") {
            event.preventDefault();
            $("#history-dialog")[0].close();
          }
        });
        $("#history-dialog").on("close", () => { historyRequest += 1; });
        $("#history-prev").on("click", () => loadHistory(Math.max(1, historyPage - 1)));
        $("#history-next").on("click", () => loadHistory(Math.min(historyPages, historyPage + 1)));
      }
    }

    // -------- code for city map selector component UI
    class CityMapSelectorUI {
      bindEvents() {
        $("#city-map-open").on("click", () => {
          if (run || !progressReady) return;
          $("#city-map-dialog")[0].showModal();
          void loadCityMaps(1);
        });
        $("#city-map-close").on("click", () => $("#city-map-dialog")[0].close());
        $("#city-map-dialog").on("cancel", event => { if (cityMapSwitching) event.preventDefault(); });
        $("#city-map-dialog").on("close", () => { cityMapRequest += 1; });
        $("#city-map-retry").on("click", () => { void loadCityMaps(cityMapPage); });
        $("#city-map-prev").on("click", () => { void loadCityMaps(Math.max(1, cityMapPage - 1)); });
        $("#city-map-next").on("click", () => {
          if (cityMapPage < cityMapPageCount) void loadCityMaps(cityMapPage + 1);
        });
      }
    }

    // -------- code for building details component UI
    class BuildingDetailsUI {
      bindEvents() {
        $("#building-details-close").on("click", () => $("#building-details-dialog")[0].close());
        $("#building-details-dialog").on("close", () => {
          buildingDetailsRequest += 1;
          selectedBuildingDetails = null;
        });
        $("#building-details-remove").on("click", confirmBuildingRemoval);
      }
    }

    // -------- code for game rules component UI
    class GameRulesUI {
      bindEvents() {
        $("#game-rules-open").on("click", () => {
          $("#game-rules-dialog")[0].showModal();
          void loadGameRules();
        });
        $("#game-rules-close").on("click", () => $("#game-rules-dialog")[0].close());
        $("#game-rules-dialog").on("close", () => { gameRulesRequest += 1; });
        $("#game-rules-retry").on("click", () => { void loadGameRules(); });
      }
    }

    // -------- code for simulation dialog component UI
    class SimulationDialogUI {
      bindEvents() {
        $("#simulation-results-open").on("click", openSimulationResults);
        $("#simulation-close").on("click", () => $("#simulation-dialog")[0].close());
        $("#log").on("click", "[data-simulation-log-layout]", event => {
          const layout = $(event.currentTarget).attr("data-simulation-log-layout");
          if (!["cards", "timeline"].includes(layout) || layout === simulationLogLayout) return;
          simulationLogLayout = layout;
          renderSimulationLog();
        });
      }
    }

    // -------- code for lesson panel component UI
    class LessonPanelUI {
      bindEvents() {
        $(document).on("click", "button", handleGameAction);
        $("#building-category").on("change", event => {
          buildingCategory = event.currentTarget.value;
          renderBuildingMenu();
          scheduleProgressSave();
        });
        $("#building-category-badges").on("click", "button", event => {
          selectUnlockedBuildingCategory(event.currentTarget.dataset.c);
        });
        $("#notes-tab-panel").on("input", "#ta", event => {
          if (cur < 0 || !progressReady) return;
          noteDrafts[LESSONS[cur].id] = event.currentTarget.value;
          scheduleProgressSave(500);
        });
        $("#lesson-dialog-close").on("click", () => {
          analytics.events.lessonClosed();
          $("#lesson-dialog")[0].close();
        });
        $("#lesson-dialog").on("close", () => analytics.events.lessonClosed());
        $("#lesson-tab-list").on("click", "[role=tab]", event => {
          activateLessonDialogTab(event.currentTarget.dataset.lessonTab);
        });
        $("#lesson-tab-list").on("keydown", "[role=tab]", event => {
          const tabs = Array.from(document.querySelectorAll(".lesson-dialog-tab"));
          const currentIndex = tabs.indexOf(event.currentTarget);
          let nextIndex;
          if (event.key === "ArrowRight") nextIndex = (currentIndex + 1) % tabs.length;
          else if (event.key === "ArrowLeft") nextIndex = (currentIndex - 1 + tabs.length) % tabs.length;
          else if (event.key === "Home") nextIndex = 0;
          else if (event.key === "End") nextIndex = tabs.length - 1;
          else return;

          event.preventDefault();
          activateLessonDialogTab(tabs[nextIndex].dataset.lessonTab, { focus: true });
        });
        $("#low-energy-dismiss").on("click", () => $("#low-energy-dialog")[0].close());
        $("#low-energy-lessons").on("click", () => {
          $("#low-energy-dialog")[0].close();
          if (window.matchMedia("(max-width: 767px)").matches) {
            activateMobileSectionTab("learn");
          } else {
            $("#learning-section")[0].scrollIntoView({ behavior: "smooth", block: "start" });
          }
          $("#lesson-level")[0].focus({ preventScroll: true });
        });
        $("#lesson-level").on("change", event => {
          lessonLevel = event.currentTarget.value;
          lessonPage = 0;
          void loadLessonPage().catch(error => {
            console.error("Lesson page could not be loaded:", error);
            setStatusMessage(`Could not load lessons: ${error.message}`);
          });
        });
        $("#lesson-prev").on("click", () => {
          lessonPage = Math.max(0, lessonPage - 1);
          void loadLessonPage().catch(error => {
            console.error("Previous lesson page could not be loaded:", error);
            setStatusMessage(`Could not load lessons: ${error.message}`);
          });
        });
        $("#lesson-next").on("click", () => {
          lessonPage += 1;
          void loadLessonPage().catch(error => {
            console.error("Next lesson page could not be loaded:", error);
            setStatusMessage(`Could not load lessons: ${error.message}`);
          });
        });
      }
    }

    // -------- code for game progress component UI
    class GameProgressUI {
      bindEvents() {
        $("#progress-retry").on("click", retryGameProgress);
        $("#progress-download").on("click", downloadProgress);
        $("#progress-use-saved").on("click", useSavedProgress);
      }
    }

    // -------- code for error dialog component UI
    class ErrorDialogUI {
      bindEvents() {
        $("#error-close").on("click", () => $("#error-dialog")[0].close());
        $("#error-retry").on("click", () => window.location.reload());
      }
    }

    // -------- code for responsive navigation component UI
    class ResponsiveNavigationUI {
      configureBuildMenuOrder() {
        const mobileLayout = window.matchMedia("(max-width: 767px)");
        const buildMenu = document.getElementById("build-menu-section");
        const cityVideoSection = document.getElementById("city-video-section");
        const cityColumn = cityVideoSection?.parentElement;
        const learningGroup = cityVideoSection?.nextElementSibling;
        const sidebar = buildMenu?.parentElement;

        if (!buildMenu || !cityColumn || !learningGroup || !sidebar) {
          throw new Error("The responsive build menu layout is missing a required section.");
        }

        const updateOrder = () => {
          if (mobileLayout.matches) {
            if (buildMenu.parentElement !== cityColumn
              || buildMenu.previousElementSibling !== cityVideoSection
              || buildMenu.nextElementSibling !== learningGroup) {
              cityColumn.insertBefore(buildMenu, learningGroup);
            }
            return;
          }
          if (buildMenu.parentElement !== sidebar || sidebar.firstElementChild !== buildMenu) {
            sidebar.insertBefore(buildMenu, sidebar.firstElementChild);
          }
        };

        updateOrder();
        mobileLayout.addEventListener("change", updateOrder);
      }

      activateSectionTab(view, { focus = false, scroll = true } = {}) {
        if (!window.matchMedia("(max-width: 767px)").matches) return;
        const nav = document.querySelector(".mobile-section-nav");
        const tabs = Array.from(nav.querySelectorAll('[role="tab"]'));
        const activeTab = tabs.find(tab => tab.dataset.mobileTab === view);
        if (!activeTab) {
          throw new Error(`Unknown mobile section tab: ${view}`);
        }

        const changed = document.body.dataset.mobileView !== view;
        document.body.dataset.mobileView = view;
        tabs.forEach(tab => {
          const selected = tab === activeTab;
          tab.setAttribute("aria-selected", String(selected));
          tab.tabIndex = selected ? 0 : -1;
        });

        if (focus) activeTab.focus();
        if (changed && scroll) {
          nav.scrollIntoView({
            behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth",
            block: "start"
          });
        }
      }

      configureSectionTabs() {
        const nav = document.querySelector(".mobile-section-nav");
        const tabs = Array.from(nav.querySelectorAll('[role="tab"]'));
        if (!tabs.length) {
          throw new Error("The mobile section tab list is empty.");
        }

        tabs.forEach(tab => {
          const panelIds = (tab.getAttribute("aria-controls") || "").split(/\s+/).filter(Boolean);
          if (!tab.dataset.mobileTab || !panelIds.length) {
            throw new Error(`Mobile section tab ${tab.id || "(unnamed)"} is missing its view or panels.`);
          }
          panelIds.forEach(id => {
            const panel = document.getElementById(id);
            if (!panel || panel.dataset.mobileTabView !== tab.dataset.mobileTab) {
              throw new Error(`Mobile section tab ${tab.id} references an invalid panel: ${id}`);
            }
          });
        });

        nav.addEventListener("click", event => {
          const tab = event.target.closest('[role="tab"]');
          if (tab && nav.contains(tab)) this.activateSectionTab(tab.dataset.mobileTab);
        });
        nav.addEventListener("keydown", event => {
          const currentTab = event.target.closest('[role="tab"]');
          if (!currentTab || !nav.contains(currentTab)) return;

          const currentIndex = tabs.indexOf(currentTab);
          let nextIndex;
          if (event.key === "ArrowRight") nextIndex = (currentIndex + 1) % tabs.length;
          else if (event.key === "ArrowLeft") nextIndex = (currentIndex - 1 + tabs.length) % tabs.length;
          else if (event.key === "Home") nextIndex = 0;
          else if (event.key === "End") nextIndex = tabs.length - 1;
          else return;

          event.preventDefault();
          this.activateSectionTab(tabs[nextIndex].dataset.mobileTab, { focus: true });
        });

        const selectedTab = tabs.find(tab => tab.getAttribute("aria-selected") === "true") || tabs[0];
        document.body.dataset.mobileView = selectedTab.dataset.mobileTab;
        this.activateSectionTab(selectedTab.dataset.mobileTab, { scroll: false });

        const learningShortcut = document.querySelector(".energy-shortcut");
        learningShortcut?.addEventListener("click", event => {
          if (!window.matchMedia("(max-width: 767px)").matches) return;
          event.preventDefault();
          this.activateSectionTab("learn");
        });
      }
    }

    // -------- code for notification component UI
    class NotificationUI {
      initialize() {
        roadTileNotification = new ModalNotification(
          document.getElementById("notification-dialog"),
          document.getElementById("notification-dialog-title"),
          document.getElementById("notification-dialog-message"),
          document.getElementById("notification-dialog-close")
        );
      }
    }

    // -------- code for application bootstrap component
    class EudapolisApp {
      constructor() {
        this.$languageSelect = $("#language-select");
        this.progressFlushHandled = false;
        this.uiComponents = [
          new AccountDialogUI(),
          new HistoryDialogUI(),
          new CityMapSelectorUI(),
          new BuildingDetailsUI(),
          new GameRulesUI(),
          new SimulationDialogUI(),
          new LessonPanelUI(),
          new GameProgressUI(),
          new ErrorDialogUI()
        ];
        this.bindEvents();
      }

      bindEvents() {
        const $ageGroup = $("#age-group");
        $ageGroup
          .val(analytics.getAgeGroup())
          .on("change", () => analytics.setAgeGroup($ageGroup.val()));
        this.analyticsConsentController = new AnalyticsConsentController({
          analytics,
          banner: document.getElementById("analytics-consent-banner"),
          checkbox: document.getElementById("analytics-consent"),
          allowButton: document.getElementById("analytics-consent-accept"),
          declineButton: document.getElementById("analytics-consent-decline"),
          focusTarget: document.getElementById("city-heading")
        });

        this.uiComponents.forEach(component => component.bindEvents());
        this.$languageSelect.on("change", () => this.handleLanguageChange());
        $("#city-screenshot-download").on("click", () => { void downloadCityScreenshot(); });
        $(window).on("pagehide", () => {
          if (this.progressFlushHandled) return;
          this.progressFlushHandled = true;
          if (progressReady && !progressPaused) {
            void flushGameProgress().catch(error => console.error("Progress remains unsaved:", error));
          }
        });
      }

      handleLanguageChange() {
        const requestedLanguage = this.$languageSelect.val();
        const previousLanguage = currentLanguage();
        if (run || !requestedLanguage || requestedLanguage === previousLanguage) {
          this.$languageSelect.val(previousLanguage);
          return;
        }

        this.$languageSelect.prop("disabled", true);
        try {
          let preferenceSaved = false;
          try {
            localStorage.setItem("eudapolis.language", requestedLanguage);
            preferenceSaved = true;
          } catch (error) {
            console.warn("Could not save the language preference locally:", error);
          }
          try {
            const reloadUrl = new URL(window.location.href);
            reloadUrl.searchParams.set("language", requestedLanguage);
            window.history.replaceState(window.history.state, "", reloadUrl);
            preferenceSaved = true;
          } catch (error) {
            console.warn("Could not save the language preference in the page URL:", error);
          }
          if (!preferenceSaved) throw new Error("The selected language could not be saved.");

          if (progressReady) writeProgressShadow(gameSnapshot(), progressLastAttempt);
          setStatusMessage(translate("languageReloading"));
          window.location.reload();
        } catch (error) {
          console.error("Language change failed:", error);
          try {
            if (previousLanguage) localStorage.setItem("eudapolis.language", previousLanguage);
            else localStorage.removeItem("eudapolis.language");
          } catch (storageError) {
            console.warn("Could not restore the previous language preference:", storageError);
          }
          this.$languageSelect.val(previousLanguage);
          setStatusMessage(translate("unsupportedLanguage"));
          showErrorDialog(error.message || translate("unsupportedLanguage"));
          this.$languageSelect.prop("disabled", run || Boolean(tq));
        }
      }

      async initialize() {
        try {
          const fetchStartupJSON = async (url, options, errorMessage) => {
            const response = await fetch(url, options);
            if (!response.ok) throw new Error(errorMessage);
            return response.json();
          };
          const [
            applicationConfig,
            selectedMapResponse,
            authConfig,
            nextProfileState,
            languages
          ] = await Promise.all([
            fetchStartupJSON(
              "/api/config",
              { cache: "no-store" },
              "Game configuration could not be loaded."
            ),
            selectedMapId
              ? fetchStartupJSON(
                `/api/city-maps/${encodeURIComponent(selectedMapId)}?language=en`,
                { cache: "no-store" },
                "Map could not be loaded."
              )
              : Promise.resolve(null),
            window.EUDAPOLIS_AUTH_CONFIG
              ? Promise.resolve(window.EUDAPOLIS_AUTH_CONFIG)
              : fetchStartupJSON(
                "/api/auth/config",
                { cache: "no-store" },
                "Authentication configuration could not be loaded."
              ),
            fetchStartupJSON(
              "/api/profile",
              { headers: mapHeaders() },
              "User profile could not be loaded."
            ),
            localeService.loadAvailableLanguages()
          ]);
          defaultGrid = applicationConfig.grid;
          if (selectedMapResponse) {
            selectedMap = selectedMapResponse;
            selectedMapId = selectedMap.id;
          }
          configureGrid(selectedMap ? selectedMap.metadata.grid : applicationConfig.grid);
          GOOGLE_CONFIG = authConfig;
          profileState = nextProfileState;
          let savedLanguage = new URL(window.location.href).searchParams.get("language");
          try {
            savedLanguage ||= localStorage.getItem("eudapolis.language");
          } catch {
            // The URL preference and configured language remain available.
          }
          const preferredLanguage = selectInitialLanguage(languages, savedLanguage, applicationConfig.default_language);
          const preparedProgress = await prepareGameProgress();
          await loadLanguage(preferredLanguage.code, {
            difficulty: preparedProgress.state.lessonLevel,
            page: preparedProgress.state.lessonPage + 1,
            path: preparedProgress.state.lessonPath
          });
          this.$languageSelect.prop("disabled", false);
          await loadGameProgress({ preparedProgress });
          progressReady = false;
          this.$languageSelect.prop("disabled", false);
          $("#history-open").prop("disabled", false);
          setStatusMessage(translate("chooseBuilding"));
        } catch (error) {
          console.error("Game content initialization failed:", error);
          this.$languageSelect.prop("disabled", !currentLocale());
          progressStatus("progressRestoreFailed", { error: error.message });
          $("#msg").text(currentLocale()
            ? translate("contentLoadFailed", { error: error.message })
            : `Game content could not be loaded: ${error.message}`);
          showErrorDialog(error.message || "Game content could not be loaded.");
          return;
        }

        try {
          mapView.initialize();
          backgroundMusic.setReady();
        } catch (error) {
          console.error("PlayCanvas could not initialize:", error);
          $("#msg").text(translate("rendererFailed"));
        }
        try {
          await restoreLastRun();
        } catch (error) {
          progressReady = false;
          progressStatus("progressRestoreFailed", { error: error.message });
          console.error("Saved simulation could not be restored:", error);
          return;
        }
        progressReady = true;
        $("#city-map-open").prop("disabled", false);
        renderInterface();
        appInitialized = true;
        await initializeHostAccount();
        syncAnalyticsPlayerContext();
      }
    }

    function configureResponsiveBuildMenuOrder() {
      responsiveNavigationUI.configureBuildMenuOrder();
    }

    const responsiveNavigationUI = new ResponsiveNavigationUI();
    const notificationUI = new NotificationUI();
    function activateMobileSectionTab(view, options) {
      return responsiveNavigationUI.activateSectionTab(view, options);
    }
    function configureMobileSectionTabs() {
      responsiveNavigationUI.configureSectionTabs();
    }
    function initializeNotifications() {
      notificationUI.initialize();
    }

    configureResponsiveBuildMenuOrder();
    configureMobileSectionTabs();
    initializeNotifications();
    new EudapolisApp().initialize();
