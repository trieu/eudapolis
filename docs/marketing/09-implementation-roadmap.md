
# Eudapolis × LEO CDP Implementation Roadmap

## 1. Project Objective

Implement a complete player intelligence and agentic marketing platform for Eudapolis using LEO CDP.

The implementation connects:
- Eudapolis Backend.
- PlayCanvas Game.
- Behavioral Tracking SDK.
- LEO CDP.
- Dagster.
- LangGraph.
- Marketing Channels.
- Analytics and Reporting.

The current browser baseline already provides consent-gated event creation,
Google Analytics and LEO CDP adapters, page-view tracking, and optional host
event storage. It now emits guest, account-authentication, and activation
signals described in the event tracking specification. Provider-side identity
resolution, campaign automation, and full KPI reporting still require
integration and validation.

## 2. Implementation Principles

1. Data foundation before AI.
2. Identity resolution before segmentation.
3. Lifecycle rules before campaign automation.
4. Campaign automation before multi-agent optimization.
5. Deterministic business rules before AI recommendations.
6. Every phase must have testable acceptance criteria.

## 3. Phase 1 — Data Foundation

Objective: Establish reliable player tracking and identity resolution.

### Tasks

- [ ] Review existing LEO CDP event ingestion APIs.
- [ ] Define Eudapolis event tracking schema.
- [ ] Define event naming conventions.
- [x] Implement consent-gated browser analytics and provider adapters.
- [x] Track guest starts, successful account authentication, and activation.
- [ ] Extend the current browser tracking to additional platforms as needed.
- [ ] Verify consented event ingestion in Google Analytics and LEO CDP.
- [ ] Integrate provider identity resolution and registration attribution.
- [x] Generate a persistent anonymous analytics ID only after consent.
- [ ] Integrate player_id.
- [ ] Implement cross-device Identity Resolution.
- [ ] Implement event validation.
- [ ] Implement event deduplication.

### Deliverables

- Event Tracking Specification.
- Tracking SDK.
- Event ingestion integration.
- Identity Resolution.
- Data quality validation.

### Acceptance Criteria

- Events are received by LEO CDP.
- Anonymous identities can be resolved.
- Duplicate events are handled.
- Event schema validation works.
- Tracking works across website and game.

## 4. Phase 2 — Player 360 and Intelligence

Objective: Build a unified player profile and behavioral intelligence.

### Tasks

- [ ] Design Player 360 attributes.
- [ ] Map Eudapolis data sources.
- [ ] Integrate acquisition attributes.
- [ ] Aggregate game behavior.
- [ ] Aggregate learning progress.
- [ ] Synchronize city development summaries.
- [ ] Integrate commercial events.
- [ ] Implement lifecycle attributes.
- [ ] Implement player engagement scoring.
- [ ] Implement churn risk scoring.
- [ ] Implement Dynamic Segmentation.
- [ ] Validate profile enrichment.

### Deliverables

- Player 360 Data Model.
- Profile enrichment pipelines.
- Segmentation rules.
- Player scoring.
- Player intelligence dashboard.

### Acceptance Criteria

- One canonical player profile exists.
- Profile attributes are updated.
- Behavioral segments are queryable.
- Scoring is reproducible.
- Data ownership is documented.

## 5. Phase 3 — Lifecycle and Marketing Automation

Objective: Implement the eight-stage Customer Journey.

### Tasks

- [ ] Configure Awareness.
- [ ] Configure Acquisition.
- [ ] Configure Activation.
- [ ] Configure Engagement.
- [ ] Configure Conversion.
- [ ] Configure Retention.
- [ ] Configure Loyalty.
- [ ] Configure Churned.
- [ ] Implement lifecycle transitions.
- [ ] Implement lifecycle history.
- [ ] Implement Welcome Campaign.
- [ ] Implement the activation campaign using the documented five-building,
  three-simulation, and account-contact criteria.
- [ ] Implement Learning Campaign.
- [ ] Implement Retention Campaign.
- [ ] Implement Win-back Campaign.
- [ ] Integrate email and push.
- [ ] Integrate in-game messaging.
- [ ] Implement campaign suppression rules.

### Deliverables

- Lifecycle Engine.
- Customer Journey Workflows.
- Marketing Campaigns.
- Channel Integrations.
- Campaign Reporting.

### Acceptance Criteria

- Lifecycle transitions work.
- Activation is qualified by complete account contact information, five
  distinct building unlocks, and at least three simulation runs.
- Campaign triggers work.
- Players enter and exit journeys correctly.
- Campaigns stop when objectives are achieved.
- Consent and frequency caps are enforced.
- Campaign performance is measurable.

## 6. Phase 4 — Agentic Marketing

Objective: Introduce AI-driven player analysis and personalized marketing.

### Tasks

- [ ] Design LangGraph agent architecture.
- [ ] Implement player context retrieval.
- [ ] Implement Player Segmentation Agent.
- [ ] Implement Lifecycle Agent.
- [ ] Implement Learning Recommendation Agent.
- [ ] Implement Game Content Recommendation Agent.
- [ ] Implement Activation Agent.
- [ ] Implement Engagement Agent.
- [ ] Implement Churn Prediction Agent.
- [ ] Implement Win-back Agent.
- [ ] Implement Campaign Optimizer Agent.
- [ ] Integrate LEO CDP APIs.
- [ ] Implement structured agent outputs.
- [ ] Implement decision validation.
- [ ] Implement human approval.
- [ ] Implement agent observability.
- [ ] Evaluate recommendation performance.

### Deliverables

- LangGraph workflows.
- AI Agent services.
- Recommendation engine.
- Churn prediction.
- Campaign optimization.
- Agent execution audit logs.

### Acceptance Criteria

- Agents receive validated player context.
- Recommendations follow structured contracts.
- Campaign execution respects business rules.
- Decisions are traceable.
- Agent performance can be evaluated.

## 7. Phase 5 — Optimization and Growth

Objective: Continuously improve acquisition, activation, engagement, and retention.

### Tasks

- [ ] Analyze acquisition channels.
- [ ] Optimize registration conversion.
- [ ] Optimize guest-to-activated-player rate.
- [ ] Analyze learning engagement.
- [ ] Optimize recommendation relevance.
- [ ] Analyze D7 and D30 retention.
- [ ] Evaluate churn prediction.
- [ ] Run campaign A/B tests.
- [ ] Measure incremental campaign uplift.
- [ ] Optimize marketing spend.
- [ ] Develop referral programs.
- [ ] Expand educational partnerships.

### Deliverables

- Growth Analytics.
- Campaign Experimentation.
- Retention Optimization.
- Marketing Attribution.
- Continuous Improvement Reports.

## 8. Recommended Execution Priority

| Priority | Workstream | Dependency |
|---|---|---|
| P0 | Event Tracking | None |
| P0 | Identity Resolution | Tracking |
| P0 | Player 360 | Identity |
| P1 | Lifecycle Engine | Player 360 |
| P1 | Segmentation | Player 360 |
| P1 | Activation Campaign | Lifecycle |
| P2 | Learning Campaigns | Segmentation |
| P2 | Retention Campaigns | Lifecycle |
| P2 | KPI Dashboard | Event Data |
| P3 | LangGraph Agents | CDP APIs |
| P3 | Churn Prediction | Behavioral History |
| P4 | Campaign Optimization | Campaign Data |

## 9. Suggested Project Milestones

| Milestone | Expected Outcome |
|---|---|
| M1 | Tracking and Identity operational |
| M2 | Player 360 operational |
| M3 | Lifecycle and Segmentation operational |
| M4 | First Activation Campaign operational |
| M5 | Marketing Automation operational |
| M6 | AI Recommendation Agents operational |
| M7 | Agentic Marketing operational |
| M8 | Growth Optimization operational |

Actual dates and durations should be assigned after reviewing the existing codebase, available resources, and integration readiness.

## 10. Technical Ownership

| Component | Responsibility |
|---|---|
| Eudapolis Backend | Game state and player data |
| PlayCanvas | Game event tracking |
| LEO CDP | Identity, profiles, segmentation, journeys |
| Dagster | Data pipelines and scheduled processing |
| LangGraph | Agent orchestration |
| PostgreSQL | Structured operational data |
| Object Storage | Behavioral event archives |
| Marketing Integrations | Campaign delivery |
| Analytics | KPI reporting |

## 11. Testing Strategy

### Unit Testing

- Event validation.
- Identity resolution.
- Lifecycle transition rules.
- Segment qualification.
- KPI calculation.
- Agent output validation.

### Integration Testing

- PlayCanvas to Tracking API.
- Tracking API to LEO CDP.
- Player registration to Identity Resolution.
- Profile enrichment to Segmentation.
- Segmentation to Customer Journey.
- LangGraph to LEO CDP APIs.
- Campaign execution to feedback events.

### End-to-End Testing

Scenario:

1. A new player discovers Eudapolis.
2. Player visits the website.
3. Player starts a guest session and grants analytics consent.
4. The browser emits `guest_player_started`.
5. Player registers or signs in with complete contact information.
6. The browser emits `account_authenticated`.
7. Player unlocks at least five distinct building types.
8. Player runs at least three simulations.
9. The browser emits `player_activated` once for the consented visitor/profile.
10. LEO CDP ingests events and updates the player profile (integration to verify).
11. Lifecycle changes are recorded.
12. Any configured campaign is triggered and measured.

### Non-Functional Testing

- Event throughput.
- API latency.
- Event delivery reliability.
- Duplicate event handling.
- Pipeline recovery.
- Data consistency.
- Access control.
- Privacy compliance.

## 12. Definition of Done

The project is considered operational when:

- [ ] Eudapolis tracking is integrated.
- [ ] LEO CDP receives validated behavioral events.
- [ ] Player identities are resolved.
- [ ] Player 360 is available.
- [ ] Eight lifecycle stages are configured.
- [ ] Dynamic Segmentation works.
- [ ] Activation campaign is operational.
- [ ] Marketing channels are integrated.
- [ ] KPI dashboards are available.
- [ ] LangGraph agents can retrieve player context.
- [ ] AI recommendations can be evaluated.
- [ ] Campaign execution is controlled and auditable.
- [ ] End-to-end tests pass.

## 13. Final Architecture Vision

Eudapolis is responsible for creating the simulation world and managing player experiences.

LEO CDP understands the player through unified behavioral and identity data.

Dagster transforms and aggregates data.

LangGraph coordinates AI agents to analyze behavior and recommend actions.

Marketing automation delivers personalized experiences.

Feedback events continuously improve player intelligence.

The resulting architecture creates a closed-loop system:

```text
PLAYER EXPERIENCE
       |
       v
BEHAVIORAL DATA
       |
       v
LEO CDP — PLAYER INTELLIGENCE
       |
       v
SEGMENTATION & LIFECYCLE
       |
       v
LANGGRAPH — AI AGENTS
       |
       v
MARKETING DECISIONS
       |
       v
PERSONALIZED EXPERIENCE
       |
       v
PLAYER FEEDBACK
       |
       +-----------> PLAYER INTELLIGENCE
```

The long-term objective is to build an intelligent educational gaming ecosystem where marketing, learning, player engagement, and personalization work together.
