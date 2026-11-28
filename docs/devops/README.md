# Eudapolis DevOps Runbook

This runbook covers local development, configuration, testing, content
initialization, and the single-host Docker Compose deployment. It describes the
repository as it exists today; it does not imply that a CI pipeline or
production-grade high availability has been implemented.

> **Deployment status:** Eudapolis is not production-ready as supplied. The
> production Compose file is a single-host starting point. Database migrations,
> production identity and account recovery, operational monitoring, backup
> automation, and a CI/CD workflow still require implementation and review.

## 1. Deployment files

| File | Purpose |
|---|---|
| `.env.example` | Local development settings. Contains public, development-only sample credentials. |
| `.env.production.example` | Safe template for a separate, untracked production environment file. |
| `compose-dev.yaml` | Local PostgreSQL and Redis containers; their ports bind to loopback. |
| `compose.yaml` | Single-host production PostgreSQL, Redis, and `eudapolis_api` services. |
| `Dockerfile` | Production API image; installs requirements at build time and runs as a non-root user. |
| `.dockerignore` | Excludes local state, credentials, tests, and generated files from the build context. |
| `dev_start.sh` | Checks local prerequisites, starts development dependencies, and runs the API with reload. |
| `database_ops.sh` | Backs up/restores the local PostgreSQL database and exports its schema using `.env` and `compose-dev.yaml`. |
| `start.sh` | Restarts only the local API in the background, returning after HTTP readiness succeeds. |
| `stop.sh` | Gracefully stops this checkout's local API on the configured port. |
| `build_docker.sh` | Starts the production Compose stack, optionally building the API image. |
| `seed_data.sh` | Local seed entry point for simulation inputs, maps, lessons, and administrator accounts. |
| `docs/devops/nginx-example.md` | Nginx reverse proxy, HTTPS, upload limits, and production verification. |

Keep `.env` and `.env.production` out of source control. The checked-in example
files are templates, not secret stores. Do not copy their sample development
credentials to a shared or production environment.

## 2. Local development

### Requirements and first start

- Python 3.10 or later and `venv`.
- Docker Engine and the Docker Compose plugin.
- Browser network access for frontend libraries and Google Identity Services
  loaded from CDNs.

From the repository root:

```sh
cp .env.example .env
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
./dev_start.sh
```

With the example configuration, open <http://127.0.0.1:8686> or
<http://127.0.0.1:8686/docs>. `PORT` sets the local API port (default `8686`);
`HOST` controls the bind address.

`dev_start.sh` can be invoked from any directory. It requires the existing `.env`
and `.venv`, starts `postgres` and `redis` from `compose-dev.yaml`, waits for
their health checks, prepares the optional `DEV_ACCOUNT_EMAIL` account with
10,000 energy and all published bilingual lessons unlocked, and runs Uvicorn in
the foreground with auto-reload. Developer progress updates do not reset saved
city layouts. This seeder requires an explicit `dev_start.sh` marker and the
local Compose database; it is not run by production or `seed_data.sh`. Press
Ctrl+C to stop the API; the supporting containers remain running. Shell
environment values take precedence over `.env`. Development mode versions the
frontend JavaScript URL to avoid stale browser modules.

To run only the API with existing services and data:

```sh
./start.sh
./stop.sh
```

`start.sh` does not start Docker or seed data. It restarts this checkout's API
on `PORT`, waits up to 30 seconds for `/docs` to respond, and returns with the
API detached from the terminal. Closing the shell does not stop it. Use
`stop.sh` with the same `PORT` to stop it; other checkouts and unrelated
processes are left alone. Both scripts require Linux and the existing `.venv`.
Uvicorn server and access logs rotate at local midnight under `LOG_DIRECTORY`
(default `./logs`), retaining five backups. Raw startup output is appended to
`startup-YYYY-MM-DD.log` in that directory. The generated Uvicorn logging
configuration remains there so auto-reloaded workers can read it.

Stop or remove development containers without deleting their database volume:

```sh
docker compose -f compose-dev.yaml stop postgres redis
docker compose -f compose-dev.yaml down
```

Do not add `--volumes` / `-v` unless you intend to permanently delete the
development database.

Manage the local PostgreSQL database with:

```sh
./database_ops.sh --backup
./database_ops.sh --restore
./database_ops.sh --export-schema
./database_ops.sh --upgrade-schema
```

The script uses `.env` with the development `postgres` service. Backups and
schema exports are private files under `backups/`; `--backup` creates a
custom-format dump and validates it with `pg_restore --list`, while
`--export-schema` creates a plain SQL schema-only export. `--upgrade-schema`
applies every `.sql` file directly under `data/upgrade-schema` in filename
order, with stop-on-error behavior and a single PostgreSQL transaction. This
mode reads `DATABASE_URL` directly from `.env` and uses the existing Python
`psycopg` dependency from `.venv`; it does not require `psql` or use Docker.
`--restore` selects
the most recently modified `eudapolis-*.dump`, validates it, and requires you
to type `RESTORE` before replacing database objects represented in the dump.
Stop the local API before restoring to avoid concurrent database access.

These manual local operations do not include global PostgreSQL roles or the
`media_assets` volume, and are not a substitute for encrypted, off-host
production backups or restore tests.

### Development configuration

The committed `.env.example` is the authoritative list of local values. The
settings most often changed are:

| Variable | Development behavior |
|---|---|
| `HOST`, `PORT` | API bind address and port; example uses `127.0.0.1:8686`. |
| `DATABASE_URL` | SQLAlchemy `postgresql+psycopg` URL to `127.0.0.1:5601`. |
| `REDIS_URL`, `REDIS_PASSWORD` | Redis at `127.0.0.1:6379`; shared content cache and authentication rate counter. |
| `QUERY_CACHE_TTL` | Localized content cache lifetime in seconds (default `60`). |
| `GRID_WIDTH`, `GRID_HEIGHT` | Grid size; supported ranges are 15–30 columns and 12–30 rows. |
| `DEFAULT_LANGUAGE` | Default locale; the locale and game-rules files must both exist. |
| `CACHE_STATIC_ASSETS` | In-process static-file cache; each worker has its own copy. |
| `LOG_DIRECTORY`, `LOG_TO_STDERR`, `LOG_LEVEL` | Backend log destination and minimum level. Development defaults to stderr at `info`; production defaults to stderr at `info`. |
| `COOKIE_SECURE` | Use `false` for local HTTP; set `true` behind production HTTPS. |
| `GOOGLE_CLIENT_ID` | Optional Google OAuth Web client. Configure exact authorized origins. |
| `GOOGLE_ANALYTICS_MEASUREMENT_ID` | Optional public Google Analytics measurement ID; analytics still requires player consent. |
| `LEO_CDP_ENABLED`, `LEO_DATA_SOURCE_ID`, `LEO_OBSERVER_LOG_DOMAIN` | Optional LEO CDP settings; enable with `LEO_CDP_ENABLED=true`. Provider loading and tracking still require player consent. |
| `OPENAI_API_KEY` | Needed for lesson seeding and `dev_start.sh reset -y`, not normal application startup. |
| `GEMINI_API_KEY`, `IMAGE_GENERATION_MODEL` | Optional credentials and model selection for AI-generated lesson images. |
| `IMAGE_GENERATION_SIZE`, `IMAGE_GENERATION_ASPECT_RATIO`, `IMAGE_GENERATION_QUALITY`, `IMAGE_GENERATION_TIMEOUT` | Optional image-generation output settings. |
| `DEV_ACCOUNT_EMAIL`, `DEV_ACCOUNT_PASSWORD`, `DEV_ACCOUNT_NAME` | Optional account seeded by `dev_start.sh` with 10,000 energy and all published bilingual lessons unlocked. Never use example credentials outside development. |

Changing the grid or default locale requires restarting the API and reloading
the game. Increasing grid dimensions preserves saved cities; reducing them may
make existing city layouts or camera positions incompatible.

Development PostgreSQL 18 is bound to `127.0.0.1:5601` and uses the
`eudapolis_postgres` Compose volume. Compose supplies the local PostgreSQL
container's initialization defaults; the backend reads only `DATABASE_URL`.
Keep that URL consistent with the credentials in an already initialized
volume. URL-encode reserved characters in database URL credentials.

Redis is optional to the application, but its behavior changes when configured:
content cache failures fall back to PostgreSQL, whereas authentication rate
limiting fails closed with `503` if Redis is configured but unavailable. Without
Redis, the authentication counter is process-local and is not shared across
workers.

## 3. Database and content operations

### Schema changes and reset

Application startup calls SQLAlchemy `create_all()` to create missing tables. It
does not migrate existing tables, seed content, or update records. Treat schema
changes as migrations: back up data, apply a reviewed migration, and validate it
before deploying to a populated database.

For local development only, `./dev_start.sh reset -y` destructively drops and
recreates the configured database. It removes profiles, sessions, custom
content, and all other database records; the Docker volume remains. After
recreating the schema, it runs the no-argument `./seed_data.sh` pipeline, then
prepares the optional developer account and starts the API. Lesson seeding
requires `OPENAI_API_KEY` (or `OPEN_AI_KEY`) even when cached lessons are used.
Missing lesson caches trigger OpenAI requests that may incur charges.

The reset script restricts its target to the development PostgreSQL endpoint
on localhost port `5601`, checks the selected database and user against the
Compose container, and requires the explicit `-y` confirmation. **Never use
this command against shared or production data.** If seeding fails, startup
stops and the recreated database may contain only part of the seed data. Fix
the reported error, run `./seed_data.sh` again with the same `DATABASE_URL`,
and restart `./dev_start.sh` with the same database configuration.

Map selection introduced columns in run and archive tables. Existing
installations with the old schema need an explicit development reset or a
reviewed migration; `create_all()` will not add those columns.

### Seed data

Run seed commands from the repository root after configuring `.env`:

```sh
./seed_data.sh simulation-inputs
./seed_data.sh city-map
./seed_data.sh lesson-images
./seed_data.sh --publish
./seed_data.sh admin
```

The no-argument `./seed_data.sh` pipeline seeds simulation inputs, 30 sample
city maps, then published bilingual lessons. It uses five workers, force-updates
AI-generated lessons, and accepts structurally valid lesson caches with older
catalog hashes. This is a local development convenience, **not a production
seed command**. In particular, its lesson stage uses `--force` and
`--skip-catalog-check`. Production content changes require a reviewed,
backed-up, single-purpose operation.

- `simulation-inputs` reads `data/seed/edp_weather_data.csv`,
  `data/seed/economics.json`, and `data/seed/demographics.json`. The records are
  synthetic game stress scenarios, not measurements or forecasts. Weather data
  contains scenario profiles for 17 weather types. Seeding adds missing input
  names and does not overwrite existing records.
- `city-map` seeds 30 reproducible protected-landscape maps (five nature maps
  and 25 generated worlds). Reruns preserve existing map geometry and progress.
- `lesson-images` generates missing lesson illustrations using LiteLLM. It
  selects only records with `primary_media_url IS NULL` and conditionally
  updates each record only while that field remains NULL and the lesson key and
  language are unchanged. Generated files go to
  `public/media-assets/generated-assets/` on the machine running the command;
  that directory must be shared with the API's media storage. Before calling
  the model, it reuses and links a valid image already present for that lesson.
  It never overwrites an existing file or a non-NULL database URL. Reruns resume
  safely without replacing existing lesson media. Configure `DATABASE_URL`,
  `IMAGE_GENERATION_MODEL`, and the selected provider credentials first. Image
  requests may incur provider charges.
- `--publish` generates bilingual lesson batches under `data/seed/lessons/`
  and commits validated batches in individual transactions. It requires
  `DATABASE_URL` and provider credentials. For the default OpenAI model, set
  `OPENAI_API_KEY` (or legacy `OPEN_AI_KEY`). Generation normally reuses valid
  caches; missing caches or `--refresh-cache` request new batches.
- `admin` creates or updates the account configured by
  `ADMIN_ACCOUNT_EMAIL`, `ADMIN_ACCOUNT_PASSWORD`, and `ADMIN_ACCOUNT_NAME`.

Lesson-seeder options include `--dry-run`, `--workers N` (up to 16),
`--max-batches N`, `--model MODEL`, `--force`, and `--skip-catalog-check`.
`--force` only updates AI-authored lessons; human- and system-authored records
are not overwritten. `--skip-catalog-check` reuses structurally valid caches
even when their catalog or prompt fingerprints are stale; use it only when you
want to continue with the existing lesson content. Cache identity and lesson
schema checks still run. Without this option, catalog and prompt changes
invalidate caches; `--refresh-cache` explicitly regenerates them and may incur
provider charges. Cached results remain reusable when the selected model or
reasoning effort changes; their original generation metadata is preserved.
The `--update FILE` form replaces one local lesson cache without writing to the
database. Run only one seeder process against a given cache/database at a time.

Lesson generation uses LiteLLM's Responses API. Set `OPENAI_MODEL` or pass
`--model` to select a model; use LiteLLM's `provider/model` format for other
providers and configure that provider's credentials in the environment. The
selected model must support structured output and the configured
`OPENAI_REASONING_EFFORT`; unsupported combinations fail explicitly. The
existing `OPENAI_TIMEOUT`, `OPENAI_RETRIES`, and `OPENAI_MAX_OUTPUT_TOKENS`
settings apply to all providers.

Administrators can generate a lesson illustration from the lesson editor.
Image generation uses LiteLLM and stores the result under
`public/media-assets/generated-assets/`; uploaded files go to
`public/media-assets/uploaded-assets/`. Configure `IMAGE_GENERATION_MODEL`
(default `gemini-3.1-flash-lite-image`), image size, aspect ratio,
quality, timeout, and the selected provider's credentials in
`.env.production`. Production Compose passes these settings into the API
container. The default Gemini image model requires `GEMINI_API_KEY`; use
`OPENAI_API_KEY` when selecting an OpenAI image model.

The simulation input values are illustrative: flood and recession are unitless
0–100 game shock indices, demographic growth is a fractional per-decade rate,
and `people_per_home` scales a simulated home-equivalent. They are not real-world
planning data.

## 4. Production Compose deployment

### Configuration and startup

The production stack in `compose.yaml` contains exactly three services:

| Service | Purpose | Host-published port |
|---|---|---|
| `postgres` | PostgreSQL 18 database | None |
| `redis` | Redis with AOF persistence and password authentication | None |
| `eudapolis_api` | FastAPI application and static frontend | Configurable; loopback by default |

Each stateful service has a separate named volume. The stack does not expose
PostgreSQL or Redis to the host. The API defaults to `127.0.0.1:8686`, suitable
for a reverse proxy running on the same host. Put TLS termination in front of
the API and keep `COOKIE_SECURE=true`. Changing `API_BIND_HOST` to `0.0.0.0`
exposes the API on all host interfaces; do so only with deliberate firewall and
proxy controls. See the [Nginx reverse proxy guide](./nginx-example.md)
for DNS, TLS, Nginx, and verification steps.

Create `.env.production` from the tracked template and set unique secrets and
your public domain:

```sh
cp .env.production.example .env.production
openssl rand -hex 32
nano .env.production
```

Generate a separate value for `POSTGRES_PASSWORD` and `REDIS_PASSWORD`. The
hexadecimal output is URL-safe. Set the URLs to use Compose service names and
the matching credentials. Set `DOMAIN` to the same hostname used in the Nginx
configuration, and configure the required `GEMINI_API_KEY` if administrators
need AI-generated images:

```text
DATABASE_URL=postgresql+psycopg://eudapolis:<POSTGRES_PASSWORD>@postgres:5432/eudapolis
REDIS_URL=redis://:<REDIS_PASSWORD>@redis:6379/0
```

Keep `.env.production` private and untracked. Do not paste secrets into shell
history, CI logs, tickets, or `docker compose config` output. For externally
managed credentials, inject values through the deployment platform and review
the resulting container environment exposure. Compose environment files treat
unquoted `$` as interpolation; use URL-safe generated credentials, or escape
literal `$` as `$$` / quote the value. URL-encode reserved characters in URL
credentials.

Important production settings:

| Variable | Purpose |
|---|---|
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | Compose PostgreSQL container settings. Changing these values does not rotate credentials in an existing volume. |
| `DATABASE_URL` | The backend's sole database connection setting; use the `postgres` service hostname and matching database credentials. |
| `REDIS_PASSWORD`, `REDIS_URL` | Redis authentication and API URL; use the `redis` service hostname. |
| `API_BIND_HOST`, `API_PORT` | Host binding and published API port; default is loopback on port `8686` (container port `3000`). |
| `DOMAIN` | Public hostname used by the API for admin media URLs; set it to the site's DNS name. |
| `EUDAPOLIS_IMAGE` | API image name/tag; use an immutable registry tag or digest for releases. |
| `COOKIE_SECURE` | Must remain `true` when the public site is served over HTTPS. |
| `DEFAULT_LANGUAGE`, `GRID_WIDTH`, `GRID_HEIGHT` | Application locale and grid settings. |
| `CACHE_STATIC_ASSETS`, `QUERY_CACHE_TTL` | Static asset caching and localized-content cache lifetime. |
| `GOOGLE_CLIENT_ID` | Optional Google OAuth Web client; authorize the exact public origins. |
| `GOOGLE_ANALYTICS_MEASUREMENT_ID` | Optional public Google Analytics measurement ID; leave empty to disable. |
| `LEO_CDP_ENABLED`, `LEO_DATA_SOURCE_ID`, `LEO_OBSERVER_LOG_DOMAIN` | Optional LEO CDP settings; explicitly enable with `LEO_CDP_ENABLED=true`. Tracking remains consent-gated. |
| `GEMINI_API_KEY`, `IMAGE_GENERATION_MODEL`, `IMAGE_GENERATION_SIZE`, `IMAGE_GENERATION_ASPECT_RATIO`, `IMAGE_GENERATION_QUALITY`, `IMAGE_GENERATION_TIMEOUT` | LiteLLM configuration for admin-generated lesson illustrations. The default image model uses Gemini and requires `GEMINI_API_KEY`; OpenAI models use `OPENAI_API_KEY`. |
| `OPENAI_API_KEY`, `OPENAI_MODEL`, `OPENAI_REASONING_EFFORT` | Provider configuration for lesson-content generation; not required for normal API startup. `OPENAI_API_KEY` can also authenticate an OpenAI image model. |
| `COMPOSE_PROJECT_NAME` | Optional Compose project namespace. Keep it stable to reuse the same named volumes across upgrades. |

Start and wait for health checks:

```sh
./build_docker.sh
```

The script requires `.env.production` by default, checks the Docker Compose
plugin, builds the API image, and waits up to three minutes for services to
become healthy. To select a different environment file, set
`EUDAPOLIS_ENV_FILE`; relative paths are resolved from the caller's working
directory. The script accepts `--no-build` to deploy an already available image.
It does not run schema migrations or seed content.

Useful management commands:

```sh
docker compose --env-file .env.production -f compose.yaml ps
docker compose --env-file .env.production -f compose.yaml logs -f eudapolis_api
docker compose --env-file .env.production -f compose.yaml down
```

`down` preserves named volumes. Do not use `down --volumes` unless permanent
database, Redis, and lesson-media deletion is intended.

Uploaded and AI-generated lesson files are stored in the Compose `media_assets`
named volume mounted at `/app/public/media-assets` inside the read-only API
container. The volume contains separate `generated-assets/` and
`uploaded-assets/` directories. It is separate from PostgreSQL; include it in
backup, restore, host-migration, and retention procedures.

### Image and runtime

The API image uses Python 3.12, installs dependencies during build, copies only
runtime assets, and runs as a non-root user. The container has a read-only root
filesystem with `/tmp` mounted as temporary storage. Backend logs are emitted
to stderr so the container runtime can collect them; configure log rotation and
retention on the Docker host. The health checks verify database/Redis process
health and API configuration availability, not seeded game-content readiness.

`EUDAPOLIS_IMAGE` sets the API image name and tag. For CI/CD, build and publish
an immutable release tag or digest, inject that value into the deployment
environment, and run:

```sh
./build_docker.sh --no-build
```

The default image (`eudapolis-api:local`) is for local builds. Do not deploy a
mutable `latest` tag if reproducible rollbacks are required. The Dockerfile base
image and Python dependency ranges are not pinned to immutable digests/lockfiles;
review and pin these before relying on reproducible or regulated releases.

### Persistence, initialization, and scaling limits

PostgreSQL, Redis, and lesson media persist in separate named volumes. Arrange
encrypted, off-host PostgreSQL backups and test restoration before using
valuable data. Back up `media_assets` separately so restored lesson records
continue to resolve their image/video files. Redis persistence is enabled with
append-only files; it is not a substitute for a database backup.

The API startup currently runs `Base.metadata.create_all()`. This is not a
migration system and is not a coordinated multi-instance bootstrap. Run one API
instance and one worker until schema migration and initialization are moved to
a controlled single-process deployment step. Content is not seeded on startup;
the API health check can pass while game content is unavailable. Seed and
validate content using an approved operational process before directing player
traffic.

This Compose file is a single-host deployment, not a highly available
architecture. PostgreSQL and Redis are single instances; the API port mapping
does not provide load balancing. To scale out, first add migrations, separate
bootstrap, shared external database/cache services, health-aware ingress,
secret management, backups, observability, and concurrency/load testing.

## 5. CI/CD and release guidance

There is no checked-in CI/CD workflow in this repository. A deployment pipeline
should be introduced and reviewed before production release; these steps are
guidance, not an automated workflow:

1. Run unit and API tests, shell syntax checks, and Compose configuration
   validation.
2. Build the Docker image from the reviewed commit and scan dependencies and
   the image.
3. Publish an immutable image reference and retain its commit/build metadata.
4. Deploy the exact tag or digest with production secrets supplied by the
   deployment platform; do not put credentials in the repository or image.
5. Wait for health checks, run smoke tests, inspect logs/metrics, and retain a
   tested rollback reference.
6. Apply database changes through a versioned migration before routing requests;
   never rely on startup `create_all()` to migrate production data.

The checked-in production stack is suitable only when a controlled single-host
deployment is acceptable. For multiple API replicas, managed platforms, or
high availability, deploy the API and stateful services using an orchestrator
and managed infrastructure instead of scaling this Compose file directly.

## 6. Verification and tests

Install the development dependencies, then run the test suite:

```sh
PYTHONPATH=. .venv/bin/python -m pytest -q
```

Useful focused checks:

```sh
PYTHONPATH=. .venv/bin/python -m pytest -q tests/test_deployment.py tests/test_grid_config.py
node --test tests/*.cjs
bash -n dev_start.sh build_docker.sh
docker compose -f compose-dev.yaml config --quiet
docker compose --env-file .env.production -f compose.yaml config --quiet
```

The second Compose command requires a configured production environment file;
avoid printing its rendered configuration because it may contain secrets.
PostgreSQL-specific integration tests are opt-in with
`EUDAPOLIS_TEST_POSTGRES=1` and expect the local test database on port `5601`.
Use an isolated test database and never point these tests at production.

The production image and three-service stack should also be smoke-tested in an
isolated Compose project before release. Verify API health and a representative
read/write path, database connectivity, Redis authentication, logs, restart
behavior, persistence across container recreation, and backup restoration.

## 7. Troubleshooting

| Symptom | Checks |
|---|---|
| Missing `.env` or Python packages | Complete local setup; `dev_start.sh` does not create the environment or install dependencies. |
| Development PostgreSQL unhealthy or port `5601` busy | Run `docker compose -f compose-dev.yaml ps` and `docker compose -f compose-dev.yaml logs postgres`; resolve the conflict without stopping unrelated containers. |
| Production service does not become healthy | Inspect `docker compose --env-file .env.production -f compose.yaml ps` and service logs. Confirm URL hosts are `postgres` and `redis`, credentials match, and host port is available. |
| Database authentication failure after changing a password | Existing PostgreSQL volumes retain the original database credentials. Rotate the database user's password deliberately and update `DATABASE_URL`; changing the Compose variable alone does not alter an initialized database. |
| API port already in use | Change `API_PORT`; leave `API_BIND_HOST` on loopback when a same-host proxy is used. |
| Nginx returns `413 Request Entity Too Large` for a lesson upload | Set `client_max_body_size` to at least `12m` in the Nginx virtual host; the application limits each media file to 10 MB. See [`nginx-example.md`](./nginx-example.md). |
| AI lesson-image generation fails | Check `IMAGE_GENERATION_MODEL` and the matching provider credential in `.env.production` (`GEMINI_API_KEY` for the default Gemini image model); recreate the API container after changing environment values. |
| Lesson images are missing after restoring or moving the database | Restore the `media_assets` named volume as well as PostgreSQL; lesson media files are not stored in the database. |
| Content endpoint returns `503` | Content is not seeded at application startup. Check database contents and run the approved seed procedure. |
| Redis authentication or connection failure | Check `REDIS_URL`, the Redis password, and Redis service health. Auth rate limits fail closed if configured Redis is unavailable. |
| Model checksum mismatch | Restore the artifact expected by the stored rule or deploy a versioned rule and model together; do not silently replace the artifact. |
| Save conflict / `409` | Retrieve the current saved version and resolve explicitly; do not overwrite a newer revision. |

## 8. Production security checklist

- Use unique, high-entropy database and Redis credentials; keep deployment
  secrets in a secret manager.
- Terminate TLS at a trusted reverse proxy and set `COOKIE_SECURE=true`.
- Keep PostgreSQL and Redis private; restrict inbound host traffic to the proxy
  and required administration paths.
- Replace development account credentials and review Google OAuth origins.
- Back up PostgreSQL off-host, encrypt backups, and test restore and rollback.
- Back up the `media_assets` volume separately from PostgreSQL; both are needed
  to restore lessons with local images or videos.
- Add migrations, request/resource limits, monitoring, alerting, retention and
  deletion processes, and an account-recovery design. No automatic retention or
  deletion process currently exists; define and disclose a policy before
  production use.
- Replace or explicitly disable the synthetic UAT model/rule before treating
  simulation output as anything other than game behavior.
- Review legal/privacy requirements and security-test API, UI, authentication,
  database, deployment, and restore workflows.

For game behavior and product context, see [`README.md`](README.md). For schema
details, see [`docs/database_schema.md`](docs/database_schema.md).
