
# Eudapolis Customer Journey Map

## 1. Overview

Eudapolis is an educational civilization-building simulation game. Players learn urban planning, economics, demographics, infrastructure, environmental sustainability, and social development through interactive city-building experiences.

LEO CDP provides the Customer Data Platform to understand player behavior, unify player identities, manage lifecycle stages, create audience segments, and orchestrate personalized marketing campaigns.

### Objectives

- Acquire relevant players.
- Convert registered users into active players.
- Encourage learning and city development.
- Increase player engagement and retention.
- Convert eligible players into paying customers.
- Build a sustainable player community.
- Reactivate inactive players.

## 2. System Architecture

```text
EUDAPOLIS ECOSYSTEM
  |
  +-- Website
  +-- PlayCanvas Game
  +-- Community
  +-- Email / Push
        |
        v
DATA COLLECTION
  |
  +-- Tracking SDK
  +-- Tracking API
  +-- Behavioral Events
        |
        v
LEO CDP
  |
  +-- Identity Resolution
  +-- Player 360
  +-- Segmentation
  +-- Lifecycle Management
  +-- Customer Journey
        |
        v
AGENTIC MARKETING
  |
  +-- LangGraph
  +-- AI Agents
  +-- Recommendation
  +-- Campaign Optimization
        |
        v
PERSONALIZED EXPERIENCE
  |
  +-- Email
  +-- Push Notifications
  +-- In-game Messaging
  +-- Community
```

## 3. Eight Lifecycle Stages

| Stage | Description | Qualification Event |
|---|---|---|
| Awareness | Discover Eudapolis and start as a guest | page_view, guest_player_started |
| Acquisition | Authenticate an account | account_authenticated |
| Activation | Meet the Eudapolis activation criteria | player_activated |
| Engagement | Learn, build, simulate | lesson_completed, building_placed |
| Conversion | Complete a purchase | purchase_completed |
| Retention | Return to the game | player_returned |
| Loyalty | Share and recommend | city_shared, referral_completed |
| Churned | Become inactive | player_lapsed |

### Stage 01: Awareness

Objective: Introduce Eudapolis to potential players.

Touchpoints:
- Website
- YouTube
- TikTok
- Reddit
- Search engines
- Gaming communities
- Educational communities

Marketing activities:
- Civilization-building videos.
- Urban planning educational content.
- Historical city scenarios.
- Sustainable city challenges.

Primary KPI:
- Unique visitors.

### Stage 02: Acquisition

Objective: Help guest players authenticate so their progress can be associated
with a player profile.

Touchpoints:
- In-game account registration and sign-in.
- Game entry points.
- Newsletter and social campaigns (planned).

Marketing activities:
- Welcome campaign.
- Game introduction.
- Registration follow-up.

Primary KPI:
- Successful account authentications.
- Guest-to-account progression.

### Stage 03: Activation

Objective: Help players experience the core value of Eudapolis.

Activation milestone:
`player_activated`

A guest visitor is activated when the player authenticates with a non-empty
name and email, unlocks at least five distinct building types, and runs at
least three simulations. The current KPI denominator is total consented guest
players, not registered players.

Expected player activities:
- Start as a guest.
- Authenticate with complete contact information.
- Complete lessons and unlock at least five distinct building types.
- Run at least three simulations.

Marketing activities:
- First-city tutorial.
- Personalized onboarding.
- Activation reminders.

Primary KPI:
- Activation Rate = Activated Players / Total Guest Players × 100%.
- Time from `guest_player_started` to `player_activated`.

### Stage 04: Engagement

Objective: Encourage continuous learning and city development.

Player activities:
- Complete lessons.
- Place buildings.
- Unlock infrastructure.
- Develop population and economy.
- Run civilization simulations.
- Explore environmental scenarios.

Marketing activities:
- Personalized learning recommendations.
- City development challenges.
- Educational content.
- Progress notifications.

Primary KPI:
- Active players.
- Lessons completed.
- Simulations completed.
- Sessions per player.

### Stage 05: Conversion

Objective: Convert interested players into paying customers.

Potential offerings:
- Premium game features.
- Advanced scenarios.
- Additional educational content.
- Educational or institutional packages.

Marketing activities:
- Premium feature introduction.
- Personalized product recommendations.
- Relevant upgrade campaigns.

Primary KPI:
- Paying players.
- Purchase conversion rate.
- Revenue per paying player.

### Stage 06: Retention

Objective: Encourage players to return and continue developing their civilization.

Marketing activities:
- City progress reminders.
- New scenarios.
- Learning recommendations.
- Historical challenges.
- Personalized return campaigns.

Primary KPI:
- D7 retention.
- D30 retention.
- Returning players.

### Stage 07: Loyalty

Objective: Build a long-term player community.

Player activities:
- Share cities.
- Invite friends.
- Participate in community events.
- Publish achievements.
- Create educational content.

Marketing activities:
- Referral campaigns.
- Community challenges.
- Player recognition.
- Creator programs.

Primary KPI:
- Referral rate.
- City shares.
- Community advocates.

### Stage 08: Churned

Objective: Recover inactive players.

Marketing activities:
- Win-back campaigns.
- New feature announcements.
- New scenario invitations.
- Personalized return challenges.

Primary KPI:
- Win-back rate.
- Reactivated players.

## 4. Player Journey Principles

1. Registration or sign-in does not automatically mean activation.
2. Activation requires account contact details, five distinct building
   unlocks, and three simulation runs.
3. Gameplay engagement and educational engagement should be measured separately.
4. Purchase behavior must not determine educational value.
5. Churn qualification must use explicit inactivity rules.
6. Lifecycle transitions must be event-driven and auditable.

## 5. Ownership

| Component | Owner |
|---|---|
| Game events | Eudapolis Backend |
| Player identity | LEO CDP |
| Player profiles | LEO CDP |
| Gameplay state | Eudapolis Backend |
| Segmentation | LEO CDP |
| Campaign orchestration | LEO CDP |
| AI decision workflows | LangGraph |
| Batch analytics | Dagster |
| Reporting | LEO CDP / Analytics |

## 6. Related Documents

- event-tracking-specification.md
- player-360-data-model.md
- player-segmentation.md
- player-lifecycle-rules.md
- marketing-campaigns.md
- ai-agent-architecture.md
- marketing-kpi-catalog.md
- implementation-roadmap.md
