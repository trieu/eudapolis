# Eudapolis - Build a City. Shape a Civilization.

Eudapolis is an educational city-planning game. Players study lessons, build a city, and simulate 100 years of growth and unexpected events. The simulation calculates the city’s Health/Wellbeing, Wealth, Happiness, and Resilience scores.

![Concept illustration of a sustainable waterfront city at sunset, with transit, green buildings, bridges, and public spaces](media/eudapolis.jpeg)

*Eudapolis imagines a connected city shaped by thoughtful planning.*

> **Scope:** Eudapolis is a game and development/UAT simulation, not a real-world urban-planning or forecasting tool. Its current forecasting model and training data are synthetic.

## 1. Product at a glance

![Infographic showing all 20 building categories, with their Health, Wealth, Happiness, and energy-cost values](media/21-building-categories-en.png)

*The game’s 20 building categories and their impact weights and energy costs.*

### Player journey

1. **Learn:** Choose a lesson and difficulty, review the material, then complete its one-attempt quiz.
2. **Earn and unlock:** A lesson score ranges from 0–6. A score of at least 3 meets the lesson unlock threshold; lesson mastery can also affect related building impacts.
3. **Build:** Spend energy to place unlocked buildings on the map. A city needs at least one residential building before simulation.
4. **Simulate:** Run the city through ten decades and review events, metrics, resilience, score, and outcome.
5. **Improve:** Use the timeline and weakest metric to adjust the layout and run another simulation.

New games assign 21 lessons in a randomized category order, progressing through seven easy, seven medium, and seven hard lessons. Passing a quiz unlocks its category and the next lesson; failed quizzes can be retried. Notes are optional.

### City metrics and outcome

- **Health / Wellbeing, Wealth, and Happiness** describe the city’s quality of life and economic condition.
- **Resilience** measures the city’s ability to withstand shocks over the simulation.
- A city reaches **Flourishing** only when all three final metrics **and** final Resilience are at least 70. Otherwise, a surviving city does not meet the Flourishing condition; if Resilience reaches 0, the city collapses.

**Terminology note:** The project uses both `Health` and `Wellbeing` for the first dimension in different parts of the product and technical data. Keep the labels consistent when changing UI text, API fields, catalog content, or simulation rules.

## 2. Building and lesson content

The catalog at `data/seed/catalog.json` defines **108 building types** and **21 bilingual building categories**. `data/locales/*.json` contains UI translations; it does not define building or lesson simulation parameters.

The lesson generator creates **1,890 distinct logical category exercises**: 630 each for easy, medium, and hard. Each exercise is available in English and Vietnamese and has two scored questions, feedback, and a stable ID. These are template-generated capacity-planning exercises, not independently authored or real-world-validated curricula.

Key content rules:

- English rows are the canonical simulation parameters; translated rows provide display content.
- Lesson generation receives the IDs and bilingual names of the buildings in each category, so its examples can reflect the catalog without inventing gameplay effects.
- Seeding inserts missing rows but does **not** update existing rows. Keep IDs, lesson order, and unlock indices aligned across languages.
- New games receive a randomized path of 21 bilingual lessons: seven easy, seven medium, then seven hard. Each passed lesson unlocks its assigned category; all 21 categories appear once. Failed quizzes can be retried, with energy awarded only for the improvement over the previous best score. Existing saved games without a path retain their original unlock rules.
- The lesson editor selects the category unlocked by a lesson. Seeded lessons default to the catalog category used to generate them. Publish matching English and Vietnamese lessons for each category and difficulty before starting a new game; path creation fails explicitly if the published pool cannot cover all categories. Changing a published lesson's category, difficulty, or status can invalidate existing paths that contain it.
- The original eight building models are retained. Faith-based buildings have stylized models; other building types use category-colored models and apply their configured impacts.
- Homes, apartments, affordable housing, and shelters provide population capacity. Their `residentMultiplier` scales the demographic people-per-home value; proximity effects are weighted by the same multiplier.
- Townhouses and student housing also provide population capacity. The 22 newly added types reuse existing category peers' costs and impacts; they do not add special simulation rules.
- Building `cost` is charged on placement; category `energyCost` and the category trade-off text are planning references, not additional game charges or simulated effects. Category impacts seed lesson effects, which are scaled by mastery and capped per metric.
- The engine uses building `capacity` for factory and market employment and clinic, hall, and school coverage. Other capacity values are retained metadata, not real-world estimates, and do not currently change simulation results.
- The in-game **Game rules** guide is sourced from `data/game_rules/en.md` and `data/game_rules/vi.md`. Keep both guides aligned with implemented behavior.

### Placement rules

- A tile can contain only one building; placements must fit the configured grid and cannot overlap.
- Only bridges may be placed on river cells; other buildings must be placed on land.
- Protected forest, mountain, water, wetland, desert, and grassland cells cannot contain buildings. Decorative trees on ordinary land are not protected areas.
- Buildings must be unlocked by the mastery scores submitted with the simulation request.
- At least one residential building is required to run a simulation.

On narrow screens, drag the map to pan and use the `+` / `−` controls to zoom. The drag-mode control switches between panning and rotation; reset restores the default view. The map uses single-finger gestures; pinch-to-zoom is not supported.

## 3. Simulation design

### Inputs and execution

The main simulation data is stored in:

- `edp_simulation_rules`: rule version, hyperparameters, metadata, engine type, and model/agent configuration.
- `edp_weather_data`: includes flood severity.
- `edp_economics_data`: includes recession severity.
- `edp_demographics_data`: includes population growth and people per simulated home-equivalent.

Each simulation run selects one record independently and uniformly from each input table, even when a specific rule is selected. The selected records are not written back to the rule. Live city metrics continue to use the rule's configured inputs, so they may differ from a randomly sampled run. Building and lesson records store localized content, creator metadata, and Health/Wellbeing, Wealth, and Happiness impact scores.

The default `uat-hybrid` rule on a newly seeded database uses a trained multi-output linear forecaster followed by a deterministic game kernel:

1. The model estimates flood severity, recession severity, and demographic growth for each decade.
2. The deterministic kernel applies the forecasts, building placement constraints, building and lesson impacts, events, resilience changes, and final scoring.

The older deterministic `baseline` rule remains selectable by ID. The active rule with the highest ID is selected by default when no `rule_id` is supplied.

### Impact and scoring behavior

Building impact scores weight effects such as service coverage, pollution, employment, and connectivity. Lesson impacts are scaled by mastery; their combined contribution is clamped to **−10 through +10 per metric** so that adding many lessons cannot overwhelm the score. Additional building types contribute per home-equivalent of population and are scaled by mastery.

A simulation response includes the selected rule ID and version, the sampled input IDs, names, values and public provenance, decade-by-decade timeline, final outcome, score, and saved run ID. These inputs are stored with the result, so history remains accurate if the source records change. It also includes the pinned model identity, SHA-256 checksum, and forecast intervals for each simulated decade when a model is used. Older saved runs may not contain input details.

### Model limitations

The supplied model and datasets are **synthetic and intended for development/UAT only**. They are not real-city predictions, validated climate/economic/demographic science, or planning advice; the current engine does not execute LLM agents.

The v2 model is trained on 1,200 synthetic scenarios and calibrated on 400 separate synthetic scenarios. Its reported error improvements over v1 apply only to the synthetic benchmark. Forecast intervals use empirical 10th/90th-percentile residuals from synthetic calibration data; they are not validated real-world confidence intervals. The model is trained across ten decades and bounded input ranges, so inputs outside those ranges are extrapolations.

Training is offline; inference does not retrain. The JSON artifact is checked against the checksum stored in the rule. Do not replace an artifact referenced by an existing rule: publish a new model artifact and rule version instead. See `docs/TECHNICAL_DESIGN_SIMULATION.md` and `docs/FORECAST_TRAINING.md` for implementation details.

**Reproducibility limitation:** Saved runs retain the submitted city and result, including model identity, but do not snapshot the source datasets or complete rule contents. Editing referenced data or rules can therefore prevent exact reproduction of an earlier run. Production use requires immutable/versioned rules and datasets, run lineage, validated model inputs, and evaluation data.

## 4. Architecture and key components

- **City maps:** Moderators and administrators can create map
  metadata with `POST /api/system/city-maps`, supplying `name`, `csrfToken`,
  an optional `names: {"vi": "..."}` translation, and a `grid` object with
  `width`, `height`, `cell_size`, and one `river` column per row. The `name`
  field is the English default; seeded maps store their Vietnamese name in
  `metadata.names.vi`. Players can list or retrieve maps with
  `GET /api/city-maps` and `GET /api/city-maps/{id}`, using the optional
  `language` query parameter alongside `page`, `page_size` (6 by default), and
  `offset`. The list response includes the total number of maps. The City View
  selection modal shows six choices per page, including the default map on its
  first page. Progress, simulation history, and leaderboard scores are kept
  separate per map.
- **Backend:** FastAPI application assembled in `backend/main.py`; endpoint handlers are grouped in `backend/api_routers/` by content, simulation, game state, authentication, and frontend serving.
- **Frontend:** Browser-based PlayCanvas game. Tailwind, Bootstrap Icons, and Google Identity Services are loaded from CDNs, so browsers need network access.
- **Database:** PostgreSQL stores profiles, sessions, buildings, lessons, simulation rules/data, and run history.
- **Cache and rate limiting:** Redis is optional for localized content caching and shared authentication rate limits.
- **Static assets:** Files are served from `public/`; optional per-process caching is controlled by `CACHE_STATIC_ASSETS`.

The database schema reference is `docs/database_schema.md`. SQL files describing a broader architecture are reference designs, not migrations for the current simplified schema.

## 5. Local development

### Requirements

- Python 3.10 or later, with `venv`.
- Docker Engine and the Docker Compose plugin.
- Browser network access for frontend libraries and Google Identity Services loaded from CDNs.

### First-time setup

```sh
cp .env.example .env
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Review `.env`, then start the application:

```sh
./dev_start.sh
```

With the example `.env`, open:

- Game: <http://127.0.0.1:8686>
- API documentation: <http://127.0.0.1:8686/docs>

`PORT` sets the local API port. The example file uses `8686`; if `PORT` is unset, the application configuration defaults to `3000`. The startup script checks prerequisites, starts PostgreSQL and Redis through Compose, waits for PostgreSQL health, then runs Uvicorn in the foreground with auto-reload. Press `Ctrl+C` to stop the API; containers keep running.

Stop the supporting services separately:

```sh
docker compose stop postgres redis
```

`dev_start.sh` works from any directory. It does not install dependencies, create `.env`, or delete database data. It loads `.env` through Compose and Uvicorn's dotenv parser; existing environment variables take precedence. Development mode marks the frontend as development-only and versions the `app.js` URL using its modification time to avoid stale browser modules.

### Useful configuration

| Variable | Development default / behavior | Purpose |
|---|---|---|
| `DATABASE_URL` | PostgreSQL at `127.0.0.1:5601`, database `eudapolis` | SQLAlchemy `postgresql+psycopg` connection URL |
| `POSTGRES_DB` | `eudapolis` | Initial Compose database |
| `POSTGRES_USER` | `eudapolis` | Initial Compose user |
| `POSTGRES_PASSWORD` | `eudapolis-dev-only` | Local-only database password |
| `REDIS_URL` | Redis at `127.0.0.1:6379` | Shared content cache and auth rate-limit connection |
| `QUERY_CACHE_TTL` | `60` seconds | Redis lifetime for localized `/api/content` results |
| `PORT` | `8686` in `.env.example`; `3000` if unset | Local API port used by `dev_start.sh` |
| `GRID_WIDTH` | `15` (allowed: 15–30) | Playable map width |
| `GRID_HEIGHT` | `12` (allowed: 12–30) | Playable map height |
| `DEFAULT_LANGUAGE` | `vi` | Default locale (`vi` or `en`) |
| `GOOGLE_CLIENT_ID` | Empty | Optional Google OAuth Web client ID |
| `COOKIE_SECURE` | `false` | Set to `true` when serving over HTTPS |
| `DEV_ACCOUNT_EMAIL` / `DEV_ACCOUNT_PASSWORD` | Sample values in `.env.example` | Optional local development account |
| `DEV_ACCOUNT_NAME` | `Development player` | Development account display name |

The language code must have matching files in both `data/locales/` and `data/game_rules/`. A language already selected in the browser takes precedence over the default. Restart the API after changing grid or locale settings and reload open game tabs; all application instances must use the same settings.

Increasing the grid preserves saved cities. Before reducing a previously larger grid, check saved cities and camera positions: incompatible progress will fail to load rather than being overwritten. Restore the previous dimensions to access it.

PostgreSQL 18 binds to `127.0.0.1:5601` and stores data in the Compose volume `eudapolis_postgres`. Default credentials are for local development only. If credentials change, update both `DATABASE_URL` and the Compose `POSTGRES_*` variables; changing `POSTGRES_PASSWORD` does not change the password in an existing volume. URL-encode special characters in `DATABASE_URL`. `docker compose down` preserves the volume; do not use `-v` unless you intend to delete the database.

### Optional caching

- `CACHE_STATIC_ASSETS=true` caches files from `public/` in each Python worker. Each worker holds its own copy, so account for memory per worker. API and game-data responses are not included.
- When `REDIS_URL` is configured, `/api/content?language=<code>` caches localized PostgreSQL results in Redis. `QUERY_CACHE_TTL` defaults to 60 seconds. Cache failures fall back to PostgreSQL rather than failing the content request.

## 6. Database reset and content seeding

### Schema changes

Application startup creates missing tables but does **not** seed content, migrate existing tables, or overwrite existing records. `create_all()` is not a schema migration tool. Back up data and use a controlled migration process before changing a populated environment or starting multiple workers.

### Destructive development reset

The lesson schema has changed and cannot be upgraded by `create_all()`. To rebuild the local development database:

```sh
./dev_start.sh reset -y
```

> **Destructive:** This permanently drops and recreates the entire configured development database, including profiles, sessions, custom content, and other tables. The PostgreSQL volume remains, but the database schema is empty and no records are seeded. This command is for local development only—never use it against shared or production data. It accepts only a `postgresql+psycopg` URL without query parameters that points to localhost port `5601`, and checks the database name and user against the running Compose container. The `-y` confirmation is required.

### Seed content

Running `./seed_data.sh` with no arguments runs the complete local seed
pipeline: simulation inputs, 29 city maps, then published lessons using five
workers, force-updating AI lessons and accepting structurally valid caches with
older catalog hashes. Run the individual commands below when you want tighter
control over one stage.

Seed illustrative simulation inputs separately, without an AI provider:

```sh
./seed_data.sh simulation-inputs
```

This command requires `DATABASE_URL` in the environment or `.env`. It reads
[`weather.json`](data/seed/weather.json), [`economics.json`](data/seed/economics.json),
and [`demographics.json`](data/seed/demographics.json), each containing seven
synthetic profiles including the existing baseline. It inserts missing names
and never overwrites existing records; the regular lesson seeder also inserts
these inputs. Existing simulation rules still reference their configured inputs
for the live metrics preview; simulation runs sample from all available rows.
An empty input table or invalid selected record fails the run explicitly.

Flood and recession severity are unitless 0–100 **game shock indices**, not
observed flood losses or GDP changes. Demographic growth is a fractional
**per-decade** rate, compounded by the engine (the profiles range from −5%
to +14% per decade, roughly −0.51% to +1.32% annually). `people_per_home`
scales a simulated home-equivalent, not a measured household size. The values
are illustrative stress scenarios, not measurements or forecasts for a
particular city. For real data, compare like units and provenance; for example,
the World Bank reports [annual population growth](https://data.worldbank.org/indicator/SP.POP.GROW)
and [annual GDP growth](https://data.worldbank.org/indicator/NY.GDP.MKTP.KD.ZG).

Generate and seed lesson content:

```sh
./seed_data.sh --publish
```

This generates bilingual lessons and writes each validated batch to local JSON under `data/seed/lessons/`, then commits it to PostgreSQL in its own transaction. It processes up to 10 lessons per batch, runs up to three requests concurrently by default, and supports up to 16 workers.

The lesson prompt is versioned, and cache entries include a hash of the catalog.
Caches generated with an older prompt or catalog are rejected; use
`--refresh-cache` only when intentionally regenerating those batches. This
makes new AI requests and does not replace existing database lessons unless
`--force` is also supplied.

Useful options:

- `--publish`: publish lessons for players; without it, lessons remain drafts.
- `--force`: update existing AI lessons, including published and archived lessons;
  human- and system-authored lessons are never overwritten. The resulting status
  follows `--publish` (published when set, draft otherwise).
- `--dry-run`: generate/cache JSON only; do not write to PostgreSQL.
- `--workers N`: set request concurrency (`1` for sequential execution, up to `16`).
- `--max-batches N`: stop after committing a subset; rerun to resume.
- `--model MODEL`: override `OPENAI_MODEL` for generation.

Regenerate one existing cache file with a specific model, without writing to the
database:

```sh
./seed_data.sh --model gpt-6.1-terra --update data/seed/lessons/en/easy/housing-001-010.json
```

`--update` requests new content for that file's batch and replaces only that
cache file. It requires the API key but not `DATABASE_URL`; do not combine it
with seeding options such as `--publish`, `--force`, or `--refresh-cache`.

Set `OPENAI_API_KEY` (or `OPEN_AI_KEY`) in `.env`; normal database seeding also
requires `DATABASE_URL`. Completed batches are reused after interruption,
avoiding repeat provider requests.
- `--skip-catalog-check`: reuse structurally valid local lesson caches even when
their catalog hash is stale. This skips only the catalog-hash comparison;
JSON, lesson schema, scenario, language, difficulty, and prompt-version
validation still run. Use this only when intentionally accepting lesson
content generated from an older catalog. On failure, no new batches are scheduled,
but already-running batches may finish and commit. Run only one seeder process
against a given cache and database at a time. Application startup and
`dev_start.sh` do not seed content.

Create or update the configured administrator account separately:

```sh
./seed_data.sh admin
```

This uses `ADMIN_ACCOUNT_EMAIL`, `ADMIN_ACCOUNT_PASSWORD`, and `ADMIN_ACCOUNT_NAME`; normal lesson seeding does not create the administrator profile.

Seed 29 protected-landscape sample city maps:

```sh
./seed_data.sh city-map
```

This command requires `DATABASE_URL` in the environment or `.env`, but does not
use an AI provider. It retains the five nature maps and adds 24 named worlds
with varied dimensions and terrain distributions. Each world's pseudo-random
layout is generated reproducibly from its stable key, so rerunning the command
does not overwrite geometry or saved progress. The worlds include river, forest,
mountains, water, wetlands, desert and grassland, with a different dominant
landscape in each group. Bridges remain allowed on rivers only. Protected natural
terrain cannot be built on and does not add simulation effects.

Map selection adds columns to existing run and archive tables. Recreate the
development database as described above before using it with an older schema;
application startup does not migrate existing tables.

**Legacy progress warning:** Old lesson progress uses positional lesson references and cannot be mapped safely to the new catalog. Optional host-bridge saves from the old catalog are not loaded automatically. Back up old progress separately before accepting a new save, which may replace the old host save.

## 7. API overview

Interactive API documentation is available at `/docs`.

| Endpoint | Purpose |
|---|---|
| `GET /api/languages` | List supported UI languages. |
| `GET /api/config` | Return grid, river, cell size, and default locale. |
| `GET /api/content?language=en` | Return UI translations, buildings, and lessons in the game format. |
| `GET /api/game-rules?language=en` | Return the localized Markdown game guide. Invalid language: `400`; missing guide: `404`. |
| `POST /api/simulation/metrics` | Calculate current city metrics. |
| `POST /api/simulation/run` | Randomly select and snapshot inputs, then run and save a simulation; returns inputs, rule/model details, timeline, outcome, score, and run ID. |
| `GET /api/profile` | Get or create the current anonymous/server profile and account summary. |
| `GET /api/game-state` / `PUT /api/game-state` | Read or save current game state using revision-based conflict protection. |
| `GET /api/game-state/archives` | List private saved-state backups from account linking. |
| `GET /api/simulation/runs` / `GET /api/simulation/runs/{id}` | List the current profile's runs or retrieve one owned run. |
| `GET /api/leaderboard?page=1` | Return registered players' best scores; authentication required. |
| `GET /admin` and `/api/system/*` | Protected administration workspace and management APIs. |

Simulation requests contain building placements and lesson mastery, for example:

```json
{
  "placements": [{"x": 1, "y": 0, "type": "home"}],
  "mastery": {"jobs-easy-001": 6}
}
```

`mastery` maps lesson IDs to scores from 0–6. An optional `rule_id` selects a specific simulation rule; otherwise the active rule with the highest ID is used. Placements must fit the configured grid, must not overlap, and must respect river/building and unlock rules. The simulation requires at least one residential building.

> **Trust boundary:** Mastery is currently submitted by the browser and is not independently verified. Energy and gameplay are client-controlled. Do not treat client-submitted mastery, city state, or leaderboard scores as trusted competitive results.

Admin access uses local email/password login on `/admin`; Google sign-in is not loaded on that page. `/api/system/*` requires role `2` (moderator) or `3` (admin). Moderators and admins can manage lessons and buildings; only admins can manage profiles. Mutating system requests require a one-use CSRF token. `/api/system/insights` reports lesson status, publication and difficulty coverage, building category/language coverage, and valid scored-run leaderboard data.

## 8. Accounts, sessions, and saved progress

### Guest and registered players

- Guests can play and save runs. Guest access depends on a browser session cookie that expires after **seven days**; clearing or losing it removes access to that anonymous profile.
- A first Google login upgrades the current guest profile and retains its runs.
- Logging in to an existing account switches to that account; guest history is not merged. If the account has saved city state, that state takes precedence. If it has no saved state, the guest city can be copied, but guest run history is still not merged.
- Only signed-in Google or email users can view the leaderboard. It shows registered display names and best scores (10 players per page); email addresses are not exposed.
- Completed runs are private to their owner. Run endpoints require a valid session and do not allow access to another profile's runs.

### What is saved

The game automatically saves the city layout, energy, lesson mastery, notes and unfinished note drafts, selected lesson/building, in-progress quiz, camera position, and most recent simulation reference. Default-city state is stored on the profile; map-specific state is stored in `edp_city_map_progress`. Sessions hold authentication, CSRF, expiry, and session metadata only.

The save indicator reports loading, saving, errors, and conflicts. Saves use a revision check: a stale revision returns `409` rather than overwriting newer state. If another tab has changed the state, saving pauses; download the unsaved recovery copy or explicitly choose the saved version. A pending recovery copy is stored in browser local storage for the current tab/profile and may contain notes or drafts, so use care on shared devices. Keep the page open until the save indicator confirms success.

When distinct Google and email accounts are explicitly linked, the user confirms the merge. Saved simulation runs move to the email profile and sessions on the merged Google profile are revoked. If the accounts have different cities, the email account's city remains active and the other city is retained in `edp_game_state_archives`; download it from the profile dialog or private archives API. There is no in-app JSON-backup import. The run histories are merged during explicit account linking.

No automatic retention or deletion process is currently implemented. Define and disclose a retention policy before production use.

## 9. Authentication and security

- Google sign-in is optional. Configure a Google OAuth Web client, allow the exact local/production origins in Google Cloud, and set `GOOGLE_CLIENT_ID`.
- The backend validates Google ID-token signature, expiry, issuer, and audience. Sessions use opaque, hashed PostgreSQL tokens and HttpOnly, SameSite=Lax cookies. Set `COOKIE_SECURE=true` over HTTPS.
- Registration, login, Google auth/linking, and logout require a one-use, session-bound CSRF token from `GET /api/auth/csrf`.
- Email/password registration is development/UAT only: email ownership is not verified and password reset is not implemented. Passwords must be 12–256 characters and are stored as salted Argon2 hashes.
- Google and email accounts are not linked automatically by matching email. Account linking requires verification of both identities and explicit user confirmation.
- Auth attempts are limited to 20 per client address per five minutes. With Redis, the counter is atomic and shared across workers/hosts; if Redis is configured but unavailable, auth requests fail with `503`. Without Redis, the limiter is process-local.
- The optional default development account is created only when both `DEV_ACCOUNT_EMAIL` and `DEV_ACCOUNT_PASSWORD` are set. The sample credentials are public and must never be used outside local development.

Before production, add email verification and recovery, TLS, robust abuse controls, session/profile cleanup, privacy and retention policies, monitoring, and a reviewed account-security design. The limiter does not trust forwarded IP headers; configure proxy and network boundaries deliberately.

## 10. Production readiness

> **Eudapolis is not production-ready as supplied.** The Compose setup and `dev_start.sh` are for local development, use development credentials and auto-reload, and install a synthetic UAT model.

Before a real release:

1. Provision private PostgreSQL with least-privilege credentials, backups, tested restores, monitoring, and TLS where appropriate. Load secrets from a secret manager, not a committed `.env`.
2. Add and test database migrations. Replace the startup `create_all()` bootstrap with a controlled, single-process migration/bootstrap process before scaling workers.
3. Pin and review dependencies. Deploy behind a TLS-terminating reverse proxy or managed application platform; set `COOKIE_SECURE=true` and configure proxy forwarding deliberately.
4. Deploy matching schema, seed content, locale files, rule versions, and model artifacts before starting workers. Seed content manually; application startup does not seed.
5. Replace or explicitly disable the synthetic UAT rule. Approve and version the ruleset, input data, and model; set the active rule deliberately. Use immutable data/rule snapshots and run lineage for auditable results.
6. Add request limits, rate limits, abuse monitoring, role/access reviews, retention and deletion jobs, privacy/legal review, and secure account recovery.
7. Test API, UI, database, authentication, backup restore, and rollback in a production-like environment; monitor health, latency, storage, and errors.

A minimal single-worker launch after provisioning and bootstrap is:

```sh
.venv/bin/uvicorn backend.main:app --host 127.0.0.1 --port 3000
```

The command's port is explicit; the API process does not independently read `PORT`. Do not expose the development database port publicly.

## 11. Troubleshooting

| Symptom | Check |
|---|---|
| Missing `.env` or Python packages | Repeat first-time setup; the startup script reports missing prerequisites. |
| PostgreSQL unhealthy or port `5601` busy | Run `docker compose ps` and `docker compose logs postgres`; resolve the port conflict without stopping unrelated services. |
| Database authentication failure | Ensure `DATABASE_URL` matches credentials stored in the existing Compose volume; changing `POSTGRES_PASSWORD` alone does not update an existing database user. |
| API port already in use | Set `PORT` to an available port before starting. |
| Model checksum mismatch | Restore the artifact expected by the rule or deploy a new versioned artifact and rule; do not silently replace it. |
| Save conflict / `409` | Retrieve the current saved version and resolve it explicitly; do not overwrite a newer revision. |

## 12. Tests and useful references

Run the test suite:

```sh
python -m pytest -q
```

API tests use an isolated in-memory SQLite database. Also test PostgreSQL-specific behavior against a PostgreSQL service before deployment.

Related documentation:

- `docs/database_schema.md` — current tables, JSON contracts, foreign keys, defaults, and limitations.
- `docs/TECHNICAL_DESIGN_SIMULATION.md` — simulation architecture and design.
- `docs/FORECAST_TRAINING.md` — offline model training with a supplied CSV.
- `docs/forecast_training_sample.csv` — illustrative synthetic training data.
- `data/game_rules/en.md` and `data/game_rules/vi.md` — player-facing game rules.
