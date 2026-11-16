
# Eudapolis Event Tracking Specification

## 1. Purpose

Define the behavioral event contract for Eudapolis and LEO CDP, separating the
consent-gated browser events currently implemented from proposed future events.

The [current tracking inventory](current-tracking.md) is the source for the
Marketing Flow and activation KPI facts. This specification documents the
browser events that implement that flow; the broader taxonomy below includes
future work that must not be represented as implemented.

## 2. Tracking Architecture

```text
Browser game
    |
    +-- Explicit analytics consent required
    |
    +-- Google Analytics events and page views
    +-- LEO CDP action events and page views
    +-- Optional host event batches (requires host-storage consent too)
```

Google Analytics and LEO CDP receive filtered event properties. The browser
does not forward Eudapolis account IDs, anonymous IDs, session IDs, contact
details, or timestamps to either provider. Host event batches are a separate
optional destination and contain the full app event envelope.

## 3. Event Naming Convention

Use lowercase snake_case.

Format:

`{domain}_{action}`

Examples:
- account_created
- lesson_completed
- building_placed
- simulation_started
- purchase_completed
- city_shared

Event names must remain stable across SDK versions.

## 4. Current App Event Envelope

The current app builds a flat event envelope before provider filtering:

```json
{
  "event_name": "building_placed",
  "user_id": "consented-anonymous-id-or-null",
  "session_id": "browser-tab-session-id",
  "timestamp": "2026-11-08T10:30:00.000Z",
  "attempt_no": 1,
  "age_group": "unknown",
  "type": "school",
  "x": 2,
  "y": 3
}
```

### App envelope fields

| Field | Type | Description |
|---|---|---|
| `event_name` | Stable event name, sent separately by each provider adapter. |
| `user_id` | Eudapolis anonymous ID; `null` until analytics consent is granted. |
| `session_id` | Eudapolis ID for the current browser tab. |
| `timestamp` | ISO 8601 event creation time. |
| `attempt_no` | Current quiz or simulation attempt number. |
| `age_group` | Selected age band or `unknown`. |
| Event properties | Flat event-specific fields. |

These are app-side fields, not the third-party payload: built-in providers
exclude identity, contact, and timing fields, drop nested values, and limit
properties. Provider page views are emitted separately from the app event
catalog.

## 5. Event Catalog

The tables below describe the target taxonomy. Events not identified above or
in the current tracking inventory as current browser events are proposed and
must not be assumed to be implemented.

### Acquisition

| Event | Description |
|---|---|
| page_view | Website page viewed |
| video_view | Marketing video viewed |
| game_demo_started | Game demo started |
| account_created | Account registered |
| newsletter_subscribed | Newsletter subscription |

The current browser additionally emits `guest_player_started` for a guest
profile after the game is ready and analytics consent is active, and
`account_authenticated` after successful local or Google authentication.
`account_authenticated` contains only the provider, action (`register`,
`sign_in`, or `link`), and a boolean indicating whether name and email are
present; it never includes contact values.

### Onboarding

| Event | Description |
|---|---|
| tutorial_started | Tutorial started |
| tutorial_completed | Tutorial completed |
| first_city_created | First city created |
| onboarding_completed | Onboarding completed |

### Education

| Event | Description |
|---|---|
| lesson_started | Lesson started |
| lesson_completed | Lesson completed |
| lesson_quiz_submitted | Quiz submitted |
| lesson_quiz_passed | Quiz passed |

### Construction

| Event | Description |
|---|---|
| building_placed | Building placed |
| building_upgraded | Building upgraded |
| building_removed | Building removed |

### Simulation

| Event | Description |
|---|---|
| simulation_started | Simulation started |
| simulation_completed | Simulation completed |
| simulation_failed | Simulation failed |

### Progression

| Event | Description |
|---|---|
| energy_earned | Building energy earned |
| building_unlocked | Building unlocked |
| milestone_reached | Game milestone achieved |
| player_activated | Guest visitor meets the Eudapolis activation criteria |

The browser emits `player_activated` once per authenticated profile and
consented anonymous browser identity when all of these conditions are met:

- The account is authenticated and has a non-empty name and email.
- At least five distinct building types have been unlocked.
- The profile reports at least three simulation runs.

The event contains the completion flag and qualification values, not account
identifiers or contact details. Its local deduplication marker is stored in the
browser and is not sent to providers.

### Monetization

| Event | Description |
|---|---|
| checkout_started | Checkout initiated |
| purchase_completed | Purchase completed |
| subscription_cancelled | Subscription cancelled |

### Community

| Event | Description |
|---|---|
| city_shared | City shared |
| referral_sent | Referral sent |
| referral_completed | Referral completed |

### Retention

| Event | Description |
|---|---|
| session_started | Game session started |
| session_ended | Game session ended |
| player_returned | Returning player session |

## 6. Event-Specific Properties

### building_placed

```json
{
  "city_id": "city-uuid",
  "building_id": "school",
  "building_category": "education",
  "simulation_year": 2026,
  "historical_period": "modern"
}
```

### lesson_completed

```json
{
  "lesson_id": "lesson-uuid",
  "lesson_category": "urban_planning",
  "score": 4,
  "max_score": 5,
  "completion_duration_seconds": 420
}
```

### simulation_completed

```json
{
  "city_id": "city-uuid",
  "simulation_id": "simulation-uuid",
  "weather_type": "river_flood",
  "simulation_year": 2050,
  "simulation_duration_seconds": 120,
  "result_status": "completed"
}
```

### purchase_completed

```json
{
  "transaction_id": "transaction-uuid",
  "product_id": "premium_scenario",
  "currency": "USD",
  "amount": 19.99
}
```

## 7. Identity Resolution

Before authentication:
- The browser creates a persistent anonymous analytics ID only after consent.
- `guest_player_started` and subsequent events are associated with the
  provider's own browser identity; the Eudapolis ID is not included in
  third-party event properties.

After authentication:
- `account_authenticated` signals a successful account action without sending
  the account ID or contact values.
- A provider may count distinct consented browser visitors, but the current
  browser payload does not resolve identity across devices or providers.
- Cross-device identity resolution, historical event merging, and profile
  deduplication remain integration work.

Any identity resolution must follow LEO CDP identity rules and player consent.

## 8. Data Quality Rules

- Event timestamps must be valid ISO 8601 values.
- event_name must belong to the approved catalog.
- event payload must pass schema validation.
- Duplicate events must be deduplicated.
- Invalid events must be quarantined.
- Changes to the app envelope or provider payload require documentation and
  compatibility review.

## 9. Privacy and Security

- Collect only necessary behavioral data.
- Do not include passwords, authentication tokens, or payment credentials.
- Apply consent rules to marketing activation.
- Do not infer activity for visitors who have not granted analytics consent.
- Separate game operational data from marketing attributes.
- Define retention and deletion policies.
- Restrict access to sensitive player information.

## 10. Acceptance Criteria

- Consent-gated browser events match the current tracking inventory.
- The activation event is emitted only after its documented criteria are met.
- Provider payloads omit Eudapolis identity and contact fields.
- Cross-device identity resolution and full event ingestion are verified
  before claiming them as operational.
- Lifecycle triggers can consume validated events.
