# Eudapolis Simulation Engine

**Status:** Current implementation
**Primary entry point:** [`CitySimulation`](../backend/game_agents/simulation.py)
**Database:** PostgreSQL 16+ through SQLAlchemy
**Design principle:** deterministic game rules remain authoritative; hybrid forecasting only supplies bounded scenario inputs.

## 1. Scope and current architecture

The simulation runs a city through a configurable horizon of one to ten
decades. It advances the world annually, reports a city checkpoint every five
years, and stops when resilience reaches zero.

| Component | Responsibility |
|---|---|
| `CitySimulation` | Select rules and input records, validate the city, orchestrate scenario planning, step the annual timeline, and produce the summary. |
| `CityMetricsConfig` | Immutable value object grouping validated layout, catalog, housing threshold, and demographic inputs for metric evaluation. |
| `CityMetricsCalculator` | Calculate population, housing, Wellbeing, Wealth, and Happiness from the fixed layout; cache layout-only values in `_StaticCityMetrics`. |
| `_SimulationScenarioPlanner` | Stateless planner that selects five-year demographic, economic, and weather scenarios, samples weather disasters into `_WeatherPlan`, and resolves optional hybrid forecasts. |
| `_TimelineState` / `_AnnualStepContext` / `_TimelineStageOutcome` | Structured state and step containers isolating annual execution state, per-year transition outputs, and five-year checkpoint scoring. |
| `HistoricalSimulationEngine` | Advance demographic and economic state one year at a time, including causal feedback and historical events. |
| `DefaultForecaster` | Optional checked synthetic model used by `hybrid` rules. |
| `weather_simulation` | Resolve weather severity (`ResolvedWeatherProfile`) and apply mitigation, impacts, and recovery. |
| `simulation_inputs` | Select random inputs (`SimulationInputs`) and create a JSON-safe run snapshot. |
| `simulation_runs` | Use the saved city for a persisted run and store the result. |

`SimulationRule.agent_config.agents` is descriptive metadata. It is not an
agent execution framework. The current runtime has no autonomous planning
agent or LLM-controlled simulation.

## 2. High-level architecture

```mermaid
flowchart LR
    client[Client] --> preview[Metrics preview]
    client --> run[Run and save simulation]

    preview --> previewSvc[calculate_city_metrics]
    run --> runSvc[run_and_save_city_simulation]

    runSvc --> saved{Saved city source}
    saved -->|default map| profile[(edp_user_profiles)]
    saved -->|selected map| progress[(edp_city_map_progress)]
    profile --> cityInput[Validated CityInput]
    progress --> cityInput

    runSvc --> map[(edp_city_maps)]
    previewSvc --> engine
    cityInput --> engine[CitySimulation]
    map --> engine

    subgraph inputs[Rules and catalogs]
        rule[(edp_simulation_rules)]
        weather[(edp_weather_data)]
        economy[(edp_economics_data)]
        demographics[(edp_demographics_data)]
        buildings[(edp_buildings)]
        lessons[(edp_lessons)]
    end
    rule --> engine
    weather --> engine
    economy --> engine
    demographics --> engine
    buildings --> engine
    lessons --> engine

    engine --> validate[Validate rule, map, layout and mastery]
    validate --> metricsCfg[CityMetricsConfig]
    metricsCfg --> metrics[CityMetricsCalculator]
    runSvc --> timeline[timeline]
    metrics --> previewOut[initial_metrics for preview]

    timeline --> planner[_SimulationScenarioPlanner]
    planner --> forecast{Hybrid rule?}
    forecast -->|yes| model[DefaultForecaster<br/>p10 / p50 / p90]
    forecast -->|no| direct[Use selected scenario values]
    planner --> weatherPlan[_WeatherPlan<br/>scheduled & disaster events]

    timeline --> annual[HistoricalSimulationEngine<br/>annual state transitions]
    timeline --> stageMetrics[CityMetricsCalculator<br/>checkpoint metrics]
    timeline --> weatherSvc[Weather service<br/>events, mitigation, recovery]
    annual --> stepCtx[_AnnualStepContext]
    weatherPlan --> weatherSvc
    model --> stepCtx
    direct --> stepCtx
    weatherSvc --> stepCtx
    stageMetrics --> stepCtx
    stepCtx --> stageOut[_TimelineStageOutcome]
    stageOut --> checkpoint[Five-year checkpoints]

    checkpoint --> result[Timeline, annual history,<br/>summary and snapshots]
    result --> snapshot[snapshot_inputs]
    snapshot --> runRow[(edp_simulation_runs)]
```

### Runtime boundaries

| Boundary | Current responsibility | Output |
|---|---|---|
| Input resolution | Read saved state, map configuration, rule references, and catalogs (`_load_rule`, `_load_simulation_data`, `_load_city_map_configuration`). | Validated `CityInput`, `SimulationInputs`, and validated rule hyperparameters. |
| Layout calculation | Validate terrain, occupancy, and unlocks (`_configure_city_layout`), construct `CityMetricsConfig`, and calculate initial metrics. | `initial_metrics` and cached `_StaticCityMetrics`. |
| Scenario & weather planning | Stateless `_SimulationScenarioPlanner` selects non-baseline demographic and economic scenarios per five-year stage and builds `_WeatherPlan`. | `scenario_plan`, `weather_plan`, and `weather_event_plan`. |
| Annual kernel | `_step_timeline_year` advances demographics, economy, and housing via `HistoricalSimulationEngine` and updates market conditions. | `_AnnualStepContext` and `annual_history` entries. |
| Stage orchestration | Resolve five-year stage inputs (`_prepare_timeline_stage`, `_activate_timeline_stage`), evaluate weather (`_process_weather_year`), and compute `_TimelineStageOutcome`. | Five-year `timeline` rows and `forecasts` steps. |
| Result persistence | Snapshot selected inputs, plans, model identity, and outputs. | One JSON `SimulationRun` row for persisted runs. |

The two client paths share `CitySimulation` and metric formulas:

1. **Preview:** `calculate_city_metrics()` builds the engine from the submitted
   layout and returns `metrics()`. It does not run the timeline or write a
   `SimulationRun`.
2. **Persisted run:** `run_and_save_city_simulation()` first replaces the
   submitted layout with the latest server-saved state, runs `timeline()`,
   builds the result, and writes `edp_simulation_runs`.

Authentication/session and archive tables support the application but are not
part of the simulation calculation path. `agent_config.agents` is metadata;
there is no separate agent orchestration or agent-step persistence.

## 3. Simulation schema

These are the PostgreSQL tables read or written by the current simulation
flow. The authoritative column definitions are in
[`database_schema.md`](database_schema.md).

| Table | Role in the flow | Key data |
|---|---|---|
| `edp_user_profiles` | Default-map saved city and run owner. | `id`, `game_state`, `game_state_revision`. |
| `edp_city_map_progress` | Map-specific saved city and revision. | `profile_id`, `city_map_id`, `state`, `revision`. |
| `edp_city_maps` | Optional map identity and initial conditions. | Geometry metadata, river/protected areas, base population, housing, annual rates, popular weather, and housing thresholds. |
| `edp_simulation_rules` | Versioned runtime configuration. | `id`, `version`, `active`, `engine_type`, input foreign keys, `hyperparameters`, `agent_config`. |
| `edp_weather_data` | Weather and hazard catalog. | Type, severity, score impacts, duration, recovery, and hazard metadata. |
| `edp_economics_data` | Economic scenario catalog. | Scenario name, recession severity, and v3 metadata. The `baseline` row is required for timeline runs. |
| `edp_demographics_data` | Demographic scenario catalog. | Growth per decade, people per home, and scenario metadata. |
| `edp_buildings` | Building definitions used for validation and metrics. | Key, impact scores, category, capacity, resident multiplier, and unlock lesson in `metadata`. |
| `edp_lessons` | Published English lesson mastery and impacts. | Key, language/status, sort order, and impact scores. |
| `edp_simulation_runs` | Persisted run history. | Owner/map/rule IDs, rule version, `city_input`, complete `result`, timestamp. |

Relationships used by a run are:

```text
edp_user_profiles 1--* edp_city_map_progress *--1 edp_city_maps
edp_user_profiles 1--* edp_simulation_runs *--1 edp_simulation_rules
edp_simulation_rules --> edp_weather_data
edp_simulation_rules --> edp_economics_data
edp_simulation_rules --> edp_demographics_data
edp_buildings + edp_lessons --> CityMetricsCalculator
```

`edp_simulation_runs.result` is JSON because it contains the timeline,
annual history, event details, city/map context, selected scenario plans, and
forecast steps. The current schema does not use a separate agent-step table.

## 4. Request and input model

`CityInput` contains:

- `placements`: up to 900 `{x, y, type}` records (`0 <= x < 30`, `0 <= y < 30`);
- `mastery`: lesson key to score, from 0 to 6 (`MAX_LESSON_MASTERY_SCORE`);
- optional ordered `lesson_path` of 21 unique first-easy lesson keys, one per category;
- optional `rule_id`;
- optional `city_map_id`.

When `lesson_path` is omitted, category unlocks still require a mastery score
of at least 3 on that category's first easy lesson. The engine loads:

1. the selected `SimulationRule`;
2. one weather, economics, and demographics record (`SimulationInputs`);
3. the complete ordered weather, economics, and demographics catalogs;
4. published English building and lesson definitions;
5. optional city-map demographics (`CityMapBaseDemographics`), annual rates (`CityMapAnnualRates`), housing thresholds (`HousingThresholds`), geography (`CityMapGeography`), river, and protected areas.

Without an explicit rule ID, the engine selects the active rule with the
largest database ID. Supported rule types are `deterministic` and `hybrid`.
Hybrid rules additionally load the forecast model described by
`agent_config.model`.

### Validation

Before a run, the engine verifies (using strict type-guarded numeric checks via
`_is_finite_number` that reject booleans and non-finite floats):

- the selected records and referenced model data exist;
- the horizon is 1–10 decades (`MIN_DECADES` to `MAX_DECADES`);
- weather disaster probability is within 0–1 (defaulting to `DEFAULT_WEATHER_DISASTER_PROBABILITY = 0.05`);
- weather resilience cap is within 0–1;
- unrest year is a whole decade (`unrest_year % 10 == 0`) inside the horizon;
- unrest threshold and unrest loss are within 0–100;
- lesson impact scale is finite and non-negative, and pollution normalizer is finite and greater than 0;
- demographic growth is within `-0.2` to `0.3`, people per home is within `(0, 100]`, and economic recession severity is within `0` to `100`;
- placements use known buildings, unique cells, valid map terrain, and valid coordinates;
- ports, ferry terminals, flood barriers, and flood pumping stations occupy
  unprotected land sharing an edge with a river cell; ponds and drainage
  channels follow the normal land-placement rules;
- street lighting must occupy an unprotected road tile rather than a river;
- placed buildings are unlocked by lesson mastery (minimum score `MIN_BUILDING_UNLOCK_MASTERY = 3`) or the ordered lesson path;
- at least one residential building exists for timeline execution;
- a valid economic baseline exists and both initial and planned economic scenarios match the v3 `EconomicsSeed` schema.

Invalid client input returns a 4xx error (`404` or `422`); unavailable or
malformed catalog, rule, or model data returns an explicit service error (`500`
or `503`).

## 5. City metrics

`CityMetricsCalculator` is initialized via `CityMetricsConfig` and builds
housing capacity from map housing units plus placed residential buildings.
Initial population comes from map base population when available; otherwise it
is `people_per_home × housing units`.

The calculator returns:

- `pop`: rounded population (`math.floor(value + 0.5)`);
- `wb`: Wellbeing, clamped to 0–100;
- `we`: Wealth, clamped to 0–100;
- `ha`: Happiness, clamped to 0–100;
- `housing`: occupancy, vacancy, supply/demand, shortage/oversupply, and
  investment indicators (`calculate_housing_metrics`).

Core metric inputs (`_compute_raw_metric_scores` and `_apply_housing_and_custom_effects`) are:

- service capacities (`SERVICE_BUILDINGS`: `clinic`, `market`, `school`, `hall`) covered relative to population: $\min(1, \text{capacity} / \text{population})$;
- employment capacity (`EMPLOYMENT_BUILDINGS`: `factory`, `market`) covered relative to population;
- green access (`GREEN_ACCESS_BUILDINGS`: `park`, `market`) within a two-tile Chebyshev radius (`CHEBYSHEV_ACCESS_RADIUS = 2`) of residences;
- factory pollution within a two-tile Chebyshev radius, normalized by `placed_housing_units × pollution_normalizer`;
- bridge connectivity across the configured river (applying bridge happiness impact as isolation penalty when both banks are occupied without a bridge);
- lesson impacts for categories represented in the city, scaled by `score / 6 × lesson_impact_scale` and clamped to `[-10, 10]` (`MAX_LESSON_METRIC_EFFECT`);
- configured impact scores for non-core buildings (`custom_buildings`), scaled by `count × mastery × impact × BUILDING_IMPACT_SCALE`;
- housing effects:
  - Wellbeing gains `10 × housing_availability_rate` (`HOUSING_AVAILABILITY_WELLBEING_WEIGHT`) when residential buildings are placed;
  - Wealth loses $\min(10, \text{housing\_surplus} \times 20)$ (`HOUSING_SURPLUS_WEALTH_WEIGHT`);
  - Happiness loses $\min(10, \text{housing\_shortage} \times 15)$ (`HOUSING_SHORTAGE_HAPPINESS_WEIGHT`).

Building capacity and lesson mastery are applied before service coverage and
weather mitigation are calculated. Layout-only values (`pollution_ratio`,
`green_ratio`, `employment_capacity`, `service_capacities`, `lesson_effects`,
`isolation`, `custom_buildings`) are cached in `_StaticCityMetrics`;
population- and market-dependent values (`average_household_size`,
`investment_index`) are updated via `set_market_conditions()` as the timeline
advances and restored via `reset_market_conditions()` at the start of each
`timeline()` run.

Mastery for an unlocked building is `0.5 + score / 6` (`BASE_MASTERY_MULTIPLIER = 0.5`,
`MAX_LESSON_MASTERY_SCORE = 6`); buildings with `unlockLesson == -1` use a
multiplier of `1.0`. The engine loads only lessons referenced by mastery or the
path. Ordered lesson paths use category scores from
`lesson_progression.unlocked_category_scores`.

## 6. Timeline execution

`timeline()` resets calculator market conditions, validates prerequisites, and
runs `horizon = decades × 10` years (`YEARS_PER_DECADE = 10`) using
`_TimelineState` and `_step_timeline_year()`:

1. Validate the initial population and city prerequisites (`_validate_timeline_inputs`).
2. Calculate starting infrastructure and education access indices (`_infrastructure_indices`):
   - $\text{infrastructure\_index} = \min(100, 50 + \frac{\text{infrastructure\_capacity}}{\text{initial\_population}} \times 50)$
   - $\text{education\_access\_index} = \min(100, \frac{\text{education\_capacity}}{\text{initial\_population}} \times 100)$
3. Delegate to `_SimulationScenarioPlanner.plan_scenarios(horizon)` to select and
   validate one demographic and one economic non-baseline scenario for every
   five-year stage (`SIMULATION_STEP_YEARS = 5`).
4. Delegate to `_SimulationScenarioPlanner.plan_weather(horizon)` to build
   `_WeatherPlan`:
   - schedule one weather profile per five-year stage (avoiding consecutive
     duplicate weather types when possible, and preferring the map's
     `popular_weather_conditions` when configured);
   - independently sample weather disaster years using
     `weather_disaster_probability`;
   - ensure any sampled disaster year whose scheduled profile is `reference` or
     `benign_weather` is replaced with an eligible hazard profile.
5. Advance years `1` through `horizon` via `_step_timeline_year()`:
   - at the start of each five-year window (`stage_start = stage_year - 4`),
     `_prepare_timeline_stage()` resolves the stage's scenarios and optional
     hybrid forecast;
   - at the five-year boundary (`current_year == stage_year`),
     `_activate_timeline_stage()` activates the stage's growth rate, recession
     severity, and household size (`people_per_home`);
   - `_advance_timeline_year()` advances `HistoricalSimulationEngine` by one
     year and updates `CityMetricsCalculator` market conditions with the new
     `investment_index`;
   - `_process_weather_year()` evaluates any scheduled disaster event, updates
     decaying weather effects (`_update_active_weather_effects`), checks weather
     safety penalties (`_apply_weather_safety_penalty`), and records the year in
     `annual_history`;
   - at each five-year checkpoint (`current_year == stage_year`),
     `_record_timeline_stage()` builds `_TimelineStageOutcome`, updates
     resilience (`_update_timeline_resilience`), and appends the checkpoint row
     to `state.results`, stopping early if `state.collapse_year` is set.

Annual transitions use the previous year's demographic and economic state. The
historical engine applies cohort changes, migration, housing feedback,
employment, wages, investment, inflation, business closures, and scenario
drivers.

### Deterministic and hybrid stages

For a deterministic rule, the selected demographic growth, economic recession
severity, and weather severity are used directly.

For a hybrid rule, `_SimulationScenarioPlanner.forecast_stage()` invokes
`DefaultForecaster.predict()` with:

```text
weather severity
recession severity
growth per decade
forecast horizon = ceil(stage year / 10)
```

It returns bounded `p10`, `p50`, and `p90` values for all three targets. The
timeline uses the `p50` values for `growth_per_decade`, `recession_severity`,
and (when the event weather type matches the stage weather type)
`weather_severity`; the full forecast step is retained in `self.forecasts`.
The model artifact must pass its filename, SHA-256, feature contract, and
numeric-parameter checks. Contract `eudapolis-forecast-v3` also verifies the
weather-catalog checksum. Forecasts are synthetic and are not evidence of
real-world predictive accuracy.

## 7. Events and resilience

### Historical events

`HistoricalSimulationEngine` coordinates demographic and economic event
profiles. With a scenario plan, event drivers are blended into annual
transitions and their active/recovering state is returned in
`historicalEvents`.

### Weather

Weather opportunities occur at years 5, 10, 15, and so on. The configured
disaster probability is sampled independently for each opportunity:

- reference profiles do not create a disaster impact;
- hazardous profiles calculate exposure, vulnerability, and mitigation via
  `calculate_weather_effect()`;
- relevant building capacities are multiplied by mastery;
- negative impacts are reduced by mitigation up to `weather_resilience_cap`;
- if a weather event has a negative impact on an indicator and the resulting
  combined score (`metric + economy_delta + current_weather_effect`) falls below
  `50` (`CRITICAL_METRIC_THRESHOLD`), the onset penalty is `10` for resolved
  severity at least 50 and `5` for lower severity;
- effects can persist into later years (`weather_effect_at_year`) and are
  reported at subsequent five-year checkpoints as `weather_recovery` events.

The current map model does not provide calibrated local hazard exposure.
Weather exposure and vulnerability therefore default to citywide factors in
the weather service.

### Unrest, economic penalties, and collapse

At each five-year checkpoint (`_create_timeline_stage_outcome`):

- **Economic and demographic event penalties:** negative shocks are assessed
  once at onset, accumulated for the next checkpoint, and are not repeated for
  recovery. Economic scenarios qualify when their database severity is positive
  and a configured economic effect is negative or an economic rate is adverse
  relative to the stored baseline. Severity at least 70 costs 10
  when Wealth is below 35; qualifying negative shocks cost 5 when Wealth is
  35–49. Demographic decline or rapid growth under housing shortage costs 10
  when the immediate shock has magnitude at least 0.1 and Wellbeing or
  Happiness is below 35, or 5 when the weaker indicator is 35–49. Rapid growth
  means configured growth of at least 0.1 per decade or a positive immediate
  shock of at least 0.1. Positive and neutral events have no direct penalty.
- **Weather stage effects:** if any weather event has occurred during the run,
  current rounded lingering weather effects are added to Wellbeing, Wealth, and
  Happiness, and active weather effects from prior stages are appended as
  `weather_recovery` events.
- **Unrest:** at `unrest_year`, Happiness below `unrest_threshold` reduces
  Happiness by `unrest_loss`, adds a resilience penalty of `10`
  (`UNREST_PENALTY`), and records `unrest_after_low_happiness` (otherwise
  `city_remained_calm`).

Seeded maps use a deterministic coordinate-derived initial resilience from 1 to
30, stored as `metadata.initial_resilience`; the default map and maps without
that field use 20. These are synthetic game values. Resilience and collapse
(`_update_timeline_resilience`) are then updated:

- Wellbeing, Wealth, and Happiness are clamped to `0–100` (`MIN_SCORE` to `MAX_SCORE`);
- based on `minimum_score = min(wellbeing, wealth, happiness)`:
  - `minimum_score >= 70` (`RESILIENCE_THRIVING_THRESHOLD`): resilience gains `+6` (`RESILIENCE_THRIVING_GAIN`);
  - `50 <= minimum_score < 70` (`RESILIENCE_STABLE_THRESHOLD`): resilience changes by `-4` (`RESILIENCE_STABLE_LOSS`);
  - `35 <= minimum_score < 50` (`RESILIENCE_FRAGILE_THRESHOLD`): resilience changes by `-15` (`RESILIENCE_FRAGILE_LOSS`);
  - `minimum_score < 35`: resilience changes by `-30` (`RESILIENCE_CRITICAL_LOSS`);
- accumulated stage `penalty` is subtracted and resilience is capped at `100`;
- if `resilience <= 0`, resilience is clamped to `0`, `collapse_year` is set to
  `year`, and the simulation stops.

## 8. Run outputs

Each checkpoint contains:

- `yr`, `pop`, `wb`, `we`, `ha`, `R`;
- `housing` indicators;
- `resilience_impacts` containing event types, profile names, onset years, and
  pre-clamp resilience penalties. The summary collects these for the result UI;
- `w` (weakest metric `[name, score]`) and `dead` (collapse year, or `0`);
- `eventType` and `eventOutcome` (summarized across `REPORTABLE_EVENT_TYPES`:
  single event's `(type, outcome)`, `("multiple", None)` when multiple reportable
  events occur, or `(None, None)`);
- `events` (detailed stage events);
- `demographics` and `economy` state;
- `historicalEvents` and `weatherEffect`.

The persisted result also contains:

- `initial_metrics`;
- the five-year `timeline`;
- complete `annual_history`;
- `summary`;
- `city_context`, map geometry, and saved-state revision;
- `historical_events` definitions;
- `inputs` snapshot (selected inputs, scenario plans, and weather plans);
- `forecast` model identity and forecast steps for hybrid runs;
- building, metric-reference-building, lesson, and rule metadata used by the run.

### Summary and outcome

`summary()` computes the final score as the rounded combination of:

```text
50% × average(Wellbeing, Wealth, Happiness)
+ 30% × Resilience
+ 20 × average mastery / 6
```

(`SUMMARY_CITY_METRICS_WEIGHT = 0.5`, `SUMMARY_RESILIENCE_WEIGHT = 0.3`,
`SUMMARY_MASTERY_WEIGHT = 20`). If the city collapsed (`dead > 0`), the score is
multiplied by `dead / 100`. The outcome is:

- `collapsed` when the final collapse year is non-zero;
- `flourishing` when all three city metrics are at least `80` (`CITY_SCORE_TARGET`)
  and resilience is at least `76` (`RESILIENCE_TARGET`);
- `fragile` otherwise.

Non-flourishing summaries include `planning_suggestion`: the indicator with
the largest absolute point deficit relative to its flourishing target (80 for
each city metric and 76 for resilience). Ties are resolved in the order
Wellbeing, Wealth, Happiness, then Resilience. Flourishing summaries have no
planning suggestion. The score formula and outcome thresholds remain unchanged.
The summary rejects missing, non-finite, or out-of-range final scores and
invalid collapse years rather than producing misleading results. The results
card shows the selected focus and its final score with general planning
guidance, not a diagnosis of the cause or a guaranteed improvement. Existing
saved suggestions remain unchanged; older runs without `planning_suggestion`
use their final checkpoint's weakest metric.

## 9. Clean code and engineering standards

`backend/game_agents/simulation.py` follows the standards defined in
[`skills_python_clean_code.md`](skills_python_clean_code.md):

- **Single Responsibility & Modularity:** Layout metric calculations are
  encapsulated in `CityMetricsCalculator` (configured via `CityMetricsConfig`
  and cached in `_StaticCityMetrics`), scenario and weather scheduling in
  `_SimulationScenarioPlanner` and `_WeatherPlan`, and timeline state/step
  transitions in `_TimelineState`, `_AnnualStepContext`, and
  `_TimelineStageOutcome`.
- **Symbolic Constants:** Domain thresholds, weights, and bounds (`MIN_DECADES`,
  `MAX_DECADES`, `CHEBYSHEV_ACCESS_RADIUS`, `CRITICAL_METRIC_THRESHOLD`,
  `RESILIENCE_*`, `SUMMARY_*`, etc.) are defined as named module constants
  instead of magic numbers.
- **Function Size & Parameter Limits:** Every function and method is under 50
  lines, takes at most 5 parameters, and has explicit type annotations and
  docstrings.
- **Strict Validation & Type Safety:** Input validation uses `_is_finite_number`
  (`TypeGuard[int | float]`) to reject booleans and non-finite floats, and
  explicitly checks nullable database records before use with zero static type
  diagnostics.
- **PEP 8 Formatting:** All lines adhere to the 79-character line length cap.

## 10. Persistence and replay boundaries

`run_and_save_city_simulation()` uses the profile's latest server-saved city
for the selected map. A missing saved city is rejected (`409`). The metrics
preview can still calculate against the submitted layout without persisting a
run.

The run snapshot records selected input values, public metadata, planned
scenarios, weather profiles, event years, rule ID/version, model ID, and model
checksum. This protects the result from losing its selected inputs when seed
records change. However, rules and input records remain editable in the
database, and scenario selection uses `SystemRandom`; the rule ID alone does
not guarantee bit-for-bit replay. Exact replay would require immutable
catalogs and a persisted random seed or complete plan.

## 11. Configuration reference

The main rule hyperparameters are:

```json
{
  "decades": 10,
  "unrest_year": 70,
  "unrest_threshold": 55,
  "unrest_loss": 15,
  "lesson_impact_scale": 1.0,
  "weather_resilience_cap": 0.75,
  "pollution_normalizer": 1.2,
  "weather_disaster_probability": 0.05
}
```

The engine also consumes city-map annual rates and housing thresholds when a
map is selected. Building definitions, capacities, category metadata, and
impact scores come from the localized building catalog; the English catalog is
used by the simulation service.

## 12. Future direction

The implementation is intentionally a bounded hybrid engine:

1. keep the deterministic kernel authoritative for validation, state
   transitions, constraints, and scoring;
2. improve the offline synthetic forecaster and compare it with deterministic
   baselines;
3. add immutable rule/model/input manifests and a run seed for reproducibility;
4. add typed planning recommendations only after they can be validated by the
   same kernel;
5. keep any future climate, economics, or demographics agents advisory and
   unable to write final metrics or bypass terrain, capacity, and safety rules.

An autonomous LLM planner, multi-agent execution graph, and real-world
calibration pipeline are not part of the current runtime.

## 13. Related documentation

- [`skills_python_clean_code.md`](skills_python_clean_code.md) — Python clean
  code standards applied across the simulation engine.
- [`database_schema.md`](database_schema.md) — implemented SQLAlchemy tables and
  rule configuration.
- [`FORECAST_TRAINING.md`](FORECAST_TRAINING.md) — synthetic CSV contract,
  training, and model limitations.
- [`backend/services/historical_simulation.py`](../backend/services/historical_simulation.py) —
  annual demographic/economic transitions.
- [`backend/services/weather_simulation.py`](../backend/services/weather_simulation.py) —
  weather mitigation and recovery.
- [`backend/services/simulation_runs.py`](../backend/services/simulation_runs.py) —
  persistence and result snapshots.
- [`eudapolis_simulation_engine.sql`](eudapolis_simulation_engine.sql) — legacy
  design/seed SQL; not a migration for the current schema.
- [`edp_simulation_runs.optional.sql`](edp_simulation_runs.optional.sql) —
  optional proposal, not the implemented run schema.
