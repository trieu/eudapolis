function clampPercentage(value) {
  return Math.max(0, Math.min(100, value));
}

/** Resolve the simulation inputs that apply to one recorded year. */
export function effectiveSimulationInputs(inputs, forecast, year) {
  if (!inputs || !Number.isInteger(year) || !["deterministic", "hybrid"].includes(inputs.engine_type) ||
      typeof inputs.weather?.weather_type !== "string" || !inputs.weather.weather_type) {
    throw new Error("Invalid effective simulation inputs.");
  }

  const step = inputs.engine_type === "hybrid"
    ? forecast?.steps?.find(item => item.year === year)
    : null;
  const growth = inputs.engine_type === "hybrid" ? step?.growth_per_decade?.p50 : inputs.demographics?.growth_per_decade;
  const recession = inputs.engine_type === "hybrid" ? step?.recession_severity?.p50 : inputs.economics?.recession_severity;
  const weatherSeverity = inputs.engine_type === "hybrid"
    ? step?.weather_severity?.p50
    : inputs.weather?.severity;

  if (![growth, recession, weatherSeverity].every(Number.isFinite)) {
    throw new Error("Invalid effective simulation inputs.");
  }
  return { growth, recession, weatherSeverity };
}

/** Render city-wide simulation indicators and let users scrub recorded years. */
export class SimulationMapOverlay {
  constructor({ root, openButton, translate, formatNumber, onIndexChange }) {
    if (!root || !openButton || typeof translate !== "function" || typeof formatNumber !== "function" ||
        typeof onIndexChange !== "function") {
      throw new Error("SimulationMapOverlay is missing a required dependency.");
    }

    this.root = root;
    this.openButton = openButton;
    this.translate = translate;
    this.formatNumber = formatNumber;
    this.onIndexChange = onIndexChange;
    this.timeline = [];
    this.inputs = null;
    this.forecast = null;
    this.index = 0;
    this.playing = false;
    this.elements = {
      year: this.requireElement("[data-simulation-map-year]"),
      close: this.requireElement("[data-simulation-map-close]"),
      slider: this.requireElement("[data-simulation-map-slider]"),
      weatherValue: this.requireElement("[data-simulation-map-weather]"),
      weatherContext: this.requireElement("[data-simulation-map-weather-context]"),
      weatherMeter: this.requireElement("[data-simulation-map-weather-meter]"),
      populationValue: this.requireElement("[data-simulation-map-population]"),
      populationContext: this.requireElement("[data-simulation-map-population-context]"),
      populationMeter: this.requireElement("[data-simulation-map-population-meter]"),
      economyValue: this.requireElement("[data-simulation-map-economy]"),
      economyContext: this.requireElement("[data-simulation-map-economy-context]"),
      economyMeter: this.requireElement("[data-simulation-map-economy-meter]")
    };
    this.peakPopulation = 0;
    this.elements.slider.disabled = true;
    this.openButton.hidden = true;

    this.elements.slider.addEventListener("input", () => {
      this.setIndex(Number(this.elements.slider.value));
    });
    this.elements.close.addEventListener("click", () => this.hide());
    this.openButton.addEventListener("click", () => this.show());
  }

  requireElement(selector) {
    const element = this.root.querySelector(selector);
    if (!element) throw new Error(`Simulation map overlay is missing ${selector}.`);
    return element;
  }

  /** Show a run and initialize its selected year. */
  setTimeline(timeline, inputs, forecast, options = {}) {
    const hasSelectedIndex = options && Object.prototype.hasOwnProperty.call(options, "selectedIndex");
    const selectedIndex = hasSelectedIndex
      ? options.selectedIndex
      : Array.isArray(timeline) ? timeline.length - 1 : -1;
    if (!Array.isArray(timeline) || !timeline.length ||
        timeline.some(state => !state || !Number.isInteger(state.yr) ||
          !Number.isFinite(state.pop) || state.pop < 0 ||
          !Number.isFinite(state.we) || state.we < 0 || state.we > 100) ||
        !Number.isInteger(selectedIndex) || selectedIndex < 0 || selectedIndex >= timeline.length) {
      throw new Error("Invalid simulation timeline for map overlay.");
    }

    if (inputs) {
      try {
        timeline.forEach(state => effectiveSimulationInputs(inputs, forecast, state.yr));
      } catch {
        throw new Error("Invalid simulation inputs for map overlay.");
      }
    }

    this.timeline = timeline;
    this.inputs = inputs;
    this.forecast = forecast;
    this.peakPopulation = timeline.reduce((peak, state) => Math.max(peak, state.pop), 0);
    this.playing = Boolean(options?.playing);
    this.setIndex(selectedIndex);
    this.root.hidden = false;
    this.openButton.hidden = true;
  }

  /** Show the active run's map indicators. */
  show() {
    if (!this.timeline.length) return;
    this.root.hidden = false;
    this.openButton.hidden = true;
    this.elements.close.focus();
  }

  /** Hide the overlay without discarding the active run or selected year. */
  hide() {
    if (!this.timeline.length) return;
    this.root.hidden = true;
    this.openButton.hidden = false;
    this.openButton.focus();
  }

  /** Select a timeline entry and notify the application. */
  setIndex(index) {
    if (!Number.isInteger(index) || index < 0 || index >= this.timeline.length) {
      throw new Error("Invalid simulation map timeline index.");
    }
    this.index = index;
    this.render();
    this.onIndexChange(index);
  }

  /** Disable manual scrubbing while the simulation animation is advancing. */
  setPlaying(playing) {
    this.playing = Boolean(playing);
    this.elements.slider.disabled = this.playing || !this.timeline.length;
  }

  /** Hide the overlay when the active city has no completed run. */
  clear() {
    this.timeline = [];
    this.inputs = null;
    this.forecast = null;
    this.index = 0;
    this.peakPopulation = 0;
    this.playing = false;
    this.elements.slider.min = "0";
    this.elements.slider.max = "0";
    this.elements.slider.value = "0";
    this.elements.slider.setAttribute("aria-valuetext", "");
    this.elements.slider.disabled = true;
    this.elements.year.textContent = "";
    this.elements.weatherValue.textContent = "";
    this.elements.weatherContext.textContent = "";
    this.elements.populationValue.textContent = "";
    this.elements.populationContext.textContent = "";
    this.elements.economyValue.textContent = "";
    this.elements.economyContext.textContent = "";
    this.setMeter(this.elements.weatherMeter, 0, "", this.translate("simulationMapWeather"));
    this.setMeter(this.elements.populationMeter, 0, "", this.translate("simulationMapDemographics"));
    this.setMeter(this.elements.economyMeter, 0, "", this.translate("simulationMapEconomics"));
    this.root.hidden = true;
    this.openButton.hidden = true;
  }

  setMeter(meter, value, text, label) {
    const percentage = clampPercentage(value);
    meter.querySelector("span").style.width = `${percentage}%`;
    meter.setAttribute("aria-label", label);
    meter.setAttribute("aria-valuenow", String(Math.round(percentage)));
    meter.setAttribute("aria-valuetext", text);
  }

  render() {
    const state = this.timeline[this.index];
    if (!state) return;

    const { slider } = this.elements;
    slider.min = "0";
    slider.max = String(this.timeline.length - 1);
    slider.value = String(this.index);
    slider.disabled = this.playing;
    const yearText = this.translate("simulationYear", { year: state.yr });
    slider.setAttribute("aria-valuetext", yearText);
    this.elements.year.textContent = yearText;
    this.elements.populationValue.textContent = this.formatNumber(state.pop);

    const populationShare = this.peakPopulation ? state.pop / this.peakPopulation * 100 : 0;
    this.setMeter(
      this.elements.populationMeter,
      populationShare,
      this.translate("simulationMapPopulationPeak", { percentage: this.formatNumber(populationShare) }),
      this.translate("simulationMapDemographics")
    );

    if (!this.inputs) {
      const unavailable = this.translate("simulationInputsUnavailable");
      this.elements.weatherValue.textContent = unavailable;
      this.elements.weatherContext.textContent = "";
      this.elements.populationContext.textContent = unavailable;
      this.elements.economyValue.textContent = `${this.formatNumber(state.we)}/100`;
      this.elements.economyContext.textContent = unavailable;
      this.setMeter(this.elements.weatherMeter, 0, unavailable, this.translate("simulationMapWeather"));
      this.setMeter(
        this.elements.economyMeter,
        state.we,
        `${this.formatNumber(state.we)}/100`,
        this.translate("simulationMapEconomics")
      );
      return;
    }

    const effective = effectiveSimulationInputs(this.inputs, this.forecast, state.yr);
    const latestWeather = this.timeline.slice(0, this.index + 1)
      .flatMap(step => Array.isArray(step.events) ? step.events : [])
      .filter(event => event.type === "weather" &&
        typeof event.weather?.weather_type === "string" && Number.isFinite(event.weather?.severity))
      .at(-1);
    const weatherTypeId = latestWeather?.weather.weather_type ?? this.inputs.weather.weather_type;
    const weatherSeverity = latestWeather?.weather.severity ?? effective.weatherSeverity;
    const typeKey = `weatherType_${weatherTypeId}`;
    const translatedType = this.translate(typeKey);
    const weatherType = translatedType === typeKey
      ? weatherTypeId.replace(/_/g, " ")
      : translatedType;
    const weatherText = `${weatherType} · ${this.formatNumber(weatherSeverity)}/100`;
    const economyText = `${this.formatNumber(state.we)}/100`;
    const hasDisasterPlan = Array.isArray(this.inputs.weather_event_years);
    const disasterProbabilityValue = this.inputs.weather_disaster_probability;
    if (hasDisasterPlan && (
      !Number.isFinite(disasterProbabilityValue)
      || disasterProbabilityValue < 0
      || disasterProbabilityValue > 1
    )) {
      throw new Error("Invalid weather disaster probability.");
    }
    const disasterProbability = hasDisasterPlan
      ? this.formatNumber(disasterProbabilityValue * 100)
      : "";
    this.elements.weatherValue.textContent = weatherText;
    this.elements.weatherContext.textContent = latestWeather
      ? this.translate("simulationMapWeatherLatest", { year: latestWeather.event_year ?? state.yr })
      : hasDisasterPlan
      ? this.inputs.weather_event_years.length
        ? this.translate("simulationMapWeatherDisasterYears", {
          years: this.inputs.weather_event_years.join(", "),
          probability: disasterProbability,
        })
        : this.translate("simulationMapNoWeatherDisasters", { probability: disasterProbability })
      : Array.isArray(this.inputs.weather_years)
      ? this.translate("simulationMapWeatherYears", { years: this.inputs.weather_years.join(", ") })
      : this.translate("simulationMapWeatherYear", { year: this.inputs.weather_year });
    this.elements.populationContext.textContent = this.translate("simulationMapGrowth", {
      growth: this.formatNumber(effective.growth * 100),
      percentage: this.formatNumber(populationShare)
    });
    this.elements.economyValue.textContent = economyText;
    this.elements.economyContext.textContent = Number.isFinite(state.economy?.financial_stress_index)
      ? this.translate("simulationMapEconomicStress", {
        severity: this.formatNumber(state.economy.financial_stress_index), year: state.yr,
      })
      : this.translate("simulationMapRecession", {
        severity: this.formatNumber(effective.recession), year: this.inputs.recession_year,
      });
    this.setMeter(
      this.elements.weatherMeter,
      weatherSeverity,
      weatherText,
      this.translate("simulationMapWeather")
    );
    this.setMeter(
      this.elements.economyMeter,
      state.we,
      economyText,
      this.translate("simulationMapEconomics")
    );
  }
}
