
# Eudapolis Marketing KPI Catalog

## 1. Purpose

Define standardized marketing, player engagement, learning, conversion, and retention metrics for Eudapolis.

All metrics must have consistent definitions, time windows, data sources, and calculation rules.

## 2. KPI Categories

1. Acquisition
2. Activation
3. Engagement
4. Learning
5. City Development
6. Conversion
7. Retention
8. Loyalty
9. Churn
10. Campaign Performance

## 3. Acquisition KPIs

### Unique Visitors

Number of distinct visitors within a reporting period.

```text
COUNT(DISTINCT anonymous_id)
```

### New Registrations

Number of newly created player accounts.

```text
COUNT(DISTINCT player_id)
WHERE account_created_at IN reporting_period
```

### Registration Conversion Rate

```text
New Registrations / Unique Visitors * 100
```

### Customer Acquisition Cost

```text
Marketing Acquisition Spend / New Acquired Players
```

Use consistent attribution and spend periods.

## 4. Activation KPIs

### Activated Players

Number of consented guest visitors who later meet all activation requirements:

```text
COUNT(DISTINCT provider_visitor)
WHERE event_name = 'player_activated'
```

### Activation Rate

```text
Activated Players / Total Guest Players * 100%
```

`Total Guest Players` is the distinct provider-managed visitor count that emits
`guest_player_started`. `Activated Players` is the distinct visitor count that
emits `player_activated`. Use the same provider, consented audience, acquisition
cohort, and observation window for both counts; do not sum Google Analytics and
LEO CDP visitors as if their identifiers were shared.

A guest visitor is activated only after all of these conditions are met:

1. The player has authenticated and has a non-empty name and email.
2. The player has unlocked at least five distinct building types.
3. The player has run at least three simulations.

The browser emits `player_activated` once per authenticated profile and
consented anonymous browser identity. Provider-level user counts are
browser-based; cross-device deduplication and identity resolution are not
currently provided by the frontend event payload. Visitors who decline
analytics consent are not included in either count.

### Time to First City

```text
first_city_created_at - account_created_at
```

Report median and percentile distributions.

### Tutorial Completion Rate

```text
Players Completing Tutorial / Players Starting Tutorial * 100
```

## 5. Engagement KPIs

### Daily Active Players (DAP)

Distinct players with at least one qualifying game activity in a calendar day.

### Weekly Active Players (WAP)

Distinct players with qualifying activity in a rolling or calendar week.

### Monthly Active Players (MAP)

Distinct players with qualifying activity in a rolling or calendar month.

### Average Sessions per Player

```text
Total Sessions / Distinct Active Players
```

### Average Playtime

```text
Total Playtime Seconds / Distinct Active Players
```

Define session timeout and exclude invalid sessions.

## 6. Learning KPIs

### Lessons Completed

```text
COUNT(lesson_completed events)
```

### Lesson Completion Rate

```text
Completed Lessons / Started Lessons * 100
```

Calculate using eligible lesson attempts.

### Average Quiz Score

```text
SUM(Quiz Scores) / COUNT(Valid Quiz Attempts)
```

### Learning Engagement Rate

```text
Players Completing At Least One Lesson
/
Active Players * 100
```

## 7. City Development KPIs

### Cities Created

```text
COUNT(DISTINCT city_id)
```

### Average Buildings per City

```text
Total Buildings / Total Active Cities
```

### Simulation Completion Rate

```text
Completed Simulations / Started Simulations * 100
```

### City Development Activity

Track:
- Buildings placed.
- Buildings upgraded.
- Infrastructure categories used.
- Development milestones reached.

These are product engagement metrics and must not be treated as proof of real-world urban sustainability.

## 8. Conversion KPIs

### Paying Players

Distinct players with at least one successful purchase.

### Purchase Conversion Rate

```text
Paying Players / Eligible Players * 100
```

### Average Revenue per Paying User (ARPPU)

```text
Recognized Revenue / Paying Players
```

### Average Revenue per User (ARPU)

```text
Recognized Revenue / Active Players
```

### Customer Lifetime Value (CLV)

Estimate revenue or contribution margin over a defined customer lifetime.

Document the prediction model and assumptions separately from observed revenue.

## 9. Retention KPIs

### D1 Retention

Percentage of a defined cohort returning on day 1.

### D7 Retention

Percentage of a defined cohort returning on day 7.

### D30 Retention

Percentage of a defined cohort returning on day 30.

```text
Retention Rate =
Players Returning on Target Day
/
Eligible Cohort Players
* 100
```

Define whether the calculation uses exact-day or rolling-window retention.

### Returning Players

Distinct players active in the reporting period who were active before that period.

## 10. Loyalty KPIs

### City Share Rate

```text
Players Sharing a City / Eligible Active Players * 100
```

### Referral Completion Rate

```text
Completed Referrals / Referral Invites Sent * 100
```

### Referred Player Activation Rate

```text
Activated Referred Players / Registered Referred Players * 100
```

## 11. Churn KPIs

### Churned Players

Distinct players qualifying for the configured churn policy.

### Churn Rate

```text
Players Churned During Period
/
Eligible Active Players at Period Start
* 100
```

### Win-back Rate

```text
Reactivated Churned Players
/
Eligible Churned Players Contacted
* 100
```

### Churn Prediction Performance

Evaluate:
- Precision.
- Recall.
- F1 score.
- ROC-AUC.
- Probability calibration.

## 12. Campaign KPIs

| KPI | Definition |
|---|---|
| Delivery Rate | Delivered / Sent |
| Open Rate | Unique Opens / Delivered |
| Click Rate | Unique Clicks / Delivered |
| Conversion Rate | Conversions / Eligible Recipients |
| Unsubscribe Rate | Unsubscribes / Delivered |
| Campaign Revenue | Attributed Recognized Revenue |
| Incremental Uplift | Treatment Outcome - Control Outcome |

Email open rate should be treated cautiously because privacy features can distort open tracking.

## 13. Cohort Analysis

Required cohort dimensions:
- Registration date.
- First activation date.
- Acquisition source.
- Campaign.
- Country.
- Player segment.
- First purchase date.

Required cohort reporting:
- D1 retention.
- D7 retention.
- D30 retention.
- Learning completion.
- City creation.
- Purchase conversion.

## 14. Dashboard Requirements

### Executive Dashboard

- Unique visitors.
- New registrations.
- Activated players.
- Active players.
- Paying players.
- Revenue.
- D7 retention.
- D30 retention.

### Lifecycle Dashboard

- Players per stage.
- Stage conversion.
- Lifecycle transitions.
- Stage duration.
- Churned players.

### Learning Dashboard

- Lessons started.
- Lessons completed.
- Quiz performance.
- Learning engagement.

### Campaign Dashboard

- Campaign reach.
- Delivery.
- Clicks.
- Conversions.
- Incremental uplift.

## 15. KPI Governance

Every KPI must define:
- Metric name.
- Business definition.
- Calculation formula.
- Data source.
- Aggregation window.
- Attribution rule.
- Owner.
- Refresh frequency.

Avoid changing KPI definitions without versioning.

## 16. Acceptance Criteria

- KPI definitions are documented.
- Data sources are identified.
- Calculations are reproducible.
- Cohort analysis is available.
- Dashboards distinguish actual data from estimates.
- Campaign uplift can be measured using control groups.
