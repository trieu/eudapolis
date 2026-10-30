# Eudapolis

**Build for People. Plan for Generations.**

Eudapolis is an educational urban-planning and city-systems simulation. Players learn concepts from mathematics, physics, psychology, economics, risk and community life, then apply that knowledge to plan a city and test how well it can serve people over a 100-year period.

The objective is not simply to create the largest or richest city. Players balance three measures of human and civic outcomes — **Wellbeing, Wealth and Happiness** — while building a city resilient enough to handle long-term growth and disruptive events.

## Core gameplay

1. **Learn:** Read short lessons and write notes in the learning library.
2. **Demonstrate mastery:** Complete quizzes to earn energy and unlock buildings. Higher scores improve the effectiveness of unlocked buildings.
3. **Plan the city:** Place homes, factories, markets, bridges, parks, clinics, schools and community halls on an interactive 3D map.
4. **Manage trade-offs:** Employment and economic activity must be balanced against pollution, access to services, green space, connectivity and community needs.
5. **Simulate 100 years:** Test the city against population growth, recession, flooding and social unrest. Review the decade-by-decade metrics and improve the plan.

The city aims to reach at least **70 Wellbeing, 70 Wealth and 70 Happiness**. A high score in only one measure is not enough to make a flourishing city.

## Technology

- **PlayCanvas 2.23.3** — browser-based 3D city scene and map interaction.
- **Tailwind CSS v4 Browser CDN** — responsive interface styling.
- **JavaScript ES modules** — game logic and analytics.
- **Google Identity Services** — Google One Tap sign-in.
- **Node.js, Express and `google-auth-library`** — example backend for Google ID-token verification and session creation.

PlayCanvas and Tailwind are loaded from CDNs. The project does not currently include a production build pipeline for bundling or compiling these dependencies.

## Project structure

```text
.
├── public/
│   ├── index.html                  # Web application shell
│   ├── app.js                      # Client-side game and interface logic
│   ├── analytics.js                # Client-side event tracking module
│   └── app.css
├── data/
│   └── locales/
│       ├── en.json                 # English UI and learning content
│       └── vi.json                 # Vietnamese UI and learning content
├── google-auth-server.example.js   # Express app and Google token verification
├── .env.example                    # Local environment variable template
├── package.json
└── README.md
```

The Express example serves the frontend from `public/` and locale data through its API.

## Languages and learning content

The language selector loads its options from `GET /api/languages`. The selected UI, building names, lessons, questions, answer options and feedback are fetched from `GET /api/content?language=<code>`. The locale JSON files live in `data/locales/`; adding another valid locale file makes it available in the selector.

Each locale contains `language`, `ui`, `buildings` and `lessons`. A lesson has a stable `id`, title, subject, facts and questions; each question has an `id`, prompt and answer options with localized text and feedback plus a numeric score.

Locale files use the same schema and lesson IDs. Keep lesson order, question order and answer scores consistent across languages so saved progress and quiz scoring remain stable. Translate display text, but do not change content IDs or score values.

## Run locally

### Requirements

- Node.js 20.6 or later (for the `--env-file` option used by the start script).
- npm.
- A Google OAuth 2.0 Web client ID to enable Google sign-in and start the bundled example server.

### Install and configure

From the project directory:

```bash
npm install express express-session google-auth-library
cp .env.example .env
```

Edit `.env` and set at least:

```dotenv
GOOGLE_CLIENT_ID=YOUR_GOOGLE_CLIENT_ID.apps.googleusercontent.com
SESSION_SECRET=replace-with-a-long-random-secret
NODE_ENV=development
PORT=3000
```

Use a long, randomly generated value for `SESSION_SECRET`. Then start the application:

```bash
npm start
```

Open <http://localhost:3000>. Serve the application over localhost or HTTPS; do not open `index.html` directly with a `file://` URL. ES modules, Google Identity Services and the same-origin authentication endpoints require a web origin.

## Configure Google One Tap

1. In Google Cloud Console, create an OAuth 2.0 client with application type **Web application**.
2. Add `http://localhost:3000` and the exact production origin to **Authorized JavaScript origins**.
3. In `public/app.js`, replace the placeholder `googleClientId` in `GOOGLE_CONFIG` with the Web client ID.
4. Put the same client ID in `.env` as `GOOGLE_CLIENT_ID`.
5. Keep `googleAuthEndpoint` set to `/api/auth/google` when using the bundled example server.
6. Restart the server after changing `.env`.

The frontend obtains a CSRF token from `/api/auth/google/csrf` and posts that token together with the Google credential to `/api/auth/google`. The backend verifies the CSRF token and validates the Google ID token with `google-auth-library`, including its signature, expiry, issuer and audience. The browser does not establish authentication by merely decoding the token.

The example creates a basic server-side session using Express's default in-memory session store. It is suitable only as a local development example. Before production, use a durable session store (for example Redis or PostgreSQL), HTTPS, rate limiting, secure secret management, account provisioning/linking and application-level authorization checks. Never put a Google client secret or session secret in frontend code.

## Analytics

`public/analytics.js` exports `createAnalytics()` and provides a single `track(eventName, properties)` entry point. Every event includes these common properties:

| Property | Meaning |
|---|---|
| `user_id` | Persistent random anonymous browser ID; it is not the Google account ID. |
| `session_id` | Random identifier generated for the current page session. |
| `timestamp` | ISO-8601 event timestamp. |
| `attempt_no` | Current quiz or simulation attempt number. |
| `age_group` | Optional age range; defaults to `unknown`. |

The age-group selector is optional. Supported values are `unknown`, `under_18`, `18_24`, `25_34`, `35_44`, `45_54` and `55_plus`.

### Event taxonomy

- **Session:** `session_start`, `session_end`, `page_hidden`, `page_visible`
- **Lessons and notes:** `book_opened`, `book_closed`, `note_saved`
- **Tests:** `test_started`, `question_viewed`, `answer_selected`, `test_completed`, `building_unlocked`
- **Energy:** `energy_earned`, `energy_spent`, `energy_refunded`, `energy_insufficient`
- **Map and buildings:** `building_selected`, `building_placed`, `building_removed`, `placement_rejected`, `city_metrics_changed`
- **Simulation:** `simulation_started`, `simulation_blocked`, `simulation_event_triggered`, `simulation_decade_completed`, `simulation_completed`, `city_edited_after_run`, `simulation_rerun`
- **Authentication:** `google_login_succeeded`

Events are logged to the browser console with the `[Eudapolis Analytics]` prefix. Open DevTools → Console to inspect them. The analytics module does not independently send events to a third-party analytics provider. The application also contains an optional, consent-gated persistence bridge for supported host environments; without that host data bridge, events remain in the console.

The anonymous ID and selected age group are stored locally in the browser. Explain this collection clearly to players and obtain any consent required by your applicable privacy rules before enabling persistence or additional analytics destinations.

## Production checklist

- Replace the development session store with a durable store.
- Serve the site and authentication API over HTTPS.
- Configure exact Google OAuth origins and the production `GOOGLE_CLIENT_ID`.
- Generate and securely store a strong `SESSION_SECRET`.
- Add rate limiting, monitoring, error handling and account lifecycle logic.
- Compile Tailwind CSS to static CSS instead of relying on the Browser CDN in production.
- Pin or self-host third-party dependencies according to your deployment and security policy.
- Review privacy notices, age-group collection, analytics consent and data retention before launch.
- Test PlayCanvas rendering, touch controls, Google sign-in and session cookies on the target desktop and mobile browsers.
