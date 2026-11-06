# Eudapolis Simulation Engine

## Technical Design: ML-Assisted, Multi-Agent Urban Simulation

**Document version:** 1.1<br>
**Database target:** PostgreSQL 16+  
**Core data model:** 4 requested tables  
**Status:** Current implementation summary followed by proposed architecture<br>
**Product principle:** Build for People. Plan for Generations.

---

## 1. Executive summary

### Implemented today

The running application uses [`CitySimulation`](../backend/game_agents/simulation.py)
and [`DefaultForecaster`](../backend/game_agents/forecast.py), not the
multi-agent orchestration described later in this proposal. Its SQLAlchemy
tables are in the default database schema; see
[`database_schema.md`](database_schema.md). The SQL examples in this folder
describe a **different proposed** `edp` schema and are not migrations.

Hybrid rules use the rule's configured synthetic forecaster at every five-year
stage, with that stage's selected weather, economic and demographic scenarios.
The model's horizon feature is measured in decades, so a stage year maps to the
next integer decade (`ceil(stage year / 10)`); the 5- and 10-year stages both
use horizon 1 but receive forecasts from their own scenario inputs. The
deterministic kernel applies each stage's forecast medians and advances
demographics and economics annually, while exposing city metrics at five-year
checkpoints.
Rules select the highest active ID by default. Each run stores the selected
input values and public metadata with its timeline, historical events,
forecast, rule ID/version and summary, so changing a seed row later does not
rewrite the run's inputs.

Simulation runs use the profile's latest server-saved placements, mastery and
lesson path for the selected map, not the live layout submitted in the
request. A missing saved city is rejected; the metrics preview still uses the
submitted live layout. A run captures the saved-state revision, map geometry
and public metadata, placed building definitions, core metric reference
definitions (including unplaced types), mastered lesson impacts,
rule hyperparameters, selected scenarios and same-type weather profiles.
The map grid controls placement validity, river connectivity and protected
areas; it does not define local hazard exposure or calibrate macroeconomic
impacts. Unsaved browser edits are not used in the run.

`CitySimulation` handles rule selection, input validation and timeline
orchestration. Its `CityMetricsCalculator` collaborator owns metric formulas
and reuses values that depend only on the fixed city layout. Nearby-building
checks use a bounded spatial lookup, and population-independent effects are
calculated once per run; changing the population or forecast still recalculates
the dynamic service coverage. These are implementation optimizations only and
do not change the simulation formulas.

Backend modules use the shared logger in
[`backend/utils/logging_utils.py`](../backend/utils/logging_utils.py).
The log directory is configured by `LOG_DIRECTORY` through `EudapolisConfig`;
`.env.example` sets it to `./logs`. Simulation and forecast model-load events
are written to `backend.log` inside that directory. The file rotates at 10 MiB
and retains up to five backups. Log entries contain
operational metadata, not submitted payload values. Successful administrator
and moderator mutations record the actor, action, resource and field names.
The existing `.gitignore` rule excludes the log directory.

V2 trains on 1,200 synthetic scenarios and calibrates on 400 different
scenarios. On 400 held-out v1-dataset rows its MAE is approximately
0.2053 flood, 0.1951 recession, and 0.00007951 growth per decade, versus
0.2075, 0.1972 and 0.00007995 for v1. This is a synthetic benchmark only,
not evidence of accuracy for real cities. See
[`FORECAST_TRAINING.md`](FORECAST_TRAINING.md) for the CSV contract, offline
trainer, and limitations; the [sample CSV](forecast_training_sample.csv)
contains invented data only. Real-data models are not supported for live
deployment by the current API, which labels forecasts as synthetic.

### Proposed direction

Eudapolis should evolve from a fixed-rule city builder into a **hybrid urban-systems simulator**. Machine-learning models forecast external conditions and city dynamics; AI agents coordinate specialist analysis and propose interventions; a deterministic simulation kernel enforces game rules, physical constraints and scoring.

The four core tables are:

1. `edp_weather_data` — weather observations, forecasts and scenario conditions.
2. `edp_economics_data` — economic indicators in extensible long format.
3. `edp_demographics_data` — aggregated population cohorts and demographic indicators.
4. `edp_simulation_rules` — versioned simulation configuration, hyperparameters, model references, AI-agent definitions, execution graph and guardrails.

**Important design decision:** `edp_simulation_rules` is a versioned *release manifest*. It stores configuration and references to deployed model versions. It does not store trained model binaries, and it should not be used to store individual simulation results.

The proposed four tables are a foundation for data and configuration. The
implemented application already stores completed runs in its own
`edp_simulation_runs` table; the proposed run ledger and agent-step trace would
add stronger lineage and are not the implemented schema.

## 2. What the current game already simulates

The current Eudapolis mechanics provide a useful deterministic baseline. The ML engine should first learn to extend and calibrate this baseline, not discard it.

| Existing mechanic | Current behaviour to parameterize |
|---|---|
| Population | Fractional people-per-home input; five annual age cohorts, cohort births/deaths, aging and separate domestic/international migration. The selected growth-per-decade rate is an annualized net-growth target. |
| Employment | Factory capacity: 12 jobs; market capacity: 8 jobs. |
| Pollution | Factories affect nearby homes within a two-tile Chebyshev radius. |
| Green access | Parks and markets benefit homes within a two-tile Chebyshev radius. |
| Service capacity | Clinic, school and community hall capacity 30; market service capacity 40 comes from a rule hyperparameter and is separate from its 8-job employment capacity. |
| Mastery and unlocks | Mastery multiplies supported building effects by `0.5 + score / 6` (up to 1.5). A lesson score of 3 passes; with a lesson path, categories unlock in order. |
| Economic scenarios | Annual GDP growth, inflation, unemployment, wages, investment, closures and derived macro indices; v3 scenarios do not receive a separate flat recession penalty. |
| Weather | A new opportunity every five years; relevant building capacities contribute to protection. |
| Unrest | Year 70; low happiness can trigger a penalty. |
| City objectives | Wellbeing, Wealth and Happiness must each reach at least 80 for a Prosperous result; integer resilience must be greater than 75. |

The implemented backend reads many values from rule hyperparameters, city
placements and selected seed records. The annual rates and event effects below
are synthetic game assumptions; they are not calibrated forecasts for real
cities.

### Catalog values used by the current simulation

[`data/seed/catalog.json`](../data/seed/catalog.json) is the source for seeded
building definitions. Its impact arrays are ordered as **Wellbeing, Wealth,
Happiness** and are copied to the backend's named `impact_scores`. The eight
core building types (`home`, `factory`, `market`, `bridge`, `park`, `clinic`,
`hall` and `school`) have dedicated metric formulas. Other buildings use the
population-weighted contribution
`count * people_per_home / population * mastery * impact`; their impact scores
therefore use a different scale from the core scores. These values are game
balance coefficients, not measured effects.

The core factory's negative Wellbeing and Happiness impacts also define the
clean-city starting contributions in the current formula:
`-factory_impact * (1 - pollution_ratio)`. Consequently a city with housing
but no factory still uses the factory definition, and changing that definition
changes its starting scores. Nearby factories reduce those contributions; at
the catalog's current values, the clean-city contributions are 30 Wellbeing
and 25 Happiness. This existing rule is not a direct negative modifier per
factory, and the displayed impact values alone do not describe the whole
formula.

Building `capacity` is a population-equivalent input, not a universal service
stat: the kernel uses it for factory/market employment, clinic/school/hall
services, education access, configured infrastructure categories and weather
mitigation. The market's service coverage uses the separate
`market_service_capacity` rule value (40 in the baseline ruleset), while its
catalog capacity (8) remains its employment capacity. A capacity of zero adds
no capacity to a formula. Weather mitigation is category-based and reduces
negative impacts; positive weather impacts are not reduced.
In particular, the recycling center and waste facility have capacities of 20
and 30 respectively, so their sanitation capacity contributes to mitigation
for applicable flood and heavy-rain profiles and to the infrastructure index.
The capacity figures are synthetic population equivalents, not real-world
facility throughput.

Building `cost` is one-time placement energy; removing a building refunds
`floor(cost / 2)`. Category `energyCost` is a planning reference and is not
charged by the current game. `unlock` is the category's catalog index, not the
mastery threshold: it must match `unlockCategoryId` (except the starter home,
which uses `-1` and no category). With a lesson path, a player unlocks the
categories sequentially by passing each lesson at score 3; without a path, the
mapped lesson for that building must have a score of at least 3. The catalog
validator enforces the category-index mapping, so changing unlock progression
also requires coordinated lesson-order changes.

The seed operation synchronizes catalog-backed statistics for existing English
and Vietnamese building rows, then invalidates their content caches. It
overwrites administrator edits to catalog-owned statistics on those rows;
back up or reconcile such edits before re-seeding. Previously saved simulation
runs keep their original result snapshots. Runs saved before
`metric_reference_buildings` was added do not contain those reference values
and cannot be retroactively reconstructed from later catalog changes.

## 2.1 Implemented annual demographic and economic model

The run starts with
`initial_population = people_per_home * residential_home_equivalents`.
Residential capacity is fixed to the placed city layout for the run. The
population is initialized across five cohorts (`0_14`, `15_24`, `25_44`,
`45_64`, `65_plus`); seed metadata may override the default age shares and
age-specific fertility/mortality rates. Fertility and mortality are annual
rates per 1,000 people; event-profile rates blend from defaults according to
the event's active/recovery factor, while structural profile rates persist.
Cohort aging transfers residents between age groups without changing total
population. The reported life-expectancy estimate is a synthetic abridged
life-table estimate from those mortality rates.

For each year `t`, the demographic accounting is:

```text
population[t+1] = population[t] + births - deaths
                  + domestic_migration + international_migration
```

The legacy `growth_per_decade` fraction `g` gives a target net change of
`population[t] * ((1 + g) ** 0.1 - 1)` per year. Natural change (births minus
deaths) is subtracted from that target to derive baseline migration; lagged
economic conditions add a separate bounded migration rate. Normal and
recovery migration flows are capped to 10% of the current population per year.
Event-specific direct cohort shocks are bounded by the affected cohort and
applied once at the event start, with subsequent recovery represented as
bounded migration flows.

The economy begins from the required `baseline` economic profile. Selected and
baseline economic records must satisfy the v3 schema; missing or older records
fail explicitly rather than falling back to another profile. Rate
fields such as GDP growth, inflation, unemployment, wage growth, interest,
and investment are percentage points per year. For v3 scenarios, business
closure is a cumulative percentage over the active window. GDP, prices,
income, consumption, investment and business counts are dimensionless indices
starting at 100. Tax revenue, spending, debt, poverty and inequality are
bounded ratios or indices as named in each annual state. Recession severity
remains a 0–100 scenario stress input; it is not interpreted as a GDP
contraction percentage. Structured scenarios move rates toward their metadata
targets during the active/recovery factor. V3 profiles do not receive an
additional flat diversity-based recession penalty.
At each economic-event stage, the existing resilience rule still
applies a five-point penalty when a non-baseline scenario starts and
Wealth is below 50. Economic scenarios are reported through the historical
event record, rather than a second recession event.

V3 events start at five-year stages. Their month-level
factors ramp over one, three or twelve months for sudden, rapid or gradual
onset, respectively, and decline linearly during recovery; the annual model
uses the arithmetic mean of the twelve monthly factors. Active fractions use
the exact month duration. A scenario's cumulative business closure fraction
`p` over `m` months becomes `1 - (1 - p) ** (n / m)` for the `n` active
months in an annual step; baseline closure applies only to the remaining
months. Other modelled unemployment and consumption effects are separate.

Aggregate and business investment have separate indices. Their v3 percentage
deviations are applied relative to a baseline trajectory via successive factor
ratios, not compounded as a new growth rate. Property-market valuation and
productive-capital deviations are separate indices; neither is added directly
to GDP or net worth. Income, revenue, trade, productivity and Gini-point
deviations are applied to their corresponding indicators. A migration-rate
signal is reported in `net_migration_change_per_1000`; this engine does not
convert it into population. Annual results, event progress, selected scenario
metadata and the baseline profile are saved with the run.

Current limitations: the runtime assumes citywide unit exposure for economic
scenarios; sector/asset lists are descriptive and
are not weighted against a local economic inventory. There is no full
stock-flow balance sheet, owner-specific net worth or durable
structural regime transition. Asset and capital indices are deviations that
return toward their prior trajectory as the factor recovers, not a calibrated
reconstruction model. These approximations do not implement every requirement
in the economics specification.

The interest-rate path is a synthetic rule: it responds to the scenario's
configured rate when present, excess inflation and recession stress, then
reduces investment growth. Disposable income is a bounded income index adjusted
for unemployment and lagged poverty; consumption responds to its real change,
and weak consumption can increase closures or reduce business creation.
Business survival is derived as `100 - business_closure_pct`. These derived
relationships are game calibration assumptions, not estimated elasticities.

The annual update order uses previous-year demographic and economic states to
calculate bounded housing pressure, fertility, migration and productivity
feedback. It then advances macroeconomic state and cohort accounting; the
result is sampled every five years for city metrics and resilience scoring.
A fresh demographic and economic scenario starts at each stage. Overlapping
scenario rates and economic impacts use weights proportional to their active
or recovery factors, normalized when their total exceeds one; each event keeps
its own duration and recovery. Their direct effects, recovery factors and
event snapshots are saved in the run; the simulation log labels active events
and recoveries. Weather opportunities recur every five years, independently
selecting a profile for each opportunity.
Consecutive weather types differ when alternatives exist; each event uses its
own severity, impacts and recovery. Planned years and profiles are saved with
the run. Current maps have no calibrated
hazard footprints or regional exposure, so demographic/economic historical
events and weather effects are citywide scenario inputs.

This design deliberately avoids inventing parcel-level risks, historical
probabilities, or measured forecasts. Synthetic scenario rates are illustrative
and suitable for game progression and controlled testing only. Existing
development databases with an integer `people_per_home` column must be
recreated to use fractional values; no migration is provided.

## 3. Design principles

### 3.1 Hybrid before ML-only

Use ML where the world is uncertain or data-driven:

- forecast weather hazards and climate exposure;
- forecast jobs, wages, inflation, rents and economic shocks;
- forecast population, migration and demographic vulnerability;
- estimate uncertainty and alternative future trajectories.

Use deterministic code for invariants and game mechanics:

- tile terrain validation and placement costs;
- population cannot be negative;
- metrics stay within defined bounds;
- a model cannot place a building on the river unless the bridge rule permits it;
- event sequencing and scoring are versioned and repeatable.

An LLM planning agent may propose actions and explain trade-offs. It must not write final city metrics directly or bypass placement and simulation constraints.

### 3.2 Separate training from simulation inference

Training is an offline pipeline. Simulation runs load approved model versions and perform inference. Do not retrain a model every time a player clicks **Finish city**.

A practical lifecycle is:

1. Ingest and validate source data.
2. Build point-in-time-correct training features.
3. Train and evaluate models offline.
4. Register approved models in MLflow.
5. Publish a new immutable `edp_simulation_rules` version referencing those model versions.
6. Run simulations using that ruleset.

### 3.3 Reproducibility

Each simulation must be attributable to:

- an immutable ruleset version;
- exact model versions, not an unrecorded moving alias;
- a random seed;
- a data snapshot or immutable input manifest;
- a versioned feature contract;
- an engine build/version.

A model alias such as `@champion` can be used during deployment selection, but the resolved model version must be recorded for each run.

### 3.4 Preserve provenance and uncertainty

Every input row records source, source version, data kind and quality score. ML predictions should expose at least a median and lower/upper interval (for example P10/P50/P90), rather than a single opaque number.

### 3.5 No person-level demographic data

The proposed demographics table stores aggregate cohorts only. Do not add names, emails, phone numbers or individual-level records to this simulation data model.

## 4. High-level architecture

```text
Weather providers       Economic datasets       Demographic datasets
       |                       |                         |
       v                       v                         v
 edp_weather_data       edp_economics_data       edp_demographics_data
       \                       |                         /
        \______________________|________________________/
                               |
                               v
                    Feature / Snapshot Builder
                    - point-in-time joins
                    - validation and quality checks
                    - city-map feature extraction
                               |
                               v
                   edp_simulation_rules (version)
                   - simulation parameters
                   - feature and objective contracts
                   - rules and guardrails
                   - model versions and agent graph
                               |
                               v
                    Simulation Orchestrator
              +----------------+----------------+
              |                |                |
              v                v                v
        Climate Agent    Economy Agent    Demographics Agent
           (ML)              (ML)               (ML)
              \                |                /
               \_______________|_______________/
                               |
                               v
                     Urban Planning Agent
                     - proposes interventions
                     - compares scenarios
                     - returns typed recommendations
                               |
                               v
                  Deterministic Simulation Kernel
                  - validates and applies actions
                  - advances each decade
                  - calculates city metrics
                  - triggers recession/flood/unrest
                               |
                               v
                     Resilience / Safety Critic
                               |
                               v
                Simulation result + run/agent trace
```

This diagram is a proposed architecture, not the current runtime. The proposed
run ledger and step trace differ from the implemented completed-run table.

## 5. Core data model

### 5.1 Shared dimensions

The three data tables use these common identifiers:

| Field | Meaning |
|---|---|
| `tenant_id` | Tenant/workspace boundary. |
| `city_id` | City or world being simulated. |
| `region_id` | District, zone, ward, grid or other spatial aggregation key. |
| `scenario_id` | Optional scenario overlay; null means baseline dataset. |
| `data_kind` | `observed`, `forecast`, `scenario` or `synthetic`. |
| `source_name` | Source system/provider or generator. |
| `source_version` | Source dataset or connector version. |
| `source_record_key` | Source-side identity for idempotent ingestion. |
| `quality_score` | Normalized quality estimate from 0.0 to 1.0. |

The sample uses UUIDs for tenant and city IDs, and text for region IDs. A city/region master table can be introduced later if spatial hierarchy and geometry become first-class database entities.

### 5.2 `edp_weather_data`

**Grain:** one weather measurement or forecast for one region/grid cell at one valid time, from one source.

Important time semantics:

- `valid_at`: when the weather condition applies.
- `issued_at`: when a forecast was published. It is required for forecast rows.

The `data_kind` distinction prevents the model from confusing historical observations with forecasts or generated scenarios. `features` is an extension point for provider-specific data such as river level, drainage capacity, air quality or storm category.

### 5.3 `edp_economics_data`

**Grain:** one economic indicator for one city/region, sector and period.

This table uses a *long/tidy* layout: one row per indicator, rather than a very wide table with a column for every possible economic measure. Examples of `indicator_code` include:

- `GDP_GROWTH_YOY`
- `UNEMPLOYMENT_RATE`
- `CPI_INFLATION_YOY`
- `MEDIAN_MONTHLY_WAGE`
- `RENT_INDEX`
- `ENERGY_PRICE`
- `TAX_REVENUE`
- `CONSTRUCTION_COST_INDEX`

`unit_code` defines the unit; `currency_code` is populated only for currency values. Do not compare or combine values with different units or currency bases without an explicit transformation.

### 5.4 `edp_demographics_data`

**Grain:** one aggregate cohort for one city/region and period.

`cohort_scheme` defines the grouping scheme, for example `age_band_v1`. `cohort_key` identifies one cohort within that scheme. Only sum `population_count` across cohorts that are mutually exclusive within the same scheme, region and period. Do not sum overlapping slices such as age-band cohorts and income-band cohorts together.

Useful fields include population, net migration, employment rate, median income, education index and vulnerability index. `attributes` supports future cohort dimensions without requiring an immediate schema migration.

### 5.5 `edp_simulation_rules`

This is the extensibility centre of the design. It is one row per **ruleset key + environment + version**.

| Column | Purpose |
|---|---|
| `rule_set_key`, `version` | Stable logical name and immutable version number. |
| `environment`, `status` | `dev` / `staging` / `prod`; `draft` / `validated` / `active` / `retired`. |
| `engine_mode` | `deterministic`, `ml`, `hybrid` or `multi_agent`. |
| `engine_version`, `config_schema_version` | Engine compatibility and JSON contract version. |
| `simulation_config` | Horizon, time step, population growth, Monte Carlo sample count and seed policy. |
| `feature_config` | Required input features, feature schema and source mappings. |
| `objective_config` | Wellbeing/Wealth/Happiness targets, metric bounds and success criteria. |
| `rule_config` | Deterministic game rules, building costs, capacities, event timing and penalties. |
| `hyperparameters` | Simulation/inference settings and an audit snapshot of model training parameters. |
| `model_config` | Model Registry references, exact model versions, task and input/output contracts. |
| `agent_config` | Agent definitions, dependencies, tools, timeouts, retries and execution graph. |
| `guardrail_config` | Bounds, confidence limits, action constraints and validation policies. |
| `fallback_config` | Deterministic behaviour when an agent fails or confidence is low. |
| `metadata` | Owner, purpose, tags, change log and governance metadata. |
| `config_checksum` | Hash of canonicalized config JSON for integrity checks. |

**Do not put model weights in JSONB.** Store model artifacts in an artifact store / MLflow. Use the ruleset to point at a model version. Model training parameters should be traceable to the ML experiment; the `hyperparameters` column is a runtime configuration and audit snapshot, not the source of truth for the trained artifact.

## 6. AI agent design

### 6.1 Recommended agent roles

| Agent | Type | Responsibility | Output |
|---|---|---|---|
| `climate_forecaster` | ML predictor | Heat, rainfall, flood and hazard forecasts. | Probabilities and P10/P50/P90 forecasts. |
| `economy_forecaster` | ML predictor | GDP/output, employment, wages, inflation, rent and energy forecasts. | Economic indicators by period/sector. |
| `demographics_forecaster` | ML predictor | Cohort population, migration and vulnerability. | Cohort projections. |
| `urban_planning_advisor` | LLM planner | Propose and compare planning interventions. | Typed recommendations with rationale and trade-offs. |
| `resilience_critic` | Deterministic or ML critic | Check guardrails, constraints and objective impacts. | Accept/reject plus validation reasons. |
| `simulation_orchestrator` | Workflow/orchestration service | Resolve dependencies, run agents, retry and record trace. | Run state and agent execution manifest. |

Do not force every role to be an LLM. Forecasting agents should normally be numerical models. LLM agents are better suited to tool-mediated reasoning, explanation and constrained planning proposals.

### 6.2 Agent contract

Each agent definition should contain:

```json
{
  "agent_id": "climate_forecaster",
  "agent_type": "ml_predictor",
  "enabled": true,
  "model_key": "climate_risk",
  "input_contract": "weather_features.v1",
  "output_contract": "climate_risk.v1",
  "depends_on": [],
  "timeout_seconds": 30,
  "max_retries": 2,
  "on_failure": "deterministic_fallback"
}
```

The `agent_config` JSON contains an `agents` array and an `execution_graph`. The schema can later add `tool_allowlist`, `prompt_template_ref`, `memory_policy`, `budget_limit`, `human_approval_required`, `region_scope`, `model_ref` and `feature_contract` without adding a column for every new agent type.

### 6.3 Agent safety and authority

1. Agents receive typed input snapshots; they do not query arbitrary production tables directly.
2. Agents return typed JSON outputs; validate them before use.
3. LLM-generated actions must pass the deterministic placement/policy validator.
4. Only the simulation kernel writes canonical city state and final metrics.
5. Store the model version, prompt/template version, tool calls, validation result and output for each agent execution.
6. Set timeouts, retries, concurrency limits and token/cost budgets in configuration.

## 7. ML approach and training plan

### 7.1 Start with three predictive models

| Model | Initial algorithm candidates | Target examples |
|---|---|---|
| Climate risk | LightGBM / XGBoost; probabilistic regression or classification | Flood probability, heat stress, precipitation bands. |
| Economic forecast | LightGBM / XGBoost; multi-target or one model per indicator | Employment, wage growth, inflation, rent, energy costs. |
| Demographic forecast | LightGBM / XGBoost; cohort-wise forecasting | Population by age cohort, net migration, vulnerability. |

Start with interpretable tabular models and a strong baseline. Consider temporal deep-learning models only when the dataset has enough history, cities and forecast horizons to justify their operational cost.

### 7.2 Feature construction

Build a point-in-time feature snapshot for each simulation step using:

- weather values valid for the period and forecasts issued no later than the simulation cutoff;
- the latest economics and demographics records available as of the cutoff;
- city map features: building counts, land-use mix, distance to factory/park/market, road/bridge connectivity, population density and service coverage;
- lagged metrics from prior simulation steps;
- scenario changes such as new zoning, tax policy, climate stress or infrastructure investment.

Avoid future leakage. A forecast published after a simulated decision time must not be used as an input to that decision. For time-dependent model validation, use chronological train/validation/test splits, not random row splits.

### 7.3 Prediction output

Prefer an output contract such as:

```json
{
  "region_id": "central",
  "target": "flood_probability",
  "period": "2036-01-01",
  "p10": 0.18,
  "p50": 0.34,
  "p90": 0.61,
  "model_uri": "models:/eudapolis.climate_risk/1",
  "confidence": 0.82
}
```

The simulator can run expected, optimistic and stress scenarios from prediction intervals. It should not silently treat P50 as certainty.

### 7.4 Model evaluation

- Climate: Brier score / log loss for probabilities; MAE or pinball loss for continuous forecasts; calibration plots.
- Economics: MAE, RMSE, MAPE or sMAPE by indicator; forecast bias by sector and horizon.
- Demographics: MAE / WAPE by cohort and forecast horizon; check that projected cohorts reconcile with total population.
- Planning recommendations: constraint pass rate, objective improvement, robustness under stress scenarios and human review.

Record metrics by model version and forecast horizon. Compare ML models with naive and deterministic baselines before promotion.

## 8. Simulation execution lifecycle

1. **Request:** client submits city state, scenario, horizon and requested ruleset/environment.
2. **Resolve:** load one active `edp_simulation_rules` version and resolve exact model versions.
3. **Snapshot:** read point-in-time weather/economics/demographics data and extract city-map features.
4. **Validate:** check freshness, quality scores, required features, units and missingness.
5. **Predict:** run climate, economic and demographic agents in parallel where dependencies allow.
6. **Plan:** optional urban planning agent proposes interventions; proposals are not yet applied.
7. **Critique:** validate proposed actions against costs, terrain, safety limits and objective guardrails.
8. **Simulate:** deterministic kernel advances each year/decade, applies approved actions and updates metrics.
9. **Evaluate:** calculate Wellbeing, Wealth, Happiness and Resilience; trigger recession, flood or unrest events.
10. **Persist:** record final metrics and run/agent lineage (Phase 2 tables).
11. **Explain:** return forecast ranges, driver attribution, interventions and reasons for any rejected action.

The same request, with the same rule version, data snapshot, model versions and random seed, should produce a repeatable result within defined numerical tolerances.

## 9. Sample ruleset configuration

The SQL seed inserts an active development ruleset named `eudapolis_hybrid_city_engine`, version `1`. Its key JSON sections look like this:

```json
{
  "simulation_config": {
    "time_horizon_years": 100,
    "time_step_years": 10,
    "population_growth_rate_per_decade": 0.06,
    "population_per_home": 10,
    "initial_resilience": 100,
    "monte_carlo_samples": 100,
    "random_seed_policy": "provided_by_run_request"
  },
  "objective_config": {
    "metric_targets": {"wellbeing": 80, "wealth": 80, "happiness": 80},
    "metric_bounds": [0, 100],
    "success_criteria": "wellbeing >= 80 AND wealth >= 80 AND happiness >= 80 AND resilience > 75"
  },
  "agent_config": {
    "execution_graph": [
      {"step": 10, "agent_id": "climate_forecaster", "depends_on": []},
      {"step": 20, "agent_id": "economy_forecaster", "depends_on": []},
      {"step": 30, "agent_id": "demographics_forecaster", "depends_on": []},
      {"step": 40, "agent_id": "urban_planning_advisor", "depends_on": ["climate_forecaster", "economy_forecaster", "demographics_forecaster"]},
      {"step": 50, "agent_id": "resilience_critic", "depends_on": ["urban_planning_advisor"]}
    ]
  }
}
```

The complete JSON, including the existing building costs, capacities, pollution radius and event rules, is in `eudapolis_simulation_engine.sql`.

## 10. Example analytics queries

### 10.1 Total population by age scheme

```sql
SELECT
    city_id,
    region_id,
    period_end,
    SUM(population_count) AS population
FROM edp.edp_demographics_data
WHERE cohort_scheme = 'age_band_v1'
  AND data_kind IN ('observed', 'synthetic')
GROUP BY city_id, region_id, period_end;
```

### 10.2 Latest economic features

```sql
SELECT DISTINCT ON (indicator_code)
    indicator_code,
    value_numeric,
    unit_code,
    currency_code,
    period_end
FROM edp.edp_economics_data
WHERE tenant_id = :tenant_id
  AND city_id = :city_id
  AND region_id = :region_id
  AND period_end <= :as_of_date
ORDER BY indicator_code, period_end DESC;
```

### 10.3 Select the active ruleset

```sql
SELECT
    rule_set_id,
    version,
    engine_mode,
    simulation_config,
    model_config,
    agent_config
FROM edp.edp_simulation_rules
WHERE tenant_id = :tenant_id
  AND rule_set_key = 'eudapolis_hybrid_city_engine'
  AND environment = 'prod'
  AND status = 'active';
```

### 10.4 Find rulesets containing an agent

```sql
SELECT rule_set_key, version, environment, status
FROM edp.edp_simulation_rules
WHERE agent_config @> '{"agents":[{"agent_id":"climate_forecaster"}]}'::jsonb;
```

## 11. Operational tables recommended for Phase 2

The four requested tables do not store simulation executions. For production, add:

### `edp_simulation_runs`

One row per requested simulation. Store `run_id`, city, `rule_set_id`, scenario, status, random seed, exact model versions, input data manifest/fingerprint, final metrics, outcome, timestamps and artifact URI.

### `edp_simulation_run_steps`

One row per agent execution or simulation step. Store `run_id`, timestep/year, `agent_id`, model URI, input/output payloads, validation result, latency, token usage and errors.

These are provided in `edp_simulation_runs.optional.sql`. Do not mix run records into `edp_simulation_rules`: configuration and execution history have different lifecycles and query patterns.

For large run artifacts, store full trajectories, grids and Monte Carlo outputs in object storage (Parquet/JSON) and persist a URI plus checksum in PostgreSQL. Keep compact searchable metrics in Postgres.

## 12. PostgreSQL implementation guidance

- Use PostgreSQL `JSONB` for genuinely extensible agent/model/rule metadata, but keep frequently filtered dimensions (tenant, city, region, time, indicator, status, version) as typed columns.
- Use GIN indexes only for JSONB paths that are queried. JSONB GIN indexes support containment and key/path-oriented search patterns; index choice should match actual operators.
- Add range partitioning by `valid_at` / period columns only after data volume and query patterns justify it. Partitioning has operational cost and should not be added speculatively.
- For time-series queries, index by tenant, city, region and valid/period time.
- Keep source ingestion idempotent using `source_name + source_record_key`.
- Store all timestamps as `TIMESTAMPTZ`; preserve source timezone metadata when needed.
- Treat data-kind, unit, currency, cohort scheme and source version as part of the feature contract.
- Run `ANALYZE` after major bulk loads and monitor index usage with `EXPLAIN (ANALYZE, BUFFERS)`.

## 13. Versioning and governance rules

1. Never edit an active or validated ruleset's configuration in place. Create version N+1.
2. Validate JSON configuration against a versioned JSON Schema before promotion.
3. Require offline tests before status transitions: `draft` → `validated` → `active`.
4. Allow only one active version per `tenant_id + rule_set_key + environment`.
5. Pin exact model versions in a release. If a model alias is used for deployment, resolve and record the immutable version before execution.
6. Record `config_checksum`, engine version, feature schema version and random seed.
7. Keep secrets (API keys, credentials, tokens) outside PostgreSQL JSON configuration. Use environment/secret management references.
8. Store agent prompts/templates by immutable version or artifact reference, not as silently mutable external text.
9. Include a fallback policy for every non-critical agent; fail closed for safety-critical validation.
10. Keep synthetic and observed data clearly separated and never present synthetic sample data as factual city data.

## 14. Implementation roadmap

| Phase | Scope | Deliverable |
|---|---|---|
| 1 — Data foundation | Create four core tables; load synthetic demo data; define units and cohort schemes. | PostgreSQL schema and ingestion contracts. |
| 2 — Deterministic extraction | Move game constants/formulas into `rule_config`; preserve current game as baseline. | Config-driven simulator matching current game behaviour. |
| 3 — Forecasting MVP | Train climate, economy and demographic baseline models; register versions. | Three ML inference agents with deterministic fallback. |
| 4 — Multi-agent planning | Add planning advisor and resilience critic with strict typed contracts. | Constrained planning recommendations. |
| 5 — Reproducibility | Add run and step tables, seeds, snapshots and artifact storage. | Replayable, auditable simulations. |
| 6 — Calibration / learning | Compare predicted outcomes with observed/validated outcomes; retrain offline. | Model monitoring, drift detection and controlled releases. |

## 15. Recommended decision

Build **Eudapolis Hybrid Simulation Engine v1** around the four requested core tables. Keep the deterministic engine as the authoritative state-transition and constraint layer. Start with three numerical forecasting agents (climate, economics, demographics), then add an LLM planning advisor and a deterministic resilience critic.

Do not begin with an autonomous LLM that controls the whole city. The more reliable architecture is **ML forecasts + bounded agents + deterministic simulation + reproducible run history**.

## 16. References

- PostgreSQL 16 JSON types and JSONB indexing: https://www.postgresql.org/docs/16/datatype-json.html
- PostgreSQL declarative table partitioning: https://www.postgresql.org/docs/current/ddl-partitioning.html
- MLflow Model Registry: https://www.mlflow.org/docs/latest/ml/model-registry/
- MLflow Model Registry workflows and aliases: https://www.mlflow.org/docs/latest/ml/model-registry/workflow/
- Google Cloud documentation on chronological splits for time-dependent tabular data: https://docs.cloud.google.com/gemini-enterprise-agent-platform/machine-learning/tabular-data/data-splits

---

**Deliverables in this folder**

- `TECHNICAL_DESIGN_SIMULATION.md` — current summary and proposed architecture.
- `database_schema.md` — implemented SQLAlchemy schema.
- `FORECAST_TRAINING.md` and `forecast_training_sample.csv` — CSV training contract and illustrative synthetic sample.
- `eudapolis_simulation_engine.sql` — proposed PostgreSQL DDL and synthetic demo data, not a migration.
- `edp_simulation_runs.optional.sql` — proposed run ledger and agent-step trace, not the implemented run schema.
