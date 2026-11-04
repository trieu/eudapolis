# Eudapolis — Historical Demographic & Economic Simulation Upgrade

## Objective

Upgrade the existing Eudapolis simulation engine to produce more realistic, historically grounded city development and decline.

Review the existing codebase before making changes. Identify current seed files, database models, simulation services, event processing, city state calculations and dependencies.

Implement the upgrade using the existing architecture and coding conventions. Do not create a parallel simulation system or break existing functionality.

The scope includes:

- `data/seed/demographics.json`
- `data/seed/economics.json`
- Demographic simulation engine
- Economic simulation engine
- Historical event modeling
- Cross-domain causal relationships
- Time-based simulation and recovery
- Validation, testing and seed compatibility

---

## 1. Demographic Simulation

### 1.1 Historical demographic factors

Support the following demographic drivers:

**Population and fertility**
- Birth rates and fertility changes
- Baby booms and baby busts
- Delayed marriage and family formation
- Family planning
- Infant and maternal mortality
- Household size changes

**Mortality and public health**
- COVID-19
- Black Death
- Spanish flu
- Cholera
- Tuberculosis
- HIV/AIDS
- Healthcare system collapse
- Medical advancement
- Vaccination and sanitation

**Migration**
- Rural-to-urban migration
- International immigration
- Skilled worker migration
- Brain drain
- Refugee influx
- Forced displacement
- Suburbanization
- Economic migration

**War and political instability**
- World wars
- Civil wars
- Genocide
- Political instability
- Forced relocation
- Border changes

**Economic and social factors**
- Unemployment
- Poverty
- Income inequality
- Housing affordability
- Education access
- Healthcare accessibility
- Industrialization
- Deindustrialization
- Social mobility

**Environmental factors**
- Climate change
- Sea-level rise
- Floods
- Droughts
- Extreme heat
- Earthquakes
- Wildfires
- Water shortages
- Environmental pollution

### 1.2 Demographic equation

Implement a population accounting model:

Population(t+1) = Population(t) + Births - Deaths + Immigration - Emigration

Calculate births and deaths from the relevant population cohorts and annual demographic rates.

Avoid applying arbitrary growth percentages directly to the entire population when more accurate birth, death and migration data are available.

### 1.3 Age structure

Introduce age-based population cohorts:

- 0–14: Children
- 15–24: Young adults
- 25–44: Prime working age
- 45–64: Mature working age
- 65+: Elderly

Simulate:
- Aging between cohorts
- Age-specific fertility
- Age-specific mortality
- Working-age population
- Dependency ratio
- Life expectancy

Ensure population is conserved when individuals transition between age cohorts, except for births, deaths and migration.

### 1.4 Household and housing dynamics

Separate household occupancy from population density.

Support:
- Average household size
- Household formation
- Housing demand
- Housing shortages
- Overcrowding
- Homelessness
- Multigenerational households
- Housing affordability

Use realistic modern household assumptions rather than treating 10–20 people per home as normal.

---

## 2. Economic Simulation

### 2.1 Historical economic factors

Support these historical and structural economic scenarios:

**Financial crises**
- Great Depression (1929–1939)
- Japanese Asset Bubble (1986–1991)
- Asian Financial Crisis (1997–1998)
- Dot-com Bubble (2000–2002)
- Global Financial Crisis (2007–2009)
- European Sovereign Debt Crisis (2010–2012)

**Inflation and supply shocks**
- 1973 Oil Crisis
- 1979 Oil Crisis
- Global Inflation Shock (2021–2023)
- Energy Supply Crisis
- Food Security Crisis
- Hyperinflation
- Supply Chain Disruptions

**Economic development**
- Industrial Revolution
- Globalization
- Technology Productivity Boom
- AI and Automation
- Foreign Direct Investment
- Infrastructure Development
- Industrial Expansion

**Structural economic decline**
- Deindustrialization
- High Unemployment
- Brain Drain
- Corruption
- Income Inequality
- Fiscal Mismanagement
- Sovereign Debt Crisis
- Housing Bubble Collapse

**External shocks**
- COVID-19 Economic Crisis
- Trade Wars
- Military Conflicts
- Climate Economic Crisis
- Natural Disasters

### 2.2 Economic indicators

Implement annual economic state variables:

- GDP and GDP growth
- GDP per capita
- Inflation
- Unemployment
- Wage growth
- Household disposable income
- Purchasing power
- Business creation
- Business closure
- Business survival rate
- Investment growth
- Industrial productivity
- Government tax revenue
- Government spending
- Public debt
- Interest rates
- Poverty rate
- Income inequality
- Housing affordability

Use consistent units and clearly distinguish rates, levels and percentage changes.

### 2.3 Economic relationships

Implement causal relationships such as:

- Higher unemployment reduces household disposable income.
- Lower disposable income reduces consumption.
- Lower consumption reduces business revenue.
- Business failures increase unemployment.
- Inflation reduces real purchasing power.
- Higher interest rates reduce credit availability and investment.
- Excessive debt increases financial vulnerability.
- Productivity growth can increase GDP and real wages.
- Infrastructure investment improves long-term productivity.
- Corruption reduces investment efficiency.
- Income inequality can weaken broad-based consumption and social mobility.

Avoid simplistic assumptions that every economic variable changes in the same direction.

---

## 3. Historical Event Engine

Introduce a reusable historical event mechanism.

Each event should support:

- Event identifier
- Event name
- Category
- Historical reference
- Start year
- Duration
- Severity (0–100)
- Geographic impact
- Affected population groups
- Affected economic sectors
- Direct demographic impacts
- Direct economic impacts
- Indirect impacts
- Recovery duration
- Recovery curve
- Event dependencies
- Event interaction rules

Events must be time-dependent rather than permanent multipliers.

Examples:

**COVID-19**
- Temporary mortality shock
- Healthcare expenditure increase
- Tourism and hospitality contraction
- Supply-chain disruption
- Temporary unemployment increase
- Remote work adoption
- Long-term changes in urban mobility

**Great Depression**
- Banking failures
- Credit contraction
- Deflation
- Mass unemployment
- Business bankruptcies
- Lower household formation
- Migration changes

**Industrial Revolution**
- Productivity improvement
- Factory development
- Employment transformation
- Rural-to-urban migration
- Population concentration
- Housing and infrastructure pressure

Support multiple simultaneous events, including overlapping crises and recovery periods.

---

## 4. Cross-Domain Causal Simulation

This is the most important requirement.

Demographics, economics, infrastructure, buildings and public services must influence one another.

Implement a dependency model such as:

### Economic crisis → Demographic decline

Economic recession
→ Business closures
→ Unemployment
→ Household income decline
→ Poverty increase
→ Reduced fertility
→ Increased emigration
→ Population decline

### Population growth → Economic pressure

Population growth
→ Housing demand
→ Housing price increases
→ Infrastructure pressure
→ Higher public expenditure
→ Potential overcrowding
→ Productivity and quality-of-life changes

### Population aging → Economic slowdown

Low fertility
→ Smaller young population
→ Aging workforce
→ Labor shortages
→ Higher dependency ratio
→ Higher healthcare and pension expenditure
→ Fiscal pressure

### Infrastructure investment → Economic development

Infrastructure investment
→ Improved transportation
→ Better accessibility
→ Business attraction
→ Employment growth
→ Higher productivity
→ Increased tax revenue
→ Improved public services

### Poverty → Social instability

Economic decline
→ Poverty
→ Reduced access to education and healthcare
→ Lower productivity
→ Social instability
→ Reduced investment
→ Further economic decline

Implement these as explicit, testable relationships instead of embedding arbitrary multipliers throughout the code.

---

## 5. Simulation Architecture

Use the existing technology stack and architecture.

Prefer modular services:

- DemographicEngine
- EconomicEngine
- HistoricalEventEngine
- MigrationEngine
- HousingEngine
- PublicServiceEngine
- CausalDependencyEngine

Adapt naming to existing conventions.

Suggested simulation cycle:

1. Load city state.
2. Load demographic and economic parameters.
3. Identify active historical events.
4. Calculate event impacts.
5. Calculate economic changes.
6. Calculate births, deaths and migration.
7. Calculate housing and infrastructure pressure.
8. Update public services and government finances.
9. Evaluate cross-domain feedback loops.
10. Apply constraints and validation.
11. Persist the updated city state.
12. Record simulation metrics and event history.

Ensure calculations are deterministic when the same initial state, parameters and random seed are provided.

Avoid circular calculation dependencies. Use a defined update order, previous-period state values and controlled feedback iterations where necessary.

---

## 6. Seed Data Requirements

Update:

`data/seed/demographics.json`

and:

`data/seed/economics.json`

Replace repetitive generic scenarios with historically meaningful scenarios.

Preserve backward compatibility for existing fields:

- Demographics: `name`, `growth_per_decade`, `people_per_home`, `metadata_json`
- Economics: `name`, `recession_severity`, `metadata_json`

Extend metadata with structured fields for:
- `data_kind`
- `scenario_type`
- `historical_reference`
- `description`
- `drivers`
- `event_shock_pct`
- `recovery_years`
- `affected_groups`
- `affected_sectors`

For economics, additionally support:
- `gdp_growth_pct`
- `inflation_pct`
- `unemployment_pct`
- `wage_growth_pct`
- `business_closure_pct`
- `investment_change_pct`
- `recession_duration_years`

Use historical references for scenario identity, but mark invented numerical parameters as synthetic.

Do not claim illustrative simulation values are actual historical statistics.

Validate all JSON files and ensure the seed loader handles optional metadata fields safely.

---

## 7. Simulation Accuracy and Constraints

Implement these rules:

1. Population must never become negative.
2. Deaths cannot exceed the population in the affected cohorts.
3. Births must respect age-specific fertility and population structure.
4. Migration must distinguish domestic migration from international migration.
5. Economic indicators must have explicit units and time periods.
6. Inflation and GDP growth must be modeled independently.
7. Unemployment must not be confused with unemployment growth.
8. Household occupancy must not be confused with population density.
9. Recession severity must not be treated as GDP decline.
10. Temporary events must have start, duration and recovery behavior.
11. Persistent structural factors must have long-term effects.
12. Multiple events must not produce uncontrolled additive impacts.
13. Economic and demographic feedback loops must be bounded and stable.
14. Avoid double-counting an event's direct and indirect effects.
15. Historical events must be geographically scoped where appropriate.

Use realistic scenario ranges and configurable calibration parameters.

---

## 8. Testing Requirements

Create unit tests and integration tests covering:

**Demographics**
- Stable population
- High fertility
- Low fertility
- Aging population
- Pandemic mortality
- War-related mortality
- Mass migration
- Refugee influx
- Housing shortage
- Population decline

**Economics**
- Normal economic growth
- Mild recession
- Great Depression-type collapse
- Asian Financial Crisis-type shock
- Inflation crisis
- Energy crisis
- Housing bubble collapse
- Industrial expansion
- AI-driven productivity transition
- Long-term structural decline

**Cross-domain**
- Recession causing emigration
- Unemployment reducing fertility
- Population growth increasing housing demand
- Aging increasing healthcare expenditure
- Industrialization increasing migration
- Infrastructure investment improving productivity
- Poverty reducing human capital
- Climate disasters affecting economic and demographic outcomes

Test:
- Deterministic simulation
- Multi-year simulation
- Multiple overlapping events
- Recovery after shocks
- Numerical stability
- Data validation
- Backward compatibility

---

## 9. Deliverables

Complete the implementation rather than providing recommendations only.

Expected outputs:

1. Updated `data/seed/demographics.json`.
2. Updated `data/seed/economics.json`.
3. Updated or new simulation engine modules.
4. Updated data models and migrations if required.
5. Historical event processing.
6. Cross-domain causal dependency implementation.
7. Unit and integration tests.
8. Documentation explaining simulation equations, parameters and assumptions.

Before modifying files:
- Inspect the existing architecture.
- Identify reusable components.
- Avoid unnecessary dependencies.
- Do not overwrite unrelated functionality.

After implementation:
- Run tests.
- Validate both JSON seed files.
- Report changed files.
- Report test results.
- Document any incomplete functionality.

**Definition of success:**

A simulated city should be capable of experiencing economic expansion, industrialization, overpopulation, pandemics, wars, financial crises, aging, migration, climate disasters, poverty, urban decline and eventual recovery.

The outcome must emerge from interacting demographic and economic mechanisms over time, not simply from selecting a predefined growth or recession percentage.

The goal is a historically informed, causally connected city simulation engine for Eudapolis.