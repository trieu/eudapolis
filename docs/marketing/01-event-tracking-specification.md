
# Eudapolis Event Tracking Specification

## 1. Purpose

Define a standardized behavioral event tracking contract for Eudapolis and LEO CDP.

The specification covers:
- Website tracking.
- PlayCanvas game tracking.
- Player behavior.
- Learning activities.
- City development.
- Simulation activities.
- Monetization.
- Community interactions.

## 2. Tracking Architecture

```text
Website / PlayCanvas
        |
        v
Tracking SDK
        |
        v
Tracking API
        |
        v
Event Validation
        |
        v
LEO CDP Ingestion
        |
        +-- Identity Resolution
        +-- Event Storage
        +-- Profile Enrichment
        +-- Segmentation
        +-- Journey Triggers
```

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

## 4. Common Event Schema

```json
{
  "schema_version": "1.0",
  "event_id": "uuid",
  "tenant_id": "eudapolis",
  "event_name": "building_placed",
  "datetime": "2026-11-08T10:30:00Z",
  "unix_timestamp": 1794133800000,
  "player_id": "player-uuid",
  "anonymous_id": "anonymous-uuid",
  "session_id": "session-uuid",
  "properties": {},
  "context": {
    "platform": "web",
    "game_engine": "playcanvas",
    "utm_source": "youtube",
    "utm_medium": "video",
    "utm_campaign": "eudapolis_launch"
  }
}
```

### Required fields

| Field | Type | Description |
|---|---|---|
| schema_version | string | Event schema version |
| event_id | UUID | Unique event identifier |
| tenant_id | string | Tenant identifier |
| event_name | string | Event name |
| datetime | ISO 8601 | UTC event time |
| player_id | UUID/string | Authenticated player |
| anonymous_id | string | Anonymous visitor identity |
| session_id | string | Session identifier |
| properties | object | Event-specific attributes |
| context | object | Platform and acquisition context |

`unix_timestamp` must use milliseconds since Unix epoch.

For anonymous users, player_id may be null.

## 5. Event Catalog

### Acquisition

| Event | Description |
|---|---|
| page_view | Website page viewed |
| video_view | Marketing video viewed |
| game_demo_started | Game demo started |
| account_created | Account registered |
| newsletter_subscribed | Newsletter subscription |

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
- Generate anonymous_id.
- Persist anonymous identity across supported sessions.
- Associate events with anonymous_id.

After authentication:
- Associate player_id with the authenticated identity.
- Resolve anonymous activity to the player profile.
- Preserve historical event attribution.
- Prevent duplicate profiles.

Identity resolution must follow LEO CDP identity rules and user consent.

## 8. Data Quality Rules

- event_id must be unique.
- datetime must be UTC.
- event_name must belong to the approved catalog.
- player_id must reference a valid identity when provided.
- event payload must pass schema validation.
- Duplicate events must be deduplicated.
- Invalid events must be quarantined.
- Schema changes require versioning.

## 9. Privacy and Security

- Collect only necessary behavioral data.
- Do not include passwords, authentication tokens, or payment credentials.
- Apply consent rules to marketing activation.
- Separate game operational data from marketing attributes.
- Define retention and deletion policies.
- Restrict access to sensitive player information.

## 10. Acceptance Criteria

- All approved events are documented.
- SDK events conform to the schema.
- Duplicate events are handled.
- Anonymous-to-registered identity resolution works.
- Events are available in LEO CDP.
- Lifecycle triggers can consume validated events.
