# Eudapolis Marketing Documentation

## Overview

This documentation describes how Eudapolis can use LEO CDP to understand and engage players across the website and PlayCanvas game. It follows the marketing lifecycle from tracking player activity and unifying it into a player profile, through audience segmentation and campaign delivery, to measuring outcomes and planning implementation.

The documents are a shared product and technical reference for the data contracts, lifecycle rules, campaign strategy, and proposed agent architecture.

## Eudapolis in-game

![Eudapolis city-building interface with the city health dashboard and planning grid](./media-assets/eudapolis-city-builder.png)

*The city-building interface, captured from the publicly accessible Eudapolis page.*

## Marketing Flow

This is five-stage flow:

Player Touchpoints → Event Tracking → LEO CDP → Marketing Activation → Business Outcomes

The bottom feedback loop represents continuous measurement, learning and optimization.

![Eudapolis marketing flow](./media-assets/eudapolis-marketing-flow.png)

## Game Trailer

<div align="center">
  <video src="../../public/media/game-trailer.mp4" controls autoplay muted loop playsinline width="100%" height="660px">
    Your browser does not support HTML5 video.
  </video>
</div>


## Documentation index

| Document | What it covers |
| --- | --- |
| [Customer Journey Map](./07-eudapolis-customer-journey-map.md) | Player journey, ecosystem touchpoints, and marketing objectives. |
| [Event Tracking Specification](./01-event-tracking-specification.md) | Behavioral events collected from the website and game. |
| [Player 360 Data Model](./02-player-360-data-model.md) | The unified player profile and its data ownership. |
| [Player Lifecycle Rules](./03-player-lifecycle-rules.md) | Lifecycle states, transitions, qualification, and inactivity rules. |
| [Player Segmentation](./04-player-segmentation.md) | Audience dimensions and dynamic segment definitions. |
| [Marketing Campaigns](./05-marketing-campaigns.md) | Lifecycle-triggered campaign workflows and objectives. |
| [Marketing KPI Catalog](./06-marketing-kpi-catalog.md) | Standardized acquisition, engagement, learning, and retention metrics. |
| [AI Agent Architecture](./08-ai-agent-architecture.md) | Proposed agents for player analysis and marketing orchestration. |
| [Implementation Roadmap](./09-implementation-roadmap.md) | Delivery phases and dependencies for the proposed platform. |