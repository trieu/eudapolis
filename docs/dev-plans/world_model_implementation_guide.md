# Eudapolis World Model — New Tables Implementation Guide

**Audience:** Vibe-coding agents and engineers implementing the Eudapolis backend, simulation engine, and data access layer  
**Database:** PostgreSQL 18+  
**Status:** Implementation guide for the six World Model tables; baseline DDL is in `data/schema.sql`

---

## 1. Objective

Define and integrate six tables that extend the existing Eudapolis schema into a usable World Model:

1. `edp_infrastructure_data`
2. `edp_environment_data`
3. `edp_governance_data`
4. `edp_world_state`
5. `edp_causal_relationships`
6. `edp_simulation_events`

The implementation must preserve the existing application and schema. Do not rename or replace existing tables.
The current `data/schema.sql` already contains the baseline DDL for these six tables; this guide defines their contracts and the remaining application behavior.

The World Model must support this loop:

```text
Map Baseline + Configuration
          |
          v
   World State Snapshot
          |
          +<---- Scheduled / Player / Agent Events
          |
          v
  Causal Mechanisms + Simulation Rules
          |
          v
   Deterministic State Transition
          |
          v
   Updated Domain State
          |
          v
   New World State Snapshot
```

The simulation engine owns state transitions. AI agents may interpret state, propose events, or suggest policies, but they must not bypass validation or directly mutate authoritative simulation state.

---

## 2. Existing schema context

The existing application tables in `data/schema.sql` include:

| Existing table | Current responsibility |
|---|---|
| `edp_city_maps` | Map identity, geography, country/region, base year, baseline population, and baseline city indicators |
| `edp_buildings` | Building catalog/definitions, keyed by `key`; this is not a table of placed building instances |
| `edp_weather_data` | Global weather scenario/configuration records and impact parameters |
| `edp_economics_data` | Global economic scenario/configuration records |
| `edp_demographics_data` | Global demographic scenario/configuration records |
| `edp_simulation_rules` | Versioned simulation configuration referencing weather, economics, and demographics records |
| `edp_simulation_runs` | A player's or process's simulation run, with input and result JSON |
| `edp_city_map_progress` | Player progress for a map |
| `edp_game_state_archives` | Archived game state |
| `edp_user_profiles` | User/player profile |

The same schema file already contains the six World Model tables specified below. Keep its DDL synchronized with this guide when changing their contracts.

Important distinctions:

- `edp_buildings` describes what a building type is. `edp_infrastructure_data.building_states` describes placed building instances and their current simulated state.
- The existing weather, economics, and demographics tables are global configuration catalogs. They do not represent per-map snapshots.
- `edp_city_maps` contains baseline values. Do not treat those baseline values as the current state after simulation has advanced.
- `edp_simulation_runs.city_input` and `result` are existing run-level JSON payloads. The new World Model tables provide normalized domain snapshots and relationships; they do not automatically replace run history.

---

## 3. Table responsibilities

| Table | One-sentence responsibility | Data nature |
|---|---|---|
| `edp_infrastructure_data` | Stores the infrastructure and placed-building state of a map at a version/year | Map state snapshot |
| `edp_environment_data` | Stores environmental conditions, resources, and hazards for a map | Map state snapshot |
| `edp_governance_data` | Stores political, governance, and public-finance state for a map | Map state snapshot |
| `edp_world_state` | Joins the six domain sources into one coherent, versioned world snapshot | Canonical aggregate snapshot |
| `edp_causal_relationships` | Defines modeled mechanisms connecting a cause variable to an effect variable | Causal model definition |
| `edp_simulation_events` | Records events that occur or are scheduled in the simulated world | Time-based occurrence / input |

Do not collapse these responsibilities into one large JSON object. `joint_state` is a convenient aggregate representation, while the domain tables remain the authoritative source for their respective state.

---

## 4. `edp_infrastructure_data`

### Purpose

Store infrastructure state for one city map, including all building instances placed on that map and their operational condition.

The building catalog is `edp_buildings`. Each placed instance in `building_states` should refer to a catalog entry using `building_key`.

### Columns

| Column | Type | Meaning |
|---|---|---|
| `id` | `BIGINT IDENTITY` | Snapshot row identifier |
| `map_id` | `UUID` | Parent `edp_city_maps.id` |
| `state_version` | `INTEGER` | Monotonically increasing version for this map |
| `simulation_year` | `INTEGER NULL` | In-game year represented by this snapshot |
| `building_states` | `JSONB` | Array of placed building instances and their states |
| `infrastructure_state` | `JSONB` | Aggregate infrastructure indicators and networks |
| `metadata` | `JSONB` | Additional provenance or extension data |
| `created_at`, `updated_at` | `TIMESTAMPTZ` | Record timestamps |

### `building_states` contract

Use an array. Each element represents one placed instance, not a building catalog definition.

Example:

```json
[
  {
    "instance_id": "building-0001",
    "building_key": "hospital",
    "name": "District Hospital",
    "category": "healthcare",
    "location": {
      "type": "point",
      "coordinates": [106.7009, 10.7769]
    },
    "operational_state": "operational",
    "condition": 92.5,
    "capacity": {
      "value": 500,
      "unit": "beds"
    },
    "utilization": 0.78,
    "construction_year": 2025,
    "metadata": {}
  }
]
```

Implementation rules:

- `building_key` should match `edp_buildings.key`. The current JSON-based design does not enforce this as a database foreign key; validate it in the service layer.
- `instance_id` must be stable across snapshots for the same placed building.
- A building's condition, utilization, capacity, and operational state are simulation state, not catalog metadata.
- Define and validate allowed `operational_state` values in application code. Suggested initial values: `planned`, `under_construction`, `operational`, `degraded`, `damaged`, `closed`, `demolished`.
- Store coordinates consistently as longitude/latitude (GeoJSON order) if using GeoJSON-style coordinates.
- `infrastructure_state` should hold network and aggregate values such as road capacity, transit capacity, congestion, housing supply, utility coverage, and service accessibility. Avoid duplicating every building instance in this object.

---

## 5. `edp_environment_data`

### Purpose

Store environmental state for a map at a specific simulation version/year.

### Columns

| Column | Type | Meaning |
|---|---|---|
| `id` | `BIGINT IDENTITY` | Snapshot row identifier |
| `map_id` | `UUID` | Parent map |
| `state_version` | `INTEGER` | Map-local state version |
| `simulation_year` | `INTEGER NULL` | In-game year |
| `environment_state` | `JSONB` | Environmental quality and conditions |
| `resource_state` | `JSONB` | Natural resources and availability |
| `hazard_state` | `JSONB` | Environmental hazards and exposure |
| `metadata` | `JSONB` | Provenance and extension data |
| `created_at`, `updated_at` | `TIMESTAMPTZ` | Record timestamps |

Suggested JSON structure:

```json
{
  "environment_state": {
    "air_quality_index": 68,
    "water_quality": 72,
    "soil_quality": 81,
    "biodiversity_index": 65,
    "pollution_level": 32,
    "temperature_c": 29.5
  },
  "resource_state": {
    "freshwater": {
      "availability": 74,
      "renewable": true
    },
    "energy": {
      "available_capacity_mw": 850,
      "renewable_share": 0.32
    },
    "land": {
      "developable_area_km2": 18.4
    }
  },
  "hazard_state": {
    "flood_risk": 0.62,
    "drought_risk": 0.18,
    "heat_stress": 0.41,
    "active_hazards": []
  }
}
```

Implementation rules:

- Keep units explicit and consistent.
- Define metric ranges and normalization rules in the simulation domain layer.
- Distinguish a hazard's probability/risk from an active hazard event. Active occurrences belong in `edp_simulation_events`; exposure and risk belong here.
- Do not assume every environmental indicator is a percentage. Store units or document the metric contract.

---

## 6. `edp_governance_data`

### Purpose

Store the political and institutional context governing the map, including public finance.

`country_name` is a snapshot attribute. It is intentionally stored even though `edp_city_maps` also has `country_name`, so historical snapshots can retain the name used when they were created.

### Columns

| Column | Type | Meaning |
|---|---|---|
| `id` | `BIGINT IDENTITY` | Snapshot row identifier |
| `map_id` | `UUID` | Parent map |
| `country_name` | `VARCHAR(150)` | Country name represented by this snapshot |
| `state_version` | `INTEGER` | Map-local state version |
| `simulation_year` | `INTEGER NULL` | In-game year |
| `political_state` | `JSONB` | Political system and political stability |
| `governance_state` | `JSONB` | Institutional capacity, public trust, policy execution |
| `public_finance_state` | `JSONB` | Revenue, spending, debt, and fiscal capacity |
| `metadata` | `JSONB` | Provenance and extension data |
| `created_at`, `updated_at` | `TIMESTAMPTZ` | Record timestamps |

Suggested JSON structure:

```json
{
  "political_state": {
    "system": "democratic",
    "stability": 72,
    "political_competition": 65,
    "transition_risk": 0.12
  },
  "governance_state": {
    "institutional_capacity": 68,
    "policy_execution": 61,
    "corruption_risk": 0.24,
    "public_trust": 57
  },
  "public_finance_state": {
    "annual_revenue": 1200000000,
    "annual_expenditure": 1150000000,
    "public_debt": 4200000000,
    "infrastructure_budget_share": 0.22,
    "currency": "USD"
  }
}
```

Implementation rules:

- These are simulation variables, not assertions about real-world governments.
- Avoid hard-coding a single political-system vocabulary into the database. Validate supported values through versioned domain configuration.
- Monetary values must include a currency and a consistent price basis/year if the engine compares values over time.
- Policies that cause changes should be represented as events or policy actions, not silently overwritten into this snapshot.

---

## 7. `edp_world_state`

### Purpose

Represent one coherent world snapshot for a map at an in-game year and revision.

This is the canonical aggregate input for a simulation step and the canonical state representation for AI analysis. It references six source records:

1. `edp_weather_data`
2. `edp_economics_data`
3. `edp_demographics_data`
4. `edp_infrastructure_data`
5. `edp_environment_data`
6. `edp_governance_data`

### Columns

| Column | Type | Meaning |
|---|---|---|
| `id` | `UUID` | World snapshot identifier |
| `map_id` | `UUID` | Parent map |
| `profile_id` | `VARCHAR(36) NOT NULL` | Owning/creating profile; references `edp_user_profiles.id` |
| `simulation_year` | `INTEGER` | In-game year |
| `revision` | `INTEGER` | Revision for the same map/year |
| `weather_data_id` | `INTEGER` | Selected weather configuration |
| `economics_data_id` | `INTEGER` | Selected economics configuration |
| `demographics_data_id` | `INTEGER` | Selected demographics configuration |
| `infrastructure_data_id` | `BIGINT` | Infrastructure snapshot |
| `environment_data_id` | `BIGINT` | Environment snapshot |
| `governance_data_id` | `BIGINT` | Governance snapshot |
| `joint_state` | `JSONB` | Combined, interpretable state |
| `joint_embedding` | `JSONB NULL` | Optional embedding payload |
| `embedding_model` | `VARCHAR(200) NULL` | Embedding model identifier |
| `embedding_version` | `VARCHAR(80) NULL` | Embedding model/version |
| `source_hash` | `VARCHAR(128) NULL` | Hash of source inputs for reproducibility |
| `metadata` | `JSONB` | Provenance and extension data |
| `created_at` | `TIMESTAMPTZ` | Snapshot creation time |

### `joint_state` contract

Keep stable domain keys. Example:

```json
{
  "schema_version": "1.0",
  "map_id": "00000000-0000-0000-0000-000000000000",
  "simulation_year": 2035,
  "domains": {
    "weather": {},
    "economics": {},
    "demographics": {},
    "infrastructure": {},
    "environment": {},
    "governance": {}
  },
  "indicators": {
    "wellbeing": 0,
    "wealth": 0,
    "happiness": 0
  },
  "derived_at": "2026-01-01T00:00:00Z"
}
```

The example values are placeholders. The implementation must map actual fields from the six source records and must not invent missing values.

### Critical distinction: `joint_state` versus `joint_embedding`

- `joint_state` is structured JSON representing the actual state. It is inspectable and should be the normal input to simulation and agent reasoning.
- `joint_embedding` is optional model output for semantic/vector similarity. The current DDL requires it to be a JSON object; JSONB storage does not provide efficient vector similarity search.
- Do not call `joint_state` an embedding.
- If vector search is required, add a pgvector column with a fixed dimension and an explicit model/version migration. Do not silently change the JSONB column's meaning.

### Snapshot creation rules

1. Load and validate all six source records.
2. Verify that the three map-specific snapshots belong to the same `map_id` as the world state.
3. Build `joint_state` deterministically from those records.
4. Compute `source_hash` from a canonical serialization of the source inputs and relevant simulation configuration.
5. Insert a new revision; do not overwrite an old world-state snapshot.
6. Commit the domain snapshots and world-state row in one database transaction.

**Map consistency:** `data/schema.sql` now uses composite unique constraints and foreign keys for the infrastructure, environment, and governance references. Keep the matching service-level map validation; existing databases created from an older schema need an equivalent upgrade before relying on these constraints.

---

## 8. `edp_causal_relationships`

### Purpose

Store explicit modeled mechanisms connecting a cause variable to an effect variable.

This table is a causal model definition, not a raw correlation table. A relationship must describe a plausible mechanism, direction, conditions, lag, provenance, and confidence where known.

### Columns

| Column | Type | Meaning |
|---|---|---|
| `id` | `BIGINT IDENTITY` | Relationship row ID |
| `map_id` | `UUID NULL` | Optional map-specific override; NULL means generally applicable |
| `world_state_id` | `UUID NULL` | Optional snapshot context |
| `relationship_key` | `VARCHAR(160) NULL` | Stable logical key; application should enforce uniqueness/versioning |
| `cause_domain` | `VARCHAR(60)` | Source domain |
| `cause_variable` | `VARCHAR(160)` | Source variable |
| `effect_domain` | `VARCHAR(60)` | Target domain |
| `effect_variable` | `VARCHAR(160)` | Target variable |
| `expected_direction` | `VARCHAR(30)` | `positive`, `negative`, `mixed`, `context_dependent`, or `unknown` |
| `mechanism` | `TEXT` | Explanation of how the cause may affect the effect |
| `lag_period` | `VARCHAR(80) NULL` | Expected delay |
| `conditions` | `JSONB` | Conditions/moderators under which the relationship applies |
| `source_domains` | `TEXT[]` | Source domains used to define the relationship |
| `source_refs` | `JSONB` | Flexible references to source records |
| `confidence` | `NUMERIC(5,4) NULL` | Confidence from 0 to 1, NULL if unknown |
| `evidence` | `JSONB` | Evidence and validation status |
| `is_active` | `BOOLEAN` | Whether the relationship is available to the engine |
| `version` | `INTEGER` | Relationship definition version |
| `metadata` | `JSONB` | Additional model metadata |
| `created_at`, `updated_at` | `TIMESTAMPTZ` | Record timestamps |

### Example relationship records

These are starting hypotheses, not validated scientific facts.

| Cause | Effect | Direction | Mechanism |
|---|---|---|---|
| Industrial investment | Employment | Positive | Investment may expand productive capacity and labor demand |
| Employment opportunities | In-migration | Positive | Jobs may attract workers, subject to wages, housing, and access |
| Population | Housing demand | Positive | More residents generally increase housing demand |
| Housing demand | Housing prices | Context-dependent | Demand pressure can raise prices when supply is constrained |
| Housing prices | Housing affordability | Negative | Higher prices relative to income reduce affordability |
| Population and activity | Transport demand | Positive | More residents and activity generally generate more trips |
| Traffic congestion | Travel time | Positive | Congestion generally increases travel time |
| Traffic congestion | Productivity | Negative | Longer and less reliable journeys can reduce productivity |
| Industrial output | Pollution | Positive | Output may increase pollution depending on technology and regulation |
| Education | Labor productivity | Positive | Skills may improve productivity, depending on quality and job matching |
| Public transport capacity | Road congestion | Context-dependent | Congestion may fall if the service attracts mode shift |

### Engine rules

- Do not infer causal truth from the existence of rows in the six source tables.
- Seed relationships must carry evidence such as `{"status":"illustrative_hypothesis"}` and have `confidence = NULL` until calibrated.
- The engine must only apply relationships with `is_active = true` and a supported implementation.
- `expected_direction` is descriptive. It is not a numeric coefficient.
- Quantitative simulation requires a calibrated function/coefficient, units, bounds, lag behavior, and conditions. Store those parameters in `conditions` or a separately versioned model configuration; do not derive numeric effects from the direction string.
- Keep the relationship definition separate from an event. A causal relationship explains a mechanism; an event supplies an occurrence or intervention that may activate it.

### Migration note

The current DDL enforces uniqueness for non-null `(relationship_key, version)` pairs with a partial unique index. Seed through `INSERT ... ON CONFLICT` or an application upsert using that same key.

---

## 9. `edp_simulation_events`

### Purpose

Represent a time-based occurrence or intervention that can change one or more simulation domains.

Examples:

- Natural hazard: flood, drought, heatwave, cyclone.
- Infrastructure project: metro line opened, bridge built, water plant upgraded.
- Economic event: recession, industrial investment, supply-chain disruption.
- Political event: election, policy change, tax reform, public investment program.
- Social event: migration wave, public-health crisis, demographic shift.
- Player action: zoning change, new service, budget allocation, construction decision.
- Agent-proposed scenario event: an AI agent proposes an event for evaluation by the deterministic engine.

### Columns

| Column | Type | Meaning |
|---|---|---|
| `id` | `UUID` | Event identifier |
| `map_id` | `UUID` | Map affected by the event |
| `simulation_run_id` | `VARCHAR(36) NULL` | Optional related simulation run |
| `event_key` | `VARCHAR(120)` | Logical event identifier |
| `event_type` | `VARCHAR(50)` | Specific event type |
| `category` | `VARCHAR(50)` | Broad domain/category |
| `title` | `VARCHAR(200)` | Display title |
| `description` | `TEXT NULL` | Human-readable explanation |
| `start_year` | `INTEGER` | In-game start year |
| `end_year` | `INTEGER NULL` | Optional in-game end year |
| `duration_steps` | `INTEGER NULL` | Optional engine-step duration |
| `status` | `VARCHAR(20)` | `draft`, `scheduled`, `active`, `completed`, `cancelled` |
| `source_type` | `VARCHAR(20)` | `system`, `player`, `agent`, `historical`, `scenario` |
| `source_ref` | `JSONB` | Reference to the source/action/user/agent |
| `trigger_condition` | `JSONB` | Conditions that cause activation |
| `event_payload` | `JSONB` | Engine-readable event parameters |
| `affected_domains` | `TEXT[]` | Domains potentially affected |
| `affected_entities` | `JSONB` | Specific affected buildings, zones, networks, or populations |
| `causal_context` | `JSONB` | Optional causal relationship references/context |
| `severity` | `DOUBLE PRECISION NULL` | Severity from 0 to 100 |
| `probability` | `DOUBLE PRECISION NULL` | Probability from 0 to 1 |
| `metadata` | `JSONB` | Versioning and provenance metadata |
| `created_at`, `updated_at` | `TIMESTAMPTZ` | Record timestamps |

### Event payload contract

The payload is event-type-specific, but it must be versioned and validated. Example:

```json
{
  "schema_version": "1.0",
  "parameters": {
    "rainfall_mm": 320,
    "duration_hours": 48,
    "flood_depth_m": 0.8
  },
  "effects": [
    {
      "domain": "infrastructure",
      "variable": "building_condition",
      "operation": "decrease",
      "magnitude": 12,
      "unit": "points"
    },
    {
      "domain": "environment",
      "variable": "water_quality",
      "operation": "decrease",
      "magnitude": 8,
      "unit": "points"
    }
  ]
}
```

This is an illustrative payload shape, not a universal event definition. Implement a typed event registry/validator per `event_type`. Do not execute arbitrary code or arbitrary SQL from JSON payloads.

### Event lifecycle

```text
draft -> scheduled -> active -> completed
   |         |          |
   +------> cancelled <-+
```

Expected behavior:

- `draft`: not eligible for simulation.
- `scheduled`: eligible when its start year/trigger is reached.
- `active`: currently affecting the world.
- `completed`: its duration/effects have ended; persistent consequences may remain in state.
- `cancelled`: must not be applied.

New event rows default to `scheduled`; explicitly set `draft` when an event must await review.

`start_year` and `end_year` are in-game calendar years, not wall-clock timestamps. Define how the engine maps one simulation step to a calendar interval.

### Event processing rules

1. Load events for the map and current simulation period.
2. Filter by lifecycle status and trigger conditions.
3. Validate the event payload against its event-type schema.
4. Resolve affected entities and applicable causal relationships.
5. Apply effects through deterministic simulation functions.
6. Record the event's resulting status and update the domain state.
7. Create the new `edp_world_state` revision in the same transaction before committing the step.

The same event must not be applied twice to the same simulation step. Implement idempotency in the event processor (for example, a processed-event ledger keyed by event and simulation step, or an equivalent durable run-step record). The current table does not contain a `processed_at` or `last_applied_step` field, so do not pretend it provides exactly-once processing by itself.

The current run integration stores events observed in a completed simulation as history. It does not replay those rows as scheduled inputs.

---

## 10. Domain and variable naming contract

Use stable machine-readable domain names across causal relationships, events, and `joint_state`.

Recommended initial domain identifiers:

- `weather`
- `economics`
- `demographics`
- `infrastructure`
- `environment`
- `governance`

Do not invent additional domain names ad hoc in individual services. If the project later adds `health`, `education`, `culture`, or `mobility` as independent domains, version the domain contract and decide whether they are separate source tables or subdomains of existing tables.

Variable names should be stable `snake_case` identifiers, for example:

- `population`
- `population_growth_rate`
- `employment_rate`
- `gdp_per_capita`
- `housing_demand`
- `housing_affordability`
- `road_congestion`
- `public_transport_capacity`
- `air_quality_index`
- `water_availability`
- `flood_risk`
- `institutional_capacity`
- `public_trust`

Do not use display labels as variable identifiers.

---

## 11. Implementation architecture

Keep persistence, domain logic, and AI orchestration separate.

### Suggested backend modules

Adapt these paths to the repository's actual conventions; do not create a parallel architecture if equivalent modules already exist.

```text
backend/
  models/
    infrastructure_data.py
    environment_data.py
    governance_data.py
    world_state.py
    causal_relationship.py
    simulation_event.py

  repositories/
    infrastructure_repository.py
    environment_repository.py
    governance_repository.py
    world_state_repository.py
    causal_relationship_repository.py
    simulation_event_repository.py

  schemas/
    world_state.py
    causal_relationship.py
    simulation_event.py

  services/
    world_state_builder.py
    world_state_service.py
    causal_engine.py
    event_service.py
    simulation_orchestrator.py

  simulation/
    state_transition.py
    domain/
      weather.py
      economics.py
      demographics.py
      infrastructure.py
      environment.py
      governance.py
```

### Responsibilities

- **Models:** SQLAlchemy mappings and database constraints.
- **Repositories:** database reads/writes only; no simulation formulas.
- **Schemas:** Pydantic request/response and JSON payload validation.
- **World State Builder:** load the six sources, validate map consistency, build canonical `joint_state`, compute source hash.
- **Causal Engine:** resolve active causal definitions and evaluate supported mechanisms.
- **Event Service:** event validation, scheduling, lifecycle, and idempotency.
- **Simulation Orchestrator:** coordinate a simulation step and transaction boundaries.
- **State Transition:** deterministic calculations; same inputs and rule versions must produce the same outputs.

AI agents can propose event records, causal hypotheses, or policy alternatives. The deterministic engine must validate and apply them. AI output must never be trusted as a direct state mutation.

---

## 12. Recommended simulation-step transaction

A simulation step should be reproducible and atomic.

```text
BEGIN TRANSACTION

1. Lock/read the latest world state for the map.
2. Load the referenced domain snapshots and active simulation rules.
3. Load eligible events for the target simulation year/step.
4. Validate events and causal definitions.
5. Apply event effects and deterministic domain transitions.
6. Persist new infrastructure/environment/governance snapshots.
7. Persist any other changed domain state using the project's established pattern.
8. Build the new joint_state from the exact source records.
9. Compute source_hash and insert a new edp_world_state revision.
10. Persist event processing outcomes / idempotency records.
11. Link the simulation run to its input and output as appropriate. The current integration stores these IDs and revisions in `SimulationRun.result["world_model"]`; each snapshot's metadata also records the run ID.

COMMIT
```

If any required step fails, roll back the transaction. Do not leave a world state pointing to only some of its domain snapshots.

Use row-level locking or optimistic concurrency control to prevent two workers from advancing the same map revision concurrently.

---

## 13. API/service operations to implement

Follow existing API conventions and authentication. These are logical operations, not a mandate to use these exact URL paths.

| Operation | Expected behavior |
|---|---|
| Get latest world state | Return latest revision for a map |
| Get world state by year/revision | Return a reproducible historical snapshot |
| Create world state | Validate six sources and create an immutable snapshot |
| Get infrastructure state | Return map's latest or requested infrastructure version |
| Update infrastructure state | Create a new version; do not mutate a historical snapshot |
| Get environment state | Return requested environmental snapshot |
| Update environment state | Create a new version |
| Get governance state | Return requested governance snapshot |
| Update governance state | Create a new version |
| List causal relationships | Filter by map, domain, variable, and active status |
| Create/update causal relationship | Validate domain/variable identifiers and version |
| Create event | Validate type, payload, map, source, and time range |
| Schedule/cancel event | Enforce valid lifecycle transitions |
| List events | Filter by map, time range, category, and status |
| Advance simulation | Run one deterministic step and persist the resulting snapshot |

Do not expose unrestricted generic JSON patch endpoints for authoritative world state. Use typed domain operations and validation.

---

## 14. Data integrity and migration hardening

Before production use, address these issues:

1. **Map consistency:** `data/schema.sql` and the ORM mappings enforce that each infrastructure/environment/governance snapshot belongs to the world state's `map_id`. Apply the corresponding schema upgrade to existing databases.
2. **Causal seed idempotency:** the schema uses a partial unique index on non-null `(relationship_key, version)` pairs; seed with `ON CONFLICT` or an application upsert.
3. **Causal relationship versioning:** updates should create a new version or an explicit revision workflow. Do not silently overwrite a relationship used by historical simulation runs.
4. **Event idempotency:** the event table alone does not prove whether an event has already been applied. Add a processed-event ledger or a durable event/step application record.
5. **Timestamp handling:** the SQL migration intentionally does not add `updated_at` triggers. Follow the application's existing timestamp strategy consistently.
6. **JSON validation:** database checks validate JSON container types, not the full nested payload contract. Validate nested fields in Pydantic/domain code.
7. **Snapshot immutability:** once a world state revision is used by a simulation run, do not update its source data in place. Create a new revision.
8. **Indexes:** add indexes based on observed query patterns; avoid adding GIN indexes to every JSONB field without a demonstrated query need.

---

## 15. Acceptance criteria

The implementation is complete only when all of the following pass:

### Database
- [ ] All six tables exist with the intended columns, types, defaults, checks, indexes, and foreign keys.
- [ ] Every world-state row has an owning profile that exists in `edp_user_profiles`.
- [ ] Existing Eudapolis tables and data remain intact.
- [ ] A domain snapshot cannot be attached to a world state for a different map.
- [ ] Re-running seed logic does not create duplicate causal relationships.

### Domain persistence
- [ ] A map can have multiple infrastructure, environment, and governance versions.
- [ ] Placed building instances reference valid `edp_buildings.key` values at service-validation time.
- [ ] A world state can be built from all six source domains.
- [ ] Historical world-state revisions remain readable and unchanged.

### Causal model
- [ ] Relationships validate domain, variable, direction, conditions, and version.
- [ ] Illustrative hypotheses are not treated as calibrated numeric rules.
- [ ] Inactive relationships are not evaluated by the causal engine.
- [ ] Missing coefficients or unsupported mechanisms fail safely rather than inventing effects.

### Events
- [ ] Events can be drafted, scheduled, activated, completed, and cancelled according to valid transitions.
- [ ] Event payloads are validated by event type.
- [ ] Events outside the map/time scope are not applied.
- [ ] Retrying a simulation step does not apply the same event twice.
- [ ] AI-proposed events require validation before entering the active simulation.

### Simulation
- [ ] One simulation step creates a coherent set of domain snapshots and a new world-state revision.
- [ ] A failed step rolls back without creating a partial world state.
- [ ] The same inputs, event set, and rule versions produce deterministic outputs.
- [ ] A prior run can identify the exact world-state revision and rule version used.

---

## 16. Implementation order

Implement in this order to minimize dependency churn:

1. Keep the schema and deployment upgrade synchronized for `edp_infrastructure_data`, `edp_environment_data`, `edp_governance_data`, `edp_world_state`, `edp_causal_relationships`, and `edp_simulation_events`.
2. Add SQLAlchemy models and persistence tests for all six tables.
3. Add Pydantic schemas and validators for building, domain-state, causal-definition, and event payloads.
4. Implement versioned infrastructure, environment, and governance snapshot creation.
5. Implement `WorldStateBuilder` to validate map/profile ownership, assemble the six domains, and create immutable input/output revisions with a canonical source hash.
6. Link each simulation run to its input/output world-state IDs and persist observed events in the same transaction.
7. Implement causal relationship retrieval/versioning and scheduled-event validation/lifecycle/idempotency before applying scheduled events to simulation transitions.
8. Apply only calibrated causal mechanisms and validated events in the deterministic simulation step; retain existing transition behavior until those rules are defined.
9. Add API operations and authorization for World Model state, relationships, and events.
10. Add integration tests covering a mapped run, snapshot consistency, a validated event, and rollback on failure.

Do not implement AI-generated causal coefficients as part of the first persistence milestone. First make the state model, deterministic transitions, provenance, and replay reliable.

### Current implementation

- `seed_data.sh city-map` creates version-one infrastructure, environment, and governance baselines from each map's existing game-scale fields without overwriting them. A custom map receives the same baseline when its first run is saved.
- `CitySimulation` loads these baselines. Infrastructure baseline housing units feed the existing housing and annual causal calculations; environmental and governance values are preserved in snapshots but do not yet introduce new simulation formulas.
- Mapped runs save input/output domain and world-state snapshots and observed checkpoint events atomically with the run. Unmapped runs retain their existing behavior.
- Run `initial_metrics` are captured before advancing the timeline, matching the input world-state snapshot.
- Output snapshots include the final annual demographic and economic state alongside the selected configuration; the run's annual history remains the source for those calculated values. Source hashes include the captured map, building, lesson, rule, and scenario inputs.
- Mapped runs load the latest `edp_world_state` for the profile and map. The
  loaded year is the next transition's base year, while the first run still uses
  the map baseline.
- Active `edp_causal_relationships` are evaluated only when they declare the
  supported `linear_delta` implementation, calibrated evidence, a numeric
  coefficient, a supported scale, and a valid year lag. Illustrative or
  incomplete relationships remain definitions and do not change state.
- Scheduled and active `edp_simulation_events` are evaluated only when their
  map, calendar year, trigger, versioned payload, supported domains, and typed
  effects are valid. Applied event rows are linked to the run and completed in
  the same transaction as the new domain and world-state snapshots.
- Domain effects are persisted in the output infrastructure, environment, or
  governance snapshot. Supported annual population, economic, wellbeing, and
  resilience effects are included in the deterministic timeline.
- The implementation currently uses event completion status and the atomic run
  transaction as its application boundary. It does not yet provide a separate
  processed-event/step ledger for independently retriable event workers.
- World Model management APIs remain to be implemented. Checkpoint event rows
  are observations, while rows loaded from `edp_simulation_events` are
  transition inputs.
- Existing grid placements have no persistent building-instance identifier; the current snapshot uses map/grid coordinates as an identity approximation and cannot distinguish a replacement at the same location.
- `create_all` does not alter existing tables. Apply the updated schema to an existing database before using these models; in particular, older World Model tables need the owner column and map-consistency constraints.

---

## Final implementation principle

Eudapolis must be able to answer four separate questions:

1. **What is the state of this world?** — `edp_world_state` and its domain snapshots.
2. **What happened or is about to happen?** — `edp_simulation_events`.
3. **How can one variable affect another?** — `edp_causal_relationships`.
4. **How did the world reach this state?** — immutable revisions, event provenance, simulation rules, and replayable runs.

Keep these concepts separate. That separation is the foundation for a simulation engine that is explainable, testable, reproducible, and safe to extend.
