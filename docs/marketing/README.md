# Eudapolis Marketing Documentation

## Overview

This collection is a product and technical design reference for connecting Eudapolis player activity with LEO CDP. It covers the path from event tracking and unified player profiles through lifecycle management, segmentation, campaigns, measurement, and implementation planning.

> **Scope:** These documents describe the intended design. Treat integrations and campaigns as planned unless the current application code confirms they are implemented.

## Eudapolis in-game

![Eudapolis city-building interface with the city health dashboard and planning grid](./media-assets/eudapolis-city-builder.png)

*The city-building interface, captured from the publicly accessible Eudapolis page.*

## Marketing Flow

The diagram summarizes the proposed five-stage path from player touchpoints to business outcomes. Its feedback loop shows how KPIs and experiments can inform ongoing measurement and optimization.

![Marketing-flow diagram connecting player touchpoints, event tracking, LEO CDP, marketing activation, and business outcomes, with a measurement feedback loop](./media-assets/eudapolis-marketing-flow.png)

Use the [current tracking inventory](./current-tracking.md) for the Marketing
Flow and activation KPI facts, and the [event tracking specification](./01-event-tracking-specification.md)
for the supporting event names and payloads. The primary KPI is activated guest
players divided by total guest players; activation requires complete account
contact details, five distinct building unlocks, and three simulation runs.
Analytics participation remains consent-gated, and this frontend does not claim
that CDP campaigns are live.

## Game Trailer

<div align="center">
  <a href="https://www.youtube.com/shorts/Sj6uEAdz0Qk" target="_blank" rel="noopener noreferrer">
    <img
      src="https://img.youtube.com/vi/Sj6uEAdz0Qk/maxresdefault.jpg"
      alt="Watch the Eudapolis game trailer on YouTube"
      width="480"
    />
  </a>
</div>

*Select the preview to watch the trailer on YouTube.*

## Documentation map

Read in order from player journey and data foundations through activation, measurement, and implementation.

| Document | Focus |
| --- | --- |
| [Current Tracking](./current-tracking.md) | Implemented frontend events, consent behavior, and activation KPI facts. |
| [Customer Journey Map](./07-eudapolis-customer-journey-map.md) | Player journey, ecosystem touchpoints, and marketing objectives. |
| [Event Tracking Specification](./01-event-tracking-specification.md) | Behavioral events collected from the website and game. |
| [Player 360 Data Model](./02-player-360-data-model.md) | The unified player profile and its data ownership. |
| [Player Lifecycle Rules](./03-player-lifecycle-rules.md) | Lifecycle states, transitions, qualification, and inactivity rules. |
| [Player Segmentation](./04-player-segmentation.md) | Audience dimensions and dynamic segment definitions. |
| [Marketing Campaigns](./05-marketing-campaigns.md) | Lifecycle-triggered campaign workflows and objectives. |
| [Marketing KPI Catalog](./06-marketing-kpi-catalog.md) | Standardized acquisition, engagement, learning, and retention metrics. |
| [AI Agent Architecture](./08-ai-agent-architecture.md) | Proposed agents for player analysis and marketing orchestration. |
| [Implementation Roadmap](./09-implementation-roadmap.md) | Delivery phases and dependencies for the proposed platform. |