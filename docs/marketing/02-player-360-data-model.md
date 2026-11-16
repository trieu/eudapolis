
# Eudapolis Player 360 Data Model

## 1. Purpose

Define the unified player profile in LEO CDP.

Player 360 combines acquisition, identity, game behavior, learning progress, city development, and commercial information.

The purpose is to understand each player's relationship with Eudapolis without duplicating the authoritative game database.

This is a target LEO CDP profile design, not a claim that the browser currently
synchronizes a complete Player 360 profile. The frontend emits consent-gated
events; Eudapolis remains the source of truth for accounts, lesson progress,
city state, and simulation runs.

## 2. Data Ownership

| Data | System of Record |
|---|---|
| Authentication | Eudapolis Backend |
| Player account | Eudapolis Backend |
| City state | Eudapolis Backend |
| Building inventory | Eudapolis Backend |
| Simulation results | Eudapolis Backend |
| Lesson progress | Eudapolis Backend |
| Marketing identity | LEO CDP |
| Marketing segments | LEO CDP |
| Lifecycle stage | LEO CDP |
| Campaign history | LEO CDP |
| Behavioral aggregates | LEO CDP |

## 3. Player 360 Architecture

```text
PLAYER DATA SOURCES
  |
  +-- Website
  +-- PlayCanvas
  +-- Registration
  +-- Learning System
  +-- City Simulation
  +-- Transactions
        |
        v
LEO CDP IDENTITY RESOLUTION
        |
        v
PLAYER 360 PROFILE
  |
  +-- Identity
  +-- Acquisition
  +-- Game Behavior
  +-- Learning
  +-- City Development
  +-- Commercial
  +-- Lifecycle
        |
        v
SEGMENTATION / JOURNEY / AI
```

## 4. Profile Structure

### Identity

| Attribute | Type | Description |
|---|---|---|
| player_id | UUID | Primary player identity |
| anonymous_ids | array | Associated anonymous IDs |
| email | string | Email address, if provided |
| country | string | Country |
| preferred_language | string | Language preference |
| created_at | timestamp | Account creation |
| last_seen_at | timestamp | Last activity |

### Acquisition

| Attribute | Type | Description |
|---|---|---|
| first_source | string | First acquisition source |
| first_medium | string | First acquisition medium |
| first_campaign | string | First campaign |
| latest_source | string | Latest known source |
| referral_code | string | Referral identifier |
| landing_page | string | Initial landing page |

### Game Behavior

| Attribute | Type | Description |
|---|---|---|
| total_sessions | integer | Total sessions |
| total_playtime_seconds | integer | Total playing time |
| last_session_at | timestamp | Last session |
| cities_created | integer | Number of cities |
| buildings_placed | integer | Buildings placed |
| simulations_completed | integer | Completed simulations |
| last_game_event_at | timestamp | Latest game activity |

### Learning

| Attribute | Type | Description |
|---|---|---|
| lessons_started | integer | Lessons started |
| lessons_completed | integer | Lessons completed |
| average_quiz_score | float | Average quiz score |
| learning_topics | array | Learning interests |
| last_lesson_at | timestamp | Latest lesson activity |

### City Development

| Attribute | Type | Description |
|---|---|---|
| total_population | integer | Aggregated population |
| city_count | integer | Number of cities |
| building_categories | array | Categories used |
| development_milestones | array | Achieved milestones |
| last_city_update_at | timestamp | Latest city update |

These fields represent aggregated marketing attributes, not a replacement for the full city simulation state.

### Commercial

| Attribute | Type | Description |
|---|---|---|
| total_orders | integer | Successful orders |
| total_revenue | decimal | Total recognized revenue |
| currency | string | Reporting currency |
| subscription_status | string | Current subscription |
| first_purchase_at | timestamp | First purchase |
| last_purchase_at | timestamp | Latest purchase |

### Lifecycle

| Attribute | Type | Description |
|---|---|---|
| lifecycle_stage | string | Current lifecycle |
| lifecycle_updated_at | timestamp | Latest stage transition |
| engagement_score | float | Engagement score |
| churn_risk_score | float | Churn risk |
| activation_status | string | Activation state |
| activated_at | timestamp | First `player_activated` event |
| contact_info_complete | boolean | Whether required name and email fields are present; never store the values in event properties |
| unlocked_building_count | integer | Number of distinct building types unlocked |
| simulation_run_count | integer | Simulation runs reported for the currently selected city map |
| last_journey_id | string | Latest journey |

## 5. Recommended Database Structure

Suggested logical entities:

```text
cdp_player_profile
cdp_player_identity
cdp_player_acquisition
cdp_player_behavior
cdp_player_learning
cdp_player_city_summary
cdp_player_commercial
cdp_player_lifecycle
cdp_player_segment_membership
cdp_player_campaign_history
```

Implementation may use normalized tables, JSONB attributes, or existing LEO CDP profile extensions.

Do not create redundant tables if equivalent LEO CDP entities already exist.

## 6. Profile Update Strategy

| Data | Update Strategy |
|---|---|
| Identity | Event-driven |
| Acquisition | Consent-gated provider page views and guest/authentication events; profile attribution sync is planned |
| Game behavior | Event-driven aggregation from consented events; source game state remains in Eudapolis |
| Learning | Event-driven aggregation from consented events; source lesson progress remains in Eudapolis |
| City summary | Backend event / periodic sync |
| Commercial | Transaction events |
| Lifecycle | Event-driven + scheduled evaluation |
| Churn risk | Scheduled scoring |

## 7. Data Governance

- Define data ownership.
- Maintain source-of-truth rules.
- Validate data types.
- Handle missing values.
- Track attribute freshness.
- Apply access control.
- Maintain audit history.
- Respect player consent.
- Do not forward Eudapolis IDs or contact values in Google Analytics or LEO CDP
  event properties.
- Implement deletion and retention policies.

## 8. Acceptance Criteria

- A player has one canonical profile after the planned identity integration.
- Anonymous browser activity can be resolved only according to provider
  identity and consent rules; cross-device resolution is not supplied by the
  current frontend payload.
- Acquisition attribution is preserved.
- Game and learning attributes are available.
- City summary data is synchronized.
- Lifecycle attributes are updated.
- Profile data can be used for segmentation.
