
# Eudapolis Player Lifecycle Rules

## 1. Purpose

Define the lifecycle state machine for Eudapolis players.

LEO CDP manages the player lifecycle using behavioral events, profile attributes, qualification rules, and inactivity policies.

## 2. Lifecycle State Machine

```text
AWARENESS
    |
    v
ACQUISITION
    |
    v
ACTIVATION
    |
    v
ENGAGEMENT
    |
    v
CONVERSION
    |
    v
RETENTION
    |
    v
LOYALTY

Any eligible active stage
    |
    v
CHURNED
    |
    v
REACTIVATED
    |
    v
RETENTION
```

The eight canonical stages remain:

1. Awareness
2. Acquisition
3. Activation
4. Engagement
5. Conversion
6. Retention
7. Loyalty
8. Churned

`REACTIVATED` is an event or transition outcome, not a ninth canonical lifecycle stage.

## 3. Lifecycle Definitions

### Awareness

Qualification:
- A visitor interacts with an Eudapolis marketing touchpoint.
- No known registered identity is available.

Entry events:
- page_view
- video_view
- game_demo_started

### Acquisition

Qualification:
- Player creates an account.

Entry event:
- account_created

### Activation

Qualification:
- Player creates their first city.

Entry event:
- first_city_created

Optional supporting milestones:
- tutorial_completed
- first_lesson_completed
- first_building_placed

### Engagement

Qualification:
- Player demonstrates meaningful gameplay or learning activity.

Supporting events:
- lesson_completed
- building_placed
- simulation_completed
- milestone_reached

### Conversion

Qualification:
- Player completes a successful commercial transaction.

Entry event:
- purchase_completed

Conversion is a commercial milestone and does not imply that the player stops progressing through the other lifecycle stages.

### Retention

Qualification:
- Player returns and continues meaningful activity.

Supporting events:
- session_started
- player_returned
- lesson_completed

### Loyalty

Qualification:
- Player demonstrates sustained advocacy or community contribution.

Supporting events:
- referral_completed
- city_shared
- community_contribution_completed

### Churned

Qualification:
- Player exceeds the configured inactivity threshold.

Entry event:
- player_lapsed

## 4. Transition Rules

| Current Stage | Trigger | Next Stage |
|---|---|---|
| Awareness | account_created | Acquisition |
| Acquisition | first_city_created | Activation |
| Activation | meaningful activity | Engagement |
| Engagement | purchase_completed | Conversion |
| Conversion | continued activity | Retention |
| Engagement | continued activity | Retention |
| Retention | advocacy qualification | Loyalty |
| Any eligible active stage | inactivity threshold | Churned |
| Churned | player returns | Previous active progression / Retention |

Lifecycle classification should use milestones and qualification rules, not simply overwrite the player stage whenever an arbitrary event arrives.

## 5. Inactivity Policy

Suggested initial configuration:

| Inactivity | Classification |
|---|---|
| 0-7 days | Active |
| 8-14 days | Engagement declining |
| 15-29 days | At risk |
| 30+ days | Churned |

These are configurable business thresholds.

Use the latest meaningful game or learning activity rather than page views alone.

## 6. Reactivation Rules

When a churned player returns:

1. Receive session_started.
2. Check previous lifecycle state.
3. Verify player identity.
4. Record reactivation timestamp.
5. Emit player_reactivated.
6. Return player to Retention.
7. Exclude player from ongoing win-back campaigns.
8. Resume relevant learning and engagement journeys.

## 7. Lifecycle Data Attributes

| Attribute | Description |
|---|---|
| lifecycle_stage | Current stage |
| previous_lifecycle_stage | Previous stage |
| lifecycle_entered_at | Stage entry timestamp |
| lifecycle_updated_at | Last transition |
| last_meaningful_activity_at | Last qualifying activity |
| activation_at | First activation timestamp |
| first_purchase_at | First purchase |
| churned_at | Churn timestamp |
| reactivated_at | Reactivation timestamp |
| lifecycle_reason | Transition reason |

## 8. Implementation Requirements

- Use a centralized lifecycle transition service.
- Make event processing idempotent.
- Handle late-arriving events.
- Preserve lifecycle history.
- Prevent duplicate transitions.
- Support scheduled inactivity evaluation.
- Allow configurable thresholds.
- Log every transition and its reason.

## 9. Acceptance Criteria

- All eight lifecycle stages are supported.
- Transition rules are deterministic.
- Churn qualification is configurable.
- Reactivation is recorded.
- Historical stage changes are auditable.
- Lifecycle data is available to segmentation and campaigns.
