# Task: Audit and Improve the Eudapolis City Simulation Engine

## Objective

Review the building catalog and improve:

- `data/seed/catalog.json`
- `backend/game_agents/simulation.py`

The goal is to make Eudapolis capable of evaluating whether a player-designed city can survive, operate sustainably, and grow over time.

The simulation must behave like an intelligent urban planning and city systems analyst, not simply a building-score calculator.

## 1. Fact-check the Building Catalog

Inspect `data/seed/catalog.json` in its entirety.

Verify the factual and logical correctness of:

- Building names, types, and real-world functions.
- Building categories and their relationships.
- Infrastructure dependencies.
- Building capacity and population coverage.
- Building impacts on wellbeing, wealth, and happiness.
- Building costs and unlock conditions.
- Environmental impacts and potential negative externalities.
- Essential infrastructure required for urban survival and long-term development.

Use credible urban planning, infrastructure, public health, and sustainable development references when factual verification is necessary.

Important:
- Distinguish real-world facts from game balancing assumptions.
- Do not treat illustrative capacity values or impact scores as real-world measurements.
- Preserve the existing catalog schema unless a change is justified.
- Identify missing building types, duplicated functionality, incorrect classifications, and unrealistic assumptions.
- Provide specific recommendations for corrections.

## 2. Audit and Improve simulation.py

Inspect the existing implementation before making changes.

Understand the current architecture, data models, simulation rules, building placement system, city state, and agent workflow.

Improve the simulation engine without unnecessarily breaking existing APIs, database models, game mechanics, or frontend integrations.

The simulation must:

1. Retrieve the player's current city map and all placed buildings.
2. Inspect every building instance, not just building categories or predefined core buildings.
3. Aggregate buildings by type, category, location, and service capacity.
4. Evaluate the city's current infrastructure and operational capabilities.
5. Identify missing, insufficient, redundant, or poorly distributed infrastructure.
6. Evaluate dependencies and interactions between different building systems.
7. Estimate whether the city can support its current population and future growth.
8. Generate actionable recommendations based on the actual city state.

Never assume that a building exists just because its category is unlocked.

Only buildings actually placed on the current map should count toward existing infrastructure and service coverage.

## 3. Build an Essential City Infrastructure Assessment

Evaluate the city across the following systems:

| System | What to evaluate |
|---|---|
| Housing | Residential capacity and affordability |
| Water | Clean water supply and distribution |
| Sanitation | Wastewater, drainage and waste management |
| Energy | Electricity generation and distribution |
| Food | Food production, storage and distribution |
| Healthcare | Clinics, hospitals and medical access |
| Education | Schools and human capital development |
| Transportation | Roads, bridges and public transit |
| Economy | Employment, commercial activity and productivity |
| Public Safety | Emergency services, fire protection and security |
| Environment | Green spaces, pollution and climate resilience |
| Governance | Public administration and coordination |
| Community | Social services, recreation and cultural facilities |
| Digital Infrastructure | Internet connectivity and digital access |

For each system, determine:

- Is it present?
- Is its capacity sufficient?
- Is its coverage geographically adequate?
- Is it accessible to the population?
- Does it depend on another missing infrastructure system?
- Is it resilient to environmental and economic shocks?

Do not assume every city needs every specialized building. Recommendations must reflect population, geography, climate, economic structure, development stage, and existing infrastructure.

## 4. Analyze the Entire City as an Interconnected System

The simulation must consider dependencies and cascading failures.

Examples:

- Housing growth increases demand for water, electricity, sanitation, healthcare, and transportation.
- Industrial expansion increases employment and wealth but may increase pollution and infrastructure demand.
- Hospitals require reliable electricity, clean water, transportation access, and sufficient staffing.
- Schools contribute to long-term human capital and economic development.
- Food security depends on production, storage, transportation, and distribution.
- Flood protection and drainage influence the resilience of residential and economic areas.
- Public transportation improves accessibility and reduces dependence on private vehicles.
- Green spaces improve environmental quality and urban wellbeing.

Evaluate both positive and negative interactions.

Do not evaluate buildings independently when their effectiveness depends on other infrastructure.

## 5. Generate an Essential Building Recommendation List

After analyzing the current city, generate a prioritized list of buildings that the player should consider adding.

Each recommendation must include:

- Building ID from the catalog.
- Building name.
- Building category.
- Priority: CRITICAL, HIGH, MEDIUM, or LOW.
- Current infrastructure gap.
- Why the building is necessary.
- Expected impact on city survival and growth.
- Estimated population or service demand it addresses.
- Dependencies and prerequisites.
- Consequences of not building it.

Recommendations must be based on actual gaps in the current city.

Do not recommend buildings that are already sufficiently provided by existing infrastructure unless additional capacity or geographic coverage is needed.

Do not recommend every building in the catalog.

## 6. Evaluate City Survival and Long-Term Growth

The simulation should assess three primary dimensions:

- **Survival:** Can the city provide essential resources and services to its population?
- **Sustainability:** Can the city maintain its infrastructure, environment, and economic systems over time?
- **Growth:** Can the city support population growth, employment, productivity, and quality of life?

Maintain the existing Eudapolis outcome dimensions:

- Wellbeing
- Wealth
- Happiness

These scores should complement, not replace, infrastructure adequacy and survival assessments.

A city must not be considered successful simply because it has high aggregate scores while lacking essential infrastructure.

## 7. Expected Agent Output

The simulation agent should return a structured assessment containing:

1. City overview and current population.
2. Complete inventory of placed buildings.
3. Infrastructure assessment by system.
4. Critical deficiencies and potential cascading failures.
5. Essential buildings currently missing.
6. Prioritized building recommendations.
7. Risks to city survival and sustainability.
8. Opportunities for economic and demographic growth.
9. Wellbeing, Wealth, and Happiness assessment.
10. Overall city development status.

Use structured JSON output compatible with the existing backend and frontend contracts.

## 8. Engineering Requirements

- Preserve existing project architecture and coding conventions.
- Reuse catalog definitions instead of hardcoding building information.
- Support all building types dynamically, including future catalog additions.
- Avoid duplicate recommendations.
- Use deterministic calculations for infrastructure capacity, dependencies, and city metrics wherever possible.
- Use AI agents for contextual reasoning, explanations, and strategic recommendations.
- Validate AI-generated recommendations against actual catalog IDs, placement data, and simulation rules.
- Handle missing data, empty maps, invalid buildings, and insufficient infrastructure gracefully.
- Add unit tests and integration tests for the new logic.
- Ensure performance remains suitable for large city maps.

## 9. Deliverables

1. Fact-check report for `catalog.json`.
2. Corrected catalog if necessary.
3. Improved `backend/game_agents/simulation.py`.
4. Supporting modules or models if necessary.
5. Tests covering infrastructure assessment and recommendation logic.
6. Example JSON output from a simulated city.
7. Summary of implementation changes and any remaining limitations.

**Final principle:**

Eudapolis should evaluate the city the player has actually designed, understand what that city needs to survive, identify what prevents it from growing, and recommend the most important infrastructure investments.

The objective is not to build the largest city or maximize scores. It is to build a functional, resilient, sustainable, and livable civilization.