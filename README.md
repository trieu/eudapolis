# Eudapolis - Build a City. Shape a Civilization.


Eudapolis is an educational city-planning game. Players study lessons, build a city, and simulate a configured period of growth and unexpected events, up to 100 years. The simulation calculates the city’s Health/Wellbeing, Wealth, Happiness, and Resilience scores.

![Concept illustration of a sustainable waterfront city at sunset, with transit, green buildings, bridges, and public spaces](public/media/eudapolis.jpeg)

*Eudapolis imagines a connected city shaped by thoughtful planning.*

> **Scope:** Eudapolis is a game and development/UAT simulation, not a real-world urban-planning or forecasting tool. The supplied forecast models and training data are synthetic.

> **For contributors and coding agents:** This README summarizes the current
> implementation, not a substitute for source code. Verify behavior in the
> relevant code and tests before making changes; do not treat proposed designs
> as implemented game rules. Keep the English and Vietnamese player guides
> aligned when changing gameplay.

## 1. Product at a glance

![Infographic showing all 21 building categories, with their Health, Wealth, Happiness, and energy-cost values](public/media/21-building-categories-en.png)

*The game’s 21 building categories and their impact weights and energy costs.*

### The map of all current features

This map groups implemented player, administration, and developer features.
Optional integrations require configuration. Proposed CDP campaigns and
agent workflows are not listed as live features.

| Feature area | Current capabilities | Primary implementation |
|---|---|---|
| Lessons and quizzes | Browse paginated English/Vietnamese lessons by difficulty; read lesson content and media; answer quizzes with feedback, retry failed quizzes, and save notes. | [`public/app.js`](public/app.js), [`backend/api_routers/content_api.py`](backend/api_routers/content_api.py), [`backend/services/lesson_progression.py`](backend/services/lesson_progression.py) |
| Progression and energy | Follow a randomized category-lesson path, earn energy from score improvements, unlock building categories, and apply lesson mastery to building and simulation impacts. | [`public/app.js`](public/app.js), [`backend/services/lesson_progression.py`](backend/services/lesson_progression.py), [`backend/game_agents/simulation.py`](backend/game_agents/simulation.py) |
| City maps and construction | Select a map, inspect buildings and protected areas, and place or remove buildings subject to energy, footprint, road, river, terrain, and unlock rules. | [`public/mapview.js`](public/mapview.js), [`public/building-models/`](public/building-models/), [`backend/services/city_maps.py`](backend/services/city_maps.py) |
| City metrics | Review population, housing occupancy, wellbeing, wealth, and happiness; the simulation also assesses infrastructure services and deficits. | [`backend/services/housing.py`](backend/services/housing.py), [`backend/services/infrastructure.py`](backend/services/infrastructure.py), [`backend/services/simulation_runs.py`](backend/services/simulation_runs.py) |
| Simulation engine | Run deterministic or hybrid simulations over a configurable horizon up to 100 years, using sampled weather, economic, and demographic inputs; calculate events, resilience, outcomes, and scores. The supplied forecasts are synthetic UAT data, not real-world predictions. | [`backend/api_routers/simulation_api.py`](backend/api_routers/simulation_api.py), [`backend/services/simulation_runs.py`](backend/services/simulation_runs.py), [`backend/services/historical_simulation.py`](backend/services/historical_simulation.py), [`backend/game_agents/forecast.py`](backend/game_agents/forecast.py) |
| Results and history | View charts, event logs, sampled inputs, forecast details when available, and a year-selectable city-wide indicator overlay; revisit private saved runs for the selected map. | [`public/app.js`](public/app.js), [`public/simulation-map.js`](public/simulation-map.js), [`backend/api_routers/simulation_api.py`](backend/api_routers/simulation_api.py) |
| Saved progress | Automatically save per-map layouts, energy, mastery, notes/drafts, quiz state, camera position, and recent run; detect revision conflicts and download a recovery copy or linked-account archive. | [`public/app.js`](public/app.js), [`backend/api_routers/game_state_api.py`](backend/api_routers/game_state_api.py), [`backend/services/game_state.py`](backend/services/game_state.py) |
| Accounts and security | Play with a guest session; register or sign in locally or with Google; explicitly link accounts; protect authentication with session cookies, CSRF tokens, password hashing, and rate limits. Google sign-in is optional. | [`backend/api_routers/auth_api.py`](backend/api_routers/auth_api.py), [`backend/api_routers/dependencies_api.py`](backend/api_routers/dependencies_api.py), [`backend/utils/redis_utils.py`](backend/utils/redis_utils.py) |
| Leaderboard | Signed-in players can view rankings based on their best score per map and opt in to share their map-score breakdown; sharing can be withdrawn. | [`backend/api_routers/leaderboard_api.py`](backend/api_routers/leaderboard_api.py), [`backend/services/leaderboard.py`](backend/services/leaderboard.py) |
| Player interface | Switch between English and Vietnamese, read localized game rules, navigate a responsive layout, pan/zoom/rotate the map, download a city screenshot, and control background music. | [`public/index.html`](public/index.html), [`public/app.js`](public/app.js), [`public/mapview.js`](public/mapview.js), [`public/background-music.js`](public/background-music.js) |
| Analytics and privacy | Opt in or withdraw consent for configured Google Analytics and LEO CDP page views and gameplay events, including guest and activation signals; optional host event storage requires separate consent. | [`public/analytics.js`](public/analytics.js), [`public/analytics-consent.js`](public/analytics-consent.js), [`public/analytics-providers.js`](public/analytics-providers.js), [tracking inventory](docs/marketing/current-tracking.md) |
| Content administration | Moderators and admins can create, edit, copy, and delete lessons and buildings and create city maps through the management API. Admins can manage lesson media via URLs, uploads, or configured generation. | [`public/admin.js`](public/admin.js), [`backend/api_routers/system_api.py`](backend/api_routers/system_api.py), [`backend/services/lesson_media.py`](backend/services/lesson_media.py) |
| Player administration and reports | Admins can manage profiles and reset local passwords; the management workspace shows content coverage, catalog summaries, scored-run reports, and saved-state inspection. | [`public/admin.html`](public/admin.html), [`backend/api_routers/system_api.py`](backend/api_routers/system_api.py), [`backend/services/insights_report.py`](backend/services/insights_report.py) |
| Data and model tools | Seed buildings, lessons, maps, and simulation inputs; optionally generate missing lesson images; train forecast artifacts offline from synthetic scenarios or explicitly split CSV data. | [`seed_data.sh`](seed_data.sh), [`backend/scripts/`](backend/scripts/), [`backend/game_agents/train_default_model.py`](backend/game_agents/train_default_model.py), [`backend/game_agents/train_from_csv.py`](backend/game_agents/train_from_csv.py) |
| Runtime and operations | FastAPI serves the browser app and API; PostgreSQL stores game data; optional Redis supports content caching and shared auth rate limits. Docker Compose, local startup, seeding, and test scripts support development and deployment. | [`backend/main.py`](backend/main.py), [`backend/utils/redis_utils.py`](backend/utils/redis_utils.py), [`compose.yaml`](compose.yaml), [`dev_start.sh`](dev_start.sh), [`run_unit_tests.sh`](run_unit_tests.sh) |

### Player journey

1. **Learn:** Choose a lesson and difficulty, review the material, then complete its quiz. Failed quizzes can be retried.
2. **Earn and unlock:** A lesson score ranges from 0–6. A score of at least 3 passes; category unlocks follow the ordered path, and mastery can affect related building impacts.
3. **Build:** Spend energy to place unlocked buildings on the map. A city needs at least one residential building before simulation.
4. **Simulate:** Save the city, then run its configured horizon of one to ten decades. Review five-year checkpoints, events, metrics, resilience, score, and outcome.
5. **Improve:** Use the timeline and weakest metric to adjust the layout and run another simulation.

New games list the first easy lesson from each of the 21 categories in a randomized order. Passing each unlocks its category and the next category lesson. All other lessons remain available to earn energy; failed quizzes can be retried. Notes are optional.

### City metrics and outcome

- **Health / Wellbeing, Wealth, and Happiness** describe the city’s quality of life and economic condition.
- **Resilience** measures the city’s ability to withstand shocks over the simulation.
- A city reaches **Flourishing** only when all three final metrics are at least
  80, final Resilience is at least 76, and, when an infrastructure assessment
  is present, survival services are sufficient. Otherwise a surviving city is
  **Fragile**; if Resilience reaches 0, it **Collapses**. The 70-point threshold
  controls the resilience gain at a checkpoint, not the final outcome.

**Terminology note:** The project uses both `Health` and `Wellbeing` for the first dimension in different parts of the product and technical data. Keep the labels consistent when changing UI text, API fields, catalog content, or simulation rules.

## 2. Building and lesson content

The catalog at `data/seed/catalog.json` defines **135 building types** and **21 bilingual building categories**. `data/locales/*.json` contains UI translations; it does not define building or lesson simulation parameters.

Each building key identifies one database row. Its `language` JSON stores localized
`name`, `categoryLabel`, and category-level `tradeoffs` under `en` and `vi`;
simulation parameters are shared across languages. Reseeding refreshes these
catalog-backed translations and preserves additional locale fields.

Buildings also record UTC `created_at` and `updated_at` timestamps. Administrators
can author `activity_log` as locale-to-string-list mappings and `history` as an
ordered `events` array with `date`, localized `description`, and `source` strings.
Use history only for identified real-world buildings and cite the source; empty
objects mean no content has been supplied. These are educational descriptions,
not an activity tracker or simulation inputs. Seed data leaves them empty and
reseeding preserves edits.

The building schema is incompatible with earlier schemas, including the previous
one-row-per-language schema and schemas without the new building fields.
`create_all` does not migrate existing tables: back up any data you need, recreate
the development database using the documented local reset workflow, then reseed it.
For local Compose development, `./dev_start.sh reset -y` **deletes the entire
development database**, recreates it, and reseeds it. No automatic migration or
reset is performed.

The default lesson-generation configuration targets **1,890 logical exercises**
(21 categories × 30 scenarios × 3 difficulties), in English and Vietnamese.
The AI lesson seeder generates and validates educational content using
prompt templates; grading and simulation impacts are application-owned.
Database contents depend on seeding and later edits. Generated material is not
independently validated as real-world curriculum.

Key content rules:

- Each building row stores shared simulation parameters and localized display content.
- Lesson generation receives the IDs and bilingual names of the buildings in each category, so its examples can reflect the catalog without inventing gameplay effects.
- Lesson seeding normally leaves existing rows unchanged. `--force` updates
  existing AI-authored lessons, including published ones, but not human- or
  system-authored lessons. The no-argument `seed_data.sh` uses `--force` and
  `--skip-catalog-check`; review its effects and provider costs before running.
  Keep IDs, lesson order, and unlock indices aligned across languages.
- New games receive a randomized path of 21 bilingual easy lessons, using the first lesson from each category. Passing a path lesson unlocks its assigned category; all 21 categories appear once. Other lessons at every difficulty remain available for energy. Failed quizzes can be retried, with energy awarded only for the improvement over the previous best score.
- The lesson editor selects the category unlocked by a lesson. Seeded lessons default to the catalog category used to generate them. New paths require a published, matching English and Vietnamese first Easy lesson for every category; otherwise path creation fails. Changing a path lesson's category, difficulty, or status can invalidate existing paths.
- Building types have 3D representations and use their configured simulation impacts; visual appearance does not establish additional game rules.
- Homes, apartments, affordable housing, and shelters provide population capacity. Their `residentMultiplier` scales the demographic people-per-home value; proximity effects are weighted by the same multiplier.
- Townhouses and student housing also provide population capacity.
- Building `cost` is charged on placement; category `energyCost` and the category trade-off text are planning references, not additional game charges or simulated effects. Category impacts seed lesson effects, which are scaled by mastery and capped per metric.
- Building `capacity` is an illustrative population-equivalent value, not a real-world estimate. It is used for factory and market employment; clinic, hall, and school coverage; historical education and configured infrastructure indices; and weather mitigation in categories relevant to the selected profile and indicator. Market service coverage uses the simulation rule's separate capacity.
- The in-game **Game rules** guide is sourced from `data/game_rules/en.md` and `data/game_rules/vi.md`. Keep both guides aligned with implemented behavior.

The guides currently omit the survival-services requirement for a Flourishing
outcome; the simulation summary in `backend/game_agents/simulation.py` enforces
it when an infrastructure assessment is present.

### Placement rules

- A tile can contain only one building; placements must fit the configured grid and cannot overlap.
- Bridges are placed on river tiles. Ports have a multi-tile footprint spanning
  river and adjacent land; ports, ferry terminals, flood barriers, and flood
  pumping stations require unprotected land adjacent to a river.
- Street lighting requires an empty road tile; other buildings cannot be placed
  on road tiles. Multi-tile footprints must also satisfy the applicable rules.
- Protected forest, mountain, water, wetland, desert, and grassland cells cannot contain buildings. Decorative trees on ordinary land are not protected areas.
- Buildings must be unlocked by the mastery scores submitted with the simulation request.
- At least one residential building is required to run a simulation.

On narrow screens, drag the map to pan and use the `+` / `−` controls to zoom in closely or out. On desktop, the mouse wheel also controls zoom. The drag-mode control switches between panning and rotation; reset restores the default view. The map uses single-finger gestures; pinch-to-zoom is not supported.

Tap an existing building to open its details. To remove it, use **Remove building** in that dialog; the dialog shows the energy refund and asks for confirmation. Removal refunds half the original building cost, rounded down.

## 3. Simulation design

### Inputs and execution

The main simulation data is stored in:

- `edp_simulation_rules`: rule version, hyperparameters, metadata, engine type, and model/agent configuration.
- `edp_weather_data`: includes flood severity.
- `edp_economics_data`: includes recession severity.
- `edp_demographics_data`: includes population growth and people per simulated home-equivalent.

Each run selects initial demographic and economic records and a
type-balanced weather profile, then plans demographic, economic, and weather
scenarios for each five-year stage. A map's configured
`popular_weather_conditions` can constrain its stage weather choices. The
selected records are not written back to the rule. Live city metrics use the
rule's configured inputs and current browser layout, so they can differ from a
run.

On a newly seeded database, the highest-ID active rule is normally
`uat-hybrid` version 3, using the synthetic weather-profile forecaster and a
deterministic game kernel. Existing databases can retain different active
versions. For a hybrid run:

1. At each five-year stage, the model estimates weather severity, recession
   severity, and demographic growth from that stage's selected inputs. The
   model horizon is measured in decades.
2. The kernel advances demographic and economic state annually and reports
   five-year checkpoints, applying building and lesson impacts, events,
   resilience changes, and final scoring.

The older deterministic `baseline` rule remains selectable by ID. The active rule with the highest ID is selected by default when no `rule_id` is supplied.

### Impact and scoring behavior

Building impact scores weight effects such as service coverage, pollution, employment, and connectivity. Lesson impacts are scaled by mastery; their combined contribution is clamped to **−10 through +10 per metric** so that adding many lessons cannot overwhelm the score. Additional building types contribute per home-equivalent of population and are scaled by mastery.

A simulation response includes the selected rule ID and version, sampled input
details and planned scenarios, annual history, five-year timeline, final
outcome, score, saved city context, and run ID. When a model is used, it also
includes the pinned model identity, SHA-256 checksum, and per-stage forecast
intervals. Saved results retain these snapshots; older runs may lack details.

### Model limitations

The supplied model and datasets are **synthetic and intended for development/UAT only**. They are not real-city predictions, validated climate/economic/demographic science, or planning advice; the current engine does not execute LLM agents.

The older v2 model was trained on 1,200 synthetic scenarios and calibrated on
400 separate synthetic scenarios. Its reported improvements over v1 apply only
to the synthetic benchmark. The current v3 artifact also depends on the
weather catalog checksum. Forecast intervals use artifact residual bounds;
they are not validated real-world confidence intervals. Inputs outside a
model's training range are extrapolations.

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
  selection modal shows up to three choices per page, including the default map on its
  first page. Progress and simulation history are kept separate per map; the
  leaderboard totals each player's best score across all maps.
- **Backend:** FastAPI application assembled in `backend/main.py`; endpoint handlers are grouped in `backend/api_routers/` by content, simulation, game state, authentication, leaderboard, and frontend serving.
- **Frontend:** Browser-based PlayCanvas game. Tailwind, Bootstrap Icons, and Google Identity Services are loaded from CDNs, so browsers need network access.
- **Database:** PostgreSQL stores profiles, sessions, buildings, lessons, simulation rules/data, and run history.
- **Cache and rate limiting:** Redis is optional for localized content caching and shared authentication rate limits.
- **Static assets:** Files are served from `public/`; optional per-process caching is controlled by `CACHE_STATIC_ASSETS`.

The database schema reference is `docs/database_schema.md`. SQL files describing a broader architecture are reference designs, not migrations for the current simplified schema.

## 5. Development and operations

Developer setup, environment configuration, content seeding, tests, Docker
deployment, and operational limitations are documented in the
[DevOps runbook](docs/devops/README.md). A CI/CD workflow is not implemented.

## 6. API overview

Interactive API documentation is available at `/docs`.

| Endpoint | Purpose |
|---|---|
| `GET /api/languages` | List supported UI languages. |
| `GET /api/config` | Return grid, river, cell size, and default locale. |
| `GET /api/content?language=en&difficulty=easy&page=1` | Return UI translations, buildings, and one six-lesson page for the selected difficulty. |
| `GET /api/content/index?language=en` | Return lightweight lesson ID, order, and progression metadata without lesson text or questions. |
| `GET /api/city-maps` / `GET /api/city-maps/{id}` | List maps or retrieve one map's localized metadata. |
| `GET /api/lesson-path` | Create a randomized bilingual Easy category path. |
| `POST /api/lessons/{lesson_key}/answer` | Grade a selected answer and return feedback. |
| `GET /api/game-rules?language=en` | Return the localized Markdown game guide. Invalid language: `400`; missing guide: `404`. |
| `POST /api/simulation/metrics` | Calculate current city metrics. |
| `POST /api/simulation/run` | Run and save a simulation from the latest server-saved city for the selected map; returns input snapshots, rule/model details, timeline, outcome, score, and run ID. |
| `GET /api/profile` | Get or create the current anonymous/server profile and account summary. |
| `GET /api/game-state` / `PUT /api/game-state` | Read or save current game state using revision-based conflict protection. |
| `GET /api/game-state/archives` | List private saved-state backups from account linking. |
| `GET /api/simulation/runs` / `GET /api/simulation/runs/{id}` | List the current profile's runs or retrieve one owned run. |
| `GET /api/leaderboard?page=1` | Rank registered players by the sum of their best score on each map; authentication required. |
| `POST /api/leaderboard/sharing` | Opt in or withdraw map-score sharing; registered session and CSRF token required. |
| `GET /api/leaderboard/results/{run_id}` | Return the opted-in player's total and best score per map; authentication required. The run ID must identify their latest run. |
| `GET /admin` and `/api/system/*` | Protected administration workspace and management APIs. |

The metrics endpoint accepts building placements and lesson mastery, for example:

```json
{
  "placements": [{"x": 1, "y": 0, "type": "home"}],
  "mastery": {"jobs-easy-001": 6}
}
```

`mastery` maps lesson IDs to scores from 0–6. An optional `rule_id` selects a
specific simulation rule; otherwise the active rule with the highest ID is
used. The run endpoint validates the request but loads placements, mastery, and
lesson path from the latest server-saved state for the selected map; unsaved
browser edits are not simulated. Save the city first. Placements must fit the
grid and respect terrain and unlock rules; a run requires a placed residential
building, even when a map has baseline housing.

> **Trust boundary:** Mastery is currently submitted by the browser and is not independently verified. Energy and gameplay are client-controlled. Do not treat client-submitted mastery, city state, or leaderboard scores as trusted competitive results.

Admin access uses local email/password login on `/admin`; Google sign-in is not loaded on that page. `/api/system/*` requires role `2` (moderator) or `3` (admin). Moderators and admins can manage lessons and buildings; only admins can manage profiles. Mutating system requests require a one-use CSRF token. `/api/system/insights` reports lesson status, publication and difficulty coverage, building category/language coverage, and valid scored-run leaderboard data.

## 7. Accounts, sessions, and saved progress

### Guest and registered players

- Guests can play and save runs. Guest access depends on a browser session cookie that expires after **seven days**; clearing or losing it removes access to that anonymous profile.
- A first Google login upgrades the current guest profile and retains its runs.
- Logging in to an existing account switches to that account; guest history is not merged. If the account has saved city state, that state takes precedence. If it has no saved state, the guest city can be copied, but guest run history is still not merged.
- Only signed-in Google or email users can view the leaderboard. It ranks registered display names by the sum of their best score on each map, including the default map (10 players per page); email addresses are not exposed. Players can opt in to share their played maps and best score for each. Layouts, notes, account details, and full simulation histories remain private. Sharing is off by default and can be withdrawn at any time.
- Completed runs are private to their owner. Run endpoints require a valid session and do not allow access to another profile's runs.

### What is saved

The game automatically saves the city layout, energy, lesson mastery, notes and unfinished note drafts, selected lesson/building, in-progress quiz, camera position, and most recent simulation reference. Default-city state is stored on the profile; map-specific state is stored in `edp_city_map_progress`. Sessions hold authentication, CSRF, expiry, and session metadata only.

The save indicator reports loading, saving, errors, and conflicts. Saves use a revision check: a stale revision returns `409` rather than overwriting newer state. If another tab has changed the state, saving pauses; download the unsaved recovery copy or explicitly choose the saved version. A pending recovery copy is stored in browser local storage for the current tab/profile and may contain notes or drafts, so use care on shared devices. Keep the page open until the save indicator confirms success.

When distinct Google and email accounts are explicitly linked, the user confirms the merge. Saved simulation runs move to the email profile and sessions on the merged Google profile are revoked. If the accounts have different cities, the email account's city remains active and the other city is retained in `edp_game_state_archives`; download it from the profile dialog or private archives API. There is no in-app JSON-backup import. The run histories are merged during explicit account linking.

## 8. Authentication and security

- Google sign-in is optional. Configure a Google OAuth Web client, allow the exact local/production origins in Google Cloud, and set `GOOGLE_CLIENT_ID`.
- The backend validates Google ID-token signature, expiry, issuer, and audience. Sessions use opaque, hashed PostgreSQL tokens and HttpOnly, SameSite=Lax cookies. Set `COOKIE_SECURE=true` over HTTPS.
- Registration, login, Google auth/linking, and logout require a one-use, session-bound CSRF token from `GET /api/auth/csrf`.
- Email/password registration is development/UAT only: email ownership is not verified and password reset is not implemented. Passwords must be 12–256 characters and are stored as salted Argon2 hashes.
- Google and email accounts are not linked automatically by matching email. Account linking requires verification of both identities and explicit user confirmation.
- Auth attempts are limited to 20 per client address per five minutes. With Redis, the counter is atomic and shared across workers/hosts; if Redis is configured but unavailable, auth requests fail with `503`. Without Redis, the limiter is process-local.
- `./dev_start.sh` creates the optional development account when `DEV_ACCOUNT_EMAIL` and `DEV_ACCOUNT_PASSWORD` are set, grants it administrator access, and refreshes it to 10,000 energy with all published bilingual lessons unlocked. This local-only seeding does not run from `seed_data.sh` or in production. The sample credentials are public and must never be used outside local development.

Production security controls and deployment limitations are covered in the
[DevOps runbook](docs/devops/README.md). The authentication limiter does not
trust forwarded IP headers; configure proxy and network boundaries deliberately.

## 9. Optional analytics

Analytics providers remain inactive until a player allows sharing in the first-visit consent banner or account preferences. Configure them in local `.env` using the variable names in [`.env.example`](.env.example). For production Compose deployments, set them in `.env.production` as described in the [DevOps runbook](docs/devops/README.md).

- `GOOGLE_ANALYTICS_MEASUREMENT_ID`: Google measurement ID; leave empty to disable Google Analytics.
- `LEO_CDP_ENABLED`: set to `true` to enable LEO CDP.
- `LEO_DATA_SOURCE_ID` and `LEO_OBSERVER_LOG_DOMAIN`: LEO Observer configuration.

The backend renders `EUDAPOLIS_ANALYTICS_CONFIG` from these settings and [`public/index.html`](public/index.html) loads it before the `app.js` module. These settings are public client configuration, not secrets. Analytics consent is separate from host progress-storage consent; host event storage requires both. Provider SDK versions, data-source host allowlisting, and third-party event payload handling should be verified with the providers.

## 10. Useful references

Related documentation:

- [`docs/devops/README.md`](docs/devops/README.md) — developer setup, operations, deployment, testing, and production limitations.
- [`docs/database_schema.md`](docs/database_schema.md) — current tables, JSON contracts, foreign keys, defaults, and limitations.
- [`docs/TECHNICAL_DESIGN_SIMULATION.md`](docs/TECHNICAL_DESIGN_SIMULATION.md) — current simulation implementation and proposed ML-assisted, multi-agent architecture.
- [`docs/marketing/README.md`](docs/marketing/README.md) — player data, lifecycle marketing, campaigns, KPIs, and the proposed marketing-agent architecture.
- [`docs/FORECAST_TRAINING.md`](docs/FORECAST_TRAINING.md) — offline model training with a supplied CSV.
- [`docs/forecast_training_sample.csv`](docs/forecast_training_sample.csv) — illustrative synthetic training data.
- [`data/game_rules/en.md`](data/game_rules/en.md) and [`data/game_rules/vi.md`](data/game_rules/vi.md) — player-facing game rules.
