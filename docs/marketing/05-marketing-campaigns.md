
# Eudapolis Marketing Campaigns

## 1. Purpose

Define marketing automation workflows for the Eudapolis player lifecycle.

LEO CDP orchestrates campaigns using behavioral triggers, audience segments, lifecycle transitions, and player profile attributes.

## 2. Campaign Strategy

| Campaign | Lifecycle Stage | Objective |
|---|---|---|
| Discover Eudapolis | Awareness | Generate interest |
| Welcome to Eudapolis | Acquisition | Introduce the game |
| Complete Your First Civilization | Activation | Become an activated player |
| Learn & Develop | Engagement | Increase learning |
| Build a Better City | Engagement | Encourage development |
| Explore Advanced Scenarios | Engagement | Increase gameplay depth |
| Discover Premium | Conversion | Generate purchases |
| Continue Your Civilization | Retention | Encourage return |
| Share Your City | Loyalty | Generate advocacy |
| Return to Eudapolis | Churned | Reactivate players |

## 3. Campaign 01: Welcome to Eudapolis

Audience:
- Consent-identified visitors entering the Acquisition stage for the first
  time.

Trigger:
- The first `account_authenticated` event observed for a provider visitor.

Workflow:

```text
account_authenticated
      |
      v
Create Welcome Journey
      |
      v
Send Welcome Email
      |
      v
Wait Configured Period
      |
      v
Check player_activated
      |
      +-- YES --> Engagement Journey
      |
      +-- NO --> Activation Journey
```

Success metrics:
- Email delivery rate.
- Click-through rate.
- First game session rate.

## 4. Campaign 02: Complete Your First Civilization

Audience:
- GUEST_PLAYERS
- Authenticated players who have not emitted `player_activated`.

Trigger:
- `guest_player_started`, `account_authenticated`, `building_unlocked`, or
  `simulation_completed`, while the player has not emitted `player_activated`.

Workflow:

1. Identify the player.
2. Check onboarding status.
3. Recommend beginner tutorial.
4. Send personalized reminder.
5. Check whether the player has authenticated with complete contact
   information, unlocked at least five distinct building types, and run at
   least three simulations.
6. Stop campaign after activation.
7. Move player into learning engagement.

Success metrics:
- Activation Rate using the matching guest-player cohort and observation
  window.
- Time from `guest_player_started` to `player_activated`.
- Activation uplift against a holdout group.

These are proposed campaign workflows. Browser tracking events do not imply
that campaign execution through LEO CDP is live.

## 5. Campaign 03: Learn & Develop

Audience:
- ACTIVATED_PLAYERS
- LEARNING_BEGINNERS

Triggers:
- player_activated
- lesson_completed

Workflow:

1. Analyze completed lessons.
2. Identify incomplete learning topics.
3. Recommend a relevant next lesson.
4. Notify the player.
5. Track lesson_started.
6. Track lesson_completed.
7. Update Player 360.

Success metrics:
- Lesson completion rate.
- Lessons per active player.
- Learning return rate.

## 6. Campaign 04: Build a Better City

Audience:
- URBAN_PLANNERS
- HIGHLY_ENGAGED

Triggers:
- building_placed
- milestone_reached

Workflow:

1. Analyze city development behavior.
2. Identify relevant building categories.
3. Recommend a city development challenge.
4. Track building and simulation events.
5. Evaluate player response.

Success metrics:
- Challenge participation.
- Buildings placed.
- Simulation completion.

## 7. Campaign 05: Discover Premium

Audience:
- PREMIUM_PROSPECTS

Trigger:
- Engagement qualification.

Workflow:

1. Evaluate commercial eligibility.
2. Check current subscription and purchase history.
3. Identify relevant premium offering.
4. Send product information.
5. Track checkout_started.
6. Track purchase_completed.
7. Stop prospecting after successful purchase.

Success metrics:
- Purchase conversion.
- Revenue.
- Revenue per paying player.

## 8. Campaign 06: Continue Your Civilization

Audience:
- Previously active players.

Trigger:
- Declining engagement or inactivity warning.

Workflow:

1. Detect declining activity.
2. Identify the player's last city milestone.
3. Recommend a relevant continuation.
4. Send a progress reminder.
5. Track returning sessions.
6. Evaluate retention.

Success metrics:
- Return rate.
- D7 retention.
- D30 retention.

## 9. Campaign 07: Share Your City

Audience:
- COMMUNITY_ADVOCATES

Trigger:
- city_shared or achievement milestone.

Workflow:

1. Identify eligible players.
2. Recommend sharing a city.
3. Generate a referral invitation.
4. Track referral_sent.
5. Track referral_completed.

Success metrics:
- City shares.
- Referral conversion.
- Referred player activation.

## 10. Campaign 08: Return to Eudapolis

Audience:
- CHURNED_PLAYERS

Trigger:
- player_lapsed

Workflow:

1. Identify inactive players.
2. Evaluate previous gameplay interests.
3. Select relevant new content.
4. Send a win-back message.
5. Track player_returned.
6. Stop win-back sequence after reactivation.

Success metrics:
- Win-back rate.
- Reactivated players.
- Post-reactivation retention.

## 11. Campaign Execution Rules

- Check marketing consent before execution.
- Apply channel-specific frequency caps.
- Exclude converted or ineligible audiences.
- Stop journeys when their objectives are achieved.
- Prevent overlapping campaigns from sending conflicting messages.
- Respect unsubscribe and suppression lists.
- Maintain campaign execution logs.
- Use holdout groups to measure incremental uplift.

## 12. Campaign Channels

| Channel | Use Case |
|---|---|
| Email | Education, onboarding, announcements |
| Push | Reminders, milestones, return notifications |
| In-game | Tutorials, recommendations, challenges |
| Community | Events, referrals, social engagement |

## 13. Acceptance Criteria

- Campaigns support behavioral triggers.
- Segments can enter and exit journeys.
- Campaigns support wait and condition nodes.
- Frequency caps are enforced.
- Consent is checked before activation.
- Campaign attribution is recorded.
- Performance can be reported.
