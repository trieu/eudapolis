---
author: Eudapolis Research
date: 17 November 2026
# Headings already include section numbers.
header-includes:
  - \setcounter{secnumdepth}{0}
lang: en
subtitle: Research and Technical Architecture Proposal for Eudapolis
title: World Model for City and Civilization Simulation
---

# Abstract

This paper proposes a structured World Model for Eudapolis, an
educational city-planning and civilization simulation platform. The
objective is to represent how a city operates, changes over time, and
responds to player decisions, external events, and long-term structural
pressures. The proposed architecture combines deterministic simulation,
system dynamics, spatial modeling, demographic and economic models,
infrastructure and environmental systems, scenario planning, and
AI-assisted analysis.

The central design principle is to separate world representation from
state-transition mechanisms, planning, explanation, and rendering. The
World Model should not be treated as one large neural network or as a
language model that directly invents simulation outcomes. It should be
implemented as a modular, versioned, testable hybrid dynamic system.
Explicit simulation rules govern authoritative state changes; AI
supports analysis, explanation, and recommendations.

**Keywords:** World Model; city simulation; civilization simulation;
system dynamics; spatial modeling; causal relationships;
model-predictive control; Eudapolis.

# 1. Introduction

Cities are complex systems. Their development emerges from interactions
among population, economic activity, land use, infrastructure, public
services, governance, culture, and the natural environment. A decision
in one domain can create consequences in several others, sometimes after
a substantial delay.

For example, establishing an industrial district can create employment
and attract residents. Population growth can increase demand for
housing, transportation, water, energy, schools, and healthcare.
Industrial production and additional travel can increase environmental
pressure. If infrastructure and public services do not expand at a
suitable pace, economic growth may coincide with congestion, pollution,
inequality, and declining quality of life.

Eudapolis should model the city as an interconnected system whose state
evolves over time, rather than as a collection of buildings that
independently add or subtract points.

## 1.1. Research objectives

The proposed World Model should:

1.  Represent the state of a city across multiple domains.
2.  Model interactions and feedback among those domains.
3.  Simulate the consequences of player actions and external events.
4.  Represent spatial constraints and geographic relationships.
5.  Support long-term scenarios over a configurable horizon of up to 100
    years.
6.  Explain why important indicators change.
7.  Provide a reliable environment for planning, experimentation, and
    learning.

## 1.2. Design position

This proposal adopts a **hybrid dynamic system** approach: explicit
rules and equations, spatial data, domain-specific simulation models,
and AI-assisted analysis.

It does not assume that any particular combination of algorithms will
produce human-level intelligence. It defines an engineering architecture
for a transparent and extensible educational simulation.

# 2. Conceptual Architecture

The Eudapolis architecture should separate five responsibilities.

  -----------------------------------------------------------------------
  Component                           Responsibility
  ----------------------------------- -----------------------------------
  World Model                         Represents entities, variables,
                                      relationships, and constraints

  Simulation Engine                   Calculates state transitions over
                                      time

  Planning Engine                     Runs alternative action sequences
                                      and compares possible outcomes

  AI Agent Layer                      Analyzes results, explains
                                      mechanisms, and proposes actions

  World Rendering Engine              Displays the simulated world and
                                      its state
  -----------------------------------------------------------------------

The World Model describes what exists and how the system is structured.
The Simulation Engine calculates how that system changes. The Planning
Engine evaluates possible futures. The AI Agent Layer communicates and
reasons over simulation evidence. The rendering engine presents the
result.

## 2.1. High-level architecture

``` text
PLAYER ACTIONS / EXTERNAL EVENTS
              |
              v
        +-------------+
        | WORLD STATE |
        +-------------+
              |
              v
        +-------------+
        | WORLD MODEL |
        | Entities,   |
        | Rules, Links|
        +-------------+
              |
              v
      +------------------+
      | SIMULATION ENGINE|
      | Domain Models    |
      +------------------+
              |
              v
       +---------------+
       | PLANNING ENGINE|
       | Scenarios/MPC  |
       +---------------+
          |          |
          v          v
    +----------+ +-----------+
    | AI AGENTS| | RENDERING |
    | Explain  | | PlayCanvas|
    +----------+ +-----------+
```

## 2.2. Architectural principles

-   **Deterministic core:** identical initial state, actions,
    parameters, model versions, and random seed should reproduce
    identical results.
-   **Modularity:** each domain model has a clear responsibility and
    interface.
-   **Explainability:** important state changes can be traced to inputs,
    rules, and causal assumptions.
-   **Spatial awareness:** urban activities and infrastructure are
    associated with geographic locations.
-   **Temporal consistency:** delayed effects, construction time,
    degradation, and maintenance are represented.
-   **Scenario isolation:** exploratory simulations do not mutate the
    committed player world.
-   **Versioning:** rules, parameters, schemas, and model
    implementations are versioned.
-   **AI separation:** language models do not directly overwrite
    authoritative simulation state.

# 3. World State Representation

The World State is the authoritative representation of a city at a
particular simulation time.

$$ W_t = \{G_t, P_t, E_t, I_t, S_t, N_t, C_t\} $$

where:

-   $G_t$: geography and spatial configuration.
-   $P_t$: population and demographic structure.
-   $E_t$: economic activity.
-   $I_t$: infrastructure and service capacity.
-   $S_t$: social conditions.
-   $N_t$: natural environment and resources.
-   $C_t$: civilization, culture, and governance.

The World State should specify units, time periods, geographic scope,
and data provenance.

## 3.1. State, parameters, actions, and external inputs

  -----------------------------------------------------------------------
  Concept                 Definition              Example
  ----------------------- ----------------------- -----------------------
  State                   Current condition of    Population, GDP, air
                          the world               quality

  Parameter               Value controlling model Birth rate,
                          behavior                productivity

  Action                  Deliberate intervention Build a hospital,
                                                  change a tax rate

  External input          Condition outside the   Drought, recession
                          player's direct control 
  -----------------------------------------------------------------------

A population of 100,000 is a state variable. A birth rate of 12 per
1,000 people per year is a parameter. Building a hospital is an action.
Keeping these categories separate makes the system easier to test and
explain.

## 3.2. Illustrative World State

The following JSON is an example schema, not measured data from a real
city.

``` json
{
  "world_id": "world_001",
  "city_id": "city_001",
  "simulation_year": 2050,
  "version": 12,
  "demographics": {
    "population": 2400000,
    "growth_rate": 0.018,
    "median_age": 34
  },
  "economics": {
    "gdp": 12500000000,
    "employment_rate": 0.91,
    "productivity_index": 75,
    "public_revenue": 850000000
  },
  "infrastructure": {
    "housing_capacity": 850000,
    "road_capacity": 75000,
    "water_capacity": 500000,
    "healthcare_capacity": 0.82
  },
  "environment": {
    "air_quality": 61,
    "water_quality": 75,
    "green_coverage": 0.22,
    "flood_risk": 0.35
  },
  "society": {
    "education_index": 78,
    "health_index": 80,
    "safety_index": 72,
    "inequality_index": 0.32
  },
  "civilization": {
    "governance_index": 70,
    "cultural_heritage": 85,
    "institutional_capacity": 68
  },
  "metrics": {
    "wellbeing": 76,
    "wealth": 68,
    "happiness": 73
  }
}
```

A production schema must define the unit and scale of every field.
Monetary values need a currency and price year; rates need a time
denominator; capacity values need a service unit and period.

# 4. Domain Models

The World Model should be decomposed into domain-specific models. Each
model owns a coherent set of variables and transition logic while
exposing dependencies required by other models.

## 4.1. Demographic Model

The Demographic Model represents population change and population
structure.

Core variables include total population, birth and death rates,
immigration, emigration, age distribution, household size, population
density, education level, and labor-force participation.

A basic population balance equation is:

$$ P_{t+1} = P_t + B_t - D_t + I_t - O_t $$

where $B_t$ is births, $D_t$ is deaths, $I_t$ is immigration, and $O_t$
is emigration during period $t$.

This aggregate equation is suitable for an introductory model. A more
detailed implementation should use age cohorts or population groups
because age structure affects labor supply, education demand, healthcare
demand, and social expenditure.

## 4.2. Economic Model

The Economic Model represents production, employment, income,
consumption, investment, and public finance.

Core variables include GDP or a clearly defined output measure,
employment, unemployment, labor supply and demand, household income,
business output, productivity, consumer demand, investment, tax revenue,
public expenditure, debt, and cost of living.

An industrial investment can increase productive capacity and labor
demand. Employment can increase household income and consumption,
supporting local businesses. However, growth can also increase housing
costs, infrastructure demand, and environmental pressure.

The model should represent relationships such as:

-   Labor supply and labor demand.
-   Productivity and education.
-   Investment and infrastructure.
-   Income and consumption.
-   Tax revenue and public services.
-   Housing costs and labor mobility.

Economic growth should not automatically imply improved living
conditions. Distribution, affordability, public services, and
environmental costs also matter.

## 4.3. Spatial Model

The Spatial Model represents the geographic structure of the city and
location-dependent relationships.

Core elements include land parcels, land use, buildings, roads,
transport networks, terrain, elevation, population and employment
distribution, service accessibility, utility coverage, environmental
zones, and hazard exposure.

A parcel may contain area, land use, elevation, flood risk, road
accessibility, utility coverage, and development capacity.

The Spatial Model should answer:

-   Where is residential development suitable?
-   Which districts lack access to healthcare or education?
-   How long does it take residents to reach essential services?
-   Which areas are exposed to flooding?
-   Where could additional development create transport bottlenecks?

Spatial relationships influence demographic, economic, infrastructure,
and environmental models. They are not merely visual attributes.

## 4.4. Infrastructure Model

The Infrastructure Model represents capacity, demand, coverage,
reliability, and lifecycle.

Relevant systems include housing, roads, public transportation,
electricity, water, sanitation, waste management, digital connectivity,
healthcare, education, and emergency response.

Each asset or service should define capacity, demand, utilization,
coverage, reliability, construction cost, operating cost, maintenance
cost, degradation rate, and construction or renewal time.

A simple utilization measure is:

$$ U = \frac{D}{C} $$

where $D$ is demand and $C$ is available capacity.

If hospital demand is 15,000 visits per month and capacity is 10,000
visits per month, utilization is 150 percent. The model must define how
overload affects waiting time, service quality, and health outcomes.

Infrastructure should be modeled as a lifecycle system: construction,
operation, maintenance, and renewal.

## 4.5. Social Model

The Social Model represents social conditions and access to
opportunities.

Possible variables include education access, healthcare access, public
safety, poverty, income inequality, housing affordability, social
mobility, community participation, and social cohesion.

If housing prices increase faster than household income, affordability
can decline. Workers may move farther from employment centers,
increasing travel time and transport demand. This can affect
productivity, family time, and quality of life.

## 4.6. Environmental Model

The Environmental Model represents environmental conditions, resource
availability, and ecological pressure.

Core variables include air and water quality, carbon emissions, energy
and water consumption, green-space coverage, biodiversity, waste
generation, urban heat, flood risk, and resource availability.

Urban development can increase impervious surfaces, reduce infiltration,
intensify heat exposure, and increase energy demand. Green
infrastructure, public transportation, retention systems, and permeable
surfaces can mitigate some of these effects.

Environmental effects should be spatially differentiated where possible.
A city-wide average can conceal severe local exposure.

## 4.7. Governance Model

The Governance Model represents institutions and policy mechanisms
through which the city is managed.

Possible elements include taxation, public budgets, land-use regulation,
planning permissions, public investment, service delivery, regulatory
enforcement, institutional capacity, transparency, and accountability.

Governance actions should affect the simulation through explicit
mechanisms. A property-tax change, for example, may affect public
revenue, development incentives, household costs, and land-use
decisions.

## 4.8. Cultural Model

The Cultural Model represents cultural identity, heritage, collective
practices, and continuity of place.

Possible variables include heritage assets, historic districts, public
cultural spaces, community traditions, arts and recreation, local
identity, and cultural participation.

A city can become wealthier while losing historic places, cultural
continuity, or community spaces. The model should make these trade-offs
visible.

# 5. World Dynamics Engine

The World Dynamics Engine coordinates domain models and calculates how
the city changes.

## 5.1. State transition function

$$ W_{t+1} = F(W_t, A_t, \Theta, X_t) $$

where $W_t$ is the current World State, $A_t$ is player action,
$\Theta$ is the set of model parameters and rules, $X_t$ is
external input, $F$ is the combined transition function, and $W_{t+1}$
is the resulting state.

The function should be decomposed into domain-specific transitions
rather than implemented as one monolithic calculation.

``` python
def simulate_demographics(state, parameters, actions):
    ...

def simulate_economy(state, parameters, actions):
    ...

def simulate_spatial(state, parameters, actions):
    ...

def simulate_infrastructure(state, parameters, actions):
    ...

def simulate_environment(state, parameters, actions):
    ...

def simulate_social(state, parameters, actions):
    ...

def simulate_governance(state, parameters, actions):
    ...
```

The orchestration layer manages dependencies, intermediate values,
validation, and the final state commit.

## 5.2. Dependencies

Domain models depend on one another:

-   Economic activity depends partly on population, labor supply,
    infrastructure, and accessibility.
-   Transport demand depends on the spatial distribution of residents
    and jobs.
-   Environmental pressure depends on industrial activity, energy use,
    transport, and land cover.
-   Public expenditure depends on policy, population, infrastructure
    condition, and service demand.

The engine should define a dependency graph and calculate models in a
controlled order. Where feedback requires iterative calculation, the
iteration method and convergence criteria should be explicit.

## 5.3. Causal relationships

Illustrative modeled relationships include:

  Cause                       Effect               Expected direction
  --------------------------- -------------------- ----------------------
  Industrial investment       Employment           Positive
  Employment opportunities    In-migration         Potentially positive
  Population growth           Housing demand       Positive
  Housing demand              Housing prices       Potentially positive
  Housing prices              Affordability        Negative
  Population and activity     Transport demand     Positive
  Congestion                  Travel time          Positive
  Congestion                  Productivity         Potentially negative
  Industrial output           Pollution            Potentially positive
  Education                   Labor productivity   Potentially positive
  Public transport capacity   Road congestion      Potentially negative

These are hypotheses or model assumptions until supported and calibrated
with suitable evidence. Their strength may depend on context, time,
geography, and other variables.

## 5.4. Feedback loops

System dynamics provides a useful framework for representing reinforcing
and balancing feedback.

A **reinforcing loop** may occur when investment creates employment,
attracts residents, increases demand, and encourages further investment.
Under suitable conditions, this can amplify growth.

A **balancing loop** may occur when population growth increases water
demand, creating shortages. Investment in water infrastructure can
increase supply and reduce the shortage.

A city model should represent both growth mechanisms and stabilizing
mechanisms. Continuous growth in every indicator is neither realistic
nor a suitable definition of urban success.

# 6. Temporal Simulation

Eudapolis should support simulation horizons of up to 100 years while
allowing different domains to update at different frequencies.

## 6.1. Time-step strategy

  -----------------------------------------------------------------------
  Frequency                           Potential applications
  ----------------------------------- -----------------------------------
  Monthly or quarterly                Budget flows, service demand,
                                      selected economic variables

  Annual                              Population, employment, land-use
                                      change, infrastructure state

  Event-driven                        Construction completion, disasters,
                                      policy changes, asset failures
  -----------------------------------------------------------------------

The correct time step depends on the behavior being represented. Annual
updates are not suitable for processes whose important dynamics occur
over hours or days unless those processes are intentionally aggregated.

## 6.2. Illustrative historical phases

  -----------------------------------------------------------------------
  Period                              Illustrative theme
  ----------------------------------- -----------------------------------
  Years 0--10                         Foundation: basic housing,
                                      services, and infrastructure

  Years 10--30                        Expansion: population growth,
                                      industrialization, and transport

  Years 30--50                        Transformation: economic
                                      restructuring and environmental
                                      pressure

  Years 50--75                        Adaptation: resilience, renewal,
                                      and institutional change

  Years 75--100                       Legacy: intergenerational outcomes
                                      and long-term sustainability
  -----------------------------------------------------------------------

These phases can organize learning content. They should not be
hard-coded as universal stages. Cities may follow different
trajectories, skip stages, or experience decline and recovery.

## 6.3. External events

External events can affect multiple domains simultaneously. Examples
include recession, pandemic, migration wave, flood, drought, heatwave,
energy crisis, technological breakthrough, political change, and natural
disaster.

A drought may reduce water availability, affect production, increase
costs, influence food prices, place pressure on public budgets, and
alter migration patterns.

Events should be structured inputs with duration, intensity, geographic
scope, and affected domains rather than isolated random score changes.

# 7. Spatial World Model

## 7.1. Spatial hierarchy

``` text
World
  `-- Region
       `-- City
            `-- District
                 `-- Zone
                      `-- Parcel
                           `-- Building
```

-   **Region:** climate, terrain, regional economy, and inter-city
    relationships.
-   **City:** population, economy, budget, and policy.
-   **District:** local density, services, and infrastructure.
-   **Zone:** permitted or intended land uses.
-   **Parcel:** land attributes and development constraints.
-   **Building:** capacity, function, resource demand, and operational
    effects.

## 7.2. Building semantics

A building should not be only a rendered object. It should be a
simulation entity with defined inputs, outputs, capacities, costs, and
impacts.

``` json
{
  "building_id": "industrial_001",
  "category": "industry_logistics",
  "location": {
    "district_id": "district_001",
    "parcel_id": "parcel_012"
  },
  "capacity": {
    "jobs": 500,
    "production": 10000
  },
  "demand": {
    "water": 1200,
    "energy": 2500,
    "transport": 800
  },
  "impact": {
    "pollution": 65,
    "traffic": 40
  },
  "financial": {
    "construction_cost": 1000000,
    "maintenance_cost": 50000
  }
}
```

These values are illustrative. A production schema must define units,
time periods, capacity utilization, and the meaning of every impact
score.

When a player places a building, the simulation should validate the
parcel and land-use rules, check spatial and environmental constraints,
check utility capacity, calculate costs, add capacity and demand to
relevant systems, calculate cross-domain effects, and record the action
and resulting state changes.

# 8. Planning and What-if Simulation

The Planning Engine uses the World Model to evaluate alternative actions
before they are committed to the player's city.

## 8.1. Scenario evaluation

Suppose the player can choose among three interventions:

-   **Scenario A:** establish an industrial district.
-   **Scenario B:** develop a residential district.
-   **Scenario C:** invest in public transportation.

The Planning Engine creates isolated copies of the current World State,
applies each action, and simulates each scenario over a selected
horizon.

  -----------------------------------------------------------------------
  Scenario                Potential benefit       Potential trade-off
  ----------------------- ----------------------- -----------------------
  Industrial district     Employment and          Pollution and freight
                          production              demand

  Residential district    Housing capacity        Additional service and
                                                  transport demand

  Public transportation   Accessibility and       Capital and operating
                          congestion relief       cost
  -----------------------------------------------------------------------

Scenario results must be calculated by the simulation, not invented by
the language model.

## 8.2. Objective function

A simplified objective function is:

$$ J(a) = w_1 W_b + w_2 W_e + w_3 H - w_4 R - w_5 C $$

where $W_b$ is Wellbeing, $W_e$ is Wealth, $H$ is Happiness, $R$ is risk
or adverse impact, $C$ is cost, and $w_i$ are objective weights.

The metrics must be normalized, defined, and tested before combination.
A single weighted score can conceal trade-offs. Planning should also
enforce constraints such as minimum environmental quality, fiscal
sustainability, safety, and equitable access to essential services.
Multi-objective comparison or Pareto analysis may be more informative
than a single ranking.

## 8.3. Model-predictive planning

Model-Predictive Control (MPC) offers a useful planning pattern:

1.  Read the current state.
2.  Predict outcomes over a finite planning horizon.
3.  Evaluate candidate action sequences.
4.  Select an acceptable sequence.
5.  Commit only the first action.
6.  Observe the new state.
7.  Re-plan using updated information.

MPC is a planning and control method that uses a model. It is not a
replacement for the entire simulation engine. Its performance depends on
model quality, objectives, constraints, and computational budget.

# 9. Calibration, Validation, and Learning

A simulation should not be treated as credible merely because its
outputs look plausible. Its assumptions and behavior need to be tested.

## 9.1. Data sources

  -----------------------------------------------------------------------
  Source                              Role
  ----------------------------------- -----------------------------------
  Historical city data                Estimate parameters and compare
                                      model behavior with observed
                                      trajectories

  Scientific research                 Inform mechanisms, ranges, and
                                      model structure

  Explicit simulation rules           Define educational abstractions and
                                      game constraints

  Simulation outcomes                 Support testing, sensitivity
                                      analysis, and controlled refinement
  -----------------------------------------------------------------------

Relevant research domains include urban economics, demography,
transportation engineering, environmental science, land-use planning,
public health, and system dynamics.

Potential case-study cities include Singapore, Seoul, Tokyo, Los
Angeles, and Rotterdam. They should be treated as distinct contexts, not
interchangeable templates.

## 9.2. Calibration

Calibration adjusts model parameters so that the model reproduces
selected observed patterns or reference behaviors.

Examples include population growth, migration response to employment,
housing supply response to demand, infrastructure degradation, transport
demand, energy use, and water consumption.

Calibration should record the data source, period, geographic scope,
parameter range, and uncertainty.

## 9.3. Validation

Validation should include:

-   Historical back-testing where data are available.
-   Conservation and accounting checks.
-   Boundary and constraint checks.
-   Sensitivity analysis.
-   Extreme-condition tests.
-   Cross-domain consistency checks.
-   Reproducibility tests.

For example, a model should not allow water consumption to exceed
available supply without representing shortages, restrictions, or
another explicit mechanism.

## 9.4. AI-assisted calibration

AI agents may identify suspicious outputs and propose parameter changes.
Updates should follow a controlled process: record the proposal,
identify supporting evidence or hypotheses, run benchmark scenarios,
compare performance, approve or reject the change, and version the
updated parameters.

AI should not silently modify authoritative simulation rules.

# 10. Database and Data Architecture

The current backend uses SQLAlchemy ORM models and creates their tables
at application startup. `DATABASE_URL` configures the database and
defaults to PostgreSQL. Flexible state and result documents are stored
in JSON columns, with PostgreSQL JSONB variants on selected fields.
City maps currently store latitude and longitude as scalar values; the
backend does not define PostGIS geometry columns.

## 10.1. Implemented and proposed tables

### Tables currently implemented

| Table | Current persisted data |
| --- | --- |
| `edp_city_maps` | City identity, scalar geographic coordinates, initial demographic, economic, service, environmental, social, and governance values, plus map metadata. |
| `edp_city_map_progress` | A profile's saved state and revision for an individual city map. |
| `edp_user_profiles` | User and authentication profile data, the saved game-state JSON document, and its revision. |
| `edp_game_state_archives` | Archived game-state JSON for a profile, with optional city-map association, source, and creation time. |
| `edp_simulation_runs` | Simulation input and result JSON, profile, optional city map, rule ID and version, and creation time. |
| `edp_simulation_rules` | Named, versioned rule configuration, including engine type, hyperparameters, agent configuration, and references to weather, economics, and demographics data. |
| `edp_weather_data` | Weather and hazard scenarios, severity, duration, recovery, indicator impacts, and metadata. |
| `edp_economics_data` | Named economics data entries, including recession severity and metadata. |
| `edp_demographics_data` | Named demographic data entries, including growth-per-decade, people-per-home, and metadata. |
| `edp_buildings` | Building definitions and their impact scores, language data, metadata, activity log, and history; this is not a table of placed city-building instances. |
| `edp_lessons` | Localized lesson content, answer keys, impact scores, publication status, and authoring metadata. |
| `edp_user_sessions` | Hashed session and CSRF tokens, profile association, expiration, and metadata. |

### Proposed logical simulation tables

The following proposed inventory is retained as a target design. The
status column distinguishes tables already present from proposed
entities that currently have no dedicated table:

| Proposed table | Responsibility | Current status |
| --- | --- | --- |
| `edp_world_state` | Current or indexed world-state records | No dedicated table. Current state is stored in `edp_user_profiles.game_state` and `edp_city_map_progress.state` JSON fields. |
| `edp_simulation_run` | Simulation execution metadata | Implemented as `edp_simulation_runs` (plural); input and result are JSON fields. |
| `edp_simulation_snapshot` | State snapshots over time | No run-linked snapshot table. `edp_game_state_archives` archives profile/map state, but is not a simulation timeline. |
| `edp_simulation_rules` | Rule definitions and versions | Implemented as `edp_simulation_rules`. |
| `edp_simulation_parameters` | Model parameters and versions | No separate table; hyperparameters are stored on `edp_simulation_rules`. |
| `edp_simulation_events` | External events | No dedicated event table. `edp_weather_data` stores weather/hazard scenarios, not a timeline of events. |
| `edp_simulation_actions` | Player actions and interventions | No dedicated table; actions are not persisted as ordered run records. |
| `edp_causal_relationships` | Documented model relationships | No dedicated table. |
| `edp_demographics_data` | Demographic state and inputs | Implemented as `edp_demographics_data` for named demographic data entries; it is not a demographic history table. |
| `edp_economics_data` | Economic state and inputs | Implemented as `edp_economics_data` for named economics data entries; it is not an economic history table. |
| `edp_weather_data` | Weather and climate inputs | Implemented as `edp_weather_data` for weather/hazard scenarios and modeled impacts. |
| `edp_infrastructure_state` | Infrastructure capacity and condition | No dedicated table; some initial service values are stored on `edp_city_maps`, with player state stored as JSON. |
| `edp_environment_state` | Environmental state | No dedicated table; initial environmental values are stored on `edp_city_maps`, with player state stored as JSON. |
| `edp_social_state` | Social indicators | No dedicated table; initial social values are stored on `edp_city_maps`, with player state stored as JSON. |
| `edp_governance_state` | Governance and public finance | No dedicated table; initial governance values are stored on `edp_city_maps`, with player state stored as JSON. |
| `edp_spatial_entities` | Spatial objects and geographic hierarchy | No dedicated table or PostGIS geometry columns; `edp_city_maps` stores scalar coordinates and area. |
| `edp_building_instances` | Constructed simulation buildings | No instances table. `edp_buildings` stores building definitions; placements are part of saved game-state JSON. |
| `edp_scenario_results` | Alternative scenario outputs | No separate table; `edp_simulation_runs.result` stores a run result as JSON. |
| `edp_simulation_metrics` | Derived indicators and scores | No dedicated table; metrics may be included in run-result JSON. |

This proposed list is a logical table inventory, not a final normalized
schema. Implementation must define keys, indexes, partitioning,
retention, and ownership for each domain. The current schema is not the
complete normalized world-simulation design; some state and simulation
input or output is stored in JSON fields instead of dedicated tables.

## 10.2. Snapshot and replay

A simulation run should preserve enough information to reproduce its
results:

-   Initial World State identifier and version.
-   Ordered actions and external events.
-   Simulation rule version.
-   Parameter version.
-   Software or model version.
-   Random seed.
-   Time-step configuration.
-   Output snapshot identifiers.

A conceptual run:

``` text
simulation_run_001
  |-- Year 2000: World State v1
  |-- Year 2001: World State v2
  |-- Year 2002: World State v3
  |-- ...
  `-- Year 2100: World State v101
```

This enables replay, comparison, debugging, and historical analysis.
Scenario branches should be isolated from the committed player state.

# 11. Simulation Execution Workflow

A simulation cycle should follow a controlled process.

``` mermaid
flowchart TD
    A["Player Action or External Event"] --> B["Action Validator"]
    B --> C["Load World State"]
    C --> D["World Dynamics Engine"]
    D --> E["Demographic Model"]
    D --> F["Economic Model"]
    D --> G["Spatial Model"]
    D --> H["Infrastructure Model"]
    D --> I["Environmental Model"]
    D --> J["Social and Governance Models"]
    E --> K["State Aggregation"]
    F --> K
    G --> K
    H --> K
    I --> K
    J --> K
    K --> L["Constraint Validation"]
    L --> M["Calculate Civilization Metrics"]
    M --> N["Persist World Snapshot"]
    N --> O["Publish Simulation Events"]
    O --> P["PlayCanvas Visualization"]
    O --> Q["AI Agent Analysis"]
```

Domain models should not independently commit partial updates to the
authoritative database. A safer workflow is:

1.  Read a consistent input snapshot.
2.  Calculate intermediate domain results.
3.  Resolve dependencies and feedback.
4.  Assemble the next World State.
5.  Validate constraints and invariants.
6.  Persist the new snapshot atomically.
7.  Publish events for visualization and analysis.

# 12. AI Agent Layer

The AI Agent Layer should use the World Model and simulation results as
evidence. It should not replace the deterministic simulation core.

## 12.1. Agent responsibilities

  -----------------------------------------------------------------------
  Agent                               Responsibility
  ----------------------------------- -----------------------------------
  City Analyst                        Analyze current state and
                                      historical trends

  Urban Planner                       Propose land-use and infrastructure
                                      interventions

  Economic Analyst                    Analyze employment, productivity,
                                      income, and public finance

  Environmental Analyst               Evaluate environmental pressures
                                      and resilience

  Policy Advisor                      Compare policy options and
                                      trade-offs

  Civilization Historian              Explain historical patterns and
                                      long-term change

  Simulation Critic                   Identify prediction errors,
                                      inconsistencies, and model
                                      limitations
  -----------------------------------------------------------------------

These roles may be implemented as separate agents, specialized tools, or
workflows within LangGraph. A separate agent is not required for every
responsibility.

## 12.2. Example analytical workflow

Player question: "Why has my city become wealthier while residents are
less happy?"

The AI workflow should:

1.  Read the current World State.
2.  Retrieve historical snapshots.
3.  Compare income, housing costs, travel time, pollution, service
    access, and other relevant indicators.
4.  Identify plausible contributing mechanisms.
5.  Distinguish measured simulation relationships from assumptions.
6.  Propose candidate interventions.
7.  Submit interventions to the Planning Engine.
8.  Present scenario results and trade-offs.

The answer should distinguish correlation, modeled causal mechanisms,
and assumptions. It should not claim causal certainty merely because two
indicators changed together.

# 13. From City Simulation to Civilization Simulation

The architecture can expand through three levels.

## 13.1. Level 1: City Simulation

Focus on population, economy, housing, transportation, infrastructure,
environment, and public services. This level establishes the core urban
system.

## 13.2. Level 2: Civilization Simulation

Add culture, institutions, technology, education, trade, migration
between cities, political organization, conflict and cooperation,
heritage, and collective identity.

## 13.3. Level 3: Historical World Simulation

Add multiple civilizations and cities, regional networks, historical
technological change, climate transitions, geopolitical relationships,
trade routes, migration, and cultural exchange.

Historical what-if scenarios can let players change selected initial
conditions and explore alternative trajectories. Such outputs should be
presented as counterfactual simulations, not claims about what certainly
would have happened.

# 14. Implementation Roadmap

Implementation should be incremental. Building every domain at once
would create a large system before its core assumptions and cross-domain
behavior have been validated.

  -----------------------------------------------------------------------
  Phase                   Scope                   Deliverable
  ----------------------- ----------------------- -----------------------
  1                       World State and         Reproducible state
                          Simulation Core         transitions

  2                       Demographics and        Population and economic
                          Economy                 dynamics

  3                       Spatial Model and       Location-aware urban
                          Buildings               simulation

  4                       Infrastructure and      Capacity, demand, and
                          Environment             environmental dynamics

  5                       Social and Governance   Broader civilization
                          Models                  indicators

  6                       Planning and What-if    Isolated scenario
                          Simulation              evaluation

  7                       AI Agent Layer          Analysis, explanation,
                                                  and recommendations

  8                       Historical Civilization Multi-city and
                          Simulation              historical scenarios
  -----------------------------------------------------------------------

## 14.1. Recommended MVP

The first MVP should validate cross-domain simulation rather than
maximize the number of indicators.

**Domain models:**

1.  Demographics.
2.  Economy.
3.  Spatial.
4.  Infrastructure.
5.  Environment.

**Initial building categories:**

1.  Housing.
2.  Industry.
3.  Local business.
4.  Road and transport.
5.  Green space.
6.  Healthcare.

**Core capabilities:**

-   Annual simulation steps.
-   Configurable horizon up to 100 years.
-   External events.
-   Versioned World State snapshots.
-   Three or more alternative what-if scenarios.
-   Replay and comparison.
-   Wellbeing, Wealth, and Happiness indicators.

The MVP should demonstrate that a building or policy decision can
produce traceable effects across multiple domains over time.

# 15. Technical Stack Recommendation

  -----------------------------------------------------------------------
  Layer                   Technology              Responsibility
  ----------------------- ----------------------- -----------------------
  Relational data         PostgreSQL              Authoritative
                                                  simulation records

  Spatial data            PostGIS                 Geometry, proximity,
                                                  and spatial queries

  Flexible metadata       JSONB                   Configurable domain
                                                  metadata

  Simulation computation  Python                  Domain models and state
                                                  transitions

  Data processing         Polars                  Efficient tabular and
                                                  batch computation

  Orchestration           Dagster                 Scheduled and batch
                                                  simulation workflows

  AI orchestration        LangGraph               Agent workflows and
                                                  tool coordination

  3D rendering            PlayCanvas              Interactive city
                                                  visualization
  -----------------------------------------------------------------------

The stack should be used according to workload. Dagster is useful for
orchestration and repeatable data workflows, but the interactive
simulation loop may require a dedicated application service. Polars is
suitable for many tabular computations, while spatial operations may
require PostGIS or specialized geospatial libraries.

# 16. Research and Engineering Risks

## 16.1. False precision

A simulation may produce detailed numerical outputs without sufficient
evidence to justify that precision. Each metric should document
assumptions, units, and uncertainty.

## 16.2. Oversimplified causal relationships

A relationship plausible in one city may not apply in another.
Parameters and mechanisms should be context-sensitive where evidence
supports that distinction.

## 16.3. Model complexity

More variables do not automatically improve a simulation. Complexity
should be justified by learning objectives, available evidence, and
measurable improvements in model behavior.

## 16.4. Temporal and spatial resolution

Annual city-level averages may hide local congestion, seasonal flooding,
or service-access problems. The architecture should allow more detailed
models where the educational purpose requires them.

## 16.5. Computational cost

Running many 100-year scenarios can become expensive. The Planning
Engine should support scenario limits, caching, parallel execution,
reduced-order models where appropriate, and explicit computational
budgets.

## 16.6. AI-generated explanations

An AI agent may produce a persuasive explanation that is not supported
by the simulation. Explanations should be grounded in recorded state
changes, model outputs, and documented assumptions.

# 17. Evaluation Framework

The World Model should be evaluated on more than whether its outputs
look realistic.

  -----------------------------------------------------------------------
  Dimension                           Evaluation question
  ----------------------------------- -----------------------------------
  Reproducibility                     Can the same run be reproduced from
                                      the same inputs?

  Internal consistency                Do state transitions preserve
                                      defined constraints?

  Cross-domain coherence              Do related systems respond
                                      consistently?

  Spatial validity                    Do location and accessibility
                                      affect outcomes appropriately?

  Temporal behavior                   Are delays, accumulation, and
                                      degradation represented?

  Calibration                         Does the model reproduce selected
                                      reference patterns?

  Sensitivity                         Do outputs respond plausibly to
                                      parameter changes?

  Explainability                      Can important changes be traced to
                                      model mechanisms?

  Educational value                   Does the simulation help players
                                      understand trade-offs?
  -----------------------------------------------------------------------

A benchmark suite should include ordinary conditions, rapid growth,
economic contraction, infrastructure overload, environmental shocks, and
recovery scenarios.

# 18. Conclusion

Eudapolis should treat the World Model as the foundation of its
Civilization Learning Engine.

The goal is not simply to generate a visually convincing city or
calculate disconnected scores. It is to represent an interconnected
system in which geography, population, economy, infrastructure, society,
environment, governance, and culture influence one another over time.

The recommended architecture separates five responsibilities:

1.  **World Model:** represents the structure and state of the world.
2.  **Simulation Engine:** calculates how the world changes.
3.  **Planning Engine:** explores alternative actions and possible
    futures.
4.  **AI Agent Layer:** analyzes, explains, teaches, and recommends.
5.  **World Rendering Engine:** makes the simulation visible and
    interactive.

The first implementation should be a deterministic, modular, spatially
aware city simulation. Once its domain models, causal assumptions, and
validation processes are reliable, Eudapolis can expand toward
multi-city and historical civilization simulation.

> **If we change the world today, what kind of civilization will we
> create tomorrow?**

This question should guide both the technical architecture and the
educational experience of Eudapolis.

# Appendix A. Engineering Checklist

-   [ ] Define the World State schema and units.
-   [ ] Separate state variables, parameters, actions, and external
    inputs.
-   [ ] Define domain-model interfaces.
-   [ ] Document cross-domain dependencies.
-   [ ] Define state-transition ordering.
-   [ ] Define feedback and iterative calculation rules.
-   [ ] Implement deterministic simulation and seeded randomness.
-   [ ] Implement snapshot persistence and replay.
-   [ ] Add spatial entities and building semantics.
-   [ ] Define model constraints and invariants.
-   [ ] Implement scenario isolation.
-   [ ] Version rules, parameters, and software.
-   [ ] Build calibration and benchmark scenarios.
-   [ ] Ground AI explanations in simulation evidence.
-   [ ] Measure educational outcomes.

# Appendix B. Terminology

  -----------------------------------------------------------------------
  Term                                Definition
  ----------------------------------- -----------------------------------
  World Model                         Structured representation of
                                      entities, states, relationships,
                                      and constraints

  World State                         Values describing the simulated
                                      world at a given time

  State Transition                    Calculation producing a new state
                                      from a prior state and inputs

  Parameter                           Value controlling model behavior

  Action                              Intervention applied to the
                                      simulated world

  External Event                      Input originating outside the
                                      player's direct control

  Causal Relationship                 Modeled mechanism connecting a
                                      cause and an effect

  Feedback Loop                       Circular chain of effects that
                                      reinforces or counteracts change

  System Dynamics                     Modeling approach for stocks,
                                      flows, feedback, and delays

  MPC                                 Model-Predictive Control; planning
                                      through repeated prediction and
                                      re-optimization

  Scenario                            Isolated simulation branch with
                                      specified assumptions and actions

  Calibration                         Estimating model parameters using
                                      reference data

  Validation                          Testing whether a model is
                                      sufficiently credible for its
                                      intended purpose

  Digital Twin                        Digital representation of a
                                      real-world system, often connected
                                      to observed data; not every
                                      simulation is a digital twin
  -----------------------------------------------------------------------

# References and Further Reading

The following works are foundational starting points for the methods
discussed. They are not evidence that the proposed Eudapolis
architecture has already been empirically validated.

1.  Forrester, J. W. (1969). *Urban Dynamics*. MIT Press.
2.  Sterman, J. D. (2000). *Business Dynamics: Systems Thinking and
    Modeling for a Complex World*. Irwin/McGraw-Hill.
3.  Meadows, D. H. (2008). *Thinking in Systems: A Primer*. Chelsea
    Green Publishing.
4.  Batty, M. (2013). *The New Science of Cities*. MIT Press.
5.  Goodchild, M. F. (2007). Citizens as sensors: The world of
    volunteered geography. *GeoJournal*, 69, 211--221.
6.  Macal, C. M., & North, M. J. (2010). Tutorial on agent-based
    modelling and simulation. *Journal of Simulation*, 4, 151--162.
7.  Camacho, E. F., & Alba, C. B. (2013). *Model Predictive Control*
    (2nd ed.). Springer.
8.  Simon, H. A. (1962). The architecture of complexity. *Proceedings of
    the American Philosophical Society*, 106(6), 467--482.
