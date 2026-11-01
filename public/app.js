    import * as pc from 'playcanvas';
    import { createAnalytics } from './analytics.js';

    const $ = window.jQuery;
    if (!$) throw new Error("jQuery must load before the Eudapolis application.");
    const Handlebars = window.Handlebars;
    if (!Handlebars) throw new Error("Handlebars must load before the Eudapolis application.");

    const analytics = createAnalytics({ storageKey: 'eudapolis.anonymous_user_id' });
    let W, H, CELL, RX;
    let BUILDING_DEFINITIONS = {};
    let LESSONS = [];
    const CATALOG_VERSION = "scenarios-v1", LESSON_PAGE_SIZE = 6;
    let lessonLevel = "easy", lessonPage = 0;
    let buildingCategory = "housing";
    const BUILDING_CATEGORIES = { other: "Other" };
    const BUILDING_CATEGORY_ICONS = {
      housing: "bi-house", local_business: "bi-shop", industry_logistics: "bi-factory",
      transport_networks: "bi-signpost-2", public_transit: "bi-bus-front",
      green_space: "bi-tree", healthcare: "bi-heart-pulse", education: "bi-mortarboard",
      community_services: "bi-people", culture_recreation: "bi-palette",
      water_supply: "bi-droplet", sanitation_waste: "bi-recycle",
      energy_utilities: "bi-lightning-charge", emergency_response: "bi-life-preserver",
      public_safety: "bi-shield-check", food_systems: "bi-basket",
      flood_protection: "bi-water", climate_adaptation: "bi-tree-fill",
      digital_connectivity: "bi-wifi", civic_governance: "bi-building",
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

    let map = {}, energy = 6, sel = "home", previousBuilding = "home", hv = null, done = {}, notes = [], noteDrafts = {}, cur = -1, tq = null, quizResult = null;
    let stress = 0, run = false, collapsed = 0, TL = [], simulationSummary = null;
    let lowEnergyDialogShown = false;
    let DB = null, USR = null, UID = null, cons = false, analyticsQueue = [], analyticsDirty = false, saveTimer = 0;
    let currentBookOpenedAt = null, currentQuizStartedAt = 0, currentQuestionStartedAt = 0;
    const visitedBooks = new Set(), quizAttemptCounts = {},
      css = name => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
    let simulationAttemptCount = 0, previousSimulationScore = null, cityChangesSinceRun = 0, hasCompletedSimulation = false;
    let googleIdentityInitialized = false, googleIntent = "login", googleBusy = false, profileState = null, accountMode = "profile";
    let GOOGLE_CONFIG = window.EUDAPOLIS_AUTH_CONFIG || {
      googleClientId: "YOUR_GOOGLE_CLIENT_ID.apps.googleusercontent.com",
      googleAuthEndpoint: "/api/auth/google"
    };
    let cityMetrics = null, lastMetricsRequest = "", metricsRequestNumber = 0;
    let historyPage = 1, historyPages = 1, historyRequest = 0;
    let leaderboardPage = 1, leaderboardPages = 1, leaderboardRequest = 0;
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
    const escapeHTML = value => String(value).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
    const isBuildingUnlocked = type => BUILDING_DEFINITIONS[type].unlockLesson === -1 || (BUILDING_DEFINITIONS[type].unlockLesson >= 0 && (done[BUILDING_DEFINITIONS[type].unlockLesson] ?? -1) >= 3);
    const getBuildingMasteryMultiplier = type => BUILDING_DEFINITIONS[type].unlockLesson === -1 ? 1 : .5 + (done[BUILDING_DEFINITIONS[type].unlockLesson] || 0) / 6;

    class LocaleService {
      constructor($languageSelect) {
        this.$languageSelect = $languageSelect;
        this.content = null;
        this.languageCode = null;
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

      async loadAvailableLanguages() {
        const languages = await this.requestJSON("/api/languages");
        if (!Array.isArray(languages) || !languages.some(language => language.code === "en")) {
          throw new Error("The server did not provide a valid language list.");
        }
        this.$languageSelect.empty();
        languages.forEach(language => {
          this.$languageSelect.append($("<option>").val(language.code).text(language.name));
        });
        return languages;
      }

      async load(languageCode) {
        setContentLoading(true);
        try {
          const content = await this.requestJSON(`/api/content?language=${encodeURIComponent(languageCode)}`);
          this.validateContent(content, languageCode);
          if (this.content && (content.lessons.length !== this.content.lessons.length ||
              content.lessons.some((lesson, index) => lesson.id !== this.content.lessons[index].id))) {
            throw new Error(this.translate("languageContentMismatch"));
          }
          this.content = content;
          this.languageCode = languageCode;
          try {
            localStorage.setItem("eudapolis.language", languageCode);
          } catch {
            // Language selection still works when browser storage is unavailable.
          }
          this.$languageSelect.val(languageCode);
          this.applyTranslations();
          $("#game-rules-open").prop("disabled", false);
          renderMapMode();
          return content;
        } finally {
          setContentLoading(false);
        }
      }
    }

    const localeService = new LocaleService($("#language-select"));
    const translate = (...args) => localeService.translate(...args);
    const currentLocale = () => localeService.content;
    const currentLanguage = () => localeService.languageCode;

    function configureGrid(grid) {
      if (!grid || !Number.isInteger(grid.width) || grid.width < 1 ||
          !Number.isInteger(grid.height) || grid.height < 1 ||
          !Number.isFinite(grid.cell_size) || grid.cell_size <= 0 ||
          !Array.isArray(grid.river) || grid.river.length !== grid.height ||
          grid.river.some(x => !Number.isInteger(x) || x < 0 || x >= grid.width)) {
        throw new Error("Invalid grid configuration.");
      }
      W = grid.width; H = grid.height; CELL = grid.cell_size; RX = grid.river.slice();
    }

    function selectInitialLanguage(languages, savedLanguage, defaultCode) {
      const defaultLanguage = languages.find(language => language.code === defaultCode);
      if (!defaultLanguage) throw new Error("The configured default language is unavailable.");
      return languages.find(language => language.code === savedLanguage) ?? defaultLanguage;
    }

    async function loadLanguage(languageCode) {
      const content = await localeService.load(languageCode);
      configureBuildingCategories(content.buildingCategories);
      BUILDING_DEFINITIONS = content.buildings;
      LESSONS = content.lessons;

      renderAccount();
      refreshLeaderboard();
      if (progressStatusState) progressStatus(progressStatusState.key, progressStatusState.values, progressStatusState.options);

      if (appInitialized) {
        renderInterface();
        if (tq) renderQuizQuestion(false);
        else if (quizResult) renderQuizResult();
        else if (cur >= 0) renderLessonContent(cur);
        if (TL.length && !run) {
          drawSimulationChart(simulationChartPointCount);
          renderSimulationLog();
          renderSimulationSummary();
        }
      }
      if ($("#game-rules-dialog").prop("open")) void loadGameRules();
    }

    let gameRulesRequest = 0;
    const GAME_RULES_ALLOWED_TAGS = new Set([
      "p", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "li",
      "strong", "em", "del", "blockquote", "pre", "code", "br", "hr", "a",
      "table", "thead", "tbody", "tr", "th", "td"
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

    // ── PlayCanvas scene ─────────────────────────────────────────────────────
    const canvas = $("#city3d")[0];
    const buildingMarkersRoot = $("#city-building-markers")[0];
    let app, cameraEntity, terrainRoot, effectsRoot, buildingsRoot, hoverRoot, hoverTile;
    let buildingMarkers = [];
    const MIN_MAP_PITCH = .55, DEFAULT_MAP_PITCH = .92;
    const defaultMapZoom = () => matchMedia("(max-width: 767px)").matches ? 10 : 9.6;
    let zoom = defaultMapZoom(), yaw = 0, pitch = DEFAULT_MAP_PITCH, dragState = null, hovered = null;
    let cameraTargetX = 0, cameraTargetZ = 0;
    let mapMode = matchMedia("(max-width: 767px)").matches ? "pan" : "rotate";
    const mats = {};

    function renderMapMode() {
      if (!currentLocale()) return;
      const label = translate(mapMode === "pan" ? "mapPan" : "mapRotate");
      const $button = $("#map-mode");
      $("#map-mode-label").text(label);
      $button.attr("aria-pressed", String(mapMode === "pan"));
      $button.attr("aria-label", translate("mapModeSwitch", { mode: label }));
      $button.find("i").attr("class", `bi ${mapMode === "pan" ? "bi-arrows-move" : "bi-arrow-repeat"}`);
      const helpKey = sel === "erase"
        ? (mapMode === "pan" ? "mapRemovePanHelp" : "mapRemoveRotateHelp")
        : (mapMode === "pan" ? "mapPanHelp" : "mapRotateHelp");
      $("#map-help").text(translate(helpKey));
    }

    function createMaterial(key, hex, options = {}) {
      if (mats[key]) return mats[key];
      const color = new pc.Color().fromString(hex);
      const m = new pc.StandardMaterial();
      m.diffuse = color;
      m.metalness = options.metalness ?? .02;
      m.gloss = options.gloss ?? 35;
      if (options.opacity !== undefined) {
        m.opacity = options.opacity;
        m.blendType = pc.BLEND_NORMAL;
        m.depthWrite = false;
      }
      if (options.emissive) m.emissive = new pc.Color().fromString(options.emissive);
      m.update();
      mats[key] = m;
      return m;
    }

    function addScenePrimitive(parent, name, type, position, scale, mat, rotation = [0, 0, 0]) {
      const entity = new pc.Entity(name);
      entity.addComponent("render", { type, material: mat, castShadows: false, receiveShadows: true });
      parent.addChild(entity);
      entity.setLocalPosition(position[0], position[1], position[2]);
      entity.setLocalScale(scale[0], scale[1], scale[2]);
      entity.setLocalEulerAngles(rotation[0], rotation[1], rotation[2]);
      return entity;
    }

    function clearEntityChildren(root) {
      if (!root) return;
      [...root.children].forEach(child => child.destroy());
    }

    function gridXToWorld(x) { return (x - (W - 1) / 2) * CELL; }
    function gridYToWorld(y) { return (y - (H - 1) / 2) * CELL; }

    function updateCameraPose() {
      if (!cameraEntity) return;
      const radius = 23;
      const horizontal = radius * Math.cos(pitch);
      cameraEntity.setPosition(cameraTargetX + Math.sin(yaw) * horizontal, radius * Math.sin(pitch), cameraTargetZ + Math.cos(yaw) * horizontal);
      cameraEntity.lookAt(cameraTargetX, 0, cameraTargetZ);
      cameraEntity.camera.orthoHeight = zoom;
      updateBuildingMarkers();
    }

    function isRoadTile(x, y) {
      if (!Number.isInteger(x) || !Number.isInteger(y) || x < 0 || y < 0 || y >= H || x >= W) return false;
      if (x === RX[y]) return false;
      return [2, 5, 8, 10].includes(y) || [2, 6, 10, 13].includes(x);
    }

    function addRoadNetwork(landMats, road, lane) {
      for (let y = 0; y < H; y++) {
        for (let x = 0; x < W; x++) {
          if (x === RX[y]) continue;
          const centerX = gridXToWorld(x), centerZ = gridYToWorld(y);
          const landMaterial = landMats[(x * 3 + y * 5) % landMats.length];
          if (isRoadTile(x, y) && [2, 5, 8, 10].includes(y)) {
            addScenePrimitive(terrainRoot, `Road horizontal ${x}-${y}`, "box",
              [centerX, .085, centerZ], [CELL * .92, .025, CELL * .2], road);
            addScenePrimitive(terrainRoot, `Lane horizontal ${x}-${y}`, "box",
              [centerX, .102, centerZ], [CELL * .48, .012, .025], lane);
          }
          if (isRoadTile(x, y) && [2, 6, 10, 13].includes(x)) {
            addScenePrimitive(terrainRoot, `Road vertical ${x}-${y}`, "box",
              [centerX, .087, centerZ], [CELL * .2, .027, CELL * .92], road);
            addScenePrimitive(terrainRoot, `Lane vertical ${x}-${y}`, "box",
              [centerX, .104, centerZ], [.025, .012, CELL * .48], lane);
          }
          if (!isRoadTile(x, y) && (x * 7 + y * 11) % 9 === 0) {
            addScenePrimitive(terrainRoot, `Landscape patch ${x}-${y}`, "box",
              [centerX, .09, centerZ], [CELL * .34, .018, CELL * .34], landMaterial);
          }
        }
      }
    }

    function addLandscapeTrees(leaf, trunk) {
      const treeTiles = [];
      for (let y = 0; y < H; y++) {
        for (let x = 0; x < W; x++) {
          if (x === RX[y] || (x * 5 + y * 3) % 8 !== 0) continue;
          treeTiles.push([x, y]);
        }
      }
      treeTiles.slice(0, 20).forEach(([x, y], index) => {
        const group = new pc.Entity(`Landscape grove ${x}-${y}`);
        terrainRoot.addChild(group);
        group.setPosition(gridXToWorld(x), .1, gridYToWorld(y));
        const scale = index % 3 === 0 ? 1.15 : .85;
        addScenePrimitive(group, "Tree trunk", "cylinder", [0, .28 * scale, 0],
          [.06 * scale, .42 * scale, .06 * scale], trunk);
        addScenePrimitive(group, "Tree crown", "sphere", [0, .66 * scale, 0],
          [.32 * scale, .4 * scale, .32 * scale], leaf);
        if (index % 4 === 0) {
          addScenePrimitive(group, "Tree crown second", "sphere",
            [.2 * scale, .52 * scale, .12 * scale],
            [.22 * scale, .28 * scale, .22 * scale], leaf);
        }
      });
    }

    function initializePlayCanvasScene() {
      renderMapMode();
      app = new pc.Application(canvas, { graphicsDeviceOptions: { antialias: true, alpha: false } });
      app.graphicsDevice.maxPixelRatio = Math.min(window.devicePixelRatio || 1, 1.7);
      app.setCanvasResolution(pc.RESOLUTION_AUTO);
      app.scene.ambientLight = new pc.Color(.48, .55, .64);
      app.scene.exposure = 1.1;
      app.scene.toneMapping = pc.TONEMAP_ACES;

      cameraEntity = new pc.Entity("City camera");
      cameraEntity.addComponent("camera", {
        projection: pc.PROJECTION_ORTHOGRAPHIC,
        orthoHeight: zoom,
        nearClip: .1,
        farClip: 100,
        clearColor: new pc.Color(.72, .83, .88)
      });
      app.root.addChild(cameraEntity);
      updateCameraPose();

      const sun = new pc.Entity("Sunlight");
      sun.addComponent("light", { type: "directional", color: new pc.Color(1, .91, .78), intensity: 1.65 });
      sun.setEulerAngles(42, 28, 0);
      app.root.addChild(sun);
      const fill = new pc.Entity("Fill light");
      fill.addComponent("light", { type: "directional", color: new pc.Color(.55, .72, 1), intensity: .48 });
      fill.setEulerAngles(150, -120, 0);
      app.root.addChild(fill);

      terrainRoot = new pc.Entity("Terrain");
      effectsRoot = new pc.Entity("Influence zones");
      buildingsRoot = new pc.Entity("City buildings");
      hoverRoot = new pc.Entity("Tile hover");
      app.root.addChild(terrainRoot); app.root.addChild(effectsRoot); app.root.addChild(buildingsRoot); app.root.addChild(hoverRoot);

      const base = createMaterial("base", "#1f3a45");
      addScenePrimitive(terrainRoot, "Terrain base", "box", [0, -.22, 0], [W * CELL + .5, .32, H * CELL + .5], base);
      const landColors = ["#79a96d", "#8ab978", "#72a765", "#95c47d"];
      const landMats = landColors.map((c, i) => createMaterial("land" + i, c));
      const water = createMaterial("water", "#08a9df", { gloss: 92, metalness: .12, emissive: "#075985" });
      const bank = createMaterial("bank", "#d9c17b", { gloss: 55 });
      const road = createMaterial("road", "#394957", { gloss: 48 });
      const lane = createMaterial("lane", "#f5e7a5", { gloss: 30 });
      const trunk = createMaterial("landscape-trunk", "#76543a");
      const leaf = createMaterial("landscape-leaf", "#32834b", { gloss: 42 });
      for (let y = 0; y < H; y++) {
        for (let x = 0; x < W; x++) {
          const river = x === RX[y];
          const tileMat = river ? water : landMats[(x * 3 + y * 5) % landMats.length];
          addScenePrimitive(terrainRoot, `Tile ${x}-${y}`, "box", [gridXToWorld(x), -.015, gridYToWorld(y)], [CELL * .965, .16, CELL * .965], tileMat);
          if (river) {
            addScenePrimitive(terrainRoot, `River bank ${x}-${y}`, "box", [gridXToWorld(x), .006, gridYToWorld(y)], [CELL * .99, .018, CELL * .99], bank);
            addScenePrimitive(terrainRoot, `River water ${x}-${y}`, "box", [gridXToWorld(x), .03, gridYToWorld(y)], [CELL * .86, .026, CELL * .86], water);
          }
        }
      }
      addRoadNetwork(landMats, road, lane);
      addLandscapeTrees(leaf, trunk);
      hoverTile = addScenePrimitive(hoverRoot, "Hover tile", "box", [0, .105, 0], [CELL * .88, .025, CELL * .88], createMaterial("hover", "#7dd3fc", { opacity: .38, emissive: "#0c4a6e" }));
      hoverTile.enabled = false;
      window.addEventListener("resize", () => {
        app.resizeCanvas();
        updateBuildingMarkers();
      });
      app.start();
      renderCityScene();
      // Keep native pointer events for pointer capture and unmodified map coordinates.
      canvas.addEventListener("pointerdown", handleMapPointerDown);
      canvas.addEventListener("pointermove", handleMapPointerMove);
      canvas.addEventListener("pointerup", handleMapPointerUp);
      canvas.addEventListener("pointercancel", event => {
        if (dragState?.pointerId === event.pointerId) dragState = null;
      });
      canvas.addEventListener("pointerleave", () => { if (!dragState) updateHoveredGridCell(null); });
      canvas.addEventListener("wheel", event => {
        event.preventDefault(); zoom = Math.max(6.4, Math.min(21, zoom + Math.sign(event.deltaY) * .75)); updateCameraPose(); scheduleProgressSave(500);
      }, { passive: false });
      $("#camera-reset").on("click", () => { yaw = 0; pitch = DEFAULT_MAP_PITCH; zoom = defaultMapZoom(); cameraTargetX = cameraTargetZ = 0; updateCameraPose(); scheduleProgressSave(); });
      $("#map-mode").on("click", () => { mapMode = mapMode === "pan" ? "rotate" : "pan"; renderMapMode(); scheduleProgressSave(); });
      $("#zoom-in").on("click", () => { zoom = Math.max(6.4, zoom - .8); updateCameraPose(); scheduleProgressSave(); });
      $("#zoom-out").on("click", () => { zoom = Math.min(21, zoom + .8); updateCameraPose(); scheduleProgressSave(); });
    }

    function mapPoint(clientX, clientY) {
      if (!cameraEntity?.camera) return null;
      const rect = canvas.getBoundingClientRect();
      const px = clientX - rect.left;
      const py = clientY - rect.top;
      const near = cameraEntity.camera.screenToWorld(px, py, cameraEntity.camera.nearClip);
      const far = cameraEntity.camera.screenToWorld(px, py, cameraEntity.camera.farClip);
      const dy = far.y - near.y;
      if (Math.abs(dy) < .0001) return null;
      const t = (.11 - near.y) / dy;
      if (t < 0) return null;
      return { x: near.x + (far.x - near.x) * t, z: near.z + (far.z - near.z) * t };
    }

    function pickGridCellFromPointer(event) {
      const hit = mapPoint(event.clientX, event.clientY);
      if (!hit) return null;
      const hitX = hit.x, hitZ = hit.z;
      const x = Math.floor(hitX / CELL + W / 2);
      const y = Math.floor(hitZ / CELL + H / 2);
      return x >= 0 && x < W && y >= 0 && y < H ? [x, y] : null;
    }

    function handleMapPointerDown(event) {
      if (event.button !== undefined && event.button !== 0) return;
      if (dragState || !event.isPrimary) {
        if (dragState) dragState.moved = true;
        return;
      }
      dragState = { pointerId: event.pointerId, x: event.clientX, y: event.clientY, lastX: event.clientX, lastY: event.clientY, moved: false, tile: pickGridCellFromPointer(event) };
      canvas.setPointerCapture?.(event.pointerId);
    }
    function handleMapPointerMove(event) {
      if (dragState && event.pointerId === dragState.pointerId && event.buttons) {
        const dx = event.clientX - dragState.lastX, dy = event.clientY - dragState.lastY;
        if (Math.hypot(event.clientX - dragState.x, event.clientY - dragState.y) > (event.pointerType === "touch" ? 10 : 4)) dragState.moved = true;
        if (dragState.moved) {
          if (mapMode === "pan") {
            const previous = mapPoint(dragState.lastX, dragState.lastY);
            const current = mapPoint(event.clientX, event.clientY);
            if (previous && current) {
              cameraTargetX = Math.max(-W * CELL / 2, Math.min(W * CELL / 2, cameraTargetX + previous.x - current.x));
              cameraTargetZ = Math.max(-H * CELL / 2, Math.min(H * CELL / 2, cameraTargetZ + previous.z - current.z));
            }
          } else {
            yaw -= dx * .008;
            pitch = Math.max(MIN_MAP_PITCH, Math.min(1.34, pitch + dy * .006));
          }
          updateCameraPose();
        }
        dragState.lastX = event.clientX; dragState.lastY = event.clientY;
      } else {
        const marker = buildingMarkers.find(item =>
          Number.isFinite(item.screenX) && Number.isFinite(item.screenY) &&
          Math.abs(event.clientX - item.screenX) <= 22 &&
          Math.abs(event.clientY - item.screenY) <= 22
        );
        const tile = marker ? [marker.x, marker.y] : pickGridCellFromPointer(event);
        if (!isSameGridCell(tile, hovered)) updateHoveredGridCell(tile);
      }
    }
    function handleMapPointerUp(event) {
      if (!dragState || event.pointerId !== dragState.pointerId) return;
      const state = dragState; dragState = null;
      if (state.moved) scheduleProgressSave();
      if (!state.moved && !run) {
        const tile = pickGridCellFromPointer(event) || state.tile;
        if (tile) handleTilePlacement(tile[0], tile[1]);
      }
    }
    function isSameGridCell(a, b) { return (!a && !b) || (!!a && !!b && a[0] === b[0] && a[1] === b[1]); }
    function updateHoveredGridCell(tile) {
      hovered = tile;
      if (!hoverTile) return;
      hoverTile.enabled = !!tile && !run;
      if (tile) hoverTile.setPosition(gridXToWorld(tile[0]), .105, gridYToWorld(tile[1]));
      const hoveredKey = tile ? `${tile[0]},${tile[1]}` : "";
      buildingMarkers.forEach(marker =>
        marker.element.classList.toggle("is-hovered", marker.key === hoveredKey)
      );
    }

    function addBuildingInfluenceZone(x, y, type) {
      const color = type === "factory" ? "#f97316" : "#22c55e";
      const mat = createMaterial(`zone-${type}`, color, {
        opacity: .28,
        emissive: type === "factory" ? "#9a3412" : "#166534"
      });
      const left = Math.max(-W * CELL / 2, gridXToWorld(x) - 2.5 * CELL), right = Math.min(W * CELL / 2, gridXToWorld(x) + 2.5 * CELL);
      const top = Math.max(-H * CELL / 2, gridYToWorld(y) - 2.5 * CELL), bottom = Math.min(H * CELL / 2, gridYToWorld(y) + 2.5 * CELL);
      addScenePrimitive(effectsRoot, `${type} influence`, "box", [(left + right) / 2, .1, (top + bottom) / 2], [right - left, .025, bottom - top], mat);
    }

    function createBuildingModel(x, y, type) {
      const group = new pc.Entity(`${type} ${x}-${y}`);
      buildingsRoot.addChild(group);
      group.setPosition(gridXToWorld(x), .09, gridYToWorld(y));
      const stone = createMaterial("stone", "#e6e8e4"), dark = createMaterial("dark", "#334155"), roof = createMaterial("roof", "#b4533c"), wood = createMaterial("wood", "#9a6b43"), glass = createMaterial("glass", "#8dd3e8", { metalness: .18, gloss: 85 }), leaf = createMaterial("leaf", "#2f855a"), trunk = createMaterial("trunk", "#76543a"), white = createMaterial("white", "#f8fafc"), red = createMaterial("red", "#dc5151"), gold = createMaterial("gold", "#e7b94f"), blue = createMaterial("blue", "#3478b9");
      if (type === "home") {
        addScenePrimitive(group, "House body", "box", [0, .36, 0], [.68, .65, .62], stone);
        addScenePrimitive(group, "Roof", "cone", [0, .83, 0], [.92, .5, .86], roof, [0, 45, 0]);
        addScenePrimitive(group, "Front door", "box", [.12, .23, .316], [.15, .36, .035], wood);
        addScenePrimitive(group, "Window A", "box", [-.2, .49, .322], [.16, .16, .035], glass);
        addScenePrimitive(group, "Window LESSONS", "box", [.37, .49, .322], [.12, .16, .035], glass);
      } else if (type === "factory") {
        addBuildingInfluenceZone(x, y, type);
        addScenePrimitive(group, "Factory hall", "box", [0, .43, 0], [.9, .78, .82], stone);
        addScenePrimitive(group, "Factory roof", "box", [0, .86, 0], [.98, .12, .9], dark);
        addScenePrimitive(group, "Chimney", "cylinder", [.28, 1.22, -.2], [.19, .78, .19], roof);
        addScenePrimitive(group, "Chimney cap", "cylinder", [.28, 1.63, -.2], [.24, .1, .24], dark);
        for (let i = 0; i < 3; i++) addScenePrimitive(group, `Factory window ${i}`, "box", [-.28 + i * .27, .48, .416], [.13, .16, .025], glass);
      } else if (type === "market") {
        addBuildingInfluenceZone(x, y, type);
        addScenePrimitive(group, "Market base", "box", [0, .32, 0], [.86, .58, .76], gold);
        addScenePrimitive(group, "Market canopy", "box", [0, .7, 0], [1, .16, .9], roof);
        for (let i = -2; i <= 2; i++) addScenePrimitive(group, `Canopy stripe ${i}`, "box", [i * .17, .71, .02], [.055, .17, .92], i % 2 ? white : red);
        addScenePrimitive(group, "Counter", "box", [0, .19, .4], [.78, .2, .12], wood);
      } else if (type === "bridge") {
        addScenePrimitive(group, "Bridge deck", "box", [0, .14, 0], [1.38, .15, .55], wood);
        for (let i = -2; i <= 2; i++) addScenePrimitive(group, `Bridge plank ${i}`, "box", [i * .25, .225, 0], [.035, .025, .57], gold);
        for (const z of [-.25, .25]) {
          addScenePrimitive(group, "Bridge rail", "box", [0, .37, z], [1.36, .07, .055], dark);
          for (let i = -2; i <= 2; i++) addScenePrimitive(group, "Bridge post", "box", [i * .31, .29, z], [.055, .26, .07], wood);
        }
      } else if (type === "park") {
        addBuildingInfluenceZone(x, y, type);
        addScenePrimitive(group, "Park lawn", "box", [0, .035, 0], [.98, .055, .98], createMaterial("park-grass", "#54a66f"));
        for (const [tx, tz] of [[-.25, -.18], [.25, .16], [-.12, .3]]) {
          addScenePrimitive(group, "Tree trunk", "cylinder", [tx, .31, tz], [.09, .55, .09], trunk);
          addScenePrimitive(group, "Tree crown", "sphere", [tx, .7, tz], [.48, .54, .48], leaf);
        }
        addScenePrimitive(group, "Park path", "box", [.27, .075, -.2], [.16, .035, .8], createMaterial("path", "#d7c9a6"), [0, 0, 22]);
      } else if (type === "clinic") {
        addScenePrimitive(group, "Clinic building", "box", [0, .4, 0], [.9, .72, .8], white);
        addScenePrimitive(group, "Clinic roof", "box", [0, .79, 0], [.98, .12, .88], blue);
        addScenePrimitive(group, "Clinic cross vertical", "box", [0, .53, .412], [.13, .43, .035], red);
        addScenePrimitive(group, "Clinic cross horizontal", "box", [0, .56, .414], [.36, .12, .04], red);
        addScenePrimitive(group, "Clinic window", "box", [.28, .35, .414], [.2, .18, .03], glass);
      } else if (type === "hall") {
        addScenePrimitive(group, "Hall base", "box", [0, .37, 0], [.95, .68, .82], stone);
        addScenePrimitive(group, "Hall roof", "box", [0, .75, 0], [1.02, .13, .9], roof);
        addScenePrimitive(group, "Hall dome", "sphere", [0, .91, -.04], [.44, .36, .44], gold);
        addScenePrimitive(group, "Hall entry", "box", [0, .25, .42], [.25, .45, .045], wood);
        addScenePrimitive(group, "Hall window left", "box", [-.29, .48, .42], [.15, .2, .035], glass);
        addScenePrimitive(group, "Hall window right", "box", [.29, .48, .42], [.15, .2, .035], glass);
      } else if (type === "school") {
        addScenePrimitive(group, "School body", "box", [0, .4, 0], [.98, .76, .82], gold);
        addScenePrimitive(group, "School roof", "box", [0, .82, 0], [1.08, .15, .92], blue);
        addScenePrimitive(group, "School entrance", "box", [0, .24, .42], [.22, .43, .04], wood);
        for (let i = -1; i <= 1; i++) addScenePrimitive(group, "School window", "box", [i * .28, .52, .42], [.16, .17, .035], glass);
        addScenePrimitive(group, "Flag pole", "cylinder", [.39, 1.1, -.12], [.045, .72, .045], dark);
        addScenePrimitive(group, "School flag", "box", [.52, 1.36, -.12], [.26, .16, .035], red);
      } else {
        const colors = {
          housing: "#b4533c", local_business: "#d49a24", industry_logistics: "#64748b",
          transport_networks: "#2563eb", public_transit: "#0891b2", green_space: "#2f855a",
          healthcare: "#dc5151", education: "#3478b9", community_services: "#0d9488",
          culture_recreation: "#8b5cf6", water_supply: "#0284c7", sanitation_waste: "#65a30d",
          energy_utilities: "#ca8a04", emergency_response: "#ea580c", public_safety: "#dc2626",
          food_systems: "#65a30d", flood_protection: "#0e7490", climate_adaptation: "#059669",
          digital_connectivity: "#4f46e5", civic_governance: "#475569"
        };
        const color = colors[BUILDING_DEFINITIONS[type].category] || "#64748b";
        const accent = createMaterial(`catalog-${BUILDING_DEFINITIONS[type].category}`, color);
        addScenePrimitive(group, "Building body", "box", [0, .4, 0], [.86, .75, .8], stone);
        addScenePrimitive(group, "Building roof", "box", [0, .81, 0], [.96, .12, .9], accent);
        addScenePrimitive(group, "Building entrance", "box", [0, .22, .41], [.2, .4, .035], wood);
        for (const x of [-.25, .25]) addScenePrimitive(group, "Building window", "box", [x, .5, .41], [.16, .18, .035], glass);
      }
    }

    function updateBuildingMarkers() {
      if (!cameraEntity?.camera || !buildingMarkersRoot || !buildingMarkers.length) return;
      const canvasRect = canvas.getBoundingClientRect();
      const stageRect = buildingMarkersRoot.getBoundingClientRect();
      buildingMarkers.forEach(marker => {
        const screen = cameraEntity.camera.worldToScreen(new pc.Vec3(
          gridXToWorld(marker.x),
          1.8,
          gridYToWorld(marker.y)
        ));
        const left = screen.x + canvasRect.left - stageRect.left;
        const top = screen.y + canvasRect.top - stageRect.top;
        const visible = Number.isFinite(left) && Number.isFinite(top) &&
          left >= -36 && left <= stageRect.width + 36 &&
          top >= -36 && top <= stageRect.height + 36;
        marker.element.hidden = !visible;
        if (visible) {
          marker.screenX = canvasRect.left + screen.x;
          marker.screenY = canvasRect.top + screen.y;
          marker.element.style.left = `${left}px`;
          marker.element.style.top = `${top}px`;
        } else {
          marker.screenX = marker.screenY = Number.NaN;
        }
      });
    }

    function renderCityScene() {
      if (!app || !buildingsRoot) return;
      clearEntityChildren(effectsRoot); clearEntityChildren(buildingsRoot);
      buildingMarkersRoot?.replaceChildren();
      buildingMarkers = [];
      for (const key of Object.keys(map)) {
        const [x, y] = key.split(",").map(Number), type = map[key];
        createBuildingModel(x, y, type);
        const definition = BUILDING_DEFINITIONS[type];
        if (definition && buildingMarkersRoot) {
          const marker = document.createElement("span");
          marker.className = "city-building-marker";
          marker.title = definition.name;
          marker.setAttribute("aria-hidden", "true");
          marker.dataset.tile = key;
          const icon = document.createElement("span");
          icon.className = "city-building-marker-icon";
          icon.textContent = definition.icon;
          const label = document.createElement("span");
          label.className = "city-building-marker-label";
          label.textContent = definition.name;
          marker.append(icon, label);
          buildingMarkersRoot.append(marker);
          buildingMarkers.push({ key, x, y, element: marker });
        }
      }
      if (hovered) updateHoveredGridCell(hovered);
      updateBuildingMarkers();
    }

    // ── Analytics event envelope ─────────────────────────────────────────────
    function trackEvent(eventName, properties = {}) {
      const event = analytics.track(eventName, properties);
      // The console logger is always active in development. Optional host persistence
      // remains consent-gated and receives the exact same event envelope.
      if (cons && DB && UID) {
        analyticsQueue.push(event);
        if (analyticsQueue.length > 500) analyticsQueue.shift();
        analyticsDirty = true;
      }
      return event;
    }

    function flushAnalyticsQueue() {
      if (!analyticsDirty || !DB || !UID || !cons || !analyticsQueue.length) return;
      analyticsDirty = false;
      const events = analyticsQueue.splice(0, analyticsQueue.length);
      const batchId = `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
      DB.doc(`ev/${UID}/s/${analytics.sessionId}/batches/${batchId}`).set({
        uid: UID,
        sid: analytics.sessionId,
        events
      }).catch(error => {
        console.warn("Analytics persistence failed; retaining events for retry.", error);
        analyticsQueue.unshift(...events);
        analyticsDirty = true;
      });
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
        trackEvent("city_metrics_changed", getCitySnapshot(metrics));
      } catch (error) {
        console.error("City metrics request failed:", error);
        setStatusMessage(translate("contentLoadFailed", { error: error.message }));
      }
    }

    function recordCityEditAfterSimulation() {
      if (!hasCompletedSimulation) return;
      cityChangesSinceRun += 1;
      trackEvent("city_edited_after_run", { changes_count: cityChangesSinceRun });
    }

    function closeCurrentBook() {
      if (cur < 0 || currentBookOpenedAt === null) return;
      trackEvent("book_closed", {
        book_id: cur,
        dwell_s: Math.max(0, Math.round((Date.now() - currentBookOpenedAt) / 1000))
      });
      currentBookOpenedAt = null;
    }

    // ── City model ────────────────────────────────────────────────────────────
    function cityInput() {
      return {
        placements: Object.entries(map).map(([key, type]) => {
          const [x, y] = key.split(",").map(Number);
          return { x, y, type };
        }),
        mastery: Object.fromEntries(Object.entries(done).map(([index, score]) => [LESSONS[index].id, score]))
      };
    }

    function gameSnapshot() {
      const input = cityInput();
      return {
        schemaVersion: 1, catalogVersion: CATALOG_VERSION,
        placements: input.placements, mastery: input.mastery, energy,
        notes: notes.map(note => ({ lessonId: note.lessonId, x: note.x })),
        drafts: { ...noteDrafts }, selectedBuilding: sel,
        currentLesson: cur < 0 ? null : LESSONS[cur].id,
        quiz: tq ? { lessonId: LESSONS[tq.b].id, question: tq.i, points: tq.pts,
          locked: !!tq.lock, selectedOption: tq.selectedOptionIndex ?? null } : null,
        quizResult: quizResult ? { lessonId: LESSONS[quizResult.bookId].id,
          score: quizResult.score, unlockedBuildings: quizResult.unlockedBuildings } : null,
        lessonLevel, lessonPage, buildingCategory, lastRunId,
        camera: { zoom, yaw, pitch, targetX: cameraTargetX, targetZ: cameraTargetZ, mode: mapMode },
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
      return progressTabId && progressOwner ? `eudapolis.progress.${progressOwner}.${progressTabId}` : null;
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
      if (!Number.isInteger(x) || !Number.isInteger(y) || x < 0 || x >= W || y < 0 || y >= H ||
          (x === RX[y]) !== (type === "bridge")) {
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
      const nextMap = {};
      state.placements.forEach(item => {
        if (!BUILDING_DEFINITIONS[item.type]) throw new Error(`Unknown building: ${item.type}`);
        validateStoredPlacement(item.x, item.y, item.type);
        const key = `${item.x},${item.y}`;
        if (Object.hasOwn(nextMap, key)) throw new Error("Saved city contains overlapping buildings.");
        nextMap[key] = item.type;
      });
      if (state.camera && (!Number.isFinite(state.camera.targetX) || !Number.isFinite(state.camera.targetZ) ||
          Math.abs(state.camera.targetX) > W * CELL / 2 || Math.abs(state.camera.targetZ) > H * CELL / 2)) {
        throw new Error("Saved camera position is outside the configured grid.");
      }
      state.notes.forEach(note => indexOf(note.lessonId));
      Object.keys(state.drafts).forEach(indexOf);
      if (state.selectedBuilding !== "erase" && !BUILDING_DEFINITIONS[state.selectedBuilding]) {
        throw new Error(`Unknown building: ${state.selectedBuilding}`);
      }
      const nextCur = state.currentLesson ? indexOf(state.currentLesson) : -1;
      let nextQuiz = null;
      if (state.quiz) {
        const index = indexOf(state.quiz.lessonId), question = LESSONS[index].questions[state.quiz.question];
        if (!question || (state.quiz.locked && !question.options[state.quiz.selectedOption])) {
          throw new Error("Invalid saved quiz");
        }
        nextQuiz = { b: index, i: state.quiz.question, pts: state.quiz.points,
          lock: state.quiz.locked ? 1 : 0, selectedOptionIndex: state.quiz.selectedOption };
      }
      const nextResult = state.quizResult ? {
        bookId: indexOf(state.quizResult.lessonId), score: state.quizResult.score,
        unlockedBuildings: state.quizResult.unlockedBuildings
      } : null;
      if (nextResult && nextResult.unlockedBuildings.some(type => !BUILDING_DEFINITIONS[type])) {
        throw new Error("Invalid saved quiz result");
      }
      map = nextMap; energy = state.energy; done = nextDone; notes = state.notes;
      noteDrafts = state.drafts; sel = state.selectedBuilding; cur = nextCur; tq = nextQuiz; quizResult = nextResult;
      previousBuilding = sel === "erase" ? "home" : sel;
      visitedBooks.clear();
      notes.forEach(note => { visitedBooks.add(indexOf(note.lessonId)); });
      Object.keys(done).forEach(key => visitedBooks.add(Number(key)));
      lessonLevel = state.lessonLevel; lessonPage = state.lessonPage; buildingCategory = state.buildingCategory;
      if (state.camera) {
        ({ zoom, yaw, pitch, targetX: cameraTargetX, targetZ: cameraTargetZ, mode: mapMode } = state.camera);
        pitch = Math.max(MIN_MAP_PITCH, Math.min(1.34, pitch));
      } else {
        zoom = defaultMapZoom(); yaw = 0; pitch = DEFAULT_MAP_PITCH; cameraTargetX = cameraTargetZ = 0;
        mapMode = matchMedia("(max-width: 767px)").matches ? "pan" : "rotate";
      }
      updateCameraPose();
      renderMapMode();
      lastRunId = state.lastRunId; previousSimulationScore = state.previousSimulationScore;
      cityChangesSinceRun = state.cityChangesSinceRun; simulationAttemptCount = state.simulationAttemptCount;
      currentQuizStartedAt = currentQuestionStartedAt = Date.now();
      stress = collapsed = 0; TL = []; simulationSummary = null; hasCompletedSimulation = false;
      $("#lesson-level").val(lessonLevel);
      $("#rd, #rd-empty").prop("hidden", true);
      if (tq) { $("#rd").prop("hidden", false); renderQuizQuestion(false); }
      else if (quizResult) { $("#rd").prop("hidden", false); renderQuizResult(); }
      else if (cur >= 0) renderLessonContent(cur, false);
      else $("#rd-empty").prop("hidden", false);
      $("#sm").prop("hidden", true);
      $("#simulation-results-open").prop("hidden", true);
      setSimulationStatus("");
      lastMetricsRequest = "";
    }

    async function readServerProgress() {
      const response = await fetch("/api/game-state", { cache: "no-store" });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      return response.json();
    }

    async function restoreLastRun() {
      if (!lastRunId) return;
      const result = await historyJSON(`/api/simulation/runs/${encodeURIComponent(lastRunId)}`);
      if (!result.timeline?.length || !result.summary) throw new Error("Invalid saved simulation");
      TL = result.timeline; simulationSummary = result.summary; hasCompletedSimulation = true;
      const last = TL[TL.length - 1];
      collapsed = last.dead; stress = (100 - last.R) / 100;
      previousSimulationScore = result.summary.score;
      $("#sm").prop("hidden", false);
      drawSimulationChart(TL.length);
      renderSimulationLog();
      renderSimulationSummary();
      $("#simulation-results-open").prop("hidden", false);
    }

    async function loadGameProgress({ ignoreShadow = false } = {}) {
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
      if (state) applyGameSnapshot(state);
      else {
        applyGameSnapshot({
          schemaVersion: 1, catalogVersion: CATALOG_VERSION, placements: [], mastery: {}, energy: 6,
          notes: [], drafts: {}, selectedBuilding: "home", currentLesson: null, quiz: null, quizResult: null,
          lessonLevel: "easy", lessonPage: 0, buildingCategory: "housing", lastRunId: null,
          camera: null,
          previousSimulationScore: null, cityChangesSinceRun: 0, simulationAttemptCount: 0
        });
        progressSaved = stateFingerprint(gameSnapshot());
      }
      if (appInitialized) {
        renderCityScene();
        renderInterface();
        await restoreLastRun();
      }
      progressReady = true;
      if (progressConflict) progressStatus("progressConflict", {}, { conflict: true });
      else if (shadow && stateFingerprint(gameSnapshot()) !== progressSaved) scheduleProgressSave();
      else if (!hadSavedProgress) progressStatus(progressStorageAvailable ? "progressFresh" : "progressLocalUnavailable");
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
          method: "PUT", headers: { "Content-Type": "application/json" }, body,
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

    async function postCity(endpoint, input = cityInput()) {
      const response = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(input)
      });
      if (!response.ok) {
        const payload = await response.json();
        throw new Error(typeof payload.detail === "string" ? payload.detail : `Request failed (${response.status})`);
      }
      return response.json();
    }

    const requestCityMetrics = input => postCity("/api/simulation/metrics", input);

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

    const countBuildings = type => Object.values(map).filter(value => value === type).length;
    const countResidences = () => Object.values(map).filter(type => BUILDING_DEFINITIONS[type].residentMultiplier > 0).length;

    function handleTilePlacement(x, y) {
      if (run || !progressReady) return;
      stress = collapsed = 0;
      const tileKey = `${x},${y}`;
      const isRiverTile = x === RX[y];

      if (sel === "erase") {
        const existingType = map[tileKey];
        if (!existingType) return setStatusMessage(translate("noBuildingHere"));
        const refund = Math.floor(BUILDING_DEFINITIONS[existingType].cost / 2);
        energy += refund;
        delete map[tileKey];
        trackEvent("energy_refunded", { amount: refund, building: existingType });
        trackEvent("building_removed", { type: existingType, x, y, refund });
        setStatusMessage(translate("buildingRemoved", {
          building: BUILDING_DEFINITIONS[existingType].name,
          energy: refund
        }));
        recordCityEditAfterSimulation();
        renderCityScene();
        renderInterface();
        trackCityMetricsChanged();
        return;
      }

      if (map[tileKey]) {
        trackEvent("placement_rejected", { reason: "tile_taken" });
        return setStatusMessage(translate("tileOccupied"));
      }
      if (isRoadTile(x, y)) {
        trackEvent("placement_rejected", { reason: "road_reserved" });
        if (typeof roadTileNotification !== "undefined" && roadTileNotification) {
          roadTileNotification.show(translate("roadTile"), translate("roadTileTitle"));
        }
        return setStatusMessage(translate("roadTile"));
      }
      if (isRiverTile !== (sel === "bridge")) {
        trackEvent("placement_rejected", { reason: "wrong_terrain" });
        return setStatusMessage(translate("terrainMismatch"));
      }
      const { name: buildingName, cost } = BUILDING_DEFINITIONS[sel];
      if (energy < cost) {
        trackEvent("energy_insufficient", { building: sel, balance: energy });
        trackEvent("placement_rejected", { reason: "no_energy" });
        if (typeof roadTileNotification !== "undefined" && roadTileNotification) {
          roadTileNotification.show(
            translate("notEnoughEnergy", { building: buildingName }),
            translate("notEnoughEnergyTitle")
          );
        }
        return setStatusMessage(translate("notEnoughEnergy", { building: buildingName }));
      }

      const masteryMultiplier = getBuildingMasteryMultiplier(sel);
      energy -= cost;
      map[tileKey] = sel;
      trackEvent("energy_spent", { amount: cost, building: sel });
      trackEvent("building_placed", { type: sel, x, y, cost, mastery_multiplier: masteryMultiplier });
      setStatusMessage(translate("buildingPlaced", { building: buildingName }));
      recordCityEditAfterSimulation();
      renderCityScene();
      renderInterface();
      trackCityMetricsChanged();
    }

    // ── Learning, assessment and interface ───────────────────────────────────
    function renderCityStats() {
      const metrics = cityMetrics;
      const stats = [
        [translate("wellbeing"), metrics?.wb, "#14b8a6"],
        [translate("wealth"), metrics?.we, "#f59e0b"],
        [translate("happiness"), metrics?.ha, "#ec4899"]
      ];
      $("#st").html(stats.map(([name, value, color]) =>
        `<div class="min-w-0"><div class="flex items-center justify-between gap-2 text-[11px]"><span class="truncate font-semibold text-slate-600">${escapeHTML(name)}</span><b class="text-slate-900">${value ?? "—"}</b></div><div class="stat-track"><i style="width:${value == null ? 0 : Math.max(2, value)}%;background:${color}"></i></div></div>`
      ).join("") + `<div class="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2 text-[11px]"><span class="font-semibold text-slate-500">${escapeHTML(translate("population"))}</span><b class="text-slate-900">${metrics ? metrics.pop.toLocaleString() : "—"}</b></div>`);
    }

    function lessonUnlockMarkup(lessonIndex) {
      const unlocks = Object.values(BUILDING_DEFINITIONS)
        .filter(building => building.unlockLesson === lessonIndex);
      if (!unlocks.length) {
        return `<span class="lesson-unlock lesson-unlock-none"><i class="bi bi-lightning-charge" aria-hidden="true"></i>${escapeHTML(translate("lessonEnergyOnly"))}</span>`;
      }
      const completedScore = done[lessonIndex];
      const passed = completedScore != null && completedScore >= 3;
      const failed = completedScore != null && !passed;
      const stateLabel = translate(passed ? "lessonUnlockEarned" : failed ? "lessonUnlockMissed" : "lessonUnlockPass");
      const buildingMarkup = unlocks.map(building =>
        `<span class="lesson-unlock-building"><span class="lesson-unlock-building-icon" aria-hidden="true">${escapeHTML(building.icon)}</span><span>${escapeHTML(building.name)}</span></span>`
      ).join("");
      return `<span class="lesson-unlock${passed ? " lesson-unlock-earned" : failed ? " lesson-unlock-missed" : ""}"><span class="lesson-unlock-heading"><i class="bi ${passed ? "bi-unlock-fill" : "bi-lock"}" aria-hidden="true"></i><span>${escapeHTML(stateLabel)}</span></span><span class="lesson-unlock-buildings">${buildingMarkup}</span></span>`;
    }

    function renderInterface() {
      renderCityStats();
      refreshCityMetrics();
      $("#en").text(energy);
      $("#energy-card").toggleClass("energy-card-low", energy < 2);
      const homes = countResidences();
      $("#gd").text(!Object.keys(done).length
        ? translate("stepStart")
        : !homes ? translate("stepPlaceHome")
          : energy < 2 ? translate("lowEnergy")
            : translate("keepBuilding"));
      renderBuildingMenu();
      const visibleLessons = LESSONS.map((lesson, index) => ({ lesson, index }))
        .filter(({ lesson }) => lesson.difficulty === lessonLevel);
      const pageCount = Math.max(1, Math.ceil(visibleLessons.length / LESSON_PAGE_SIZE));
      lessonPage = Math.min(lessonPage, pageCount - 1);
      $("#bk").html(
        visibleLessons.slice(lessonPage * LESSON_PAGE_SIZE, (lessonPage + 1) * LESSON_PAGE_SIZE).map(({ lesson, index }) =>
          `<button class="ui-btn lesson-card w-full${done[index] != null ? " lesson-completed" : ""}" data-b="${index}"><span class="lesson-card-icon text-base">${done[index] != null ? "✅" : "📖"}</span><span class="min-w-0 flex-1"><span class="block text-xs font-bold">${index + 1}. ${escapeHTML(lesson.title)}</span><span class="block text-[10px] text-slate-400">${escapeHTML(lesson.subject)}${done[index] != null ? ` · ${escapeHTML(translate("score", { score: done[index] }))}` : ""}</span>${lessonUnlockMarkup(index)}</span><i class="bi bi-chevron-right lesson-card-arrow text-xs" aria-hidden="true"></i></button>`
        ).join("")
      );
      $("#lesson-page").text(translate("lessonPage", { page: lessonPage + 1, total: pageCount }));
      $("#lesson-prev").prop("disabled", lessonPage === 0);
      $("#lesson-next").prop("disabled", lessonPage >= pageCount - 1);
      $("#nt").html(notes.length
        ? notes.map(note => {
          const lesson = LESSONS.find(item => item.id === note.lessonId);
          return `<p class="rounded-lg bg-slate-50 p-3 leading-relaxed"><b class="block text-slate-700">${escapeHTML(lesson?.title ?? note.b ?? "")}</b><span class="mt-1 block">${escapeHTML(note.x)}</span></p>`;
        }).join("")
        : escapeHTML(translate("noNotes")));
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
      categoryBadges.replaceChildren(...categoryStats.map(item => {
        const button = document.createElement("button");
        button.type = "button";
        button.className = `building-category-badge${item.category === buildingCategory ? " active" : ""}`;
        button.dataset.c = item.category;
        button.setAttribute("aria-pressed", String(item.category === buildingCategory));
        button.setAttribute("aria-label", `${item.label}: ${item.unlocked}`);
        const icon = document.createElement("i");
        icon.className = `bi ${BUILDING_CATEGORY_ICONS[item.category] || BUILDING_CATEGORY_ICONS.other}`;
        icon.setAttribute("aria-hidden", "true");
        const name = document.createElement("span");
        name.textContent = item.label;
        const count = document.createElement("span");
        count.className = "building-category-badge-count";
        count.textContent = item.unlocked;
        button.append(icon, name, count);
        return button;
      }));
      $("#building-selection").text(translate("buildingSelection", {
        building: sel === "erase" ? translate("removeBuildings") : BUILDING_DEFINITIONS[sel].name
      }));
      const removing = sel === "erase";
      $("#remove-building-mode").attr("aria-pressed", String(removing));
      $("#remove-tool-help").text(translate(removing ? "removeToolActiveHelp" : "removeToolHelp"));
      $("#remove-mode-notice").prop("hidden", !removing);
      renderMapMode();

      const palette = $("#pal")[0];
      const buttons = definitions.filter(([, building]) => categoryForBuilding(building) === buildingCategory)
        .map(([type, building]) => {
          const button = document.createElement("button");
          const icon = document.createElement("span");
          const name = document.createElement("span");
          const detail = document.createElement("span");
          const unlocked = isBuildingUnlocked(type);
          button.className = `ui-btn ${sel === type ? "on" : ""}`;
          button.disabled = !unlocked;
          if (unlocked) {
            button.dataset.t = type;
            button.setAttribute("aria-pressed", String(sel === type));
          } else {
            button.setAttribute("aria-label", translate("buildingLocked", { building: building.name }));
          }
          icon.className = "text-lg";
          icon.textContent = unlocked ? building.icon : "🔒";
          name.className = unlocked ? "text-xs font-bold" : "text-xs font-semibold";
          name.textContent = building.name;
          detail.className = unlocked
            ? "ml-auto rounded-md bg-slate-100 px-1.5 py-0.5 text-[10px] font-bold text-slate-500"
            : "text-[10px] text-slate-400";
          detail.textContent = unlocked ? `⚡ ${building.cost}`
            : building.unlockLesson === -2 ? translate("unlockLessonUnavailable")
              : translate("lessonNumber", { number: building.unlockLesson + 1 });
          button.append(icon, name, detail);
          return button;
        });
      palette.replaceChildren(...buttons);
    }

    function selectBuildingTool(type) {
      if (type === "erase" && sel === "erase") {
        sel = previousBuilding;
        buildingCategory = categoryForBuilding(BUILDING_DEFINITIONS[sel]);
      } else {
        if (type === "erase") previousBuilding = sel;
        else previousBuilding = type;
        sel = type;
      }
      trackEvent("building_selected", { type: sel });
      setStatusMessage(sel === "erase"
        ? translate("eraseMode")
        : translate("selectedBuilding", { building: BUILDING_DEFINITIONS[sel].name }));
      renderInterface();
    }

    function selectPaletteBuilding(type) {
      selectBuildingTool(type);
      if (energy < 2) showLowEnergyGuidance(true);
    }

    function openLessonBook(bookIndex) {
      closeCurrentBook();
      cur = bookIndex;
      tq = null;
      quizResult = null;
      const wasOpenedBefore = visitedBooks.has(bookIndex);
      visitedBooks.add(bookIndex);
      currentBookOpenedAt = Date.now();
      trackEvent("book_opened", {
        book_id: bookIndex,
        subject: LESSONS[bookIndex].subject,
        is_reopen: wasOpenedBefore
      });
      renderLessonContent(bookIndex);
      scheduleProgressSave();
    }

    function renderLessonContent(bookIndex, scroll = true) {
      const lesson = LESSONS[bookIndex];
      $("#rd-empty").prop("hidden", true);
      const lessonPanel = $("#rd")[0];
      lessonPanel.hidden = false;
      lessonPanel.innerHTML = `<div class="mb-2 flex flex-wrap items-center gap-2"><b class="text-sm text-slate-900">${escapeHTML(translate("lessonTitle", { number: bookIndex + 1, title: lesson.title }))}</b><span class="rounded-full bg-blue-50 px-2 py-0.5 text-[10px] font-bold text-blue-700">${escapeHTML(lesson.subject)}</span></div><ul class="lesson-list text-xs">${lesson.facts.map(fact => `<li>${escapeHTML(fact)}</li>`).join("")}</ul><textarea id="ta" class="note-area mt-3" maxlength="5000" placeholder="${escapeHTML(translate("notePlaceholder"))}"></textarea><div class="mt-2 flex flex-wrap gap-2"><button id="sv" class="secondary-btn">${escapeHTML(translate("saveNote"))}</button><button id="tt" class="primary-btn !px-3 !py-2 !text-xs" ${done[bookIndex] == null ? "" : "disabled"}>${escapeHTML(translate(done[bookIndex] != null ? "testCompleted" : "takeTest"))}</button></div><p class="mt-2 text-[11px] text-slate-400" id="hint">${escapeHTML(translate(done[bookIndex] != null ? "alreadyCompleted" : "noteOptional"))}</p>`;
      $("#ta").val(noteDrafts[lesson.id] || "");
      if (scroll) lessonPanel.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }

    function renderQuizQuestion(trackView = true) {
      const lesson = LESSONS[tq.b], question = lesson.questions[tq.i];
      if (trackView) {
        currentQuestionStartedAt = Date.now();
        trackEvent("question_viewed", { book_id: tq.b, q_index: tq.i });
      }
      $("#rd").html(
        `<div class="mb-3 flex items-center justify-between gap-3"><b class="text-sm text-slate-900">${escapeHTML(lesson.title)}</b><span class="rounded-full bg-slate-100 px-2 py-1 text-[10px] font-bold text-slate-500">${escapeHTML(translate("questionProgress", { current: tq.i + 1, total: lesson.questions.length }))}</span></div><p class="mb-3 text-sm font-semibold text-slate-800">${escapeHTML(question.prompt)}</p><div class="grid gap-2" id="ans">${question.options.map((option, optionIndex) => {
          const answerMarker = tq.lock
            ? tq.answerResult && option.id === tq.answerResult.correct_option_id
              ? "✓ "
              : optionIndex === tq.selectedOptionIndex && tq.answerResult ? "✕ " : ""
            : "";
          const selectedClass = tq.lock && tq.answerResult &&
            option.id === tq.answerResult.correct_option_id ? " on" : "";
          return `<button class="ui-btn w-full${selectedClass}" data-a="${optionIndex}" ${tq.lock ? "disabled" : ""}>${answerMarker}${escapeHTML(option.text)}</button>`;
        }).join("")}</div><p id="fb" class="mt-3 text-xs text-slate-600"></p>`
      );
      if (tq.lock && tq.answerResult) renderQuizFeedback();
      else if (tq.lock && !tq.answerPending) void restoreQuizAnswerResult();
    }

    async function requestQuizAnswer(quiz, optionIndex) {
      const lesson = LESSONS[quiz.b], question = lesson.questions[quiz.i];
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
      const question = LESSONS[quiz.b].questions[quiz.i];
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
      trackEvent("answer_selected", {
        book_id: quiz.b,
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
      $("#fb").html(
        `<div class="rounded-xl bg-slate-50 p-3"><b>${escapeHTML(translate(feedbackKey))}.</b> ${escapeHTML(tq.answerResult.feedback)}<div class="mt-3"><button class="primary-btn !px-3 !py-2 !text-xs" data-n="1">${escapeHTML(translate(tq.i + 1 < LESSONS[tq.b].questions.length ? "nextQuestion" : "seeResult"))}</button></div></div>`
      );
    }

    function advanceQuiz() {
      tq.i += 1;
      if (tq.i < LESSONS[tq.b].questions.length) {
        tq.lock = 0;
        renderQuizQuestion();
        scheduleProgressSave();
        return;
      }

      const bookId = tq.b;
      const score = tq.pts;
      const durationSeconds = Math.max(0, (Date.now() - currentQuizStartedAt) / 1000);
      done[bookId] = score;
      energy += score;
      const mastery = score / 6;
      const unlockedBuildings = score >= 3
        ? Object.keys(BUILDING_DEFINITIONS).filter(type => BUILDING_DEFINITIONS[type].unlockLesson === bookId)
        : [];
      trackEvent("energy_earned", { amount: score, source_book: bookId });
      trackEvent("test_completed", {
        book_id: bookId,
        score,
        max_score: 6,
        duration_s: Number(durationSeconds.toFixed(2))
      });
      unlockedBuildings.forEach(building => trackEvent("building_unlocked", {
        building,
        book_id: bookId,
        mastery
      }));

      tq = null;
      $("#language-select").prop("disabled", run);
      quizResult = { bookId, score, unlockedBuildings };
      renderQuizResult();
      renderInterface();
    }

    function renderQuizResult() {
      if (!quizResult) return;
      const { score, unlockedBuildings } = quizResult;
      const unlockedText = unlockedBuildings.length
        ? translate("unlockedBuildings", { buildings: unlockedBuildings.map(type => `${BUILDING_DEFINITIONS[type].icon} ${BUILDING_DEFINITIONS[type].name}`).join(", ") })
        : translate(score < 3 ? "needThreePoints" : "noBuildingsUnlocked");
      $("#rd").html(
        `<div class="rounded-xl bg-emerald-50 p-4"><b class="text-base text-emerald-900">${escapeHTML(translate("result", { score }))}</b><p class="mt-1 text-xs text-emerald-800">${escapeHTML(translate("energyEarned", { score }))}</p><p class="mt-2 text-xs text-slate-600">${escapeHTML(unlockedText)}</p></div>`
      );
    }

    function handleGameAction(event) {
      const button = event.target.closest("button");
      if (!button || run || !progressReady) return;
      const data = button.dataset;
      if (data.b != null) {
        openLessonBook(Number(data.b));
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
          $("#hint").text(translate("noteSaved"));
        }
        trackEvent("note_saved", { book_id: cur, char_count: value.length, note_count: notes.length });
        renderInterface();
      } else if (button.id === "tt") {
        if (cur < 0 || done[cur] != null) return;
        quizAttemptCounts[cur] = (quizAttemptCounts[cur] || 0) + 1;
        analytics.setAttemptNo(quizAttemptCounts[cur]);
        currentQuizStartedAt = Date.now();
        trackEvent("test_started", { book_id: cur, notes_count: notes.filter(note => note.lessonId === LESSONS[cur].id).length });
        quizResult = null;
        tq = { b: cur, i: 0, pts: 0, lock: 0 };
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
          for (const state of chart.$simulationTimeline ?? []) {
            if (!state.eventType) continue;
            const start = scales.x.getPixelForValue(Math.max(0, state.yr - 5));
            const end = scales.x.getPixelForValue(Math.min(100, state.yr + 5));
            ctx.fillStyle = "rgba(244, 63, 94, 0.08)";
            ctx.fillRect(start, chartArea.top, end - start, chartArea.bottom - chartArea.top);
          }

          const goalY = scales.y.getPixelForValue(70);
          ctx.beginPath();
          ctx.setLineDash([4, 3]);
          ctx.strokeStyle = "#6478ff";
          ctx.lineWidth = 1;
          ctx.moveTo(chartArea.left, goalY);
          ctx.lineTo(chartArea.right, goalY);
          ctx.stroke();
          ctx.setLineDash([]);
          ctx.fillStyle = "#334155";
          ctx.font = "600 11px ui-sans-serif, system-ui, sans-serif";
          ctx.textAlign = "right";
          ctx.fillText(translate("chartGoal"), chartArea.right - 4, goalY - 5);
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
            backgroundColor: "#fff",
            titleColor: "#0f172a",
            bodyColor: "#334155",
            borderColor: "#cbd5e1",
            borderWidth: 1,
            padding: 12,
            displayColors: true,
            callbacks: {
              title: items => items.length
                ? translate("simulationYear", { year: items[0].parsed.x })
                : "",
              label: item => `${item.dataset.label}: ${item.parsed.y}`,
              footer: items => {
                const state = timeline.find(item => item.yr === items[0]?.parsed.x);
                return state?.eventType ? getSimulationEventDescription(state) : "";
              }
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

    function openSimulationResults() {
      const dialog = $("#simulation-dialog")[0];
      if (!dialog.open) dialog.showModal();
      if (!$("#sm").prop("hidden")) drawSimulationChart(simulationChartPointCount);
    }

    function getSimulationEventDescription(state) {
      if (state.eventType === "recession") {
        return translate("recession") + translate(state.eventOutcome === "income_loss_from_low_economic_diversity" ? "recessionLow" : "recessionVaried");
      }
      if (state.eventType === "flood") {
        return translate("flood") + translate(state.eventOutcome === "insufficient_clinics_and_green_buffers" ? "floodWeak" : "floodGood");
      }
      if (state.eventType === "unrest") {
        return translate(state.eventOutcome === "unrest_after_low_happiness" ? "unrestLow" : "unrestGood");
      }
      return translate("noMajorShock");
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

    function simulationLogMarkup(timeline, { showHeader = false } = {}) {
      const entries = timeline.map(state => {
        const collapsed = Boolean(state.dead);
        const vulnerableUnrest = state.eventType === "unrest" &&
          state.eventOutcome === "unrest_after_low_happiness";
        const vulnerableFlood = state.eventType === "flood" &&
          state.eventOutcome === "insufficient_clinics_and_green_buffers";
        const appearance = collapsed
          ? {
            icon: "bi-flag-fill",
            iconTone: "bg-rose-50 text-rose-600",
            cardTone: "border-rose-200 bg-rose-50/70",
            yearTone: "text-rose-700"
          }
          : vulnerableUnrest
            ? {
              icon: "bi-cloud-rain-fill",
              iconTone: "bg-rose-50 text-rose-600",
              cardTone: "border-rose-200 bg-rose-50/70",
              yearTone: "text-rose-700"
            }
            : vulnerableFlood
              ? {
                icon: "bi-exclamation-triangle-fill",
                iconTone: "bg-amber-50 text-amber-600",
                cardTone: "border-slate-200 bg-white",
                yearTone: "text-slate-900"
              }
              : {
                icon: "bi-tree-fill",
                iconTone: "bg-emerald-50 text-emerald-600",
                cardTone: "border-slate-200 bg-white",
                yearTone: "text-slate-900"
              };

        return {
          year: translate("simulationYear", { year: state.yr }),
          population: state.pop.toLocaleString(currentLanguage()),
          people: translate("people"),
          eventDescription: collapsed
            ? translate("cityCollapsed")
            : getSimulationEventDescription(state),
          weakestLabel: translate("weakest"),
          weakestMetric: translate(state.w[0]),
          weakestValue: state.w[1],
          collapsed,
          ...appearance,
          metrics: [
            { label: translate("wellbeing"), value: state.wb, icon: "bi-heart", tone: "text-teal-600 bg-teal-50" },
            { label: translate("wealth"), value: state.we, icon: "bi-coin", tone: "text-amber-600 bg-amber-50" },
            { label: translate("happiness"), value: state.ha, icon: "bi-heart-fill", tone: "text-pink-600 bg-pink-50" },
            { label: translate("resilience"), value: state.R, icon: "bi-shield-fill", tone: "text-indigo-600 bg-indigo-50" }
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

    function renderSimulationSummary() {
      if (!TL.length) return;
      const last = TL[TL.length - 1], didCollapse = last.dead;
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
      const adviceKey = { wellbeing: "adviceWellbeing", wealth: "adviceWealth", happiness: "adviceHappiness" }[last.w[0]];
      if (outcome !== "flourishing" && !adviceKey) {
        throw new Error(`Unsupported weakest simulation metric: ${last.w[0]}`);
      }
      if (!Number.isFinite(simulationSummary.score) || simulationSummary.score < 0 || simulationSummary.score > 100) {
        throw new RangeError(`Invalid final simulation score: ${simulationSummary.score}`);
      }
      $("#rs").html(simulationSummaryTemplate({
        ...presentation,
        outcomeLabel: translate(presentation.label),
        headline,
        failedText,
        score: simulationSummary.score,
        scoreLabel: translate("simulationScoreLabel"),
        adviceLabel: translate("simulationNextStep"),
        adviceText: outcome === "flourishing" ? "" : translate(adviceKey),
        adviceHint: outcome === "flourishing" ? "" : translate("simulationAdvice")
      }));
      $("#final-metrics").html(metricMarkup(last));
    }

    async function historyJSON(url) {
      const response = await fetch(url, { cache: "no-store" });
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
        $("#history-detail-content").html(
          `<p class="mt-2 text-sm"><b>${escapeHTML(heading)}</b><br>${escapeHTML(metadata)}</p><div class="simulation-metrics">${metricMarkup(last)}</div><div class="history-detail-log">${simulationLogMarkup(result.timeline)}</div>`
        );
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
      if (!countResidences()) {
        trackEvent("simulation_blocked", { reason: "no_homes" });
        setSimulationStatus(translate("simulationBlocked"));
        return setStatusMessage(translate("simulationBlocked"));
      }
      run = true;
      lockAccountActions(true);
      $("#language-select, #building-category, #history-open, #fin").prop("disabled", true);
      setSimulationStatus(translate("simulationRunning"));
      $("#sm").prop("hidden", true);
      openSimulationResults();
      try {
        const input = cityInput();
        const result = await postCity("/api/simulation/run", input);
        if (!Array.isArray(result.timeline) || !result.timeline.length || !result.summary) throw new Error("Simulation returned no results.");
        TL = result.timeline;
        simulationSummary = result.summary;
        lastRunId = result.run_id;
        simulationAttemptCount += 1;
        analytics.setAttemptNo(simulationAttemptCount);
        trackEvent("simulation_started", {
          city_snapshot: getCitySnapshot(result.initial_metrics),
          energy_left: energy,
          books_completed: Object.keys(done).length,
          rule_id: result.rule_id
        });
        scheduleProgressSave();
      } catch (error) {
        console.error("Simulation failed:", error);
        setSimulationStatus(translate("simulationError", { error: error.message }));
        $("#sm").prop("hidden", !hasCompletedSimulation);
        run = false;
        lockAccountActions(false);
        $("#language-select, #building-category, #history-open, #fin").prop("disabled", false);
        return;
      }
      document.body.classList.add("run");
      $("#sm").prop("hidden", false);
      $("#simulation-results-open").prop("hidden", false);
      $("#ttl").text(translate("cityOverCentury"));
      $("#log, #rs, #final-metrics").html("");
      stress = 0; collapsed = 0;
      drawSimulationChart(0);
      let pointCount = 0;
      const interval = setInterval(() => {
        const state = TL[pointCount++];
        drawSimulationChart(pointCount);
        stress = (100 - state.R) / 100;
        if (state.dead) collapsed = state.dead;
        if (state.eventType) {
          trackEvent("simulation_event_triggered", { event: state.eventType, outcome: state.eventOutcome });
        }
        trackEvent("simulation_decade_completed", {
          year: state.yr,
          wellbeing: state.wb,
          wealth: state.we,
          happiness: state.ha,
          resilience: state.R
        });
        renderSimulationLog(pointCount);
        setSimulationStatus(translate("currentYear", { year: state.yr }));
        if (pointCount >= TL.length) { clearInterval(interval); completeCitySimulation(); }
      }, 750);
    }

    function completeCitySimulation() {
      const last = TL[TL.length - 1], didCollapse = last.dead;
      run = false;
      lockAccountActions(false);
      document.body.classList.remove("run");
      $("#language-select, #building-category, #history-open, #fin").prop("disabled", false);
      setSimulationStatus(translate("simulationSaved"));
      renderSimulationLog();
      renderSimulationSummary();
      const { score, outcome } = simulationSummary;
      trackEvent("simulation_completed", {
        outcome,
        collapse_year: last.dead || null,
        weakest_index: last.w[0],
        final_scores: { wellbeing: last.wb, wealth: last.we, happiness: last.ha, resilience: last.R },
        score
      });
      if (simulationAttemptCount > 1) {
        trackEvent("simulation_rerun", {
          attempt_no: simulationAttemptCount,
          score_delta: previousSimulationScore === null ? null : score - previousSimulationScore
        });
      }
      previousSimulationScore = score;
      hasCompletedSimulation = true;
      cityChangesSinceRun = 0;
      scheduleProgressSave();
      refreshProfile().catch(error => {
        console.error("Profile refresh failed:", error);
        $("#account-status").text(translate("accountFailed", { error: error.message }));
      });
    }

    // ── Optional host persistence and leaderboard bridge ─────────────────────
    function persistPlayerProgress() {
      if (!cons || !DB || !UID) return;
      clearTimeout(saveTimer);
      saveTimer = setTimeout(() => DB.doc(`data/users/${UID}/save`).set({
        catalogVersion: CATALOG_VERSION,
        consent: true,
        done,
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
      done = nextDone; energy = typeof state.energy === "number" ? state.energy : 6;
      map = nextMap; notes = nextNotes;
      notes.forEach(note => {
        const index = LESSONS.findIndex(lesson => lesson.id === note.lessonId);
        visitedBooks.add(index);
      });
      Object.keys(done).forEach(key => visitedBooks.add(Number(key)));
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
        const savedProgress = await DB.doc(`data/users/${UID}/save`).get();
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
          flushAnalyticsQueue();
          persistPlayerProgress();
        });
        renderInterface();
      } catch (error) {
        console.warn("Host account integration unavailable:", error);
        if (currentLocale()) setStatusMessage(translate("progressRestoreFailed", { error: error.message }));
      }
    }

    async function accountRequest(url, options = {}) {
      const response = await fetch(url, { cache: "no-store", ...options });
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
      $("#leaderboard-pagination").prop("hidden", true);
      if (!profileState.authenticated) {
        board.textContent = translate("signInToLeaderboard");
        return;
      }
      board.textContent = translate("accountLoading");
      try {
        const response = await accountRequest(`/api/leaderboard?page=${page}`);
        if (requestId !== leaderboardRequest) return;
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
          const row = document.createElement("p"), rank = document.createElement("span"),
            name = document.createElement("span"), score = document.createElement("strong");
          row.className = `leaderboard-row${player.is_you ? " you" : ""}`;
          rank.className = "leaderboard-rank";
          rank.textContent = String((response.page - 1) * response.page_size + index + 1);
          name.className = "leaderboard-name";
          name.textContent = player.is_you ? `${player.name} (${translate("leaderboardYou")})` : player.name;
          score.className = "leaderboard-score";
          score.textContent = translate("historyScore", { score: player.score });
          row.append(rank, name, score);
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
        if ($("#account-dialog").prop("open") && accountMode === mode) {
          showAccount("profile");
          $("#account-dialog-status").text(translate("accountSuccess"));
        } else {
          $("#account-status").text(translate("accountSuccess"));
        }
        trackEvent("google_login_succeeded", { provider: "google" });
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

    class EudapolisApp {
      constructor() {
        this.$languageSelect = $("#language-select");
        this.sessionEnded = false;
        this.bindEvents();
        this.trackSession();
      }

      bindEvents() {
        const $ageGroup = $("#age-group");
        $ageGroup
          .val(analytics.getAgeGroup())
          .on("change", () => analytics.setAgeGroup($ageGroup.val()));

        $(document).on("click", "button", handleGameAction);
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
        $("#link-google").on("click", () => showAccount("linkGoogle"));
        $("#link-local").on("click", () => showAccount("linkLocal"));
        $("#local-form").on("submit", submitLocalAccount);
        $("#account-close").on("click", () => $("#account-dialog")[0].close());
        $("#error-close").on("click", () => $("#error-dialog")[0].close());
        $("#error-retry").on("click", () => window.location.reload());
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

        this.$languageSelect.on("change", () => this.handleLanguageChange());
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
        $("#game-rules-open").on("click", () => {
          $("#game-rules-dialog")[0].showModal();
          void loadGameRules();
        });
        $("#game-rules-close").on("click", () => $("#game-rules-dialog")[0].close());
        $("#game-rules-dialog").on("close", () => { gameRulesRequest += 1; });
        $("#game-rules-retry").on("click", () => { void loadGameRules(); });
        $("#simulation-results-open").on("click", openSimulationResults);
        $("#simulation-close").on("click", () => $("#simulation-dialog")[0].close());
        $("#log").on("click", "[data-simulation-log-layout]", event => {
          const layout = $(event.currentTarget).attr("data-simulation-log-layout");
          if (!["cards", "timeline"].includes(layout) || layout === simulationLogLayout) return;
          simulationLogLayout = layout;
          renderSimulationLog();
        });
        $("#building-category").on("change", event => {
          buildingCategory = event.currentTarget.value;
          renderBuildingMenu();
          scheduleProgressSave();
        });
        $("#rd").on("input", "#ta", event => {
          if (cur < 0 || !progressReady) return;
          noteDrafts[LESSONS[cur].id] = event.currentTarget.value;
          scheduleProgressSave(500);
        });
        $("#progress-retry").on("click", retryGameProgress);
        $("#progress-download").on("click", downloadProgress);
        $("#progress-use-saved").on("click", useSavedProgress);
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
          renderInterface();
        });
        $("#lesson-prev").on("click", () => {
          lessonPage = Math.max(0, lessonPage - 1);
          renderInterface();
        });
        $("#lesson-next").on("click", () => {
          lessonPage += 1;
          renderInterface();
        });
      }

      trackSession() {
        const sessionTheme = () =>
          document.documentElement.dataset.theme || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
        trackEvent("session_start", { device: analytics.getDevice(), theme: sessionTheme() });

        $(document).on("visibilitychange", () => {
          if (document.hidden) {
            trackEvent("page_hidden", {});
            closeCurrentBook();
            flushAnalyticsQueue();
          } else {
            trackEvent("page_visible", {});
            if (cur >= 0 && currentBookOpenedAt === null) {
              currentBookOpenedAt = Date.now();
              trackEvent("book_opened", { book_id: cur, subject: LESSONS[cur].subject, is_reopen: true });
            }
          }
        });
        $(window).on("pagehide", () => {
          if (this.sessionEnded) return;
          this.sessionEnded = true;
          closeCurrentBook();
          trackEvent("session_end", { duration_s: analytics.getDurationSeconds() });
          flushAnalyticsQueue();
          if (progressReady && !progressPaused) {
            void flushGameProgress().catch(error => console.error("Progress remains unsaved:", error));
          }
        });
        $(window).on("beforeunload", flushAnalyticsQueue);
        window.setInterval(flushAnalyticsQueue, 8000);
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
          const configResponse = await fetch("/api/config", { cache: "no-store" });
          if (!configResponse.ok) throw new Error("Game configuration could not be loaded.");
          const applicationConfig = await configResponse.json();
          configureGrid(applicationConfig.grid);
          if (!window.EUDAPOLIS_AUTH_CONFIG) {
            const authResponse = await fetch("/api/auth/config");
            if (!authResponse.ok) throw new Error("Authentication configuration could not be loaded.");
            GOOGLE_CONFIG = await authResponse.json();
          }
          const profileResponse = await fetch("/api/profile");
          if (!profileResponse.ok) throw new Error("User profile could not be loaded.");
          profileState = await profileResponse.json();
          const languages = await localeService.loadAvailableLanguages();
          let savedLanguage = new URL(window.location.href).searchParams.get("language");
          try {
            savedLanguage ||= localStorage.getItem("eudapolis.language");
          } catch {
            // The URL preference and configured language remain available.
          }
          const preferredLanguage = selectInitialLanguage(languages, savedLanguage, applicationConfig.default_language);
          await loadLanguage(preferredLanguage.code);
          this.$languageSelect.prop("disabled", false);
          await loadGameProgress();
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
          initializePlayCanvasScene();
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
        renderInterface();
        appInitialized = true;
        await initializeHostAccount();
      }
    }

    function configureResponsiveBuildMenuOrder() {
      const mobileLayout = window.matchMedia("(max-width: 767px)");
      const buildMenu = document.getElementById("build-menu-section");
      const citySection = document.getElementById("city-section");
      const cityColumn = citySection?.parentElement;
      const learningGroup = citySection?.nextElementSibling;
      const sidebar = buildMenu?.parentElement;

      if (!buildMenu || !cityColumn || !learningGroup || !sidebar) {
        throw new Error("The responsive build menu layout is missing a required section.");
      }

      const updateOrder = () => {
        if (mobileLayout.matches) {
          if (buildMenu.parentElement !== cityColumn || buildMenu.nextElementSibling !== learningGroup) {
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
      window.addEventListener("resize", updateOrder, { passive: true });
    }

    function activateMobileSectionTab(view, { focus = false, scroll = true } = {}) {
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

    function configureMobileSectionTabs() {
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
        if (tab && nav.contains(tab)) activateMobileSectionTab(tab.dataset.mobileTab);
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
        activateMobileSectionTab(tabs[nextIndex].dataset.mobileTab, { focus: true });
      });

      const selectedTab = tabs.find(tab => tab.getAttribute("aria-selected") === "true") || tabs[0];
      document.body.dataset.mobileView = selectedTab.dataset.mobileTab;
      activateMobileSectionTab(selectedTab.dataset.mobileTab, { scroll: false });

      const learningShortcut = document.querySelector(".energy-shortcut");
      learningShortcut?.addEventListener("click", event => {
        if (!window.matchMedia("(max-width: 767px)").matches) return;
        event.preventDefault();
        activateMobileSectionTab("learn");
      });
    }

    function initializeNotifications() {
      roadTileNotification = new ModalNotification(
        document.getElementById("notification-dialog"),
        document.getElementById("notification-dialog-title"),
        document.getElementById("notification-dialog-message"),
        document.getElementById("notification-dialog-close")
      );
    }

    configureResponsiveBuildMenuOrder();
    configureMobileSectionTabs();
    initializeNotifications();
    new EudapolisApp().initialize();
