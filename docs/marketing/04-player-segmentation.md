
# Eudapolis Player Segmentation

## 1. Purpose

Define dynamic audience segmentation for Eudapolis using LEO CDP.

Segments classify players according to acquisition, gameplay behavior, learning progress, city development, commercial activity, and lifecycle status.

## 2. Segmentation Dimensions

| Dimension | Description |
|---|---|
| Acquisition | Source, campaign, referral |
| Game Behavior | Sessions, playtime, building activities |
| Learning | Lessons, quiz scores, learning topics |
| City Development | Cities, population, infrastructure |
| Simulation | Scenarios, simulation frequency, outcomes |
| Commercial | Purchases, subscriptions, revenue |
| Lifecycle | Awareness to Churned |

## 3. Initial Segment Catalog

### Acquisition Segments

| Segment | Qualification |
|---|---|
| NEW_VISITORS | Visitors without registration |
| ORGANIC_VISITORS | Visitors from organic sources |
| PAID_CAMPAIGN_VISITORS | Visitors from paid campaigns |
| REFERRED_VISITORS | Visitors from referral links |

### Activation Segments

| Segment | Qualification |
|---|---|
| GUEST_PLAYERS | Emitted `guest_player_started` and has not emitted `account_authenticated` |
| REGISTERED_INACTIVE | Authenticated but has no meaningful gameplay activity |
| GAME_STARTED | Started a guest game session but has not emitted `player_activated` |
| ACTIVATED_PLAYERS | Emitted `player_activated` after meeting all activation criteria |

Activation requires an authenticated profile with a name and email, at least
five distinct unlocked building types, and at least three simulation runs.
`NEW_CITY_BUILDERS` may be retained as a separate behavioral segment, but
creating a city alone does not qualify a player as activated for the primary
marketing KPI.

### Learning Segments

| Segment | Qualification |
|---|---|
| LEARNING_BEGINNERS | Few completed lessons |
| LEARNING_ENTHUSIASTS | High lesson completion |
| ADVANCED_LEARNERS | Consistently high quiz performance |
| LEARNING_INACTIVE | Previously active but no recent lessons |

### Gameplay Segments

| Segment | Qualification |
|---|---|
| URBAN_PLANNERS | Frequently build infrastructure |
| ECONOMY_BUILDERS | Frequently interact with economic systems |
| DISASTER_ANALYSTS | Frequently explore disaster scenarios |
| ENVIRONMENTALISTS | Frequently develop green infrastructure |
| HIGHLY_ENGAGED | High game engagement |

### Commercial Segments

| Segment | Qualification |
|---|---|
| PREMIUM_PROSPECTS | Eligible and engaged, not paying |
| PAID_PLAYERS | At least one successful purchase |
| SUBSCRIBERS | Active subscription |
| FORMER_CUSTOMERS | Previously paid, no active subscription |

### Retention Segments

| Segment | Qualification |
|---|---|
| ACTIVE_PLAYERS | Active within configured window |
| AT_RISK_PLAYERS | Engagement declining |
| CHURNED_PLAYERS | Exceeded inactivity threshold |
| REACTIVATED_PLAYERS | Returned after churn qualification |
| COMMUNITY_ADVOCATES | Shared or referred players |

## 4. Qualification Rules

All qualification windows and thresholds must be configurable.

Example initial rules:

| Segment | Example Rule |
|---|---|
| REGISTERED_INACTIVE | No game session after registration |
| NEW_CITY_BUILDERS | First city created within 7 days |
| LEARNING_ENTHUSIASTS | At least 10 lessons completed |
| HIGHLY_ENGAGED | At least 5 active days in 7 days |
| PREMIUM_PROSPECTS | High engagement and no purchase |
| AT_RISK_PLAYERS | Activity declines significantly |
| CHURNED_PLAYERS | No activity for 30 days |

These are initial hypotheses, not validated business thresholds.

## 5. Segment Evaluation

Recommended processing:

```text
PLAYER EVENTS
    |
    v
PLAYER PROFILE ENRICHMENT
    |
    v
ATTRIBUTE AGGREGATION
    |
    v
SEGMENT RULE EVALUATION
    |
    v
SEGMENT MEMBERSHIP
    |
    v
CUSTOMER JOURNEY
    |
    v
CAMPAIGN ACTIVATION
```

## 6. Example Segment Definitions

### REGISTERED_INACTIVE

```sql
account_authenticated_at IS NOT NULL
AND meaningful_game_activity_at IS NULL
```

### ACTIVATED_PLAYERS

```sql
player_activated_at IS NOT NULL
AND contact_info_complete = TRUE
AND unlocked_building_count >= 5
AND simulation_run_count >= 3
```

### LEARNING_ENTHUSIASTS

```sql
lessons_completed >= 10
AND last_lesson_at >= NOW() - INTERVAL '30 days'
```

### HIGHLY_ENGAGED

```sql
active_days_7d >= 5
AND total_sessions_7d >= 5
```

### PREMIUM_PROSPECTS

```sql
engagement_score >= 70
AND total_orders = 0
AND marketing_consent = TRUE
```

### AT_RISK_PLAYERS

```sql
previously_active = TRUE
AND engagement_decline_detected = TRUE
AND last_seen_at >= NOW() - INTERVAL '30 days'
```

### CHURNED_PLAYERS

```sql
last_seen_at < NOW() - INTERVAL '30 days'
AND account_status = 'active'
```

These are illustrative SQL conditions. Adapt field names and date semantics to the actual LEO CDP schema.

## 7. Segment Governance

- Segments must have a clear business purpose.
- Rules must be version-controlled.
- Membership changes must be auditable.
- Avoid conflicting campaign memberships.
- Apply frequency caps.
- Respect marketing consent.
- Separate behavioral classification from sensitive personal attributes.
- Evaluate segment performance regularly.

## 8. Acceptance Criteria

- Dynamic segments can be created.
- Membership updates automatically.
- Segment rules can be tested.
- Campaigns can consume segment membership.
- Segment size and evolution can be reported.
- Segment overlap can be analyzed.
