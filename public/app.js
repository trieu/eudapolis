    import * as pc from 'playcanvas';
    import { createAnalytics } from './analytics.js';

    const $ = window.jQuery;
    if (!$) throw new Error("jQuery must load before the Eudapolis application.");

    const analytics = createAnalytics({ storageKey: 'eudapolis.anonymous_user_id' });
    const getElementById = id => document.getElementById(id);
    const W = 12, H = 9, CELL = 1.18, RX = [5, 5, 6, 6, 5, 4, 4, 5, 5];
    let BUILDING_DEFINITIONS = {};
    let LESSONS = [];
    let appInitialized = false;

    let map = {}, energy = 6, sel = "home", hv = null, done = {}, nd = {}, notes = [], cur = -1, tq = null, quizResult = null;
    let stress = 0, run = false, collapsed = 0, TL = [];
    let DB = null, USR = null, UID = null, cons = false, analyticsQueue = [], analyticsDirty = false, saveTimer = 0;
    let currentBookOpenedAt = null, currentQuizStartedAt = 0, currentQuestionStartedAt = 0;
    const visitedBooks = new Set(), quizAttemptCounts = {},
      css = name => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
    let simulationAttemptCount = 0, previousSimulationScore = null, cityChangesSinceRun = 0, hasCompletedSimulation = false;
    let googleIdentityInitialized = false, authenticatedGoogleUser = null;
    const GOOGLE_CONFIG = window.EUDAPOLIS_AUTH_CONFIG || Object.freeze({
      googleClientId: "YOUR_GOOGLE_CLIENT_ID.apps.googleusercontent.com",
      googleAuthEndpoint: "/api/auth/google"
    });
    const setStatusMessage = message => { getElementById("msg").textContent = message; };
    const escapeHTML = value => String(value).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
    const isBuildingUnlocked = type => BUILDING_DEFINITIONS[type].unlockLesson < 0 || (done[BUILDING_DEFINITIONS[type].unlockLesson] ?? -1) >= 3;
    const getBuildingMasteryMultiplier = type => BUILDING_DEFINITIONS[type].unlockLesson < 0 ? 1 : .5 + (done[BUILDING_DEFINITIONS[type].unlockLesson] || 0) / 6;

    class LocaleService {
      constructor($languageSelect) {
        this.$languageSelect = $languageSelect;
        this.content = null;
        this.languageCode = null;
      }

      requestJSON(url) {
        return $.ajax({
          url,
          dataType: "json",
          cache: false,
          headers: { Accept: "application/json" }
        }).then(
          payload => payload,
          response => {
            throw new Error(response.responseJSON?.error || `${response.status} ${response.statusText}`);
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
          $(element).text(this.translate(element.dataset.i18n));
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
        const content = await this.requestJSON(`/api/content?language=${encodeURIComponent(languageCode)}`);
        this.validateContent(content, languageCode);
        this.content = content;
        this.languageCode = languageCode;
        try {
          localStorage.setItem("eudapolis.language", languageCode);
        } catch {
          // Language selection still works when browser storage is unavailable.
        }
        this.$languageSelect.val(languageCode);
        this.applyTranslations();
        return content;
      }
    }

    const localeService = new LocaleService($("#language-select"));
    const translate = (...args) => localeService.translate(...args);
    const currentLocale = () => localeService.content;
    const currentLanguage = () => localeService.languageCode;

    async function loadLanguage(languageCode) {
      const content = await localeService.load(languageCode);
      BUILDING_DEFINITIONS = content.buildings;
      LESSONS = content.lessons;

      if (authenticatedGoogleUser) {
        const displayName = authenticatedGoogleUser.name || "Google user";
        getElementById("google-auth-status").textContent = translate("signedInAs", { name: displayName });
        getElementById("who").textContent = translate("googleAccount", { name: displayName });
      } else if (UID) {
        getElementById("who").textContent = translate(cons ? "hostConnected" : "hostSignIn", {
          message: translate("consentToSave")
        });
        initializeGoogleOneTap();
      } else {
        getElementById("who").textContent = translate("guest");
        initializeGoogleOneTap();
      }

      if (appInitialized) {
        renderInterface();
        if (tq) renderQuizQuestion(false);
        else if (quizResult) renderQuizResult();
        else if (cur >= 0) renderLessonContent(cur);
        if (TL.length && !run) {
          renderSimulationLog();
          renderSimulationSummary();
        }
      }
    }

    // ── PlayCanvas scene ─────────────────────────────────────────────────────
    const canvas = getElementById("city3d");
    let app, cameraEntity, terrainRoot, effectsRoot, buildingsRoot, hoverRoot, hoverTile;
    let zoom = 13.6, yaw = 0, pitch = .86, dragState = null, hovered = null;
    const mats = {};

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
      cameraEntity.setPosition(Math.sin(yaw) * horizontal, radius * Math.sin(pitch), Math.cos(yaw) * horizontal);
      cameraEntity.lookAt(0, 0, 0);
      cameraEntity.camera.orthoHeight = zoom;
    }

    function initializePlayCanvasScene() {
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
        clearColor: new pc.Color(.035, .065, .10)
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

      const base = createMaterial("base", "#20384a");
      addScenePrimitive(terrainRoot, "Terrain base", "box", [0, -.22, 0], [W * CELL + .5, .32, H * CELL + .5], base);
      const landColors = ["#799b80", "#82a487", "#78977e", "#85a88a"];
      const landMats = landColors.map((c, i) => createMaterial("land" + i, c));
      const water = createMaterial("water", "#2785b6", { gloss: 88, metalness: .1 });
      const bank = createMaterial("bank", "#b6aa83");
      for (let y = 0; y < H; y++) {
        for (let x = 0; x < W; x++) {
          const river = x === RX[y];
          const tileMat = river ? water : landMats[(x * 3 + y * 5) % landMats.length];
          addScenePrimitive(terrainRoot, `Tile ${x}-${y}`, "box", [gridXToWorld(x), -.015, gridYToWorld(y)], [CELL * .965, .16, CELL * .965], tileMat);
          if (river) {
            addScenePrimitive(terrainRoot, `River bank ${x}-${y}`, "box", [gridXToWorld(x), .006, gridYToWorld(y)], [CELL * .99, .018, CELL * .99], bank);
            addScenePrimitive(terrainRoot, `River water ${x}-${y}`, "box", [gridXToWorld(x), .025, gridYToWorld(y)], [CELL * .88, .018, CELL * .88], water);
          }
        }
      }
      hoverTile = addScenePrimitive(hoverRoot, "Hover tile", "box", [0, .105, 0], [CELL * .88, .025, CELL * .88], createMaterial("hover", "#7dd3fc", { opacity: .38, emissive: "#0c4a6e" }));
      hoverTile.enabled = false;
      window.addEventListener("resize", () => app.resizeCanvas());
      app.start();
      renderCityScene();
      // Keep native pointer events for pointer capture and unmodified map coordinates.
      canvas.addEventListener("pointerdown", handleMapPointerDown);
      canvas.addEventListener("pointermove", handleMapPointerMove);
      canvas.addEventListener("pointerup", handleMapPointerUp);
      canvas.addEventListener("pointercancel", () => { dragState = null; });
      canvas.addEventListener("pointerleave", () => { if (!dragState) updateHoveredGridCell(null); });
      canvas.addEventListener("wheel", event => {
        event.preventDefault(); zoom = Math.max(9.2, Math.min(21, zoom + Math.sign(event.deltaY) * .75)); updateCameraPose();
      }, { passive: false });
      $("#camera-reset").on("click", () => { yaw = 0; pitch = .86; zoom = 13.6; updateCameraPose(); });
      $("#zoom-in").on("click", () => { zoom = Math.max(9.2, zoom - .8); updateCameraPose(); });
      $("#zoom-out").on("click", () => { zoom = Math.min(21, zoom + .8); updateCameraPose(); });
    }

    function pickGridCellFromPointer(event) {
      if (!cameraEntity?.camera) return null;
      const rect = canvas.getBoundingClientRect();
      const px = event.clientX - rect.left;
      const py = event.clientY - rect.top;
      const near = cameraEntity.camera.screenToWorld(px, py, cameraEntity.camera.nearClip);
      const far = cameraEntity.camera.screenToWorld(px, py, cameraEntity.camera.farClip);
      const dy = far.y - near.y;
      if (Math.abs(dy) < .0001) return null;
      const t = (.11 - near.y) / dy;
      if (t < 0) return null;
      const hitX = near.x + (far.x - near.x) * t;
      const hitZ = near.z + (far.z - near.z) * t;
      const x = Math.floor(hitX / CELL + W / 2);
      const y = Math.floor(hitZ / CELL + H / 2);
      return x >= 0 && x < W && y >= 0 && y < H ? [x, y] : null;
    }

    function handleMapPointerDown(event) {
      if (event.button !== undefined && event.button !== 0) return;
      dragState = { x: event.clientX, y: event.clientY, lastX: event.clientX, lastY: event.clientY, moved: false, tile: pickGridCellFromPointer(event) };
      canvas.setPointerCapture?.(event.pointerId);
    }
    function handleMapPointerMove(event) {
      if (dragState && event.buttons) {
        const dx = event.clientX - dragState.lastX, dy = event.clientY - dragState.lastY;
        if (Math.hypot(event.clientX - dragState.x, event.clientY - dragState.y) > 4) dragState.moved = true;
        if (dragState.moved) {
          yaw -= dx * .008;
          pitch = Math.max(.28, Math.min(1.34, pitch + dy * .006));
          updateCameraPose();
        }
        dragState.lastX = event.clientX; dragState.lastY = event.clientY;
      } else {
        const tile = pickGridCellFromPointer(event);
        if (!isSameGridCell(tile, hovered)) updateHoveredGridCell(tile);
      }
    }
    function handleMapPointerUp(event) {
      if (!dragState) return;
      const state = dragState; dragState = null;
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
    }

    function addBuildingInfluenceZone(x, y, type) {
      const color = type === "factory" ? "#ef4444" : "#22c55e";
      const mat = createMaterial(`zone-${type}`, color, { opacity: .16, emissive: type === "factory" ? "#7f1d1d" : "#14532d" });
      const left = Math.max(-W * CELL / 2, gridXToWorld(x) - 2.5 * CELL), right = Math.min(W * CELL / 2, gridXToWorld(x) + 2.5 * CELL);
      const top = Math.max(-H * CELL / 2, gridYToWorld(y) - 2.5 * CELL), bottom = Math.min(H * CELL / 2, gridYToWorld(y) + 2.5 * CELL);
      addScenePrimitive(effectsRoot, `${type} influence`, "box", [(left + right) / 2, .09, (top + bottom) / 2], [right - left, .012, bottom - top], mat);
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
      }
    }

    function renderCityScene() {
      if (!app || !buildingsRoot) return;
      clearEntityChildren(effectsRoot); clearEntityChildren(buildingsRoot);
      for (const key of Object.keys(map)) {
        const [x, y] = key.split(",").map(Number), type = map[key];
        createBuildingModel(x, y, type);
      }
      if (hovered) updateHoveredGridCell(hovered);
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

    function getCitySnapshot() {
      const metrics = calculateCityMetrics();
      return {
        homes: countBuildings("home"),
        pop: metrics.pop,
        wellbeing: metrics.wb,
        wealth: metrics.we,
        happiness: metrics.ha,
        building_counts: getBuildingCounts()
      };
    }

    function trackCityMetricsChanged() {
      trackEvent("city_metrics_changed", getCitySnapshot());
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
    function calculateCityMetrics(growthFactor = 1) {
      const counts = {}; let leftBank = 0, rightBank = 0; const placed = [];
      for (const key in map) {
        const [x, y] = key.split(",").map(Number), type = map[key];
        counts[type] = (counts[type] || 0) + 1;
        placed.push([x, y, type]);
        if (type !== "bridge") (x < RX[y] ? leftBank = 1 : rightBank = 1);
      }
      const count = type => counts[type] || 0;
      const population = Math.round(10 * count("home") * growthFactor);
      const coverage = (type, capacity) => population
        ? Math.min(1, count(type) * capacity * getBuildingMasteryMultiplier(type) / population)
        : 0;
      let pollution = 0, greenAccess = 0;
      placed.forEach(([x, y, type]) => {
        if (type !== "home") return;
        let nearGreenSpace = 0;
        placed.forEach(([otherX, otherY, otherType]) => {
          const distance = Math.max(Math.abs(otherX - x), Math.abs(otherY - y));
          if (otherType === "factory" && distance < 3) pollution += 1 / Math.max(distance, 1);
          if ((otherType === "park" || otherType === "market") && distance < 3) nearGreenSpace = 1;
        });
        greenAccess += nearGreenSpace;
      });
      const homeCount = count("home");
      const pollutionRatio = homeCount ? Math.min(1, pollution / (homeCount * 1.2)) : 0;
      const greenRatio = homeCount ? greenAccess / homeCount : 0;
      const employment = population
        ? Math.min(1, (12 * count("factory") * getBuildingMasteryMultiplier("factory")
          + 8 * count("market") * getBuildingMasteryMultiplier("market")) / population)
        : 0;
      const isolationPenalty = leftBank && rightBank && !count("bridge") ? 15 : 0;
      const clamp = value => Math.max(0, Math.min(100, Math.round(value)));
      return {
        pop: population,
        wb: clamp(population && 100 * (.45 * coverage("clinic", 30) + .25 * greenRatio + .3 * (1 - pollutionRatio))),
        we: clamp(population && 100 * (.55 * employment + .3 * coverage("school", 30) + .15 * coverage("market", 40))),
        ha: clamp(population && 100 * (.3 * greenRatio + .25 * coverage("hall", 30)
          + .25 * (1 - pollutionRatio) + .2 * coverage("market", 40)) - isolationPenalty)
      };
    }

    const countBuildings = type => Object.values(map).filter(value => value === type).length;

    function handleTilePlacement(x, y) {
      if (run) return;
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
      if (isRiverTile !== (sel === "bridge")) {
        trackEvent("placement_rejected", { reason: "wrong_terrain" });
        return setStatusMessage(translate("terrainMismatch"));
      }
      const { name: buildingName, cost } = BUILDING_DEFINITIONS[sel];
      if (energy < cost) {
        trackEvent("energy_insufficient", { building: sel, balance: energy });
        trackEvent("placement_rejected", { reason: "no_energy" });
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
    function renderInterface() {
      const metrics = calculateCityMetrics();
      const stats = [
        [translate("wellbeing"), metrics.wb, "#14b8a6"],
        [translate("wealth"), metrics.we, "#f59e0b"],
        [translate("happiness"), metrics.ha, "#ec4899"]
      ];
      getElementById("en").textContent = energy;
      const homes = countBuildings("home");
      getElementById("gd").textContent = !Object.keys(done).length
        ? translate("stepStart")
        : !homes ? translate("stepPlaceHome")
          : energy < 2 ? translate("lowEnergy")
            : translate("keepBuilding");
      getElementById("st").innerHTML = stats.map(([name, value, color]) =>
        `<div class="min-w-0"><div class="flex items-center justify-between gap-2 text-[11px]"><span class="truncate font-semibold text-slate-600">${escapeHTML(name)}</span><b class="text-slate-900">${value}</b></div><div class="stat-track"><i style="width:${Math.max(2, value)}%;background:${color}"></i></div></div>`
      ).join("") + `<div class="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2 text-[11px]"><span class="font-semibold text-slate-500">${escapeHTML(translate("population"))}</span><b class="text-slate-900">${metrics.pop.toLocaleString()}</b></div>`;
      getElementById("pal").innerHTML = Object.keys(BUILDING_DEFINITIONS).map(type => isBuildingUnlocked(type)
        ? `<button class="ui-btn ${sel === type ? "on" : ""}" data-t="${type}" aria-pressed="${sel === type}"><span class="text-lg">${BUILDING_DEFINITIONS[type].icon}</span><span class="text-xs font-bold">${escapeHTML(BUILDING_DEFINITIONS[type].name)}</span><span class="ml-auto rounded-md bg-slate-100 px-1.5 py-0.5 text-[10px] font-bold text-slate-500">⚡ ${BUILDING_DEFINITIONS[type].cost}</span></button>`
        : `<button class="ui-btn" disabled aria-label="${escapeHTML(translate("buildingLocked", { building: BUILDING_DEFINITIONS[type].name }))}"><span>🔒</span><span class="text-xs font-semibold">${escapeHTML(BUILDING_DEFINITIONS[type].name)}</span><span class="text-[10px] text-slate-400">${escapeHTML(translate("bookNumber", { number: BUILDING_DEFINITIONS[type].unlockLesson + 1 }))}</span></button>`
      ).join("") + `<button class="ui-btn ${sel === "erase" ? "on" : ""}" data-t="erase" aria-pressed="${sel === "erase"}"><span>🧽</span><span class="text-xs font-bold">${escapeHTML(translate("remove"))}</span></button>`;
      getElementById("bk").innerHTML = LESSONS.map((lesson, index) =>
        `<button class="ui-btn w-full" data-b="${index}"><span class="text-base">${done[index] != null ? "✅" : "📖"}</span><span class="min-w-0 flex-1"><span class="block text-xs font-bold">${index + 1}. ${escapeHTML(lesson.title)}</span><span class="block text-[10px] text-slate-400">${escapeHTML(lesson.subject)}${done[index] != null ? ` · ${escapeHTML(translate("score", { score: done[index] }))}` : ""}</span></span><span class="text-xs text-slate-400">›</span></button>`
      ).join("");
      getElementById("nt").innerHTML = notes.length
        ? notes.map(note => {
          const lesson = LESSONS.find(item => item.id === note.lessonId);
          return `<p class="rounded-lg bg-slate-50 p-3 leading-relaxed"><b class="block text-slate-700">${escapeHTML(lesson?.title ?? note.b ?? "")}</b><span class="mt-1 block">${escapeHTML(note.x)}</span></p>`;
        }).join("")
        : escapeHTML(translate("noNotes"));
      persistPlayerProgress();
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
    }

    function renderLessonContent(bookIndex) {
      const lesson = LESSONS[bookIndex];
      getElementById("rd-empty").hidden = true;
      const lessonPanel = getElementById("rd");
      lessonPanel.hidden = false;
      lessonPanel.innerHTML = `<div class="mb-2 flex flex-wrap items-center gap-2"><b class="text-sm text-slate-900">${escapeHTML(translate("bookTitle", { number: bookIndex + 1, title: lesson.title }))}</b><span class="rounded-full bg-blue-50 px-2 py-0.5 text-[10px] font-bold text-blue-700">${escapeHTML(lesson.subject)}</span></div><ul class="lesson-list text-xs">${lesson.facts.map(fact => `<li>${escapeHTML(fact)}</li>`).join("")}</ul><textarea id="ta" class="note-area mt-3" placeholder="${escapeHTML(translate("notePlaceholder"))}"></textarea><div class="mt-2 flex flex-wrap gap-2"><button id="sv" class="secondary-btn">${escapeHTML(translate("saveNote"))}</button><button id="tt" class="primary-btn !px-3 !py-2 !text-xs" ${nd[bookIndex] && done[bookIndex] == null ? "" : "disabled"}>${escapeHTML(translate(done[bookIndex] != null ? "testCompleted" : "takeTest"))}</button></div><p class="mt-2 text-[11px] text-slate-400" id="hint">${escapeHTML(translate(done[bookIndex] != null ? "alreadyCompleted" : "noteRequired"))}</p>`;
      lessonPanel.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }

    function renderQuizQuestion(trackView = true) {
      const lesson = LESSONS[tq.b], question = lesson.questions[tq.i];
      if (trackView) {
        currentQuestionStartedAt = Date.now();
        trackEvent("question_viewed", { book_id: tq.b, q_index: tq.i });
      }
      getElementById("rd").innerHTML = `<div class="mb-3 flex items-center justify-between gap-3"><b class="text-sm text-slate-900">${escapeHTML(lesson.title)}</b><span class="rounded-full bg-slate-100 px-2 py-1 text-[10px] font-bold text-slate-500">${escapeHTML(translate("questionProgress", { current: tq.i + 1, total: lesson.questions.length }))}</span></div><p class="mb-3 text-sm font-semibold text-slate-800">${escapeHTML(question.prompt)}</p><div class="grid gap-2" id="ans">${question.options.map((option, optionIndex) => {
        const answerMarker = tq.lock
          ? option.score === 3 ? "✓ " : optionIndex === tq.selectedOptionIndex ? "✕ " : ""
          : "";
        const selectedClass = tq.lock && option.score === 3 ? " on" : "";
        return `<button class="ui-btn w-full${selectedClass}" data-a="${optionIndex}" ${tq.lock ? "disabled" : ""}>${answerMarker}${escapeHTML(option.text)}</button>`;
      }).join("")}</div><p id="fb" class="mt-3 text-xs text-slate-600"></p>`;
      if (tq.lock) renderQuizFeedback();
    }

    function submitQuizAnswer(optionIndex) {
      if (tq.lock) return;
      tq.lock = 1;
      tq.selectedOptionIndex = optionIndex;
      const question = LESSONS[tq.b].questions[tq.i], selectedOption = question.options[optionIndex];
      if (!selectedOption) {
        tq.lock = 0;
        throw new Error("The selected quiz answer does not exist.");
      }
      const timeToAnswer = Math.max(0, (Date.now() - currentQuestionStartedAt) / 1000);
      tq.pts += selectedOption.score;
      trackEvent("answer_selected", {
        book_id: tq.b,
        q_index: tq.i,
        option_index: optionIndex,
        points: selectedOption.score,
        is_best: selectedOption.score === 3,
        time_to_answer_s: Number(timeToAnswer.toFixed(2))
      });
      renderQuizQuestion(false);
    }

    function renderQuizFeedback() {
      const question = LESSONS[tq.b].questions[tq.i];
      const selectedOption = question.options[tq.selectedOptionIndex];
      const feedbackKey = selectedOption.score === 3 ? "mostAccurate" : selectedOption.score === 1 ? "partlyRight" : "notAccurate";
      getElementById("fb").innerHTML = `<div class="rounded-xl bg-slate-50 p-3"><b>${escapeHTML(translate(feedbackKey))}.</b> ${escapeHTML(selectedOption.feedback)}<div class="mt-3"><button class="primary-btn !px-3 !py-2 !text-xs" data-n="1">${escapeHTML(translate(tq.i + 1 < LESSONS[tq.b].questions.length ? "nextQuestion" : "seeResult"))}</button></div></div>`;
    }

    function advanceQuiz() {
      tq.i += 1;
      if (tq.i < LESSONS[tq.b].questions.length) {
        tq.lock = 0;
        renderQuizQuestion();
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
      quizResult = { bookId, score, unlockedBuildings };
      renderQuizResult();
      renderInterface();
    }

    function renderQuizResult() {
      if (!quizResult) return;
      const { score, unlockedBuildings } = quizResult;
      const unlockedText = unlockedBuildings.length
        ? translate("unlockedBuildings", { buildings: unlockedBuildings.map(type => `${BUILDING_DEFINITIONS[type].icon} ${BUILDING_DEFINITIONS[type].name}`).join(", ") })
        : translate("needThreePoints");
      getElementById("rd").innerHTML = `<div class="rounded-xl bg-emerald-50 p-4"><b class="text-base text-emerald-900">${escapeHTML(translate("result", { score }))}</b><p class="mt-1 text-xs text-emerald-800">${escapeHTML(translate("energyEarned", { score }))}</p><p class="mt-2 text-xs text-slate-600">${escapeHTML(unlockedText)}</p></div>`;
    }

    function handleGameAction(event) {
      const button = event.target.closest("button");
      if (!button || run) return;
      const data = button.dataset;
      if (data.b != null) {
        openLessonBook(Number(data.b));
      } else if (data.t != null) {
        sel = data.t;
        trackEvent("building_selected", { type: sel });
        setStatusMessage(sel === "erase"
          ? translate("eraseMode")
          : translate("selectedBuilding", { building: BUILDING_DEFINITIONS[sel].name }));
        renderInterface();
      } else if (button.id === "sv") {
        const value = getElementById("ta")?.value.trim();
        if (cur < 0) return;
        if (!value) {
          setStatusMessage(translate("noteMustNotBeEmpty"));
          return;
        }
        notes.push({ lessonId: LESSONS[cur].id, x: value });
        nd[cur] = 1;
        getElementById("ta").value = "";
        if (done[cur] == null) {
          getElementById("tt").disabled = false;
          getElementById("hint").textContent = translate("noteSaved");
        }
        trackEvent("note_saved", { book_id: cur, char_count: value.length, note_count: notes.length });
        renderInterface();
      } else if (button.id === "tt") {
        if (cur < 0) return;
        quizAttemptCounts[cur] = (quizAttemptCounts[cur] || 0) + 1;
        analytics.setAttemptNo(quizAttemptCounts[cur]);
        currentQuizStartedAt = Date.now();
        trackEvent("test_started", { book_id: cur, notes_count: notes.filter(note => note.lessonId === LESSONS[cur].id).length });
        quizResult = null;
        tq = { b: cur, i: 0, pts: 0, lock: 0 };
        renderQuizQuestion();
      } else if (data.a != null && tq) {
        submitQuizAnswer(Number(data.a));
      } else if (data.n != null && tq) {
        advanceQuiz();
      } else if (button.id === "fin") {
        startCitySimulation();
      }
    }

    // ── Century simulation ───────────────────────────────────────────────────
    function drawSimulationChart(pointCount) {
      const chart = getElementById("tl"), context = chart.getContext("2d"), foreground = "#475569";
      const xFor = index => 20 + index * 44, yFor = value => 160 - value * 1.5;
      context.clearRect(0, 0, 480, 180);
      context.font = "11px ui-sans-serif,system-ui";
      context.fillStyle = foreground;
      context.strokeStyle = "#dbe3ee";
      [0, 50, 100].forEach(value => {
        context.beginPath(); context.moveTo(20, yFor(value)); context.lineTo(460, yFor(value));
        context.stroke(); context.fillText(value, 2, yFor(value) + 4);
      });
      context.setLineDash([4, 4]); context.strokeStyle = "#2563eb";
      context.beginPath(); context.moveTo(20, yFor(70)); context.lineTo(460, yFor(70));
      context.stroke(); context.setLineDash([]); context.fillText(translate("chartGoal"), 410, yFor(70) - 3);
      [["wb", "#14b8a6"], ["we", "#f59e0b"], ["ha", "#ec4899"], ["R", foreground]].forEach(([key, color]) => {
        context.strokeStyle = color; context.lineWidth = key === "R" ? 3 : 2;
        context.setLineDash(key === "R" ? [6, 3] : []); context.beginPath();
        TL.slice(0, pointCount).forEach((state, index) => {
          index ? context.lineTo(xFor(index + 1), yFor(state[key])) : context.moveTo(xFor(index + 1), yFor(state[key]));
        });
        context.stroke();
      });
      context.setLineDash([]); context.lineWidth = 1;
      for (let decade = 1; decade <= 10; decade++) context.fillText(decade * 10, xFor(decade) - 6, 176);
    }

    function createSimulationTimeline() {
      const timeline = [];
      let resilience = 100, collapseAt = 0;
      const economyDiversity = ((countBuildings("factory") > 0)
        + (countBuildings("market") > 0) + (countBuildings("school") > 0)) / 3;
      for (let decade = 1; decade <= 10 && !collapseAt; decade++) {
        const year = decade * 10;
        const metrics = calculateCityMetrics(Math.pow(1.06, decade));
        let { wb, we, ha } = metrics;
        let eventType = null, eventOutcome = null, resiliencePenalty = 0;
        if (year === 30) {
          const loss = Math.round(30 * (1 - economyDiversity));
          we -= loss;
          eventType = "recession";
          eventOutcome = loss ? "income_loss_from_low_economic_diversity" : "diversified_economy_absorbed_shock";
          if (we < 50) resiliencePenalty += 5;
        }
        if (year === 50) {
          const floodProtection = Math.min(1, (countBuildings("clinic") * 30 * getBuildingMasteryMultiplier("clinic")
            + countBuildings("park") * 10) / metrics.pop);
          const loss = Math.round(35 * (1 - floodProtection));
          wb -= loss;
          eventType = "flood";
          eventOutcome = loss > 12 ? "insufficient_clinics_and_green_buffers" : "protective_infrastructure_reduced_damage";
          if (wb < 50) resiliencePenalty += 10;
        }
        if (year === 70) {
          eventType = "unrest";
          if (ha < 55) {
            ha -= 15; resiliencePenalty += 10;
            eventOutcome = "unrest_after_low_happiness";
          } else {
            eventOutcome = "city_remained_calm";
          }
        }
        wb = Math.max(0, wb); we = Math.max(0, we); ha = Math.max(0, ha);
        const minimumIndex = Math.min(wb, we, ha);
        resilience = Math.min(100, resilience + (minimumIndex >= 70 ? 6 : minimumIndex >= 50 ? -4 : minimumIndex >= 35 ? -15 : -30) - resiliencePenalty);
        const weakest = [["wellbeing", wb], ["wealth", we], ["happiness", ha]].sort((a, b) => a[1] - b[1])[0];
        if (resilience <= 0) { resilience = 0; collapseAt = year; }
        timeline.push({ yr: year, wb, we, ha, R: resilience, pop: metrics.pop, eventType, eventOutcome, w: weakest, dead: collapseAt });
      }
      return timeline;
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

    function renderSimulationLog() {
      getElementById("log").innerHTML = TL.map(state => {
        const weakest = `${translate("weakest")} ${translate(state.w[0])} ${state.w[1]}.`;
        return `<p class="rounded-lg bg-slate-50 p-3 text-xs text-slate-600"><b class="text-slate-800">${escapeHTML(translate("yearLine", { year: state.yr }))}</b> ${state.pop.toLocaleString(currentLanguage())} ${escapeHTML(translate("people"))}. ${escapeHTML(getSimulationEventDescription(state))} <span class="font-semibold">${escapeHTML(weakest)}</span>${state.dead ? ` <b class="text-rose-600">${escapeHTML(translate("cityCollapsed"))}</b>` : ""}</p>`;
      }).join("");
    }

    function renderSimulationSummary() {
      if (!TL.length) return;
      const last = TL[TL.length - 1], didCollapse = last.dead;
      const headline = didCollapse
        ? translate("collapseAt", { year: didCollapse })
        : last.R >= 70 ? translate("flourishing") : translate("fragile");
      const failedText = didCollapse ? translate("failedFirst", { index: translate(last.w[0]) }) : "";
      const adviceKey = { wellbeing: "adviceWellbeing", wealth: "adviceWealth", happiness: "adviceHappiness" }[last.w[0]];
      const fixText = last.R < 70 ? translate("fix", { advice: translate(adviceKey) }) : "";
      getElementById("rs").innerHTML = `<p><b class="text-base text-slate-900">${escapeHTML(headline)}</b> ${escapeHTML(failedText)} ${escapeHTML(fixText)}</p><p class="mt-2 text-xs text-slate-500">${escapeHTML(translate("simulationAdvice"))}</p>`;
    }

    function startCitySimulation() {
      if (!countBuildings("home")) {
        trackEvent("simulation_blocked", { reason: "no_homes" });
        return setStatusMessage(translate("simulationBlocked"));
      }
      simulationAttemptCount += 1;
      analytics.setAttemptNo(simulationAttemptCount);
      const citySnapshot = getCitySnapshot();
      trackEvent("simulation_started", {
        city_snapshot: citySnapshot,
        energy_left: energy,
        books_completed: Object.keys(done).length
      });
      TL = createSimulationTimeline();
      run = true;
      getElementById("language-select").disabled = true;
      document.body.classList.add("run");
      getElementById("fin").disabled = true;
      getElementById("sm").hidden = false;
      getElementById("ttl").textContent = translate("cityOverCentury");
      getElementById("log").innerHTML = "";
      getElementById("rs").innerHTML = "";
      stress = 0; collapsed = 0;
      drawSimulationChart(0);
      getElementById("sm").scrollIntoView({ behavior: "smooth", block: "start" });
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
        renderSimulationLog();
        if (pointCount >= TL.length) { clearInterval(interval); completeCitySimulation(); }
      }, 750);
    }

    function completeCitySimulation() {
      const last = TL[TL.length - 1], didCollapse = last.dead;
      run = false;
      document.body.classList.remove("run");
      getElementById("fin").disabled = false;
      getElementById("language-select").disabled = false;
      renderSimulationLog();
      renderSimulationSummary();
      const completedBooks = Object.keys(done);
      const averageMastery = completedBooks.length
        ? completedBooks.reduce((sum, key) => sum + done[key], 0) / (6 * completedBooks.length)
        : 0;
      const score = Math.round(((last.wb + last.we + last.ha) / 3 * .5 + last.R * .3 + averageMastery * 20)
        * (didCollapse ? didCollapse / 100 : 1));
      const outcome = didCollapse ? "collapsed" : last.R >= 70 ? "flourishing" : "fragile";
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
      submitLeaderboardScore(score, last, outcome);
    }

    // ── Optional host persistence and leaderboard bridge ─────────────────────
    function persistPlayerProgress() {
      if (!cons || !DB || !UID) return;
      clearTimeout(saveTimer);
      saveTimer = setTimeout(() => DB.doc(`data/users/${UID}/save`).set({
        consent: true,
        done,
        energy,
        map: Object.keys(map).map(key => [...key.split(",").map(Number), map[key]]),
        notes
      }).catch(error => console.warn("Progress save failed:", error)), 1200);
    }

    function restorePlayerProgress(state) {
      if (state.done) done = state.done;
      if (typeof state.energy === "number") energy = state.energy;
      if (state.map) map = Object.fromEntries(state.map.map(([x, y, type]) => [`${x},${y}`, type]));
      if (state.notes) {
        notes = state.notes;
        notes.forEach(note => {
          const index = LESSONS.findIndex(lesson => lesson.id === note.lessonId
            || (!note.lessonId && lesson.title === note.b));
          if (index >= 0) { nd[index] = 1; visitedBooks.add(index); }
        });
      }
      Object.keys(done).forEach(key => visitedBooks.add(Number(key)));
    }

    function renderLeaderboard(documents) {
      USR.profiles(documents.map(document => document.id)).then(profiles => {
        getElementById("lb").innerHTML = documents.map((document, index) => {
          const value = document.data();
          const playerName = profiles[document.id]?.name || translate("player");
          const outcomeKey = {
            collapsed: "outcomeCollapsed",
            flourishing: "outcomeFlourishing",
            fragile: "outcomeFragile"
          }[value.outcome];
          const outcome = outcomeKey ? translate(outcomeKey) : value.outcome;
          return `<p class="flex items-center justify-between gap-3 rounded-lg bg-slate-50 px-3 py-2"><span><b class="mr-2 text-slate-400">${index + 1}.</b><b class="text-slate-700">${escapeHTML(playerName)}</b></span><span class="font-bold text-slate-900">${value.score} <span class="font-normal text-slate-400">${escapeHTML(outcome)}</span></span></p>`;
        }).join("") || escapeHTML(translate("noScores"));
      }).catch(error => {
        console.warn("Leaderboard profiles unavailable:", error);
        getElementById("lb").textContent = translate("scoresUnavailable");
      });
    }

    async function submitLeaderboardScore(score, lastState, outcome) {
      const appendResult = html => getElementById("rs").insertAdjacentHTML("beforeend", html);
      if (!cons || !DB) {
        appendResult(`<p class="mt-2 text-xs"><b>${escapeHTML(translate("finalScore", { score }))}</b> ${escapeHTML(translate("scoreNoConsent"))}</p>`);
        return;
      }
      try {
        const scoreReference = DB.doc(`lb/${UID}`);
        const oldScore = await scoreReference.get();
        const bestScore = oldScore.exists ? oldScore.data().score : -1;
        if (score > bestScore) await scoreReference.set({
          score, outcome, years: lastState.dead || 100,
          wb: lastState.wb, we: lastState.we, ha: lastState.ha, at: Date.now()
        });
        appendResult(`<p class="mt-2 text-xs"><b>${escapeHTML(translate("finalScore", { score }))}</b> ${escapeHTML(score > bestScore ? translate("scoreNewBest") : translate("yourBest", { score: bestScore }))}</p>`);
      } catch (error) {
        appendResult(`<p class="mt-2 text-xs text-rose-600">${escapeHTML(translate("scoreSaveFailed"))}</p>`);
        console.error("Leaderboard save failed:", error);
      }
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
          restorePlayerProgress(state);
          cons = !!state.consent;
        }
        renderCityScene();
        getElementById("who").textContent = translate("hostSignIn", {
          message: translate(cons ? "hostSaveAuto" : "consentToSave")
        });
        getElementById("cl").hidden = cons;
        $("#cx").on("change", event => {
          if (!$(event.currentTarget).prop("checked")) return;
          cons = true;
          getElementById("cl").hidden = true;
          getElementById("who").textContent = translate("hostConnected");
          flushAnalyticsQueue();
          persistPlayerProgress();
        });
        DB.collection("lb").orderBy("score", "desc").limit(10)
          .onSnapshot(snapshot => renderLeaderboard(snapshot.docs), error => console.warn("Leaderboard listener failed:", error));
        renderInterface();
      } catch (error) {
        console.warn("Host account integration unavailable:", error);
      }
    }

    // ── Google One Tap and Sign in with Google fallback ───────────────────────
    async function handleGoogleCredential(credentialResponse) {
      const credential = credentialResponse?.credential;
      if (!credential) {
        getElementById("google-auth-status").textContent = translate("googleCredentialMissing");
        return;
      }
      const endpoint = GOOGLE_CONFIG.googleAuthEndpoint;
      if (!endpoint) {
        getElementById("google-auth-status").textContent = translate("googleEndpointMissing");
        console.warn("Google credential received but no server verification endpoint is configured. The credential was not stored or logged.");
        return;
      }
      getElementById("google-auth-status").textContent = translate("verifyingGoogle");
      try {
        const csrfResponse = await fetch(`${endpoint}/csrf`, {
          method: "GET",
          credentials: "include",
          cache: "no-store"
        });
        if (!csrfResponse.ok) throw new Error(translate("googleSecurityCheckFailed"));
        const csrfPayload = await csrfResponse.json();
        if (!csrfPayload.csrfToken) throw new Error(translate("googleTokenMissing"));
        const response = await fetch(endpoint, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          credentials: "include",
          body: JSON.stringify({ credential, csrfToken: csrfPayload.csrfToken })
        });
        const result = await response.json().catch(() => ({}));
        if (!response.ok || result.authenticated !== true || !result.user) {
          throw new Error(translate("googleAccountUnverified"));
        }
        authenticatedGoogleUser = result.user;
        const displayName = authenticatedGoogleUser.name || "Google user";
        getElementById("google-auth-status").textContent = translate("signedInAs", { name: displayName });
        getElementById("who").textContent = translate("googleAccount", { name: displayName });
        trackEvent("google_login_succeeded", { provider: "google" });
      } catch (error) {
        console.error("Google sign-in failed:", error);
        getElementById("google-auth-status").textContent = translate("googleAuthFailed");
      }
    }

    function initializeGoogleOneTap() {
      if (googleIdentityInitialized) return true;
      if (!currentLocale()) return false;
      if (!window.google?.accounts?.id) return false;
      const clientId = GOOGLE_CONFIG.googleClientId;
      if (!clientId || clientId.startsWith("YOUR_GOOGLE_CLIENT_ID")) {
        getElementById("google-auth-status").textContent = translate("googleNeedsConfig");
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
      window.google.accounts.id.renderButton(getElementById("google-signin-button"), {
        type: "standard", theme: "outline", size: "large", shape: "rectangular",
        text: "signin_with", width: Math.min(320, Math.max(220, window.innerWidth - 72))
      });
      window.google.accounts.id.prompt();
      getElementById("google-auth-status").textContent = translate("googleReady");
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
        $("#google-login-prompt").on("click", () => {
          if (!currentLocale()) return;
          if (!initializeGoogleOneTap()) {
            getElementById("google-auth-status").textContent = translate("googleNotConfigured");
            return;
          }
          window.google.accounts.id.prompt();
        });
        $(window).on("google-identity-ready", initializeGoogleOneTap);
        $('script[src="https://accounts.google.com/gsi/client"]').one("load", () => {
          $(window).trigger("google-identity-ready");
        });

        this.$languageSelect.on("change", () => this.handleLanguageChange());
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
        });
        $(window).on("beforeunload", flushAnalyticsQueue);
        window.setInterval(flushAnalyticsQueue, 8000);
      }

      async handleLanguageChange() {
        const requestedLanguage = this.$languageSelect.val();
        const previousLanguage = currentLanguage();
        if (run) {
          this.$languageSelect.val(previousLanguage);
          return;
        }

        this.$languageSelect.prop("disabled", true);
        try {
          await loadLanguage(requestedLanguage);
          setStatusMessage(translate("chooseBuilding"));
        } catch (error) {
          console.error("Language change failed:", error);
          this.$languageSelect.val(previousLanguage);
          setStatusMessage(translate("unsupportedLanguage"));
        } finally {
          this.$languageSelect.prop("disabled", run);
        }
      }

      async initialize() {
        try {
          const languages = await localeService.loadAvailableLanguages();
          let savedLanguage = null;
          try {
            savedLanguage = localStorage.getItem("eudapolis.language");
          } catch {
            // Use the browser language when local storage is unavailable.
          }
          const browserLanguage = navigator.language?.split("-")[0];
          const preferredLanguage = languages.find(language => language.code === savedLanguage)
            ?? languages.find(language => language.code === browserLanguage)
            ?? languages.find(language => language.code === "en");
          await loadLanguage(preferredLanguage.code);
          this.$languageSelect.prop("disabled", false);
          setStatusMessage(translate("chooseBuilding"));
        } catch (error) {
          console.error("Game content initialization failed:", error);
          this.$languageSelect.prop("disabled", true);
          getElementById("msg").textContent = currentLocale()
            ? translate("contentLoadFailed", { error: error.message })
            : `Game content could not be loaded: ${error.message}`;
          return;
        }

        try {
          initializePlayCanvasScene();
        } catch (error) {
          console.error("PlayCanvas could not initialize:", error);
          getElementById("msg").textContent = translate("rendererFailed");
        }
        renderInterface();
        appInitialized = true;
        await initializeHostAccount();
      }
    }

    new EudapolisApp().initialize();
