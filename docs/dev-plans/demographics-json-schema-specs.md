# Eudapolis — Demographics-Only Implementation Specification

**Document type:** Implementation specification  
**Canonical seed:** [`data/seed/demographics.json`](../../data/seed/demographics.json)  
**Reference plan:** [`upgrade-simulation.md`](./upgrade-simulation.md)  
**Catalog at review:** 25 historically informed synthetic scenarios

This specification describes the current seed contract, the existing
demographic simulation, and the requirements for improving it. **Current
behavior and required improvements are distinguished explicitly.** This is
not a claim that every requirement below is already implemented.

## 1. Objective and scope

Build a deterministic, auditable demographic simulation that uses the
canonical seed to model population change, age structure, mortality, births,
migration, housing pressure, historical events and recovery.

### In scope

- The schema, validation, loading and interpretation of
  [`demographics.json`](../../data/seed/demographics.json).
- Demographic cohorts and population accounting, fertility, mortality, aging,
  domestic and international migration, and demographic event processing.
- Household and housing-demand indicators that consume the city layout's
  housing capacity without replacing the building or housing systems.
- Explicit interfaces for consuming economic, weather, infrastructure and
  public-service signals and publishing aggregate demographic outputs.
- Persistence, scenario traceability, tests and demographic documentation.

### Out of scope

- Changes to the economics or weather seed catalogs or their internal models.
- Replacing the city, building, economic, weather or public-service engines.
- Person-level records, individual identities or sensitive personal data.
- Inventing new victory conditions, game rules or historically measured rates.

Reuse [`DemographicEngine` and `HistoricalEventEngine`](../../backend/services/historical_simulation.py),
[`CitySimulation`](../../backend/game_agents/simulation.py), the existing seed
loader and run persistence; do not create a parallel simulation framework.

## 2. Meaning and provenance

Each seed row is a **reusable scenario definition**, not an observed population
time series, a forecast, or an event that automatically occurred in a
particular city. Historical references identify context only. All 25 current
rows use `data_kind: "historically_informed_synthetic"`; their numerical values
are illustrative, not verified historical measurements. Calibrate them against
an explicitly selected geography, period and observed data before using them
for any real-world forecast.

The canonical seed is the only demographics catalog to load and maintain. Do
not add a duplicate reference JSON file. The file currently has no metadata
schema version; do not claim that it already conforms to the economics v3
schema or invent a demographics version for existing rows.

## 3. Current catalog and top-level contract

The root is a JSON array. Each current record has exactly these four keys:

```json
{
  "name": "baseline_historical",
  "growth_per_decade": 0.06,
  "people_per_home": 2.8,
  "metadata_json": {
    "data_kind": "historically_informed_synthetic",
    "scenario_type": "baseline",
    "period": "modern",
    "description": "Moderate urban population growth with normal mortality, fertility and migration patterns.",
    "drivers": ["natural_population_growth", "normal_migration", "urban_development"],
    "event_shock_pct": 0.0,
    "recovery_years": 0
  }
}
```

| Field | Current meaning and constraints |
|---|---|
| `name` | Required unique lowercase snake_case scenario identifier, 1–100 characters. Keep identifiers stable for references and saved runs. |
| `growth_per_decade` | Required finite number, fractional **net growth target per decade**, not an annual percentage. The current loader accepts -0.2 through 0.3; current seed values range from -0.15 to 0.30. |
| `people_per_home` | Required finite number, greater than 0 and at most 100. It is the initial number of people per simulated residential home-equivalent, not density or an integer household count. Current values range from 2.0 to 5.5. |
| `metadata_json` | Required object. Scenario context and optional demographic assumptions; see Section 4. |

JSON integers and floating-point values are numbers; booleans, numeric strings,
NaN and infinities must not be accepted as demographic numbers. A negative
growth value denotes decline. A value of `0.06` means a 6% net-growth target
over one decade, not 6% per year.

### 3.1 Current scenario identifiers

The following is an inventory of the current file, not a claim that these are
observed events in every game:

| Scenario `name` | `scenario_type` |
|---|---|
| `baseline_historical` | `baseline` |
| `black_death_plague` | `pandemic` |
| `justinian_plague` | `pandemic` |
| `covid19_pandemic` | `pandemic` |
| `spanish_flu` | `pandemic` |
| `cholera_epidemic` | `epidemic` |
| `world_war_one` | `war` |
| `world_war_two` | `war` |
| `civil_war` | `conflict` |
| `postwar_baby_boom` | `fertility_boom` |
| `high_fertility_population_boom` | `fertility_boom` |
| `population_overcrowding` | `population_pressure` |
| `industrial_revolution` | `industrialization` |
| `rural_to_urban_migration` | `migration` |
| `refugee_influx` | `forced_migration` |
| `economic_migration_boom` | `economic_migration` |
| `great_famine` | `famine` |
| `economic_depression` | `economic_crisis` |
| `deindustrialization` | `economic_decline` |
| `low_fertility_aging` | `demographic_transition` |
| `brain_drain` | `skilled_migration` |
| `natural_disaster` | `natural_disaster` |
| `climate_change_displacement` | `climate_migration` |
| `urban_redevelopment` | `urban_regeneration` |
| `medical_advancement` | `healthcare_advancement` |

The baseline has growth `0.06`, people per home `2.8`, no direct event shock
and no recovery. The current loader requires **at least 20** unique records
and a `baseline` or `baseline_historical` name; it does not enforce an exact
count of 25. Catalog additions or removals require deliberate review and
updated tests; avoid silently renaming existing identifiers.

## 4. Metadata contract

### 4.1 Fields present in the current seed

| Field | Presence in current 25 rows | Meaning |
|---|---:|---|
| `data_kind` | 25 | Synthetic provenance; all current values are `historically_informed_synthetic`. |
| `scenario_type` | 25 | Scenario category; see Section 3.1. |
| `description` | 25 | Human-readable scenario description. |
| `drivers` | 25 | List of scenario driver identifiers; descriptive context is not itself a calibrated model. |
| `event_shock_pct` | 25 | **Fraction**, despite the suffix: `-0.40` is a negative 40% direct shock to the affected population, not -0.40%. Valid range is -1 to 1. |
| `recovery_years` | 25 | Non-negative integer recovery horizon in simulation years, not the event duration. |
| `historical_reference` | 24 | Text describing historical context; not a runtime start date or evidence that coefficients are measured. |
| `period` | 1 | Descriptive period label, currently on the baseline. |
| `affected_groups` | 8 | Descriptive group labels. Their presence does not mean the model can represent every label as a separate cohort. |
| `risk_factors` | 1 | Descriptive risk labels; optional and not automatically an applied shock. |
| `age_cohort_shares` | 1 | Optional initial cohort shares. |
| `age_specific_fertility_per_1000` | 3 | Optional annual cohort fertility rates per 1,000 residents of the modeled cohort. |
| `age_specific_mortality_per_1000` | 1 | Optional annual cohort mortality rates per 1,000 residents of the modeled cohort. |

All current records contain the first six listed metadata fields. The existing
`SeedMetadata` model requires `data_kind` and `description`; other fields are
optional at schema level. It allows `synthetic` as well as
`historically_informed_synthetic`, rejects unknown keys, and omits `None`
fields when inserting demographic metadata. Preserve these distinctions when
documenting existing records versus new validation requirements.

### 4.2 Optional timing and targeting fields supported by the loader

The current loader also accepts `event_start_year`, `event_duration_years`,
`geographic_scope`, `event_dependencies`, `interaction_rules`,
`affected_sectors` and `direct_demographic_impacts`; none appears in the
current seed. Their presence in the schema does **not** make them observed
facts. Historical years in `historical_reference` must never be treated as
simulation start years.

In the current five-year run, the selected plan supplies each event's start
year; a profile's `event_start_year` does not override it. The engine reads
`event_duration_years` when provided and otherwise uses a one-year event.
Structural zero-shock categories continue through the remaining horizon. The current
engine reads the direct population shock from `event_shock_pct`; do not assume
that a `direct_demographic_impacts` metadata map is currently applied.

Any future schema extension must define a field's units, allowable values,
ownership, default/absence behavior and interaction with existing fields
before adding seed values. Distinguish scenario definitions from runtime
event instances; do not invent dates, geographic exposures or calibration
coefficients.

## 5. Age cohorts, units and population accounting

Use the five aggregate age bands already modeled:

| Key | Ages | Default initial share | Default mortality per 1,000 per year |
|---|---:|---:|---:|
| `0_14` | 0–14 | 0.22 | 1.5 |
| `15_24` | 15–24 | 0.14 | 0.6 |
| `25_44` | 25–44 | 0.32 | 1.2 |
| `45_64` | 45–64 | 0.22 | 4.5 |
| `65_plus` | 65 and older | 0.10 | 45.0 |

The current default fertility is 35 per 1,000 per year for `25_44` and zero
for the other bands. These defaults are synthetic model assumptions, not
validated demographic statistics. Population and cohort values are continuous
model quantities; do not round them during accounting. Display rounding must
not feed back into the engine.

The current engine blends profile-specific fertility and mortality rates with
these defaults using the demographic event factor. A baseline profile has no
event, so its custom rate overrides would currently not take effect; this is a
limitation to address and test before adding such baseline overrides.

An `age_cohort_shares` object must contain exactly these five keys, with
finite non-negative numeric shares summing to one. The current engine
accepts an absolute tolerance of 0.01; any future tightening must be tested
and documented. Age-specific rate maps may contain a subset of the five
cohort keys; unspecified bands use engine defaults. Rates are finite,
non-negative and bounded by 1,000 per 1,000 per year in the current engine.
The loader's validation is less complete than the engine's: align them so
invalid shares, unknown cohort keys and invalid rate values fail during
seeding rather than only when a run starts.

For each modeled year:

```text
population_next = population_before + births - deaths
                  + net_domestic_migration + net_international_migration
```

- Calculate births from age-specific fertility and eligible cohort population;
  document that the present coarse cohorts do not explicitly represent sex,
  pregnancy, infant mortality or maternal mortality.
- Calculate deaths per age band and cap each band's deaths at its available
  population. Direct event deaths must be counted once.
- Transfer survivors between age bands without creating or removing people.
  The current annual transitions use `1/15`, `1/10`, `1/20` and `1/20` of
  survivors from successive finite-width bands.
- Report `working_age_population`, `dependency_ratio`, cohorts, and an
  explicitly synthetic life-expectancy estimate. The current dependency ratio
  is `(population_0_14 + population_65_plus) / max(working_age_population, 1)`;
  it is a model guard, not a measured dependency rate when there are no workers.
- Keep domestic and international migration separate and signed. Negative net
  migration means more departures than arrivals. Do not label a net value as
  gross immigration or gross emigration.

The current engine annualizes the selected decade trend as
`population * ((1 + growth_per_decade) ** 0.1 - 1)`, then subtracts natural
change to derive a baseline migration target. Economic and housing feedback,
direct shocks, and migration caps can cause the realized population to differ
from this target. It is not a measured birth rate. Where sufficiently
specified birth, death and migration inputs are available, improve the model
to use those inputs without additionally forcing the same aggregate growth
target; document and test the selected accounting pathway.

## 6. Events, recovery and geography

Each runtime demographic event should identify its scenario, target
geography, simulation start, duration, severity, affected cohorts and recovery
state. The reusable seed definition must remain separate from any realized
event or city-specific exposure. Use an explicit runtime geography and
document the exposure assumption; the current maps lack hazard footprints, so
current demographic shocks are citywide scenario assumptions, not
parcel-level impacts.

Current event handling applies `event_shock_pct` once at the start to the
affected population, then schedules a bounded recovery migration flow. For
negative shocks, pandemic, epidemic, war, conflict, famine and natural-disaster
categories are treated as deaths; other categories are treated as departures.
Positive fertility-boom shocks are births; other positive shocks are
arrivals. These are coarse synthetic rules, not complete historical mechanisms.

**Required improvements:**

1. Define event timing and recovery separately; a recovery horizon does not
   imply an event has repeated annually.
2. Use explicit, documented cohort targeting and exposure. Current
   `affected_groups` uses keyword matching; categories such as occupation,
   income, sex or `young_men` cannot be faithfully represented by the five
   age bands. Do not claim otherwise or silently infer measured exposure.
3. Keep mortality, fertility and migration pathways distinct and prevent the
   same loss from being applied by both an event and another domain.
4. Do not interpret post-disaster recovery as resurrecting deceased residents.
   Any later births or arrivals must be separately modeled, attributable and
   constrained; acknowledge that the current reverse migration recovery is a
   simplification needing review.
5. Support overlapping demographic, economic and weather events without
   unbounded effects or double counting. The current run starts a fresh
   demographic, economic and weather scenario every five years; demographic
   rates and growth targets use a bounded blend of active/recovering events.
6. Preserve structural demographic changes where applicable; do not force
   every transition to revert automatically.

## 7. Housing and cross-domain interfaces

Initial population currently equals placed residential home-equivalents times
the selected `people_per_home`; housing capacity is fixed for the run. The
current engine computes housing pressure from population relative to capacity
and uses it in fertility, migration and productivity feedback.

Separate household size, household formation, housing demand, available
capacity and population density. Do not derive density without a meaningful
land area. The broader plan calls for housing shortages, overcrowding,
homelessness, multigenerational households and affordability; these are
**target capabilities**, not claims that separate observed household or
homelessness stocks already exist. Define any added state and units before
implementation; do not invent arbitrary game rules.

Use explicit prior-period signals to avoid circular in-place updates:

- Economics may supply employment, real income, poverty, affordability and
  migration-rate information; demographics owns population counts and
  migration accounting. The economic
  `net_migration_change_per_1000` output is a rate deviation, not a population
  count. It is currently emitted, but is not yet wired into demographic
  migration. If integrated, convert once in the receiving demographic
  subsystem and avoid duplicating other economic migration effects.
- Weather or environmental systems may publish appropriately scoped mortality,
  displacement or service-disruption inputs. The existing weather model
  applies city-indicator effects; it does not currently establish
  hazard-specific demographic casualty or displacement counts.
- Demographics publishes population, cohorts, dependency ratio and migration
  to downstream service demand and economic calculations. It does not own
  their internal state.

Each implemented relationship must state its input, output, units, timing,
exposure, bounds and whether another mechanism already accounts for it.
Coefficients require explicit synthetic assumptions or local calibration.

## 8. Current execution and persistence

1. Seed loading validates the demographics JSON and inserts missing names
   without overwriting existing rows.
2. A simulation run selects an initial demographic profile and a fresh
   demographic, economic and weather scenario for each five-year stage; the
   live metrics preview uses rule-configured inputs.
3. The city layout and selected `people_per_home` determine initial population
   and housing capacity. The current model advances annually; displayed city
   scores are recorded at five-year checkpoints and a run can stop at collapse.
4. The annual coordinator evaluates feedback from previous-year states,
   advances economic and demographic states, and records active historical
   event snapshots.
5. [`simulation_runs.py`](../../backend/services/simulation_runs.py) saves
   input snapshots, annual history, five-year timeline, event definitions and
   summary in the run result.

Determinism is required for identical initial state, selected inputs, rule,
forecast/model and event configuration. Input selection itself is random, so
two separate runs need not select the same profiles. Preserve selected seed
metadata and timing needed to explain and replay a run; validate snapshot
completeness when adding future metadata fields.

The ORM maps `people_per_home` as floating point. This development task does
not request a database migration: do not create one. Existing local databases
with an incompatible integer column or obsolete seed rows need an explicit
development-database refresh; do not silently overwrite user data.

## 9. Validation and testing requirements

Validate the actual canonical seed, not a duplicate copy:

- Root array, required keys, unique valid names, a baseline, finite numeric
  values and all catalog records successfully load.
- Reject booleans and numeric strings for numeric values, invalid ranges,
  unknown top-level fields, malformed metadata, negative or fractional year
  values, invalid cohort keys and shares, and non-finite or out-of-range rates.
- Distinguish required and optional fields; test absent optional metadata,
  historical context, integer and floating-point numeric inputs.
- Check the current 25 identifiers and classifications as an inventory while
  keeping catalog expansion an explicit, reviewed change.
- Verify seeded fractional occupancy, non-destructive seeding, input snapshots
  and clear scenario/field-specific validation errors.

Demographic unit and integration tests must cover:

- Stable and declining populations; high and low fertility; cohort aging;
  zero population and zero working-age population.
- Pandemic, war and famine deaths; children/elderly/working-age targeting;
  capped deaths and no population loss duplicated across domains.
- Domestic migration, international migration, forced displacement, refugee
  influx, recovery flows and housing pressure.
- Event start, duration, recovery, persistent structural transitions,
  simultaneous cross-domain events and reproducibility.
- Annual conservation, non-negative cohort values, finite outputs, no
  over-removal, no repeated shock, and stable multi-year evolution.
- Economic unemployment and income signals affecting fertility/migration;
  population growth affecting housing/services; aging affecting dependency
  and downstream public-service demand; weather-to-demographic effects only
  when the corresponding interface is explicitly implemented.
- Stored annual/five-year results and input/event snapshots remaining unchanged
  after source records change.

## 10. Deliverables and acceptance

An implementation of this specification must provide:

1. A validated canonical demographics seed and loader, preserving the existing
   four top-level fields and stable scenario names.
2. Cohort-based annual accounting and explicit migration, event and recovery
   behavior in the existing simulation architecture.
3. Documented demographic interfaces for economic, weather, housing and
   service inputs, with clear ownership and no duplicate impacts.
4. Population, cohort, household/housing-demand and event outputs as supported
   by explicitly defined state and units, persisted with the run.
5. Unit and integration coverage for the validation and invariants above.
6. Documentation of equations, units, default assumptions, geographic
   limitations, missing capabilities and calibration requirements.

Completion requires tested outcomes, not merely adding metadata or scenario
names. Do not represent synthetic scenario parameters as verified historical
facts or claim a city-specific prediction without appropriate data.