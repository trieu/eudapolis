# Eudapolis

Eudapolis is an educational city-planning game. Players complete lessons,
place buildings, and test a city against a century of growth and shocks.
Wellbeing, Wealth and Happiness are calculated by the server.

The FastAPI application is assembled in `backend/main.py`; endpoint handlers
are grouped under `backend/api_routers/` by content, simulation, game state,
authentication, and frontend serving.

## Local development

Requirements: Python 3.10 or later with `venv`, a running Docker engine, and
the Docker Compose plugin. PlayCanvas, Tailwind, Bootstrap Icons and Google
Identity Services are loaded by the browser from CDNs, so the browser needs
network access.

On a narrow screen, drag the map to move around and use the + / − controls
to zoom. The drag-mode button switches between moving and rotating the map;
reset returns to the default view. Tap a land tile to place the selected
building. The map uses single-finger gestures; pinch-to-zoom is not supported.

First-time setup:

```sh
cp .env.example .env
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Review `.env`, then start both services:

```sh
./dev_start.sh
```

The script works from any directory, checks prerequisites, starts PostgreSQL
with Compose, waits for its health check, and runs Uvicorn in the foreground
with backend auto-reload. With the example `.env`, open
<http://127.0.0.1:8686> and <http://127.0.0.1:8686/docs>. `PORT` changes the
API port. Ctrl+C stops the
API; PostgreSQL and Redis keep running. Stop the services separately when finished:

```sh
docker compose stop postgres redis
```

Development startup starts PostgreSQL and Redis, marks the frontend as
development-only, and adds the
current `app.js` modification time to its script URL, so reloading the page
does not reuse a stale browser module.

`CACHE_STATIC_ASSETS=true` caches files from `public/` in each Python process
and lets browsers store them with `Cache-Control: public, max-age=0,
must-revalidate` and content-based ETags. Files are checked for changes on
every request; byte-range requests retain the framework's disk streaming
behavior. Each worker keeps its own cached copies, so size memory accordingly.
The development index still includes the `app.js` version. Set the option to
`false` (the default when unset) to retain the previous static-file behavior,
including `no-store` for the development index. API and game data responses
are not included in this cache.

When `REDIS_URL` is configured, `/api/content?language=<code>` caches the
localized PostgreSQL result in Redis. `QUERY_CACHE_TTL` controls the cache
lifetime in seconds and defaults to `60`; Redis failures fall back to the
database instead of failing content requests.

The script does not install dependencies, create `.env`, or delete database
data. It loads `.env` through Compose and Uvicorn's dotenv parser, rather than
executing it as a shell script. Existing environment variables take precedence
over `.env` for Compose and Uvicorn; `PORT` follows the same precedence.

`GRID_WIDTH` (15–30) and `GRID_HEIGHT` (12–30) configure the playable map;
the defaults are 15 × 12. The existing river is preserved and continues
straight through any added rows. `DEFAULT_LANGUAGE=vi` selects Vietnamese;
`en` selects English. The language code must match filenames in both
`data/locales/` and `data/game_rules/`. A language previously chosen in the
browser takes precedence. Restart the API after changing these
settings and reload open game tabs. All application instances must use the
same settings.

Increasing the grid preserves existing saved cities. Before reducing it from a
larger configured size, check saved cities and camera positions: incompatible
progress will fail to load rather than being overwritten. Restore the previous
dimensions to access it.

### Reset the development database

The lesson schema has changed and `create_all()` cannot upgrade the previous
database. To replace the old development database, first stop other API
instances and back up anything you want to keep, then run:

```sh
./dev_start.sh reset -y
```

**This permanently drops and recreates the entire configured development
database**, including all profiles, sessions, custom content and other tables;
the PostgreSQL volume itself remains. It creates an empty schema and starts
the API; it does not seed any records. This is intentionally not an automatic
migration and must never be used on shared or production data. The command accepts only a
`postgresql+psycopg` URL with no query parameters pointing to localhost port
5601, and verifies that the database name and user match the running Compose
container. `reset` without `-y` is rejected. Normal `./dev_start.sh` never
deletes data.

Seed the development database manually with:

```sh
./seed_data.sh --publish
```

Create or update the configured game administrator profile separately with:

```sh
./seed_data.sh admin
```

This command uses `ADMIN_ACCOUNT_EMAIL`, `ADMIN_ACCOUNT_PASSWORD`, and
`ADMIN_ACCOUNT_NAME` from `.env`. The administrator profile is not created by
normal lesson seeding.

The script generates bilingual AI lessons in batches of up to ten. Each
validated response is atomically saved as local JSON under
`data/seed/lessons/`, then immediately committed to PostgreSQL in its own
transaction as soon as it finishes, while other requests may still be running.
By default, up to three requests run concurrently; use `--workers 1` for
sequential execution or `--workers N` (up to 16) to adjust concurrency for
the provider's rate limits. On failure, no new requests are scheduled, but
already-running batches can finish and be committed. Completed batches are
reused if generation is interrupted, so rerunning the script resumes without
repeating successful OpenAI requests. Set `OPENAI_API_KEY` (or `OPEN_AI_KEY`) and
`DATABASE_URL` in `.env` before running. `--publish` makes lessons available to
players; without it they remain drafts. `--dry-run` only caches generated JSON
and never writes to PostgreSQL. `--max-batches` can intentionally stop after
committing a subset; rerun the script to resume. `./dev_start.sh` and
application startup never seed records.
Run only one seeder process against a given cache and database at a time.

Previously saved progress from the old lesson catalog uses positional lesson
references and cannot safely be mapped. Optional host-bridge saves from the old
catalog are not loaded automatically. Agreeing to save new progress can replace
the old host save, so retain a separate backup if needed.

### Configuration

| Variable | Development default | Purpose |
|---|---|---|
| `DATABASE_URL` | PostgreSQL on `127.0.0.1:5601`, database `eudapolis` | SQLAlchemy `postgresql+psycopg` connection URL |
| `POSTGRES_DB` | `eudapolis` | Initial Compose database |
| `POSTGRES_USER` | `eudapolis` | Initial Compose database user |
| `POSTGRES_PASSWORD` | `eudapolis-dev-only` | Initial Compose database password |
| `GOOGLE_CLIENT_ID` | empty | Optional Google OAuth Web client ID |
| `COOKIE_SECURE` | `false` | Set to `true` for HTTPS |
| `REDIS_URL` | Redis on `127.0.0.1:6379` | Shared cache and authentication rate-limit connection |
| `QUERY_CACHE_TTL` | `60` seconds | Lifetime of localized `/api/content` Redis entries |
| `PORT` | `8686` in `.env.example` (`3000` if unset) | Local API port used by `dev_start.sh` |
| `DEV_ACCOUNT_EMAIL` | sample email in `.env.example` | Optional local development account email |
| `DEV_ACCOUNT_PASSWORD` | public example in `.env.example` | Optional development account password |
| `DEV_ACCOUNT_NAME` | `Development player` | Development account display name |

PostgreSQL 18 binds to `127.0.0.1:5601` and stores its files in the Compose
volume `eudapolis_postgres` under `/var/lib/postgresql`. The default credentials
are **only for local development**. If changing them, update both `DATABASE_URL`
and the Compose `POSTGRES_*` variables; URL-encode special characters in the
URL. These database initialization settings only apply when the volume is
first created: changing `.env` does not change an existing database's password.
`docker compose down` stops and removes the container without removing its
volume; do not use `-v` unless you intend to delete the database.

On startup the app creates missing tables and inserts missing baseline data.
It does not overwrite existing rows. This bootstrap is intended for a fresh
database, not schema migration: use a migration tool and a controlled deployment
process before changing a populated production schema or running multiple
startup workers. Back up the database before schema or data changes.
The email-account and game-progress features add columns to
`edp_user_profiles` and `edp_user_sessions`. `create_all()` does not add
them to existing tables.
For this development project, back up any needed data and use the explicit
`./dev_start.sh reset -y` command below to rebuild the database.
The [database schema reference](docs/database_schema.md) documents the actual
tables, JSON contracts, foreign keys, defaults and operational limitations.

### Troubleshooting

- **Missing `.env` or dependencies:** repeat the first-time setup above. The
  startup script reports the missing prerequisite and exits.
- **Database unhealthy or port 5601 already in use:** check
  `docker compose ps` and `docker compose logs postgres`, then resolve the
  port conflict without stopping unrelated services.
- **Database authentication failed:** check that `DATABASE_URL` matches the
  database credentials already stored in the Compose volume; changing
  `POSTGRES_PASSWORD` alone does not update an existing user.
- **API port in use:** set `PORT` to an available port in `.env` or the
  environment before running the script.
- **Model checksum mismatch:** restore the model version expected by the rule
  or deploy a new versioned rule and artifact; do not silently overwrite it.

## API and content

Interactive API documentation is at `/docs`.

- `GET /api/languages` lists UI languages.
- `GET /api/config` returns the configured grid, river, cell size and default
  locale for the browser.
- `GET /api/content?language=en` combines UI translations with database
  buildings and lessons in the format expected by the game.
- `GET /api/game-rules?language=en` serves the corresponding Markdown guide.
  An invalid language code returns `400`; a missing guide returns `404`.
- `POST /api/simulation/metrics` computes the current city metrics.
- `POST /api/simulation/run` returns the selected rule ID and version, the
  decade-by-decade timeline, final outcome, score, and saved run ID. It saves
  each successful run to the current profile; a failed validation or save does
  not return a successful run. Both endpoints accept:

  ```json
  {"placements":[{"x":1,"y":0,"type":"home"}],"mastery":{"jobs-easy-001":6}}
  ```

  `mastery` maps lesson IDs to scores from 0 to 6. An optional `rule_id`
  selects a particular rule; otherwise the most recently inserted active rule
  is used. Placements must fit the configured map, cannot overlap, only bridges
  may be placed on river cells, and buildings must be unlocked by the submitted
  mastery scores. The simulation requires at least one residential building. Mastery is
  currently submitted by the browser and is not independently verified; energy
  and gameplay are client-controlled.
- `GET /api/profile` creates or retrieves a server-side anonymous profile.
  It returns account details, connected providers and simulation statistics
  for the current session, never the password hash.
- `GET /api/auth/csrf` issues a one-use session-bound token. Send it as
  `csrfToken` with `POST /api/auth/register`, `/api/auth/login`,
  `/api/auth/google`, `/api/auth/link/google`, `/api/auth/link/local`, and
  `/api/auth/logout`. Register accepts `name`, `email` and `password`; login
  accepts `email` and `password`. Google authentication accepts a verified ID
  credential. Registration upgrades the current guest profile; logging in to
  an existing account switches to it without merging the guest profile.
- `GET /api/leaderboard?page=1` requires an authenticated Google or email
  account and returns registered profile count plus ranked players' display
  names and **best** saved simulation score, 10 per page. Guests can play but
  cannot view the leaderboard. Registered users' names and best scores are
  visible to other signed-in users; email addresses are not included.
- `GET /api/game-state` returns the current profile's saved state and revision.
  `PUT /api/game-state` saves a validated state with its expected revision; a
  stale revision returns `409` rather than overwriting another tab's changes.
  `GET /api/game-state/archives` returns private backups from account links.
- `GET /admin` serves the protected administration workspace. It uses the
  local email/password login flow only; Google sign-in is not loaded on this
  page. The `/api/system/*` endpoints require a local profile with role `2`
  (moderator) or `3` (admin). Moderators and admins can manage lessons and
  buildings; only admins can manage profiles, and an admin cannot delete the
  profile used by their current session. Mutating system requests require the
  one-use CSRF token. Admins can create profiles with
  `POST /api/system/profiles`; lesson and building copy operations are
  available at `POST /api/system/lessons/{id}/copy` and
  `POST /api/system/buildings/{id}/copy`. `GET /api/system/insights`
  returns SQL-backed lesson status, publication coverage by language, difficulty
  distribution, building category/language coverage, and a leaderboard of
  registered profiles with at least one valid simulation score (0–100). The
  leaderboard shows each player's best score; its run count and average-score
  summary only include valid scored simulations.
- `GET /api/simulation/runs?page=1` returns the current profile's run summaries,
  newest first, 10 per page. `GET /api/simulation/runs/{id}` returns the saved
  input and full result for one run owned by that profile. Both endpoints
  require a valid session and return `Cache-Control: no-store`; another
  profile's run is not accessible. The simulation panel's **View history**
  dialog shows these results without changing the current city.

Completed runs are stored for guests as well as Google users, including the
city layout and lesson mastery submitted to the simulator. Guest access depends
on the browser's session cookie, which expires after seven days; losing or
clearing it loses access to that anonymous profile. A first Google login
upgrades the current anonymous profile, retaining its runs. Signing in to an
already-existing Google profile switches to that profile and does not merge
the current anonymous runs. Logout ends the current session. No automatic
retention or deletion process is currently implemented; establish one and
disclose it before production use.

### Game progress

The app automatically saves the current city layout, energy, lesson mastery,
notes and unfinished note drafts, selected lesson/building, in-progress quiz,
camera, and the most recent simulation reference. State is mirrored on the
current `edp_user_sessions` row and stored on the profile. A guest can reload
in the same session; guest access is lost if the session cookie expires or is
cleared. A registered player can sign back in and resume across sessions and
devices. If an account already has saved progress, its city wins over the
current guest city when signing in; the guest profile is not overwritten.
If the account has no saved state, the guest city is copied to it, but the
guest's simulation history is not merged.

The save indicator reports loading, saving, failures and conflicts. A pending
recovery copy is stored in browser local storage for the current tab and
profile; it can include notes and drafts, so use care on shared devices. If
another tab has changed the server state, saving pauses instead of overwriting
it. Download the unsaved copy or explicitly choose the saved version. Network
errors can be retried. Browser storage may be unavailable or cleared, so keep
the page open until the indicator confirms saving. `lastRunId` points to an
owned simulation result; history and state have no automatic retention policy.

If explicitly linking Google and email accounts with different saved cities,
the email account's city remains active and the Google city's state is kept in
`edp_game_state_archives`. Download the backup from the profile dialog or
retrieve it from the private archives API. There is currently no in-app import
of these JSON backups. Simulation histories are merged as described below.

`data/locales/*.json` contains only language metadata and UI text. The
[`data/seed/catalog.json`](data/seed/catalog.json) supplies 72 modern-city
building types and 20 bilingual building categories. The generator produces
**1,800 distinct logical category exercises**, each available in English and
Vietnamese: 600 easy, 600 medium and 600 hard. They are illustrative
template-generated capacity-planning exercises, not 1,800 independently authored
or real-world-validated curricula. Each has two scored questions, explanatory
feedback and stable IDs. Notes are optional; players can start a lesson's test
directly and still have one completed attempt per lesson. Players may choose any difficulty and page through
the library, with up to 6 lessons per page. Lesson cards show the icons and names
of buildings unlocked by that lesson, the 3/6 threshold and the completed result.
The build menu groups buildings by type; choose a category to view its buildings
and the remove tool.
Initial building unlocks correspond to the first twelve easy
lessons. The existing eight building models are retained; other types use
category-colored generic 3D models and contribute their configured impacts.
Homes, apartments, affordable housing and shelters also provide population
capacity: their `residentMultiplier` multiplies the demographic people-per-home
value, and proximity effects are weighted by those multipliers.

The **Game rules** button beside the city map opens an in-game guide covering
energy, lesson unlocks, placement, simulation outcomes and example strategies.
Its source is [`data/game_rules/en.md`](data/game_rules/en.md) and
[`data/game_rules/vi.md`](data/game_rules/vi.md). The dialog uses Marked to render
Markdown and permits only safe formatting and HTTP(S) or email links. Unsafe
HTML, images and unsupported elements are not displayed. Keep both guides
consistent with the implemented game rules.
The account and leaderboard panels are separate; guests can play without signing
in, but only signed-in players can view leaderboard rankings.

Seeding inserts missing rows, but does not update existing rows. Keep IDs,
lesson ordering and unlock indices consistent across languages. English rows
are the canonical simulation parameters; translated rows provide display
content. Metadata contains quiz content and building unlock/cost information.
Generated question scenarios use hypothetical capacities, not real forecasts.

## Simulation data and extension

`edp_simulation_rules` versions a rule, its hyperparameters, metadata, engine
type and agent/model configuration. Each rule references records in
`edp_weather_data`, `edp_economics_data`, and `edp_demographics_data`; the
simulator reads the referenced flood severity, recession severity, population
growth and household size for each run. `edp_buildings` and `edp_lessons`
store per-language content, human/AI creator attribution, metadata and
Wellbeing/Wealth/Happiness impact scores. The core building impact scores
weight their respective coverage, pollution, employment and connectivity
effects; lesson impacts are scaled by mastery, with their combined contribution
clamped to -10 through 10 per metric so a large catalog cannot saturate scores
just through lesson count. Additional building types add
their scores per home-equivalent of population, scaled by mastery.

The default `uat-hybrid` rule for newly seeded databases uses a trained multi-output linear forecaster
followed by the deterministic game kernel, as proposed in
[the technical design](docs/TECHNICAL_DESIGN_SIMULATION.md). The model forecasts flood
severity, recession severity and demographic growth from the three referenced
database records and the decade; the kernel applies the forecasts, placement
constraints, impact scores, events and scoring. Flourishing requires all three
final scores **and** resilience to reach 70. This corrects the former
resilience-only outcome classification. The older `baseline` deterministic rule
remains selectable by ID.

The model and its training data are **synthetic and for development/UAT only**,
not predictions of real cities. They do not execute LLM agents, provide planning
advice or represent validated climate, economic or demographic science. The
response includes the pinned model ID, SHA-256 and forecast intervals for each
simulated decade. Intervals use empirical 10th/90th percentile residuals from
synthetic calibration data; the middle value is the linear model's point estimate,
not a calibrated real-world median. Forecasts are bounded to 0–100 severity
and -0.1–0.2 growth per decade. Training covers severity 10–70, growth 0.01–0.09
and ten decades; values outside the training range are extrapolations.

The version 2 model trains on 1,200 independently generated synthetic scenarios
across all ten decades and calibrates intervals on 400 separate scenarios. On
the 400 rows of the earlier dataset's held-out scenarios, its mean absolute
errors are approximately 0.2053 for flood severity, 0.1951 for recession
severity, and 0.00007951 for growth. The v1 model scores approximately 0.2075,
0.1972, and 0.00007995 on the same rows. These small improvements establish
accuracy only for this synthetic benchmark, not real-world conditions.

For offline training with a user-supplied CSV, see
[forecast training](docs/FORECAST_TRAINING.md) and its
[illustrative synthetic CSV](docs/forecast_training_sample.csv). The offline
trainer validates the file and produces a candidate artifact; it does not
deploy real-data models or establish real-world validity.

The versioned model artifacts and v1 dataset are in `data/ml/`. To retrain v2:

```sh
python -m backend.game_agents.train_default_model
```

The trainer uses a separate seed from v1 and refuses to publish unless all
three benchmark errors improve on v1. The original v1 trainer remains available
as `python -m backend.game_agents.train_uat_model`; its model and dataset are
retained for older rules. Training is offline; inference never retrains. The JSON artifact is checked
against the checksum in the database rule and no pickle or arbitrary code is
loaded. Rebuilding an artifact can change its hash: publish a new model and
rule version instead of replacing a model referenced by an existing rule. Seed
data installs v2 as active on a new database, while an existing installation
gets it as an inactive, explicitly selectable rule on its next seed. Activating
v2 for default runs requires an intentional database configuration change; the
default selection uses the active rule with the highest ID. The v1 rule remains
selectable by ID.

Saved runs contain the submitted city and returned result, including forecast
model identity, but the source records and rules are editable and are not
snapshotted. The model hash and rule ID alone are insufficient to reproduce a
run after database edits. Production needs versioned datasets and rules, agent traces,
real training and evaluation data, deployment controls and validated
uncertainty. The SQL files under `docs/` describe a broader proposed architecture;
they are reference designs, not migrations compatible with this simplified
schema. Unknown engine types and missing or altered model artifacts fail
explicitly rather than silently falling back.

## Google sign-in and security

Google sign-in is optional. Create a Google OAuth Web client, add the exact
local and production origins in Google Cloud, and set `GOOGLE_CLIENT_ID` in
`.env` before starting the API. The browser obtains a CSRF token and the
backend verifies the ID token's signature, expiry, issuer and audience. Sessions
are opaque, hashed in PostgreSQL and use HttpOnly, SameSite=Lax cookies. Set
`COOKIE_SECURE=true` when serving over HTTPS. Configure TLS, rate limits,
appropriate database credentials, backups, privacy/retention policies and
security monitoring before production. Login does not transfer the optional
host application's separate progress data.

### Email sign-in and account linking

Email/password registration is **development/UAT only**: email ownership is
not verified, and password reset is not implemented. Passwords must contain
12–256 characters and are stored as salted Argon2 hashes, never plaintext.
Email addresses are normalized for local sign-in and unique in `login_email`.
Sessions use opaque cookies and are rotated after login and registration.
Sign-in, registration, linking and logout use single-use CSRF tokens.

The sample `.env.example` defines an optional default development account.
When both `DEV_ACCOUNT_EMAIL` and `DEV_ACCOUNT_PASSWORD` are set, startup
creates that account if its login email does not exist; it does not overwrite
existing credentials. The example password is public and **must never be used
outside local development**. To disable the default account, leave both fields
empty. The bootstrap rejects a non-local database host or `COOKIE_SECURE=true`
when these variables are set. Change both the sample email and password before
using the account, and never commit real passwords.

Google and email accounts are never linked automatically by matching email.
From the profile dialog, a signed-in email user can explicitly verify Google
and link it; a signed-in Google user can verify an existing email account's
password to link it. Linking requires the user to confirm merging profiles.
Their saved simulation runs move to the email profile, and sessions on the
merged Google profile are revoked. Other account types already linked to a
different identity are rejected. Logging into a separate existing account
does not merge the current guest's history.

Authentication attempts are limited per client address to 20 requests per
five minutes. When `REDIS_URL` is configured, the limit uses an atomic Redis
counter shared across workers and hosts; if Redis is unavailable, auth
requests fail with `503` rather than silently bypassing the limit. Without
`REDIS_URL`, standalone and test runs use a process-local limiter. The
limiter does not trust forwarded IP headers. Production still requires proper
email verification and recovery, abuse controls, TLS and a reviewed account
security design. Scores currently depend on client-submitted mastery and are
not suitable for a trusted competitive leaderboard.

Analytics remain browser-console events unless the optional consent-gated host
bridge is available. The browser stores an anonymous analytics ID and language
preference locally. The PostgreSQL leaderboard uses saved simulations and no
longer reads or writes the optional host leaderboard.

## Production deployment

**This project is not production-ready as supplied.** The Compose file and
`dev_start.sh` are for local development; they expose development credentials,
use auto-reload and start a synthetic UAT model. Before serving real users:

1. Provision PostgreSQL 18+ with private networking, least-privilege
   credentials, TLS where appropriate, monitoring, backups and tested restores.
   Supply `DATABASE_URL` from a secret manager, not a committed `.env`. Use a
   valid SQLAlchemy `postgresql+psycopg` URL; encode special characters.
2. Introduce and test database migrations and a controlled single-process
   bootstrap. The application calls `create_all()` but does not seed data on
   startup, coordinate concurrent initializations or upgrade existing tables.
   Run `seed_data.sh` manually for development content. Deploy matching schema,
   seed content, locale files and model artifacts before scaling workers.
3. Use a reviewed, pinned dependency set and deploy the application behind a
   TLS-terminating reverse proxy or managed application platform. Supply
   `DATABASE_URL`, `GOOGLE_CLIENT_ID` if sign-in is enabled, and
   `COOKIE_SECURE=true` in the process environment. For example, after
   provisioning and bootstrap, run one foreground worker with:

   ```sh
   .venv/bin/uvicorn backend.main:app --host 127.0.0.1 --port 3000
   ```

   Here `--port` is explicit; the API does not independently read `PORT`.
   Configure proxy forwarding and network access appropriately for the
   deployment rather than exposing the development database port publicly.
4. Replace or explicitly disable the synthetic UAT rule with an approved,
   versioned ruleset and validated input data and model. Set active rules
   deliberately: the highest-ID active rule is selected by default. Record
   immutable data/rule snapshots and run lineage if results must be auditable.
5. Add application-level security and operational controls: rate limits,
   request limits, session and profile retention/cleanup, abuse monitoring,
   access control, and legal/privacy review. Quiz mastery and city progress are
   client-controlled and not suitable for trusted scoring or leaderboards.
   Validate Google sign-in and CSRF behavior with real credentials and the
   intended origins. Serve HTTPS and use secure cookies.
6. Monitor API and database health, logs, latency, disk and errors; exercise
   backup restoration and rollback. Validate API, UI and PostgreSQL integration
   in a production-like environment before release.

## Tests

```sh
python -m pytest -q
```

The API tests use an isolated in-memory SQLite database. PostgreSQL-specific
deployment must also be tested against a PostgreSQL service.
