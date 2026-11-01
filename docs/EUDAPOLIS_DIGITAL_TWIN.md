# EUDAPOLIS — DIGITAL CITY TWIN
## From City Simulation to Urban Intelligence & Civilization Simulation

**Tagline:** Xây dựng Thành phố. Kiến tạo Văn minh.

**Vision:** A platform to model cities, simulate futures, and explore better ways to build civilization.

---

# 1. Executive Vision

Eudapolis aims to evolve from an educational city-building simulation game into a **Data-Driven Digital City Twin Platform**.

The platform will combine real-world geospatial data, urban intelligence, simulation engines, machine learning, and AI agents to model cities, simulate different development scenarios, and evaluate their long-term impacts.

Rather than simply creating a 3D replica of a city, Eudapolis will provide a digital environment where users can understand urban systems, experiment with planning decisions, and explore possible futures.

The ultimate goal is to help people understand how cities and civilizations evolve over time.

## Core Mission

- Understand how cities and urban systems work.
- Model real-world cities using geospatial and temporal data.
- Simulate economic, demographic, environmental, and infrastructure dynamics.
- Evaluate the consequences of urban planning decisions.
- Use AI to discover better development strategies.
- Explore sustainable futures across multiple generations.

---

# 2. Product Evolution

Eudapolis will evolve through three development levels.

## Level 1 — City Building Simulator

**Current Product**

An educational city-building simulation game where players design, develop, and manage a city over a 100-year period.

Key capabilities:

- City building and urban planning.
- Building placement and land allocation.
- Economic simulation.
- Demographic simulation.
- Weather and climate simulation.
- Wealth, Wellbeing, and Happiness evaluation.
- Scenario-based gameplay.

## Level 2 — Data-Driven Digital City

Transform the simulation environment into a geospatially aware digital city.

Key capabilities:

- Real-world geographical data integration.
- OpenStreetMap integration.
- GIS and spatial data management.
- Real-world buildings, roads, and land-use mapping.
- Population and economic data integration.
- Environmental and climate data integration.
- Spatial analytics and visualization.
- Historical city data analysis.

## Level 3 — Intelligent Digital City Twin

Develop an intelligent urban simulation and decision-support platform.

Key capabilities:

- Real-time and historical data synchronization.
- AI-powered urban analytics.
- Predictive machine learning models.
- AI urban planning agents.
- What-if scenario simulation.
- Urban development optimization.
- Climate resilience assessment.
- Long-term civilization simulation.
- Explainable AI recommendations.

---

# 3. System Architecture

Eudapolis will use a layered architecture to separate visualization, intelligence, simulation, digital twin state management, and data integration.

## 3.1 Experience Layer

Provides interactive interfaces for users.

Components:

- 3D Digital City.
- GIS Map.
- Urban Analytics Dashboard.
- Scenario Studio.
- AI Urban Planner Interface.
- Simulation Visualization.

## 3.2 Intelligence Layer

Provides AI-powered analysis and decision support.

Components:

- AI Agents.
- Predictive ML Models.
- Urban Optimization.
- Scenario Evaluation.
- Decision Support.
- Explainable Recommendations.

## 3.3 Simulation Layer

Models the dynamic behavior and interactions of urban systems.

Components:

- Urban Dynamics Engine.
- Economic Simulation.
- Demographic Simulation.
- Climate Simulation.
- Environmental Simulation.
- Infrastructure Simulation.
- Transportation Simulation.
- Social Wellbeing Simulation.

## 3.4 Digital Twin Layer

Maintains the digital representation and state of the city.

Components:

- City Objects.
- Buildings and Infrastructure.
- Spatial Relationships.
- Digital Twin States.
- Historical States.
- Temporal Data.
- Object Identity Management.

## 3.5 Data Integration Layer

Collects, transforms, and standardizes external data.

Components:

- Data Ingestion APIs.
- ETL Pipelines.
- IoT Data Integration.
- GIS Data Integration.
- Satellite Data Integration.
- Open Data Integration.
- Data Quality Management.

## 3.6 Real-World Data Sources

Potential data sources:

- Weather and climate.
- Census and population.
- Economic indicators.
- Road networks.
- Buildings and land use.
- Transportation.
- Environmental monitoring.
- Water resources.
- Public infrastructure.
- Satellite imagery.

---

# 4. Urban Intelligence Domains

Eudapolis should organize urban intelligence into independent but interconnected domains.

| Domain | Key Data and Indicators |
|---|---|
| Geography | GIS, elevation, terrain, land parcels, spatial boundaries |
| Demographics | Population, migration, age distribution, household size |
| Economics | GDP, employment, income, productivity, cost of living |
| Climate | Temperature anomalies, rainfall, flood probability, drought index |
| Environment | PM2.5, air quality, groundwater, green-space ratio, biodiversity |
| Water | Water supply, consumption, drainage, water quality |
| Infrastructure | Roads, electricity, water supply, sewage, public facilities |
| Mobility | Traffic density, transportation capacity, accessibility |
| Society | Education, healthcare, safety, public services, wellbeing |

All domains should share consistent spatial references, object identifiers, timestamps, and data provenance.

This enables cross-domain analysis and integrated urban simulation.

---

# 5. Simulation Engine

The Simulation Engine is the core computational component of Eudapolis.

It must model the interactions between urban systems rather than treating each indicator as an independent variable.

## 5.1 Simulation Model Categories

### Rule-Based Models

Represent deterministic rules and constraints.

Examples:

- Building density restrictions.
- Land-use regulations.
- Infrastructure capacity.
- Resource consumption.
- Zoning constraints.

### System Dynamics Models

Represent stocks, flows, feedback loops, and long-term system behavior.

Examples:

- Population growth.
- Migration.
- Capital accumulation.
- Employment dynamics.
- Resource consumption.
- Urban expansion.

### Machine Learning Models

Learn patterns from historical and observed data.

Examples:

- Population estimation.
- Economic forecasting.
- Traffic prediction.
- Flood-risk estimation.
- Energy demand prediction.
- Environmental anomaly detection.

### Optimization Models

Find better decisions under multiple constraints.

Examples:

- Land allocation optimization.
- Infrastructure investment.
- Public facility placement.
- Transportation planning.
- Resource allocation.
- Sustainability optimization.

**Design principle:** Machine Learning should complement, not replace, the core simulation engine. Critical simulation rules should remain interpretable, testable, and controllable.

## 5.2 Example: Urban Expansion Scenario

Scenario: Build a new residential district.

Expected simulation dependencies:

1. Increase residential land allocation.
2. Estimate population growth based on housing capacity and attractiveness.
3. Increase transportation demand.
4. Increase demand for schools and healthcare.
5. Increase electricity and water consumption.
6. Evaluate urban heat and green-space changes.
7. Estimate changes in flood risk based on land-surface characteristics.
8. Calculate infrastructure investment requirements.
9. Evaluate impacts on economic growth and public wellbeing.

The engine should evaluate these interactions over time and across spatial boundaries.

---

# 6. Digital City Twin Data Architecture

The database should distinguish real-world observations, estimated states, and simulated states.

These three categories must never be mixed.

## 6.1 State Management

| State Type | Description |
|---|---|
| Observed State | Data measured or directly observed from the real world |
| Estimated State | Data inferred or estimated from available observations |
| Simulated State | Data generated by simulation scenarios |

Every state should retain:

- City identifier.
- Spatial object identifier.
- Timestamp.
- Data source.
- State type.
- Model version.
- Confidence or uncertainty metadata.
- Scenario identifier when applicable.

## 6.2 Proposed Database Tables

### City and Geospatial Data

| Table | Purpose |
|---|---|
| `edp_cities` | City information and geographic boundaries |
| `edp_city_zones` | Urban districts and planning zones |
| `edp_city_objects` | Buildings, roads, bridges, parks, and facilities |
| `edp_geo_features` | Geometries and spatial attributes |

### Urban Domain Data

| Table | Purpose |
|---|---|
| `edp_weather_data` | Weather and climate observations |
| `edp_economics_data` | Economic indicators |
| `edp_demographics_data` | Demographic indicators |
| `edp_environment_data` | Environmental indicators |
| `edp_infrastructure_data` | Infrastructure information |
| `edp_mobility_data` | Transportation and mobility data |

### Digital Twin Management

| Table | Purpose |
|---|---|
| `edp_twin_states` | Digital Twin states over time |
| `edp_twin_objects` | Digital Twin object registry |
| `edp_twin_observations` | Real-world observations |
| `edp_twin_estimates` | Estimated urban states |

### Simulation Management

| Table | Purpose |
|---|---|
| `edp_simulation_scenarios` | Simulation scenarios |
| `edp_simulation_runs` | Simulation execution history |
| `edp_simulation_rules` | Simulation rules and hyperparameters |
| `edp_simulation_results` | Simulation outputs |
| `edp_simulation_metrics` | Evaluation metrics |

### AI Agent Management

| Table | Purpose |
|---|---|
| `edp_ai_agents` | AI Agent registry |
| `edp_agent_models` | ML and AI model registry |
| `edp_agent_executions` | Agent execution history |
| `edp_agent_recommendations` | AI-generated recommendations |

---

# 7. Technology Stack

The platform should adopt an open, modular, and scalable architecture.

| Component | Recommended Technology | Responsibility |
|---|---|---|
| 3D Digital City | PlayCanvas / CesiumJS | 3D visualization |
| GIS Visualization | MapLibre GL JS | Geospatial visualization |
| Geospatial Database | PostgreSQL + PostGIS | Spatial data management |
| Time-Series Database | TimescaleDB | Historical and sensor data |
| Backend | FastAPI | APIs and application services |
| Data Lake | MinIO / Amazon S3 | Raw and processed data |
| Data Processing | Dagster + Polars | ETL and data pipelines |
| Simulation | Python + NumPy | Urban simulation |
| Machine Learning | Scikit-learn, XGBoost, PyTorch | Predictive models |
| AI Agents | LangGraph + OpenAI | AI orchestration and decision support |
| Geospatial Formats | GeoJSON, GeoParquet, 3D Tiles | Spatial data exchange |
| Visualization | Apache Superset | Analytical dashboards |

### Technology Design Principles

1. Use PostgreSQL + PostGIS as the primary geospatial database.
2. Keep simulation logic independent from frontend visualization.
3. Separate real-world data from simulation outputs.
4. Use asynchronous processing for large simulation workloads.
5. Use Dagster for data pipeline orchestration.
6. Maintain versioning for models, rules, and scenarios.
7. Design AI Agents as modular and extensible components.
8. Support multi-city and multi-tenant architecture.

PlayCanvas can continue supporting the educational game experience, while CesiumJS can provide a geospatially accurate Digital Twin interface.

---

# 8. Core Product Features

## 8.1 Urban Intelligence Map

Visualize urban indicators across geographical areas.

Features:

- Population density.
- Economic distribution.
- Temperature and climate.
- Flood risk.
- Green-space coverage.
- Infrastructure accessibility.
- Environmental quality.

## 8.2 What-if Scenario Studio

Allow users to experiment with alternative urban development scenarios.

Example questions:

- What happens if a new highway is constructed?
- What happens if green-space coverage increases by 20%?
- What happens if population grows by 30%?
- What happens if the city experiences prolonged drought?
- What happens if public transportation investment doubles?

Users should be able to compare scenarios against a baseline.

## 8.3 AI Urban Planner

AI Agents analyze urban conditions and recommend possible development strategies.

Capabilities:

- Identify urban problems.
- Analyze domain relationships.
- Generate planning recommendations.
- Evaluate trade-offs.
- Explain simulation outcomes.
- Compare alternative strategies.

AI recommendations must be supported by relevant data, model outputs, and clearly stated assumptions.

## 8.4 Century Simulation

Simulate urban development across multiple time horizons:

- 10 years.
- 25 years.
- 50 years.
- 100 years.

Evaluate economic, demographic, environmental, infrastructure, and social outcomes.

Long-term outputs should be presented as scenarios with uncertainty ranges, not deterministic forecasts.

## 8.5 Urban Sustainability Score

Evaluate city performance through multiple dimensions.

Core indicators:

- Wealth.
- Wellbeing.
- Happiness.
- Resilience.
- Sustainability.

Avoid optimizing a single indicator at the expense of other dimensions.

---

# 9. AI Agent Architecture

AI Agents should be designed as independent modules that interact with the Simulation Engine and Digital Twin data.

Proposed Agent types:

| Agent | Responsibility |
|---|---|
| Urban Planning Agent | Analyze land use and urban development |
| Economic Agent | Evaluate economic growth and employment |
| Demographic Agent | Analyze population and migration |
| Climate Agent | Evaluate climate risks and adaptation |
| Environment Agent | Analyze environmental conditions |
| Infrastructure Agent | Evaluate infrastructure capacity |
| Mobility Agent | Analyze transportation and accessibility |
| Sustainability Agent | Evaluate long-term sustainability |
| Optimization Agent | Recommend resource allocation |
| Scenario Evaluation Agent | Compare alternative scenarios |

Each Agent should define:

- Agent identity and version.
- Input data schema.
- Output data schema.
- Model configuration.
- Execution strategy.
- Evaluation metrics.
- Dependencies.
- Execution history.

The platform should support both deterministic agents and ML-based agents.

---

# 10. Development Roadmap

The implementation should be incremental to preserve the existing Eudapolis game engine.

## Phase 1 — Geospatial Foundation

Priority: High.

- Integrate PostgreSQL + PostGIS.
- Integrate OpenStreetMap.
- Import buildings, roads, and land-use data.
- Implement GIS visualization.
- Link game objects with geographical objects.
- Establish spatial reference standards.

**Deliverable:** A geospatially enabled Eudapolis city.

## Phase 2 — Digital Twin Data Platform

- Develop data ingestion APIs.
- Integrate historical urban datasets.
- Implement real-world observation management.
- Implement Digital Twin state management.
- Establish data quality and provenance.
- Integrate external data sources.

**Deliverable:** A data-driven Digital City Twin.

## Phase 3 — Urban Simulation Engine

- Develop economic simulation.
- Develop demographic simulation.
- Develop climate and environmental simulation.
- Develop infrastructure simulation.
- Implement scenario management.
- Implement baseline comparison.
- Introduce uncertainty analysis.

**Deliverable:** A multi-domain urban simulation platform.

## Phase 4 — AI Urban Intelligence

- Develop AI Urban Planner.
- Integrate predictive ML models.
- Implement AI Agent orchestration.
- Develop optimization agents.
- Implement scenario evaluation.
- Introduce explainable recommendations.

**Deliverable:** An AI-powered urban intelligence platform.

## Phase 5 — Operational Digital Twin

- Integrate IoT sensors.
- Implement streaming data ingestion.
- Synchronize real-world city states.
- Implement model calibration.
- Introduce continuous monitoring.
- Support operational decision workflows.

**Deliverable:** An operational Digital City Twin.

---

# 11. Product Strategy

Eudapolis can eventually evolve into two complementary products sharing the same underlying data and simulation infrastructure.

## Eudapolis Academy

**Educational City Simulation**

Target users:

- Students.
- Universities.
- Researchers.
- Educational institutions.

Core capabilities:

- Learn urban planning.
- Build virtual cities.
- Explore economic and environmental systems.
- Experiment with policies.
- Learn through simulation and gamification.

## Eudapolis Intelligence

**Digital City Twin Platform**

Target users:

- Government and urban authorities.
- Urban planning organizations.
- Real estate developers.
- Infrastructure operators.
- Research institutions.

Core capabilities:

- Real-world geospatial data.
- Urban analytics.
- Digital Twin management.
- AI-powered simulation.
- Scenario analysis.
- Decision support.

Both products can share:

- Data Platform.
- Geospatial Infrastructure.
- Simulation Engine.
- AI Agent Framework.
- Urban Domain Models.

---

# 12. Strategic Differentiation

Eudapolis should not position itself merely as another Smart City Platform.

A traditional Smart City Platform primarily focuses on monitoring and improving city operations.

Eudapolis should go further by combining:

1. **Urban Intelligence:** Understand how urban systems interact.
2. **Digital Twin:** Represent real-world cities in a dynamic digital environment.
3. **Simulation:** Experiment with alternative development scenarios.
4. **Artificial Intelligence:** Discover patterns and recommend strategies.
5. **Civilization Modeling:** Explore the long-term consequences of decisions across generations.

The platform should help users answer fundamental questions:

- What will a city look like after 100 years?
- Does economic growth necessarily require environmental trade-offs?
- What happens when population doubles?
- How can cities become more resilient to climate change?
- How can we optimize human happiness rather than simply maximize GDP?
- What makes a civilization sustainable across generations?

---

# 13. Long-Term Vision

The real value of a Digital Twin is not creating a 3D replica of a city.

It is creating a digital model capable of representing real-world conditions, simulating system dynamics, evaluating alternative decisions, and understanding the potential consequences of those decisions.

Eudapolis aims to become an **Urban Intelligence & Civilization Simulation Platform**.

A platform where people can understand cities, experiment with possible futures, and explore better ways to build sustainable civilizations.

---

# EUDAPOLIS

## Xây dựng Thành phố. Kiến tạo Văn minh.

**From learning how cities work to understanding how civilizations evolve.**

*A platform to model cities, simulate futures, and explore better ways to build civilization.*
