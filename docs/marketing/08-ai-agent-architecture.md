
# Eudapolis Agentic Marketing Architecture

## 1. Purpose

Design an AI Agent architecture that connects Eudapolis player intelligence with LEO CDP marketing automation.

The system uses LangGraph to orchestrate specialized agents that analyze player behavior, recommend actions, and optimize marketing journeys.

## 2. Architecture Principles

1. LEO CDP is the source of truth for marketing identity and audience membership.
2. Eudapolis Backend is the source of truth for game state.
3. Dagster handles deterministic data pipelines and scheduled computations.
4. LangGraph orchestrates multi-agent reasoning and decision workflows.
5. AI Agents recommend actions; approved execution systems perform them.
6. Every decision must be traceable and auditable.

## 3. High-Level Architecture

```text
EUDAPOLIS
    |
    v
LEO CDP
    |
    +-- Player 360
    +-- Behavioral Events
    +-- Lifecycle
    +-- Segmentation
    +-- Campaign Context
    |
    v
LANGGRAPH ORCHESTRATOR
    |
    +-- Player Segmentation Agent
    +-- Lifecycle Agent
    +-- Learning Recommendation Agent
    +-- Content Recommendation Agent
    +-- Activation Agent
    +-- Engagement Agent
    +-- Churn Prediction Agent
    +-- Win-back Agent
    +-- Campaign Optimizer Agent
    |
    v
DECISION VALIDATION
    |
    +-- Consent Check
    +-- Eligibility Check
    +-- Frequency Cap
    +-- Business Rules
    +-- Human Approval
    |
    v
LEO CDP CAMPAIGN EXECUTION
    |
    +-- Email
    +-- Push
    +-- In-game
    |
    v
FEEDBACK EVENTS
    |
    v
LEO CDP / DAGSTER
```

## 4. Agent Responsibilities

### player_segmentation_agent

Responsibilities:
- Analyze behavioral attributes.
- Discover player groups.
- Identify emerging interests.
- Recommend segment rules.

Inputs:
- Player 360.
- Behavioral aggregates.
- Learning progress.
- City development attributes.

Outputs:
- Segment recommendations.
- Supporting evidence.
- Confidence score.

### player_lifecycle_agent

Responsibilities:
- Evaluate lifecycle eligibility.
- Analyze transition conditions.
- Recommend lifecycle changes.

Outputs:
- Current lifecycle assessment.
- Recommended transition.
- Transition reason.

The authoritative lifecycle transition service validates and applies the change.

### learning_recommendation_agent

Responsibilities:
- Analyze completed lessons.
- Identify learning gaps.
- Recommend relevant next lessons.
- Recommend suitable learning challenges.

Inputs:
- Lesson history.
- Quiz results.
- Learning topics.
- Available lesson catalog.

Outputs:
- Recommended lesson IDs.
- Recommendation rationale.

### game_content_recommendation_agent

Responsibilities:
- Analyze city development interests.
- Recommend scenarios.
- Recommend building challenges.
- Recommend historical or environmental simulations.

Outputs:
- Scenario recommendations.
- Building category recommendations.
- Content relevance score.

### activation_agent

Responsibilities:
- Detect onboarding obstacles.
- Identify consented guest visitors who have not met the activation criteria.
- Recommend onboarding interventions.

Primary objective:
- Improve `player_activated` rate: account with complete name/email, at least
  five distinct building types unlocked, and at least three simulation runs.

The browser emits the consent-gated events used to measure this objective.
Automated agent recommendations and campaign execution remain planned.

### engagement_agent

Responsibilities:
- Analyze engagement patterns.
- Identify relevant challenges.
- Recommend learning and gameplay activities.
- Optimize engagement campaigns.

### churn_prediction_agent

Responsibilities:
- Estimate churn probability.
- Detect declining engagement.
- Identify behavioral changes.
- Produce risk explanations.

Inputs:
- Session frequency.
- Recency.
- Learning activity.
- City development activity.
- Historical engagement.

Outputs:
- Churn risk score.
- Risk category.
- Supporting behavioral indicators.

### winback_agent

Responsibilities:
- Identify eligible churned players.
- Analyze historical interests.
- Recommend relevant return content.
- Propose recovery campaigns.

### campaign_optimizer_agent

Responsibilities:
- Analyze campaign performance.
- Compare campaign variants.
- Recommend timing and channel improvements.
- Evaluate incremental uplift.

## 5. LangGraph Workflow

Example: Player Activation Workflow.

```text
START
  |
  v
Load Player Context
  |
  v
Check Lifecycle
  |
  v
Activation Agent
  |
  v
Learning Recommendation Agent
  |
  v
Decision Validation
  |
  v
Human Approval (when required)
  |
  v
LEO CDP Campaign API
  |
  v
Wait for Behavioral Events
  |
  v
Evaluate Activation
  |
  +-- Activated --> END
  |
  +-- Not Activated --> Evaluate Next Action
```

## 6. Recommended Agent State

```python
from typing import Any, TypedDict


class PlayerMarketingState(TypedDict, total=False):
    player_id: str
    lifecycle_stage: str
    player_profile: dict[str, Any]
    behavioral_context: dict[str, Any]
    learning_context: dict[str, Any]
    city_context: dict[str, Any]
    audience_segments: list[str]

    agent_analysis: dict[str, Any]
    recommendations: list[dict[str, Any]]

    consent_status: bool
    campaign_eligibility: bool
    approval_required: bool
    approved: bool

    selected_action: dict[str, Any]
    execution_result: dict[str, Any]
```

## 7. Agent Decision Contract

All agents should return structured outputs.

Example:

```json
{
  "agent_name": "learning_recommendation_agent",
  "player_id": "player-uuid",
  "recommendations": [
    {
      "type": "lesson",
      "content_id": "lesson-urban-planning-02",
      "reason": "Player completed introductory urban planning lessons",
      "confidence": 0.89
    }
  ],
  "requires_approval": false
}
```

Recommendations must reference valid content IDs from the Eudapolis catalog.

## 8. Dagster and LangGraph Responsibilities

| Technology | Responsibility |
|---|---|
| Dagster | ETL and scheduled pipelines |
| Dagster | Player feature aggregation |
| Dagster | Batch churn scoring |
| Dagster | KPI snapshots |
| LangGraph | Agent orchestration |
| LangGraph | Context-aware recommendations |
| LangGraph | Multi-agent decision workflows |
| LEO CDP | Identity and segmentation |
| LEO CDP | Journey and campaign execution |

Do not use LangGraph as a replacement for deterministic data engineering.

## 9. Decision Safety

- Agents must not invent player attributes.
- Recommendations must use validated content IDs.
- Marketing consent is mandatory where required.
- Campaign execution must respect frequency caps.
- Financial transactions must be handled by authorized systems.
- Agents must not modify authoritative simulation state.
- High-impact actions require approval.
- All agent decisions must be logged.

## 10. Evaluation Metrics

| Agent | Evaluation |
|---|---|
| Segmentation | Segment quality and stability |
| Lifecycle | Classification accuracy |
| Learning Recommendation | Lesson engagement uplift |
| Content Recommendation | Recommendation acceptance |
| Activation | Activated guest-player rate and uplift |
| Engagement | Active player uplift |
| Churn Prediction | Precision, recall, calibration |
| Win-back | Reactivation rate |
| Campaign Optimizer | Incremental campaign uplift |

## 11. Implementation Sequence

1. Implement structured agent state.
2. Connect LangGraph to LEO CDP APIs.
3. Implement player context retrieval.
4. Build the activation workflow.
5. Add learning recommendations.
6. Add engagement recommendations.
7. Add churn prediction.
8. Add win-back automation.
9. Add campaign optimization.
10. Implement monitoring and evaluation.

## 12. Acceptance Criteria

- Agents use validated player context.
- LangGraph workflows are reproducible and observable.
- Recommendations follow structured contracts.
- Campaign execution passes validation.
- Decisions are auditable.
- Agent performance can be evaluated.
