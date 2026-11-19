# Database schema

This document describes the **implemented** SQLAlchemy schema in
[`backend/models/`](../backend/models/), as created in PostgreSQL 18 by
`Base.metadata.create_all()` at application startup. The tables are in the
connection's default schema, normally `public`. The SQL files in this folder
describe a different, proposed `edp` schema and are not migrations for this
implementation.

## Conventions and lifecycle

- Unless noted nullable, every column is `NOT NULL`. `id` columns on data,
  rules, building and lesson tables are PostgreSQL `integer` primary keys
  backed by sequences. JSON columns use PostgreSQL **`json`**, except city map
  metadata, which uses **`jsonb`**.
- Defaults below are Python/SQLAlchemy insert defaults unless explicitly marked
  as PostgreSQL server defaults. Raw SQL inserts must supply required values
  unless a server default is listed.
- `metadata` is the actual SQL column name. The Python attribute is
  `metadata_json` because `metadata` is reserved by SQLAlchemy.
- Normal application startup creates missing tables but does not insert seed
  data or migrate existing tables. Run [`seed_data.sh`](../seed_data.sh)
  manually to generate/cache lesson data and seed the database, or use the
  destructive local-only `./dev_start.sh reset -y` to recreate and reseed it.
  AI lesson responses are cached under `data/seed/lessons/` before each batch
  of lesson records is committed.
  Generation uses [`data/seed/catalog.json`](../data/seed/catalog.json).
  There is currently no migration framework. `create_all()` creates any
  missing mapped tables, including `edp_simulation_runs`, but will not modify
  an existing table.
- The database does not enforce most semantic values, JSON schemas, score
  ranges or creator types. Application-level validations are identified below;
  direct database edits must preserve these contracts.

## Relationships

```text
edp_weather_data       1 <-- * edp_simulation_rules
edp_economics_data     1 <-- * edp_simulation_rules
edp_demographics_data  1 <-- * edp_simulation_rules
edp_user_profiles      1 <-- * edp_user_sessions
edp_user_profiles      1 <-- * edp_simulation_runs
edp_user_profiles      1 <-- * edp_game_state_archives
edp_user_profiles      1 <-- * edp_city_map_progress
edp_city_maps          1 <-- * edp_city_map_progress
edp_city_maps          1 <-- * edp_simulation_runs
edp_city_maps          1 <-- * edp_game_state_archives
edp_simulation_rules   1 <-- * edp_simulation_runs

edp_buildings and edp_lessons have language-specific rows identified by
(key, language_code); they are not linked by foreign keys to each other.
```

The three rule-to-input foreign keys have the default PostgreSQL `NO ACTION`
delete behavior. Deleting a profile cascades to its sessions, runs and archived
game states; deleting a rule referenced by a run is blocked. Analytics remain
separate from these tables.

## `edp_weather_data`

Weather scenario inputs referenced by simulation rules.

| Column | PostgreSQL type | Constraints / default | Meaning |
|---|---|---|---|
| `id` | `integer` | PK, sequence | Record ID |
| `name` | `varchar(100)` | unique | Scenario name |
| `weather_type` | `varchar(50)` | required, non-empty | Hazard/scenario family |
| `severity` | `double precision` | 0–100 | Generalized scenario intensity, not a physical measurement |
| `wellbeing_impact` | `double precision` | -100–100 | Baseline score-point change per reference event |
| `wealth_impact` | `double precision` | -100–100 | Baseline score-point change per reference event |
| `happiness_impact` | `double precision` | -100–100 | Baseline score-point change per reference event |
| `duration_hours` | `double precision` | greater than 0 | Reference event duration |
| `recovery_days` | `double precision` | 0 or greater | Reference recovery period |
| `metadata` | `json` | required, default `{}` | Scenario mechanisms, affected systems and mitigation categories |

Seed: 50 synthetic scenario profiles across 17 weather types from
`data/seed/edp_weather_data.csv`. The score-point coefficients are illustrative
game inputs, not measured impacts or forecasts. The deterministic engine
selects/interpolates a profile by type and severity; the hybrid engine forecasts
generic severity for the selected type.

## `edp_economics_data`

Economic scenario inputs referenced by simulation rules.

| Column | PostgreSQL type | Constraints / default | Meaning |
|---|---|---|---|
| `id` | `integer` | PK, sequence | Record ID |
| `name` | `varchar(100)` | unique | Scenario name |
| `recession_severity` | `double precision` | required | Baseline recession shock; application accepts 0–100 |
| `metadata` | `json` | Python default `{}` | Source or other descriptive attributes |

Seed: 60 historically informed synthetic v3 records from
`data/seed/economics.json`, including `baseline` with severity `0`. Severity
is a unitless scenario stress index, not a measured GDP growth rate or
recession probability. Metadata includes annual macroeconomic assumptions,
month-based timing and grouped scenario impacts. Indices start at 100 and
have no physical unit. The seeder rejects existing pre-v3 economic rows rather
than silently mixing catalogs: recreate the development database or explicitly
replace its old economics catalog before reseeding. Existing v3 rows are not
overwritten.

## `edp_demographics_data`

Aggregate population assumptions; no person-level demographic records.

| Column | PostgreSQL type | Constraints / default | Meaning |
|---|---|---|---|
| `id` | `integer` | PK, sequence | Record ID |
| `name` | `varchar(100)` | unique | Scenario name |
| `growth_per_decade` | `double precision` | required | Fractional net-growth target per decade; application accepts -0.2–0.3 |
| `people_per_home` | `double precision` | required | Initial population per simulated home-equivalent; application accepts greater than 0 and at most 100 |
| `metadata` | `json` | Python default `{}` | Source or other descriptive attributes |

Seed: 25 historically informed synthetic records from
`data/seed/demographics.json`, including `baseline_historical` with growth
`0.06` and people per home `2.8`. Household occupancy is a fractional
home-equivalent input, not population density. The annual cohort engine uses
the decade growth value as a target net change and combines it with births,
deaths, and bounded migration. The input seeder inserts missing names without
overwriting existing records. Every simulation-run request independently
selects fresh demographic and economics records, then selects weather type and
profile in two uniform stages. Inputs and metadata are snapshotted with each
run; replaying the same snapshot and rule is deterministic. The weather
sampling is a balanced development stress test, not a local climatology. The
live metrics preview continues to use the records referenced by its rule.

The SQLAlchemy model now maps `people_per_home` as floating point. No migration
is maintained for this development-only change; recreate a local database that
still has the previous integer column before reseeding fractional values.

## `edp_simulation_rules`

Rule configuration, external input references and optional forecast-model
manifest. Rules are versioned by convention but are **not immutable**.

| Column | PostgreSQL type | Constraints / default | Meaning |
|---|---|---|---|
| `id` | `integer` | PK, sequence | Rule ID |
| `name` | `varchar(100)` | unique with `version` | Rule name |
| `version` | `integer` | unique with `name` | Rule version |
| `active` | `boolean` | Python default `false` | Eligible for default selection |
| `engine_type` | `varchar(30)` | Python default `deterministic` | Supported values: `deterministic`, `hybrid` |
| `weather_data_id` | `integer` | FK → `edp_weather_data.id` | Referenced weather data |
| `economics_data_id` | `integer` | FK → `edp_economics_data.id` | Referenced economics data |
| `demographics_data_id` | `integer` | FK → `edp_demographics_data.id` | Referenced demographics data |
| `hyperparameters` | `json` | required | Kernel settings described below |
| `metadata` | `json` | Python default `{}` | Description and other metadata |
| `agent_config` | `json` | Python default `{}` | Hybrid model reference and descriptive agent metadata |
| `created_at` | `timestamp with time zone` | Python default current UTC time | Creation timestamp |

`hyperparameters` must contain the keys shown below; the application checks
`decades` is an integer from 1 to 10. Other keys must have valid numeric values
and denominators must be nonzero; these conditions are not all enforced by the
database or validated before use.

```json
{
  "decades": 10,
  "unrest_year": 70, "unrest_threshold": 55, "unrest_loss": 15,
  "lesson_impact_scale": 1.0,
  "weather_resilience_cap": 0.75, "pollution_normalizer": 1.2
}
```

Weather, economic and demographic events start at five-year stages; fixed
`weather_year`, `recession_year` or `demographic_event_year` values retained
in an older rule are ignored. Planned scenarios and actual annual events are
stored with each run.

For `hybrid`, `agent_config.model` contains `model_id`, `model_file` and
`sha256`; inference checks the file name, hash and model contract before use.
`agents` is descriptive metadata; it is not an agent execution framework.
On a new database, `baseline` v1 and `uat-hybrid` v1, v2 and v3 are seeded
active; v3 is inserted last and normally becomes the default. When an existing
database is seeded, newly added v2/v3 rules are inactive until explicitly
enabled. Without an explicit rule ID the engine selects the active row with
the **largest ID**, not the highest version. Rules and input records can be
edited in place, so the ID alone does not ensure replayability. Each hybrid
version references a pinned synthetic artifact. V3 additionally verifies its
weather-catalog checksum before inference. See
[`FORECAST_TRAINING.md`](FORECAST_TRAINING.md) for CSV training and deployment
limitations.

## `edp_buildings`

One localized definition per building key and language.

| Column | PostgreSQL type | Constraints / default | Meaning |
|---|---|---|---|
| `id` | `integer` | PK, sequence | Row ID |
| `key` | `varchar(80)` | unique with `language_code`; indexed | Stable building type, e.g. `home` |
| `language_code` | `varchar(16)` | unique with `key`; indexed | Content language, e.g. `en` |
| `name` | `varchar(200)` | required | Localized name |
| `purpose` | `varchar(300)` | required | Purpose; initial seed uses the building key |
| `creator_type` | `varchar(10)` | Python default `human` | Creator category; no database enum or check |
| `creator_id` | `varchar(200)` | nullable | Optional human or AI creator identifier; not a foreign key |
| `impact_scores` | `json` | required | Numeric `wellbeing`, `wealth`, `happiness` weights |
| `metadata` | `json` | required | Building display and gameplay properties |

Seeded metadata includes `icon`, `cost`, `unlockLesson`, `capacity`,
`category`, and `residentMultiplier`. The last is the number of demographic
home-equivalents provided by a residential building (zero for others).
`unlockLesson` is a zero-based lesson `sort_order`, or `-1` for an
immediately available building. This is a logical relationship, not an FK.
English rows supply simulation impacts and capacities; localized rows provide
content. The UI obtains the name from the column. The eight core building types have special simulation behavior;
additional types use their impact scores as described in the README.

## `edp_lessons`

One localized lesson per key and language.

| Column | PostgreSQL type | Constraints / default | Meaning |
|---|---|---|---|
| `id` | `integer` | PK, sequence | Row ID |
| `key` | `varchar(80)` | unique with `language_code`; indexed | Stable lesson ID |
| `language_code` | `varchar(16)` | unique with `key`; indexed | Content language |
| `title` | `varchar(200)` | required | Localized title |
| `difficulty` | `varchar(10)` | indexed; check: `easy`, `medium`, `hard` | Selectable difficulty |
| `creator_type` | `varchar(10)` | Python default `human` | Creator category; no database enum or check |
| `creator_id` | `varchar(200)` | nullable | Optional human or AI identifier; not a foreign key |
| `impact_scores` | `json` | required | Numeric `wellbeing`, `wealth`, `happiness` effects |
| `content` | `json` | required | Public lesson content; returned by the content API |
| `answer_key` | `json` | required | Correct options and grading feedback; never included in public content |
| `metadata` | `json` | required | Generation, review, and `unlock_category_id` metadata |
| `sort_order` | `integer` | required | Display order and legacy building unlock reference |

`sort_order` is not unique or enforced consistent between translations. New
games use a saved, randomized sequence of lesson keys and the lesson's
`unlock_category_id`; older games continue to use `sort_order`. Published
English and Vietnamese versions must agree on category and difficulty to be
eligible for a new path. The
English row's impact is multiplied by submitted mastery divided by 6 and by
`lesson_impact_scale`, with the combined lesson effect clamped to -10 through
10 per metric. The client submits mastery and it is not independently verified.
The API combines `content` with the authoritative `key`, `title`, and
`difficulty` columns. The answer endpoint grades one submitted option without
returning the answer key in the content response. Lessons with status `draft`
or `archived` are excluded from the game API. The AI seeder can generate 1,890
logical lessons per language (630 per difficulty) from 21 categories and 30
scenarios per category and difficulty; generated lessons remain drafts unless
`--publish` is supplied.

## `edp_user_profiles`

Anonymous, Google-authenticated and local email/password profiles.

| Column | PostgreSQL type | Constraints / default | Meaning |
|---|---|---|---|
| `id` | `varchar(36)` | PK, Python-generated UUID string | Application profile ID |
| `google_sub` | `varchar(255)` | nullable, unique | Stable verified Google subject; multiple NULLs allowed |
| `display_name` | `varchar(200)` | nullable | Google display name |
| `profile_role` | `integer` | `NOT NULL`, Python/server default `1`, check `1`, `2`, or `3` | `1` normal user, `2` moderator, `3` admin |
| `email` | `varchar(320)` | nullable | Local registration email, or Google email when Google marks it verified |
| `login_email` | `varchar(320)` | nullable, unique | Normalized local sign-in email; multiple NULLs allowed |
| `password_hash` | `varchar(512)` | nullable | Salted Argon2 encoded hash; never returned by the API |
| `game_state` | `json` | nullable | Most recent game snapshot for the profile |
| `game_state_revision` | `integer` | Python default `0` | Optimistic concurrency version of the saved snapshot |
| `created_at` | `timestamp with time zone` | `NOT NULL`; SQLAlchemy inserts PostgreSQL `NOW()` and the column has server default `NOW()` | Profile creation timestamp; immutable after insert. The insert expression also supports existing databases created before the server default was added. |
| `updated_at` | `timestamp with time zone` | PostgreSQL `NOW()`, `NOT NULL`; SQLAlchemy emits `NOW()` on ORM updates | Profile modification timestamp |
| `last_login_at` | `timestamp with time zone` | nullable | Last successful authentication, managed by the authentication service |
| `profile_status` | `integer` | `NOT NULL`, server default `0`, check `0`, `1`, `2`, or `3` | Account lifecycle: `0` pending, `1` active, `2` inactive, `3` banned |
| `leaderboard_sharing` | `boolean` | `NOT NULL`, Python/server default `false` | Explicit opt-in to sharing the profile's latest result |

`GET /api/profile` creates an anonymous profile with role `1` if no valid session
exists. The explicit `./seed_data.sh admin` command creates or updates the
configured administrator profile with role `3`; normal lesson seeding does not
create the administrator. Role `2` is reserved for moderators.
Anonymous profiles start with status `pending`. Registration, successful local
authentication, successful Google authentication, and verified account-linking
operations set the profile to `active` and update `last_login_at`. Inactive and
banned profiles cannot sign in. The public profile API and admin profile APIs
return the lifecycle timestamps/status fields but never return `password_hash`.
Leaderboard sharing is opt-in and stored on the profile; only its latest result
for the selected map can be shared. Existing databases must be recreated using
the local reset workflow because `create_all()` does not add this column to an
existing profile table.
Registration upgrades that profile; login switches to the matched local or
Google profile without merging. Google and local credentials are never
automatically linked by email. Explicit linking verifies both identities and
requires confirmation before transferring simulation history to the local
profile. The merged Google profile and its sessions are removed. Anonymous
profiles and expired sessions are not automatically deleted.

The local account, game-state, profile lifecycle, and session metadata columns
require a fresh development database (or an independently managed migration).
`create_all()` does not alter an existing table. No automatic account-schema
migration is included.

## `edp_user_sessions`

Opaque browser session records; no raw session token is stored in this table.

| Column | PostgreSQL type | Constraints / default | Meaning |
|---|---|---|---|
| `token_hash` | `varchar(64)` | PK | SHA-256 hex digest of the cookie token |
| `profile_id` | `varchar(36)` | FK → `edp_user_profiles.id`, `ON DELETE CASCADE` | Associated profile |
| `csrf_hash` | `varchar(64)` | nullable | SHA-256 digest of pending Google login CSRF token |
| `expires_at` | `timestamp with time zone` | required | Expiry; checked when looking up a session |
| `metadata` | `json` | Python default `{}` | Session-scoped metadata; authentication state is not stored here |

Sessions expire seven days after creation. Successful login, registration and
linking rotate the session token; CSRF-protected logout deletes the current
session. Expired rows are not
automatically purged. The database and logs require access controls and an
appropriate retention policy.

The profile is the canonical snapshot owner for the default city, while
`edp_city_map_progress` owns map-specific snapshots. Sessions only authenticate
requests and provide CSRF/session expiry state. `PUT /api/game-state` locks the
session and profile, checks the expected profile or map-progress revision, and
saves the canonical snapshot; stale updates return HTTP 409.

The version 1 snapshot fields are `schemaVersion`, `catalogVersion`,
`placements`, `mastery`, `energy`, `notes`, `drafts`, `selectedBuilding`,
`currentLesson`, `quiz`, `quizResult`, `lessonLevel`, `lessonPage`,
`buildingCategory`, `camera`, `lastRunId`, `previousSimulationScore`,
`cityChangesSinceRun`, and `simulationAttemptCount`. The API validates the
shape and bounds with [`backend/models/game_state.py`](../backend/models/game_state.py), and
checks placement unlocks and ownership of `lastRunId` before saving; these
checks are not database constraints. The snapshot is client-provided and not a
trusted anti-cheat record. Guest access ends with the session cookie;
registered profiles retain their snapshot after logout. Signing into an
account with an existing snapshot selects the account snapshot. If it has
none, a guest city is copied without merging guest history.

## `edp_city_maps` and `edp_city_map_progress`

`edp_city_maps` stores a UUID primary key, name, JSONB rendering metadata, and
creation/update timestamps. The metadata includes the grid dimensions, cell
size, river column for each row, and an optional `natural_areas` list of
`{"x": 0, "y": 0, "type": "forest"}` cells. Supported types are `forest`,
`mountain`, `water`, `wetland`, `desert`, and `grassland`. Cells must be
in-bounds, unique, and not overlap the river. Buildings are rejected on these
cells by saved-state and simulation validation. Bridges remain allowed on river
cells. Legacy maps without `natural_areas` have no protected land cells.
The map seeder includes five original nature samples and 24 themed worlds.
World dimensions, river paths, and protected terrain patches are generated
deterministically from each stable world key. Seeding inserts missing IDs only,
so existing map names, grids, and saved progress are not overwritten. Seeded
maps also contain `names: {"vi": "..."}` for their Vietnamese display name;
`name` remains the canonical English display name. The public
`/api/city-maps` list and detail endpoints accept an optional `language` query
parameter and fall back to `name` when a translation is unavailable. Legacy
maps without `names.vi` continue to use their English name.

`edp_city_map_progress` has a composite primary key `(profile_id, city_map_id)`,
foreign keys to the profile and map with `ON DELETE CASCADE`, a nullable JSON
`state`, and a non-null integer `revision` defaulting to zero. Game-state,
simulation, and history requests use `X-City-Map` to select the map; requests
without it use the original profile-level default city. The header selects a
map, not an authorization credential. Profile ownership still controls access.

## `edp_game_state_archives`

Private backups of saved cities from explicitly linked Google profiles when
both accounts already have different snapshots. The local email account's city
remains active; the other snapshot is preserved rather than silently discarded.

| Column | PostgreSQL type | Constraints / default | Meaning |
|---|---|---|---|
| `id` | `varchar(36)` | PK, Python-generated UUID string | Archive ID |
| `profile_id` | `varchar(36)` | FK → `edp_user_profiles.id`, `ON DELETE CASCADE`, indexed | Owner |
| `city_map_id` | `uuid` | nullable FK → `edp_city_maps.id`, `ON DELETE RESTRICT`, indexed | Map, or null for the default city |
| `source` | `varchar(30)` | required | Origin, currently `google-link` |
| `state` | `json` | required | Archived game snapshot |
| `created_at` | `timestamp with time zone` | Python default current UTC time | Archive time |

`GET /api/game-state/archives` returns up to 100 backups belonging to the
current session's profile. The profile dialog lets the user download backups;
there is currently no in-app import. Archives are not automatically expired.

## `edp_simulation_runs`

Successful, completed simulations saved for the active anonymous or Google
profile. Validation, computation, or persistence failures do not produce a
successful run. A run is inserted and committed before the API responds.

| Column | PostgreSQL type | Constraints / default | Meaning |
|---|---|---|---|
| `id` | `varchar(36)` | PK, Python-generated UUID string | Run ID |
| `profile_id` | `varchar(36)` | FK → `edp_user_profiles.id`, `ON DELETE CASCADE` | Run owner |
| `city_map_id` | `uuid` | nullable FK → `edp_city_maps.id`, `ON DELETE RESTRICT`, indexed | Map, or null for the default city |
| `rule_id` | `integer` | FK → `edp_simulation_rules.id` | Rule used; default `NO ACTION` on delete |
| `rule_version` | `integer` | required | Version at execution time |
| `city_input` | `json` | required | Placements, mastery and lesson path from the latest saved city for the selected profile/map, plus the requested rule ID |
| `result` | `json` | required | Sampled scenarios and weather profiles, saved-state revision, map and placed-building context, initial metrics, annual history, timeline, summary and optional forecast/model ID and hash |
| `created_at` | `timestamp with time zone` | Python default current UTC time | Completion/save timestamp |

`(profile_id, created_at, id)` is indexed for newest-first history. Listing and
detail APIs filter by the current session's profile and selected map; no session returns 401,
and inaccessible run IDs return 404. New runs snapshot the chosen input IDs,
names, values and public `source`, `data_kind`, and `description` metadata;
older runs may not contain them. The table does not snapshot the full rule,
building or lesson data, or agent trace, so it is not sufficient for
deterministic replay after database configuration changes. There is no
automatic expiry or deletion policy. A guest profile's history cannot be
retrieved after its session expires unless the profile was upgraded to Google
before expiry. Signing in to an existing Google profile does not merge runs.

## Indexes and constraints

PostgreSQL creates unique B-tree indexes for each primary key and unique
constraint: input `name`; rule `(name, version)`; building and lesson
`(key, language_code)`; and nullable `google_sub` and `login_email`. Separate B-tree indexes
also exist on `edp_buildings.key`, `edp_buildings.language_code`,
`edp_lessons.key`, `edp_lessons.language_code`, `edp_lessons.difficulty`,
`edp_game_state_archives.profile_id`, and
the run-history composite `(profile_id, created_at, id)`. Other foreign keys,
JSON fields, `active`, and session expiry have no explicit indexes, and there are no
database `CHECK` constraints for the business rules above other than lesson difficulty.

## Operational inspection

With the development Compose database running:

```sh
docker compose -f compose-dev.yaml exec postgres psql -U eudapolis -d eudapolis
```

The application's connection settings come from `DATABASE_URL`; Compose's
`POSTGRES_USER` and `POSTGRES_DB` configure the PostgreSQL container.
In `psql`, `\dt`, `\d edp_simulation_rules`, and `SELECT id, name, version, active,
engine_type FROM edp_simulation_rules ORDER BY id;` inspect the schema and rule
selection without changing data. Backup and restore operations, upgrades, and
schema migrations require a tested operational process; see the README.
