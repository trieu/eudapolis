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
| `CitySimulation` | Select rules and input records, validate the city, plan scenarios, run the timeline, and produce the summary. |
| `CityMetricsCalculator` | Calculate population, housing, Wellbeing, Wealth and Happiness from the fixed layout; cache layout-only values. |
| `HistoricalSimulationEngine` | Advance demographic and economic state one year at a time, including causal feedback and historical events. |
| `DefaultForecaster` | Optional checked synthetic model used by `hybrid` rules. |
| `weather_simulation` | Resolve weather severity and apply mitigation, impacts and recovery. |
| `simulation_inputs` | Select random inputs and create a JSON-safe run snapshot. |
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
    validate --> metrics[CityMetricsCalculator]
    runSvc --> timeline[timeline]
    metrics --> previewOut[initial_metrics for preview]

    timeline --> annual[HistoricalSimulationEngine<br/>annual state transitions]
    timeline --> stageMetrics[CityMetricsCalculator<br/>checkpoint metrics]
    timeline --> forecast{Hybrid rule?}
    forecast -->|yes| model[DefaultForecaster<br/>p10 / p50 / p90]
    forecast -->|no| direct[Use selected scenario values]
    timeline --> weatherSvc[Weather service<br/>events, mitigation, recovery]
    annual --> checkpoint[Five-year checkpoints]
    model --> checkpoint
    direct --> checkpoint
    weatherSvc --> checkpoint
    stageMetrics --> checkpoint

    checkpoint --> result[Timeline, annual history,<br/>summary and snapshots]
    result --> snapshot[snapshot_inputs]
    snapshot --> runRow[(edp_simulation_runs)]
```

### Runtime boundaries

| Boundary | Current responsibility | Output |
|---|---|---|
| Input resolution | Read saved state, map configuration, rule references and catalogs. | Validated `CityInput` plus immutable-in-memory run context. |
| Layout calculation | Validate terrain, occupancy, unlocks and calculate initial metrics. | `initial_metrics` and cached layout metrics. |
| Annual kernel | Advance demographics, economy and housing using the prior year's state. | `annual_history` entries. |
| Stage orchestration | Select five-year scenarios, apply optional forecast medians and schedule weather. | Five-year `timeline` rows and forecast steps. |
| Result persistence | Snapshot selected inputs, plans, model identity and outputs. | One JSON `SimulationRun` row for persisted runs. |

The two client paths share `CitySimulation` and metric formulas:

1. **Preview:** `calculate_city_metrics()` builds the engine from the submitted
   layout and returns `metrics()`. It does not run the timeline or write a
   `SimulationRun`.
2. **Persisted run:** `run_and_save_city_simulation()` first replaces the
   submitted layout with the latest server-saved state, runs `timeline()`,
   builds the result and writes `edp_simulation_runs`.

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
| `edp_city_maps` | Optional map identity and initial conditions. | Geometry metadata, river/protected areas, base population, housing, annual rates, popular weather and housing thresholds. |
| `edp_simulation_rules` | Versioned runtime configuration. | `id`, `version`, `active`, `engine_type`, input foreign keys, `hyperparameters`, `agent_config`. |
| `edp_weather_data` | Weather and hazard catalog. | Type, severity, score impacts, duration, recovery and hazard metadata. |
| `edp_economics_data` | Economic scenario catalog. | Scenario name, recession severity and v3 metadata. The `baseline` row is required for timeline runs. |
| `edp_demographics_data` | Demographic scenario catalog. | Growth per decade, people per home and scenario metadata. |
| `edp_buildings` | Building definitions used for validation and metrics. | Key, impact scores, category, capacity, resident multiplier and unlock lesson in `metadata`. |
| `edp_lessons` | Published English lesson mastery and impacts. | Key, language/status, sort order and impact scores. |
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
annual history, event details, city/map context, selected scenario plans and
forecast steps. The current schema does not use a separate agent-step table.

## 4. Request and input model

`CityInput` contains:

- `placements`: up to 900 `{x, y, type}` records;
- `mastery`: lesson key to score, from 0 to 6;
- optional ordered `lesson_path`;
- optional `rule_id`;
- optional `city_map_id`.

The engine loads:

1. the selected `SimulationRule`;
2. one weather, economics and demographics record;
3. the complete weather, economics and demographics catalogs;
4. published English building and lesson definitions;
5. optional city-map demographics, annual rates, housing thresholds, river and protected areas.

Without an explicit rule ID, the engine selects the active rule with the
largest database ID. Supported rule types are `deterministic` and `hybrid`.
Hybrid rules additionally load the forecast model described by
`agent_config.model`.

### Validation

Before a run, the engine verifies:

- the selected records and referenced model data exist;
- the horizon is 1–10 decades;
- weather disaster probability is within 0–1;
- weather resilience cap is within 0–1;
- unrest year is a whole decade inside the horizon;
- demographic, economic and weather values are finite and within supported bounds;
- placements use known buildings, unique cells, valid map terrain and valid coordinates;
- placed buildings are unlocked by lesson mastery or the ordered lesson path;
- at least one residential building exists;
- a valid economic baseline exists for the historical engine.

Invalid client input returns a 4xx error; unavailable or malformed catalog,
rule or model data returns an explicit service error.

## 5. City metrics

`CityMetricsCalculator` builds housing capacity from map housing units plus
placed residential buildings. Initial population comes from map base population
when available; otherwise it is `people_per_home × housing units`.

The calculator returns:

- `pop`: rounded population;
- `wb`: Wellbeing, clamped to 0–100;
- `we`: Wealth, clamped to 0–100;
- `ha`: Happiness, clamped to 0–100;
- `housing`: occupancy, vacancy, supply/demand, shortage/oversupply and
  investment indicators.

Core metric inputs are:

- clinic, school, hall and market effective capacities;
- factory and market employment capacity;
- parks and markets within two tiles of residences;
- factory pollution within a two-tile Chebyshev radius;
- bridge connectivity across the configured river;
- lesson impacts for categories represented in the city;
- configured impact scores for non-core buildings, scaled by the rule's
  `buildingImpactScale`;
- housing availability, surplus and shortage effects.

Building capacity and lesson mastery are applied before service coverage and
weather mitigation are calculated. Layout-only values such as pollution,
green access, service capacity and isolation are cached; population- and
market-dependent values are recalculated as the timeline changes.

Mastery for an unlocked building is `0.5 + score / 6`; buildings with no lesson
requirement use a multiplier of 1. Ordered lesson paths use category scores
from `lesson_progression.category_scores`.

## 6. Timeline execution

`timeline()` uses `horizon = decades × 10` and performs these steps:

1. Validate the initial population and city prerequisites.
2. Calculate starting infrastructure and education access indices.
3. Plan one demographic and one economic non-baseline scenario for every
   five-year stage.
4. Plan one weather profile for every five-year stage, preferring the map's
   configured popular conditions when available.
5. Independently sample actual weather disasters at each five-year opportunity.
6. Advance years 1 through `horizon`.
7. At each five-year checkpoint, apply events, clamp metrics, update resilience,
   and append one reportable timeline row.

Annual transitions use the previous year's demographic and economic state. The
historical engine applies cohort changes, migration, housing feedback,
employment, wages, investment, inflation, business closures and scenario
drivers. The active household size and growth/recession inputs change at each
five-year stage.

### Deterministic and hybrid stages

For a deterministic rule, the selected demographic growth, economic recession
severity and weather severity are used directly.

For a hybrid rule, `DefaultForecaster.predict()` receives:

```text
weather severity
recession severity
growth per decade
forecast horizon = ceil(stage year / 10)
```

It returns bounded `p10`, `p50` and `p90` values for all three targets. The
timeline uses the `p50` values; the full forecast step is retained in the
result. The model artifact must pass its filename, SHA-256, feature contract
and numeric-parameter checks. Contract `eudapolis-forecast-v3` also verifies
the weather-catalog checksum. Forecasts are synthetic and are not evidence of
real-world predictive accuracy.

## 7. Events and resilience

### Historical events

`HistoricalSimulationEngine` coordinates demographic and economic event
profiles. With a scenario plan, event drivers are blended into annual
transitions and their active/recovering state is returned in
`historicalEvents`.

### Weather

Weather opportunities occur at years 5, 10, 15, and so on. The configured
disaster probability is sampled independently for each opportunity. A selected
weather profile may be benign/reference or hazardous:

- reference and benign profiles do not create a disaster impact;
- hazardous profiles calculate exposure, vulnerability and mitigation;
- relevant building capacities are multiplied by mastery;
- negative impacts are reduced by mitigation up to `weather_resilience_cap`;
- effects can persist into later years and are reported as recovery events.

The current map model does not provide calibrated local hazard exposure.
Weather exposure and vulnerability therefore default to citywide factors in
the weather service.

### Unrest and collapse

At `unrest_year`, Happiness below `unrest_threshold` reduces Happiness by
`unrest_loss` and adds a resilience penalty. Additional penalties apply when
weather or recession effects leave a metric below the configured safety
thresholds.

At each five-year checkpoint:

- Wellbeing, Wealth and Happiness are clamped to 0–100;
- resilience gains 6 when the weakest metric is at least 70;
- resilience loses 4, 15 or 30 when the weakest metric is below 70, 50 or 35;
- event penalties are subtracted;
- resilience is capped at 100;
- the run collapses and stops when resilience reaches 0.

## 8. Run outputs

Each checkpoint contains:

- `yr`, `pop`, `wb`, `we`, `ha`, `R`;
- housing indicators;
- weakest metric and collapse year;
- reportable event type/outcome and detailed events;
- demographic and economic state;
- historical events and active weather effects.

The persisted result also contains:

- `initial_metrics`;
- the five-year `timeline`;
- complete `annual_history`;
- `summary`;
- city context, map geometry and saved-state revision;
- historical event definitions;
- selected inputs, scenario plans and weather plans;
- forecast model identity and forecast steps for hybrid runs;
- building, metric-reference-building, lesson and rule metadata used by the run.

### Summary and outcome

The final score is the rounded combination of:

```text
50% × average(Wellbeing, Wealth, Happiness)
+ 30% × Resilience
+ 20 × average mastery / 6
```

If the city collapsed, the score is multiplied by its final
`dead / 100` factor. The outcome is:

- `collapsed` when the final collapse year is non-zero;
- `flourishing` when all three city metrics are at least 80 and resilience is
  at least 76;
- `fragile` otherwise.

## 9. Persistence and replay boundaries

`run_and_save_city_simulation()` uses the profile's latest server-saved city
for the selected map. A missing saved city is rejected. The metrics preview
can still calculate against the submitted layout without persisting a run.

The run snapshot records selected input values, public metadata, planned
scenarios, weather profiles, event years, rule ID/version, model ID and model
checksum. This protects the result from losing its selected inputs when seed
records change. However, rules and input records remain editable in the
database, and scenario selection uses `SystemRandom`; the rule ID alone does
not guarantee bit-for-bit replay. Exact replay would require immutable
catalogs and a persisted random seed or complete plan.

## 10. Configuration reference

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
map is selected. Building definitions, capacities, category metadata and
impact scores come from the localized building catalog; the English catalog is
used by the simulation service.

## 11. Future direction

The implementation is intentionally a bounded hybrid engine:

1. keep the deterministic kernel authoritative for validation, state
   transitions, constraints and scoring;
2. improve the offline synthetic forecaster and compare it with deterministic
   baselines;
3. add immutable rule/model/input manifests and a run seed for reproducibility;
4. add typed planning recommendations only after they can be validated by the
   same kernel;
5. keep any future climate, economics or demographics agents advisory and
   unable to write final metrics or bypass terrain, capacity and safety rules.

An autonomous LLM planner, multi-agent execution graph and real-world
calibration pipeline are not part of the current runtime.

## 12. Related documentation

- [`database_schema.md`](database_schema.md) — implemented SQLAlchemy tables and
  rule configuration.
- [`FORECAST_TRAINING.md`](FORECAST_TRAINING.md) — synthetic CSV contract,
  training and model limitations.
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
