# BUILD EUDAPOLIS

## Python, AI Agents & 3D Civilization Simulation

**A project-based Udemy course curriculum**

**Core technologies:** Python · Polars · Dagster · NumPy · PostgreSQL ·
PostGIS · PlayCanvas · LangChain · LangGraph · FastAPI · Docker

**Estimated video lesson time:** Approximately 69 hours\
**Suggested completion time:** 4--6 months at 8--10 hours per week,
including exercises and implementation\
**Level:** Beginner-to-advanced progression; prior programming
experience is helpful

------------------------------------------------------------------------

# 1. Course Overview

This course teaches students to design and build **Eudapolis**, an
AI-powered civilization simulation platform. Rather than teaching
technologies in isolation, the course uses one continuous project.
Students progressively develop a deterministic simulation engine, an
interactive 3D city, and an AI agent layer that analyzes the simulated
world and proposes policies.

By the end, students will have built an integrated prototype capable of
simulating a city over 100 years, visualizing its evolution, analyzing
crises and evaluating policy proposals.

## 1.1 Learning Objectives

Students will learn to:

1.  Develop a deterministic civilization simulation engine using Python.
2.  Model demographic, economic, political and environmental systems.
3.  Process large simulation datasets using Polars and NumPy.
4.  Orchestrate data and simulation workflows using Dagster.
5.  Design geospatial data models using PostgreSQL and PostGIS.
6.  Build an interactive 3D city simulation using PlayCanvas.
7.  Develop AI applications and agents using LangChain and LangGraph.
8.  Connect independent systems through APIs and real-time events.
9.  Build reproducible scenarios and analyze civilization outcomes.
10. Deploy and test an integrated simulation application.

## 1.2 Intended Audience

-   Python developers interested in simulation engineering.
-   Data engineers and analytics engineers.
-   Game developers interested in city-building and simulation.
-   AI engineers interested in agent-based applications.
-   Software engineers interested in complex systems and digital twins.
-   Students interested in economics, demographics, urban planning and
    sustainability.

## 1.3 Prerequisites

-   Basic computer literacy.
-   Basic programming knowledge is helpful but not mandatory.
-   Familiarity with command-line tools is useful.
-   No prior experience with game engines, AI agents or simulation
    modeling is required.

------------------------------------------------------------------------

# 2. The Eudapolis Architecture

Eudapolis is organized into three independently developed systems. Each
has a clearly defined responsibility and communicates through versioned
data contracts and APIs.

## 2.1 Civilization Simulation Engine

**Technology:** Python, Polars, NumPy, Dagster

The simulation engine is the authoritative source of truth. It
calculates the state of the civilization using explicit, testable and
reproducible rules.

  Domain           Simulation responsibilities
  ---------------- ---------------------------------------------------------
  Demographics     Birth, death, migration, age structure and population
  Economics        GDP, inflation, employment, income, investment and debt
  Politics         Governance, taxation, legitimacy and public spending
  Environment      Pollution, climate, natural resources and disasters
  Infrastructure   Housing, roads, utilities, hospitals and schools
  Society          Inequality, education, crime, trust and social cohesion

**Core modules:**

``` text
civilization_engine/
├── core/
│   ├── simulation.py
│   ├── simulation_clock.py
│   ├── state_manager.py
│   ├── rules_engine.py
│   └── event_processor.py
├── domains/
│   ├── demographics/
│   ├── economics/
│   ├── politics/
│   ├── environment/
│   ├── infrastructure/
│   └── society/
├── models/
├── scenarios/
├── workers/
└── definitions/
```

**Engineering principle:** Polars is the data-processing engine, not the
simulation scheduler. Dagster orchestrates batch workloads, experiments
and data pipelines. Python domain modules implement simulation rules.

## 2.2 World Rendering Engine

**Technology:** PlayCanvas, JavaScript

The rendering engine transforms simulation state into an interactive 3D
world. It visualizes the world but does not own economic or demographic
calculations.

**Main responsibilities:**

-   Procedural terrain and city map rendering.
-   Buildings, roads and infrastructure.
-   Population visualization and citizen agents.
-   Weather, seasons and environmental effects.
-   Economic and demographic heatmaps.
-   City growth and construction animations.
-   Interactive inspection of districts and buildings.

**Core modules:**

``` text
world_renderer/
├── scenes/
├── entities/
│   ├── buildings/
│   ├── roads/
│   ├── citizens/
│   └── environment/
├── systems/
│   ├── terrain_system.js
│   ├── building_system.js
│   ├── population_visualizer.js
│   ├── weather_system.js
│   └── heatmap_system.js
├── ui/
├── assets/
└── api/
```

**Performance principle:** Do not render every simulated citizen as an
individual 3D object. Use aggregated population cohorts for large-scale
simulation and instantiate individual visual agents only where needed.

## 2.3 AI Agent Layer

**Technology:** LangChain, LangGraph, LLMs, Pydantic

The AI layer analyzes simulation conditions, explains consequences,
proposes policy interventions and generates narrative events.

  -----------------------------------------------------------------------
  Agent                               Responsibility
  ----------------------------------- -----------------------------------
  Economic Analyst                    Detect recession, inflation and
                                      economic instability

  Demographic Analyst                 Analyze aging, migration and
                                      population decline

  Political Analyst                   Analyze legitimacy, corruption and
                                      governance

  Environmental Analyst               Identify ecological risks and
                                      resource depletion

  Policy Advisor                      Propose policy interventions

  Narrative Agent                     Generate events grounded in
                                      simulation conditions

  Civilization Analyst                Explain growth, crises, recovery
                                      and collapse
  -----------------------------------------------------------------------

**Proposed agent workflow:**

``` text
Simulation State
      |
      v
State Analysis
      |
      v
Problem Detection
      |
      v
Agent Reasoning (LangGraph)
      |
      v
Policy / Event Proposal
      |
      v
Schema and Rule Validation
      |
      v
Player Approval (when required)
      |
      v
Simulation Engine
      |
      v
New Civilization State
```

**Correctness principle:** LLM output is an untrusted proposal. Agents
cannot directly mutate authoritative simulation state. The simulation
engine validates every proposed action before applying it.

------------------------------------------------------------------------

# 3. Complete Course Curriculum

The curriculum contains 15 sections. Each section introduces the
required concepts and produces a working component for the Eudapolis
project.

## Section 01 --- Python for Simulation Engineering

**Estimated video time: 6 hours**

-   Python fundamentals and advanced syntax.
-   Object-oriented programming and dataclasses.
-   Type hints, Pydantic and data validation.
-   NumPy and numerical computing.
-   Asynchronous programming and multiprocessing.
-   Pytest and software testing.

**Practical project:** Build a basic population simulation.

## Section 02 --- Data Engineering with Polars

**Estimated video time: 4 hours**

-   DataFrames and LazyFrames.
-   CSV, JSON and Parquet.
-   Lazy execution and query optimization.
-   Aggregation and window functions.
-   Large-scale demographic and economic datasets.
-   Performance benchmarking.

**Practical project:** Build a demographic data processing pipeline.

## Section 03 --- Data Orchestration with Dagster

**Estimated video time: 3 hours**

-   Dagster architecture.
-   Assets, jobs and schedules.
-   Partitions and dependencies.
-   Data validation and asset checks.
-   Retry and failure handling.
-   Simulation workflow orchestration.

**Practical project:** Orchestrate a 100-year simulation pipeline.

## Section 04 --- PostgreSQL, PostGIS and Data Modeling

**Estimated video time: 5 hours**

-   PostgreSQL architecture and advanced SQL.
-   SQLAlchemy 2.x.
-   Database normalization and JSONB.
-   PostGIS spatial data types.
-   GeoAlchemy2.
-   Spatial queries and indexing.
-   Historical state and event persistence.

**Practical project:** Build the Eudapolis geographic and simulation
database.

## Section 05 --- Mathematics and Civilization Modeling

**Estimated video time: 5 hours**

-   Probability and statistics.
-   Linear algebra fundamentals.
-   Differential equations and discrete-time models.
-   Feedback loops and system dynamics.
-   Causal relationships.
-   Monte Carlo simulation.
-   Sensitivity analysis.

**Practical project:** Develop a deterministic civilization model.

## Section 06 --- Demographic Simulation Engine

**Estimated video time: 4 hours**

-   Population cohorts and age structures.
-   Fertility and mortality.
-   Migration and urbanization.
-   Population growth and decline.
-   Education and workforce.
-   Generational transitions.

**Practical project:** Simulate population evolution over 100 years.

## Section 07 --- Economic Simulation Engine

**Estimated video time: 5 hours**

-   GDP and productivity.
-   Supply and demand.
-   Inflation and unemployment.
-   Income inequality and wealth distribution.
-   Taxation and public expenditure.
-   Investment, debt and recession.
-   Industrial production and supply chains.

**Practical project:** Simulate economic growth and recession.

## Section 08 --- Political and Social Simulation

**Estimated video time: 4 hours**

-   Governance and institutions.
-   Political legitimacy.
-   Corruption and concentration of power.
-   Social inequality.
-   Trust and social cohesion.
-   Conflict and collective behavior.
-   Public policy modeling.

**Practical project:** Simulate governance crises and institutional
reform.

## Section 09 --- Environmental Simulation

**Estimated video time: 3 hours**

-   Climate and weather models.
-   Water and energy resources.
-   Pollution and waste.
-   Floods, droughts and natural disasters.
-   Resource scarcity.
-   Sustainability indicators.

**Practical project:** Simulate climate stress and environmental
collapse.

## Section 10 --- 3D Game Development with PlayCanvas

**Estimated video time: 6 hours**

-   JavaScript and modern ES modules.
-   PlayCanvas engine architecture.
-   Entities, components and scripts.
-   3D terrain and procedural maps.
-   Building placement and roads.
-   Camera and user interaction.
-   Lighting, materials and animation.
-   Optimization and level of detail.

**Practical project:** Build an interactive 3D city builder.

## Section 11 --- LLM Application Development with LangChain

**Estimated video time: 4 hours**

-   LLM fundamentals and API integration.
-   Prompt engineering.
-   Structured output with Pydantic.
-   Tool calling.
-   Retrieval-Augmented Generation (RAG).
-   Context management.
-   Model evaluation.

**Practical project:** Build an AI civilization analyst.

## Section 12 --- Multi-Agent Systems with LangGraph

**Estimated video time: 5 hours**

-   Graph-based agent architecture.
-   State management.
-   Conditional routing.
-   Multi-agent collaboration.
-   Human-in-the-loop approval.
-   Memory and checkpointing.
-   Agent validation and error handling.

**Practical project:** Build Economic, Political and Environmental AI
agents.

## Section 13 --- System Integration and Real-Time APIs

**Estimated video time: 4 hours**

-   REST API development with FastAPI.
-   WebSocket communication.
-   API authentication.
-   Event-driven architecture.
-   Simulation state synchronization.
-   Renderer and backend integration.
-   Versioned data contracts.

**Practical project:** Connect all three systems.

## Section 14 --- DevOps, Testing and Deployment

**Estimated video time: 3 hours**

-   Docker and Docker Compose.
-   CI/CD fundamentals.
-   Simulation reproducibility.
-   Integration and regression testing.
-   Performance profiling.
-   Logging and monitoring.
-   Production deployment.

**Practical project:** Deploy Eudapolis as a working application.

## Section 15 --- Final Capstone: Eudapolis

**Estimated video time: 8 hours**

Students integrate the components developed throughout the course.

**Capstone requirements:**

1.  Build a city from an initial settlement.
2.  Run a 100-year civilization simulation.
3.  Visualize the city in PlayCanvas.
4.  Introduce economic and environmental crises.
5.  Let AI agents analyze the situation.
6.  Generate and evaluate policy proposals.
7.  Produce a civilization history and endgame report.

**Final deliverable:** An operational civilization simulation prototype.

------------------------------------------------------------------------

# 4. Technology Coverage

  System                           Core technologies
  -------------------------------- ----------------------------------------------
  Civilization Simulation Engine   Python, NumPy, Polars, Dagster
  Data Platform                    PostgreSQL, PostGIS, SQLAlchemy, GeoAlchemy2
  World Rendering Engine           PlayCanvas, JavaScript, WebGL
  AI Agent Layer                   LangChain, LangGraph, Pydantic
  API and Integration              FastAPI, REST, WebSocket
  Deployment                       Docker, GitHub Actions, CI/CD

## 4.1 Recommended Architecture

``` text
                    EUDAPOLIS
                        |
          +-------------+-------------+
          |             |             |
          v             v             v
    AI AGENT LAYER   SIMULATION    WORLD RENDERER
    LangChain        ENGINE        PlayCanvas
    LangGraph        Python        JavaScript
    LLMs             Polars
                     Dagster
          |             |             |
          +-------------+-------------+
                        |
                        v
               SHARED DATA PLATFORM
               PostgreSQL
               PostGIS
               JSONB
               Event Log
                        |
                        v
                 INTEGRATION LAYER
                 FastAPI
                 REST API
                 WebSocket
                        |
                        v
                  DEPLOYMENT
                  Docker
                  CI/CD
```

The diagram represents logical responsibilities and data exchange. It
does not require all components to run in a single process.

------------------------------------------------------------------------

# 5. Learning Roadmap

The following roadmap assumes students study approximately 8--10 hours
per week.

  -----------------------------------------------------------------------
  Phase                   Learning focus          Suggested duration
  ----------------------- ----------------------- -----------------------
  Phase 1                 Python, Polars and      4--5 weeks
                          Dagster                 

  Phase 2                 PostgreSQL, PostGIS and 4--5 weeks
                          mathematics             

  Phase 3                 Demographic, economic,  5--6 weeks
                          political and           
                          environmental           
                          simulation              

  Phase 4                 PlayCanvas and 3D       3--4 weeks
                          development             

  Phase 5                 LangChain and LangGraph 3--4 weeks

  Phase 6                 Integration, deployment 4--5 weeks
                          and capstone            
  -----------------------------------------------------------------------

**Expected completion:** Approximately 4--6 months, depending on prior
experience and time spent on independent implementation.

The estimated 69 hours represent video lesson time, not the total time
required to master the technologies and complete every exercise.

------------------------------------------------------------------------

# 6. Essential Engineering Principles

These principles should be taught throughout the course, not left until
the final section.

## 6.1 Deterministic Simulation

Identical initial states, inputs, random seeds and ruleset versions
should produce identical results.

Every simulation run should record:

-   Random seed and random generator version.
-   Initial state snapshot.
-   Simulation ruleset version.
-   Scenario configuration.
-   Applied events and player decisions.
-   Final state and state-change history.

## 6.2 AI Isolation

LLM output must be treated as untrusted input.

AI agents may:

-   Analyze simulation metrics.
-   Identify risks and anomalies.
-   Explain possible consequences.
-   Propose policies.
-   Generate contextual narrative events.

AI agents must not directly modify authoritative simulation state.

## 6.3 Versioned State

Every policy proposal should reference the simulation state version on
which its analysis was based. The engine should reject or re-evaluate
stale proposals.

## 6.4 Event Sourcing and Reproducibility

Record player decisions, AI proposals, accepted policies and resulting
state changes. This enables historical analysis, debugging and replay.

## 6.5 Rendering Independence

The rendering engine displays simulation state. It must not
independently calculate GDP, fertility, mortality, employment or other
authoritative simulation metrics.

## 6.6 Scalable Population Modeling

Represent large populations through aggregated cohorts and regional
models. Use individual visual agents selectively for local interactions
and visual storytelling.

------------------------------------------------------------------------

# 7. Recommended Execution Model

Separate simulation time from real-world wall-clock time.

A possible simulation cycle:

  Step   Operation
  ------ ----------------------------------------
  1      Update population
  2      Calculate production and consumption
  3      Calculate economic indicators
  4      Update political and social indicators
  5      Update environmental conditions
  6      Evaluate events and policies
  7      Persist state and publish updates

Dagster should orchestrate batch workloads, experiments, data
preparation and scheduled analysis. A lightweight simulation runtime
should handle interactive game ticks. Do not launch a Dagster job for
every real-time game tick.

------------------------------------------------------------------------

# 8. Official Learning Resources

These official documentation sites should accompany the course.

  Technology       Official resource
  ---------------- ----------------------------------------------------------
  Python           https://docs.python.org/3/tutorial/
  Polars           https://docs.pola.rs/
  NumPy            https://numpy.org/doc/stable/
  Dagster          https://docs.dagster.io/
  PostgreSQL       https://www.postgresql.org/docs/
  PostGIS          https://postgis.net/documentation/
  SQLAlchemy       https://docs.sqlalchemy.org/
  GeoAlchemy2      https://geoalchemy-2.readthedocs.io/
  PlayCanvas       https://developer.playcanvas.com/
  LangChain        https://docs.langchain.com/
  LangGraph        https://docs.langchain.com/oss/python/langgraph/overview
  Pydantic         https://docs.pydantic.dev/
  FastAPI          https://fastapi.tiangolo.com/
  Docker           https://docs.docker.com/
  GitHub Actions   https://docs.github.com/en/actions

------------------------------------------------------------------------

# 9. Udemy Course Positioning

## Course Title

**Build Eudapolis: Python, AI Agents & 3D Civilization Simulation**

## Course Subtitle

Learn to engineer a civilization simulation from mathematical models to
interactive 3D worlds and intelligent AI advisors.

## Course Description

What does it take to build a civilization simulation?

It requires more than a game engine. It requires a deterministic model
of population, economics, politics and the environment; a 3D world that
visualizes the consequences of decisions; and an AI layer that can
interpret complex conditions and propose interventions.

In this project-based course, you will build Eudapolis from the ground
up.

You will learn Python, data engineering, mathematical simulation,
geospatial databases, 3D game development and multi-agent AI systems.
Each module contributes a working component to the final application.

By the end, you will have an integrated prototype capable of simulating
a civilization over 100 years, visualizing its development and using AI
agents to analyze crises and propose policies.

**Don't just learn Python, AI or game development separately. Build one
complete system that combines all three to simulate the evolution of a
civilization.**

------------------------------------------------------------------------

# 10. Course Development Strategy

The course should be produced incrementally, with each section
delivering a tested software component.

Recommended production order:

1.  Establish the Eudapolis repository and development environment.
2.  Build the Python simulation foundation.
3.  Implement demographic and economic models.
4.  Add political, social and environmental models.
5.  Introduce database persistence and orchestration.
6.  Build the PlayCanvas visualization.
7.  Add AI analysis and policy proposal workflows.
8.  Integrate APIs and real-time communication.
9.  Deploy and test the complete prototype.
10. Record the capstone walkthrough and publish the course.

**Teaching format for every section:**

-   Concept explanation.
-   Architecture and design decisions.
-   Guided implementation.
-   Practical exercise.
-   Automated tests.
-   Integration with the Eudapolis project.

The course should teach not only how to use libraries, but also how to
make engineering decisions, validate simulation assumptions and maintain
a reproducible software system.

------------------------------------------------------------------------

# Conclusion

Eudapolis is the continuous project that connects the entire curriculum.

The Civilization Simulation Engine calculates what happens. The World
Rendering Engine shows what happens. The AI Agent Layer helps interpret
what happens and proposes what could happen next.

The central engineering challenge is to maintain a clear boundary
between deterministic computation, visual representation and
probabilistic AI reasoning.

**EUDAPOLIS --- Build for People. Plan for Generations.**

*Learn the principles. Design the city. Test its future.*
