# Eudapolis — Historical Demographic & Economic Simulation Upgrade

## Economics-only implementation specification — `data/seed/economics.json`

**Document type:** Implementation specification  
**Target seed:** `data/seed/economics.json`  
**Catalog version:** `3.0`  
**Catalog size:** 60 economic scenario definitions  
**Canonical catalog:** `data/seed/economics.json`

> **Scope boundary:** This document specifies the economics seed and the economic simulation components that consume it. It does not specify or request changes to `data/seed/demographics.json`, the DemographicEngine, age-cohort calculations, fertility, mortality, housing occupancy or other demographic simulation logic. The economics catalog exposes one migration-rate impact as an integration output; the demographic subsystem remains the owner of population calculations.

---

## 1. Objective and implementation scope

Build a reliable, time-dependent economic scenario catalog and simulation engine for Eudapolis. The engine must represent economic expansion, contraction, financial instability, changes in productivity, commodity shocks, trade disruption, public-finance stress, disasters and recovery. It must explain how these events affect production, employment, household income, firms, public finance, asset values, productive capital and the distribution of economic outcomes.

The implementation must use the existing Eudapolis architecture and coding conventions. Review the existing seed loader, models, economic state, event processing, simulation clock, persistence and tests before changing code. Do not create a parallel simulation framework or overwrite unrelated functionality.

### In scope

- `data/seed/economics.json` and its loader/schema.
- The 60 scenario definitions in catalog version 3.0.
- Economic scenario validation and seed compatibility.
- Economic event instances and their lifecycle, if supported by the existing architecture.
- Economic shock transmission and recovery.
- Economic state variables and sector exposure.
- Economic wealth/stock-flow accounting and distributional outputs.
- Interfaces to other engines through explicitly defined outputs, without taking ownership of their state.
- Unit tests, integration tests and economics-specific documentation.

### Out of scope

- Editing `data/seed/demographics.json`.
- Reimplementing demographic simulation, age cohorts, fertility, mortality or population accounting.
- Owning or directly mutating population counts. The `impact_effects.demographic.net_migration_change_per_1000` field is an output contract for the existing migration/demographic subsystem.
- Replacing city, building, infrastructure, environment or public-service engines. The economics engine may consume their exposure/state inputs and publish economic effects through existing interfaces.

### Required outcome

A developer must be able to load `economics.json`, select a scenario by its stable `name`, instantiate that scenario for a target geography and simulation period, apply its effects over time, and record the resulting economic changes without confusing scenario assumptions with historical observations or double-counting the same effect.

---

## 2. What `economics.json` represents

`economics.json` is a **scenario definition catalog**, not a time series of observed economic statistics and not a list of events that automatically occurred in a city or country.

Each row defines a reusable economic archetype. It contains:

- A stable scenario identifier.
- A legacy scenario-stress index.
- Synthetic macroeconomic assumptions.
- Scenario family and sector/domain/asset exposure metadata.
- A default active duration and recovery horizon.
- Historical context and source links where available.
- Structured economic, asset-market, asset-stock, demographic-interface and distributional impacts.
- Engine interpretation notes and metric definitions.

The catalog values are marked `historically_informed_synthetic` and `synthetic_calibration_requires_localization`. They are illustrative calibration inputs. They are **not** measured historical averages, universal forecasts or city-specific outcomes.

Actual event date, target city/country, intensity, geographic exposure, sector exposure and realized outcomes belong to a runtime event instance, not to the reusable seed definition.

---

## 3. Exact top-level JSON contract

Every record must have exactly these top-level keys:

```json
{
  "name": "baseline",
  "recession_severity": 0,
  "metadata_json": {}
}
```

| Field | Type | Rule |
|---|---|---|
| `name` | string | Required, unique, lowercase `snake_case`, stable identifier; no year suffixes. |
| `recession_severity` | integer or number | Required, range 0–100. Legacy stress index, not a probability and not GDP decline. |
| `metadata_json` | object | Required; follows the version 3.0 metadata contract in Section 5. |

Do not add event-instance fields such as `event_id`, `start_year`, `start_date`, `city_id` or realized results to these catalog rows. Store those in the runtime event model if required.

The seed loader must reject malformed top-level records and provide actionable validation errors identifying the scenario and offending field.

---

## 4. Canonical scenario catalog

The v3 catalog contains exactly **60 unique identifiers**. Preserve their spelling exactly; references from code, runtime event instances, tests and saved simulation histories depend on these stable keys.

### Agriculture and food (`agriculture_food`)

- `drought_and_crop_failure` — `agricultural_supply_shock`
- `food_security_crisis` — `food_supply_crisis`
### Asset markets (`asset_market`)

- `dotcom_bubble` — `technology_market_correction`
- `housing_bubble_collapse` — `real_estate_crisis`
- `japanese_asset_bubble` — `asset_bubble_collapse`
- `land_and_housing_speculation` — `asset_price_and_affordability_shock`
### Baseline (`baseline`)

- `baseline` — `baseline`
### Climate and natural hazards (`climate_natural_hazards`)

- `climate_economic_crisis` — `climate_economic_shock`
- `earthquake_disaster` — `natural_disaster_shock`
- `flood_disaster` — `natural_disaster_shock`
- `water_scarcity_crisis` — `natural_resource_and_climate_shock`
### Commodities and energy (`commodity_energy`)

- `commodity_export_boom` — `commodity_price_shock`
- `commodity_export_crash` — `commodity_price_shock`
- `energy_supply_crisis` — `energy_supply_shock`
- `imported_commodity_cost_shock` — `commodity_price_shock`
- `oil_price_inflation_shock` — `energy_inflation`
- `oil_supply_shock` — `energy_crisis`
### Conflict and social disruption (`conflict_social_disruption`)

- `social_unrest_and_strike` — `social_and_labor_disruption`
- `war_economy` — `war_economic_disruption`
### Currency and capital markets (`currency_capital_markets`)

- `asian_financial_crisis` — `currency_financial_crisis`
- `currency_devaluation_crisis` — `currency_and_external_shock`
- `sudden_capital_outflow` — `capital_flow_shock`
### Demographic transition exposure (`demographic_transition`)

- `migration_influx` — `population_and_labor_supply_shock`
- `population_aging` — `demographic_transition`
- `youth_population_bulge` — `demographic_transition`
### Financial system (`financial_system`)

- `banking_system_crisis` — `financial_system_shock`
- `credit_crunch` — `financial_conditions_shock`
- `global_financial_crisis` — `global_financial_crisis`
- `great_depression` — `financial_collapse`
- `insurance_market_failure` — `risk_pricing_and_capital_shock`
### Fiscal and sovereign finance (`fiscal_sovereign_finance`)

- `european_debt_crisis` — `sovereign_debt_crisis`
- `latin_american_debt_crisis` — `sovereign_debt_crisis`
- `sovereign_default` — `sovereign_debt_crisis`
### Fiscal governance (`fiscal_governance`)

- `corruption_and_inequality` — `institutional_decline`
- `fiscal_austerity` — `fiscal_policy_shock`
- `fiscal_mismanagement` — `fiscal_crisis`
### Health and tourism (`health_tourism`)

- `pandemic_economic_crisis` — `pandemic_economic_shock`
- `tourism_collapse` — `sectoral_demand_shock`
### Industry and productivity (`industry_productivity`)

- `deindustrialization` — `structural_transformation`
- `industrial_revolution` — `industrial_transformation`
- `productivity_stagnation` — `long_run_productivity_shock`
### Infrastructure and reconstruction (`infrastructure_reconstruction`)

- `economic_recovery_and_reconstruction` — `recovery_and_reconstruction`
- `infrastructure_failure` — `public_capital_shock`
- `public_investment_boom` — `public_capital_expansion`
### Labor and human capital (`labor_human_capital`)

- `brain_drain` — `human_capital_shock`
- `education_and_skills_mismatch` — `human_capital_and_productivity_shock`
- `high_unemployment` — `labor_market_crisis`
- `informal_economy_expansion` — `labor_and_tax_base_shock`
### Macroeconomic cycles (`macroeconomic_cycle`)

- `economic_boom` — `economic_expansion`
### Monetary conditions and prices (`monetary_prices`)

- `global_inflation_shock` — `inflation_crisis`
- `hyperinflation` — `monetary_collapse`
- `monetary_tightening` — `monetary_policy_shock`
### Systemic crisis (`systemic_crisis`)

- `economic_collapse` — `systemic_economic_collapse`
### Technology and productivity (`technology_productivity`)

- `ai_automation_disruption` — `technological_disruption`
- `cyberattack_economic_disruption` — `technology_and_infrastructure_shock`
- `technology_productivity_boom` — `technology_expansion`
### Trade and geopolitics (`trade_geopolitics`)

- `globalization_boom` — `global_economic_integration`
- `sanctions_and_embargo` — `geopolitical_trade_shock`
- `shipping_route_disruption` — `logistics_and_trade_shock`
- `trade_war_protectionism` — `trade_conflict`

Do not introduce year-based identifiers such as `great_depression_1929` or `global_financial_crisis_2008`. Keep dates in `historical_reference` or in an explicitly dated runtime event instance.

---

## 5. Version 3.0 metadata contract

Every record has the following common metadata keys. `risk_factors` is optional and appears only in a subset of the current catalog; consumers must not require it.

| Metadata field | Type | Meaning / validation |
|---|---|---|
| `data_kind` | string | `historically_informed_synthetic` for the supplied catalog. |
| `scenario_type` | string | Specific scenario classification. |
| `scenario_family` | string | One of the controlled family values below. |
| `historical_reference` | string or `null` | Descriptive historical context; not a machine-readable event date. |
| `historical_sources` | array of strings | Source URLs for historical chronology/context; an empty array is valid. |
| `description` | non-empty string | Human-readable scenario description. |
| `drivers` | non-empty array of strings | Scenario drivers. |
| `gdp_growth_pct` | number | Annual real GDP/GVA growth assumption during the scenario. |
| `inflation_pct` | number | Annual consumer-price inflation assumption; negative values mean deflation. |
| `unemployment_pct` | number | Unemployment-rate level, not a change; current catalog range is 3–40 and valid domain is 0–100. |
| `wage_growth_pct` | number | Annual nominal wage-growth assumption. |
| `business_closure_pct` | number | Cumulative share of active businesses expected to close over the complete active scenario window; domain 0–100. |
| `investment_change_pct` | number | Aggregate investment deviation relative to the baseline trajectory. |
| `duration_months` | integer | Active scenario duration; authoritative for timing. Zero is reserved for `baseline`. |
| `duration_years` | integer | `ceil(duration_months / 12)`; display/compatibility only. |
| `recession_duration_years` | integer | Deprecated compatibility alias; must equal `duration_years`. |
| `recovery_months` | integer | Post-active-phase recovery horizon; authoritative for timing. Zero is allowed where no recovery phase is modeled. |
| `recovery_years` | integer | `ceil(recovery_months / 12)`; display/compatibility only. |
| `onset_profile` | string enum | `sudden`, `rapid`, `gradual` or `none`; `none` is reserved for `baseline`. |
| `spatial_scope` | string enum | Typical archetype scale; one of `local`, `city`, `regional`, `national`, `global`, `multi_scale`. Runtime target geography is authoritative. |
| `spatial_scope_basis` | string | Explains that the value describes typical archetype scale, not the event instance target. |
| `transmission_channels` | non-empty array of strings | Causal channels through which the event propagates. |
| `affected_assets` | non-empty array of strings | Asset-stock exposure groups; `all` is a wildcard and must appear alone. |
| `affected_sectors` | non-empty array of strings | Detailed sector labels retained for traceability; `all` is a wildcard and must appear alone. |
| `sector_groups` | non-empty array of strings | Normalized sector roll-ups; `all` is a wildcard and must appear alone. |
| `affected_domains` | non-empty array of strings | Socioeconomic domains exposed to the scenario; `all` is a wildcard and must appear alone. |
| `policy_levers` | array of strings | Potential policy response identifiers; may be empty. |
| `compounding_risks` | array of strings | Secondary risks; may be empty. |
| `impact_effects` | object | Exactly the five groups and numeric keys in Section 7. |
| `metric_basis` | object | Definitions/units for metrics and timing semantics; must be present. |
| `parameter_status` | string | `synthetic_calibration_requires_localization` for supplied catalog records. |
| `simulation_notes` | array of strings | Engine interpretation and accounting safeguards. |
| `metadata_version` | string | Must equal `3.0`. |
| `risk_factors` | array of strings, optional | Optional legacy/extra risk labels; do not assume presence. |

### 5.1 Controlled vocabularies

**`scenario_family`**

`agriculture_food`, `asset_market`, `baseline`, `climate_natural_hazards`, `commodity_energy`, `conflict_social_disruption`, `currency_capital_markets`, `demographic_transition`, `financial_system`, `fiscal_governance`, `fiscal_sovereign_finance`, `health_tourism`, `industry_productivity`, `infrastructure_reconstruction`, `labor_human_capital`, `macroeconomic_cycle`, `monetary_prices`, `systemic_crisis`, `technology_productivity`, `trade_geopolitics`

**`spatial_scope`**

`city`, `global`, `local`, `multi_scale`, `national`, `regional`

**`onset_profile`**

`gradual`, `none`, `rapid`, `sudden`

**`sector_groups` values present in the catalog**

`agriculture_food`, `arts_culture`, `business_personal_services`, `construction_real_estate`, `cross_sector_business_segment`, `education`, `extractives_energy_materials`, `finance_insurance`, `healthcare`, `information_communication`, `manufacturing`, `public_administration`, `tourism_hospitality`, `trade_and_retail`, `transportation_logistics`, `utilities_infrastructure`, `all`

**`affected_domains` values present in the catalog**

`agriculture`, `businesses`, `culture`, `demographics`, `distributional_outcomes`, `energy`, `environment`, `financial_system`, `geopolitics`, `governance`, `health`, `households`, `human_capital`, `industry`, `infrastructure`, `labor_market`, `natural_resources`, `public_finance`, `public_services`, `real_estate`, `technology`, `tourism`, `trade`, `all`

**`affected_assets` values present in the catalog**

`commercial_property`, `financial_assets`, `household_assets`, `human_capital`, `intangible_assets`, `inventories`, `land`, `natural_capital`, `productive_capital`, `public_infrastructure`, `residential_property`, `all`

`affected_sectors` contains detailed labels. Do not assume it has the same vocabulary as `sector_groups`; use `sector_groups` for aggregation and `affected_sectors` for detailed targeting/traceability. Wildcard `all` must appear alone in `affected_assets`, `affected_sectors`, `sector_groups` or `affected_domains`.

---

## 6. Timing, duration and numeric semantics

### 6.1 Month fields are authoritative

- `duration_months` defines the active scenario phase.
- `recovery_months` defines the post-active-phase convergence/recovery horizon.
- The runtime event's start date/period is supplied by the event instance.
- Year fields are coarse integer display/compatibility values only. They must never drive monthly or annual event scheduling.

### 6.2 Integer year-field rules

The only valid conversion is ceiling division:

```python
import math

duration_years = math.ceil(duration_months / 12)
recession_duration_years = duration_years  # deprecated alias
recovery_years = math.ceil(recovery_months / 12)
```

All three fields must be JSON integers, never floats. Examples:

| Months | Integer year display |
|---:|---:|
| 0 | 0 |
| 1 | 1 |
| 3 | 1 |
| 12 | 1 |
| 13 | 2 |
| 18 | 2 |
| 24 | 2 |

Do not use `round(months / 12, 2)`, floating-point year values or fractional years in the seed.

`recession_duration_years` is a deprecated alias retained to avoid breaking existing consumers. New code must read `duration_months`; new display code should prefer `duration_years`. If the repository confirms no existing consumer requires the alias, removal must be handled in a separate explicit schema migration, not silently.

### 6.3 Baseline and zero-duration rules

- `baseline` must have `duration_months = 0`, `duration_years = 0`, `recession_duration_years = 0`, `recovery_months = 0`, `recovery_years = 0` and `onset_profile = "none"`.
- Every non-baseline scenario must have `duration_months > 0` and `onset_profile` in `sudden`, `rapid` or `gradual`.
- `recovery_months = 0` is valid when no post-event recovery phase is modeled. Do not infer an omitted recovery horizon; it is explicitly represented as zero in this catalog.
- A zero `recession_severity` does not mean zero economic impact. Expansion, productivity transitions, reconstruction and baseline may have zero recession stress.

### 6.4 Metric interpretation

| Field | Interpretation | Do not interpret as |
|---|---|---|
| `recession_severity` | Scenario stress index, 0–100 | Probability, percentage GDP loss or unemployment rate |
| `gdp_growth_pct` | Annual real GDP/GVA growth-rate assumption | Nominal growth or a one-time cumulative percentage change |
| `inflation_pct` | Annual inflation rate | Price-level change over the full event unless compounded over time |
| `unemployment_pct` | Unemployment-rate level | Unemployment growth or percentage-point change |
| `wage_growth_pct` | Annual nominal wage growth | Real wage growth |
| `business_closure_pct` | Cumulative business closures over the full active scenario window | New closure percentage to apply every month |
| `investment_change_pct` | Aggregate investment deviation relative to baseline | The same metric as productive business investment in `impact_effects` |

Calculate real wage growth from nominal wage growth and inflation using a consistent compounding convention, for example:

\[g_{real\ wage} = rac{1 + g_{nominal\ wage}}{1 + \pi} - 1\]

Use rates as decimal values in the equation and percent values in the JSON. Handle inflation values at or below -100% as invalid input for this calculation.

`investment_change_pct` is the scenario's aggregate investment assumption. `impact_effects.economic.business_investment_change_pct` is the business-enterprise investment impact relative to baseline. They are deliberately distinct fields and may differ; do not force them to be equal. Define a single engine pathway for each state variable so the two values are not applied twice to the same investment total.

---

## 7. `impact_effects` schema and interpretation

Every scenario must contain exactly five groups and exactly these numeric keys:

```json
{
  "impact_effects": {
    "economic": {
      "household_real_income_change_pct": 0.0,
      "business_investment_change_pct": 0.0,
      "public_revenue_change_pct": 0.0,
      "trade_volume_change_pct": 0.0,
      "productivity_change_pct": 0.0
    },
    "asset_market": {
      "property_value_change_pct": 0.0
    },
    "asset_stock": {
      "capital_stock_change_pct": 0.0
    },
    "demographic": {
      "net_migration_change_per_1000": 0.0
    },
    "distributional": {
      "inequality_change_gini_points": 0.0
    }
  }
}
```

### 7.1 Group semantics

| Group | Fields | Meaning | Accounting treatment |
|---|---|---|---|
| `economic` | Household real income, business investment, public revenue, trade volume, productivity | Deviations from baseline in flows or productivity | Not direct wealth-stock amounts |
| `asset_market` | Property value | Market valuation change of existing property | Revaluation; not new construction or GDP |
| `asset_stock` | Capital stock | Net physical/productive capital-stock deviation | Negative = net capital loss; positive = net formation/restoration |
| `demographic` | Net migration per 1,000 | Change in net-migration rate relative to baseline | Interface output only; not a population count |
| `distributional` | Gini points | Change in Gini index | Distributional metric, not currency |

All values are synthetic deviations from the selected geography's baseline, not cash amounts or probabilities. `inequality_change_gini_points` is expressed in Gini points; divide by 100 only when converting to a 0–1 Gini representation.

### 7.2 Migration interface boundary

The economic engine may publish `impact_effects.demographic.net_migration_change_per_1000` to the existing migration/demographic subsystem. It must not convert that rate into population counts, births, deaths or age-cohort changes. The receiving subsystem owns those calculations. Avoid applying the same migration shock once in EconomicEngine and again in the receiving engine.

### 7.3 v2 field migration

Version 2 used `wealth_effects`, which mixed flow variables, market revaluation, physical capital damage, migration and inequality in one object. Version 3 replaces it with `impact_effects`.

- Do not load `wealth_effects` as an active v3 input.
- Do not read both `wealth_effects` and `impact_effects` for the same scenario.
- `capital_stock_damage_pct` is replaced by `asset_stock.capital_stock_change_pct` with the opposite sign convention: v3 negative means net capital loss; positive means net capital formation/restoration.
- Update consumers atomically or provide a temporary, explicit migration adapter. Do not silently mix v2 and v3 rows.

---

## 8. Economic state variables

The EconomicEngine should update only variables that the existing architecture assigns to it. Reuse current state models and avoid duplicate ownership.

### 8.1 Production and productivity

- Real GDP at national scale or city gross value added (GVA) at local scale.
- Nominal GDP/GVA and GDP/GVA deflator where supported.
- Real GDP/GVA growth and GDP/GVA per capita.
- Labor productivity and, where supported, total factor productivity.
- Sector output, value added and employment.
- Trade volume and trade balance where meaningful for the simulated geography.

### 8.2 Households and labor market

- Employment, unemployment and labor-force participation.
- Nominal wages and real wages.
- Disposable income and purchasing power.
- Savings, household debt and debt-service burden.
- Poverty and income distribution where supported.

### 8.3 Business sector

- Business formation, closures and survival.
- Business revenue, profitability and employment.
- Aggregate investment and business-enterprise investment.
- Credit availability, borrowing costs and leverage.
- Productive capital and sector concentration.

### 8.4 Public finance

- Tax and non-tax revenue.
- Operating and capital expenditure.
- Fiscal balance, public debt and debt-service costs.
- Fiscal capacity and contingent liabilities where supported.

### 8.5 Asset markets and capital stocks

- Land and property prices/rents.
- Residential and commercial property exposure.
- Productive capital stock and depreciation.
- Public infrastructure capital where this engine owns or is authorized to update it.
- Insurance premiums/availability and asset risk where supported.

Keep flows (GDP, income, revenue, investment) separate from stocks (assets, debt and capital). Do not treat a rise in a flow as an equal rise in net worth.

---

## 9. Economic event definitions and runtime instances

### 9.1 Scenario definition versus event instance

**Scenario definition:** one row in `economics.json`, identified by `name`. It supplies reusable assumptions and defaults. It is not tied to a start year or city.

**Runtime event instance:** a dated application of a scenario. If the existing architecture supports or requires event instances, store at least:

- Unique `event_id`.
- `scenario_name` referencing a seed `name`.
- Target geography identifier and geography type.
- Start simulation period/date.
- Optional duration/recovery overrides in months.
- Intensity multiplier with documented bounds.
- Sector and asset exposure overrides.
- Event lifecycle status.
- Random seed if stochastic behavior is used.
- Per-period applied intensity, impacts and recovery progress.

These fields belong in the runtime/database model, not in the scenario seed unless the current architecture explicitly uses a unified event schema.

### 9.2 Event lifecycle

1. Scheduled.
2. Active onset.
3. Active scenario phase.
4. Active phase ended.
5. Recovering, stabilizing or transitioning to a new baseline.
6. Recovered or unresolved.

Use `onset_profile`, `duration_months` and `recovery_months` to determine time behavior. The seed does not currently define a `recovery_curve`; do not assume that field exists. Implement a documented engine-level recovery profile or add a separately versioned field through an explicit migration.

Temporary shocks may converge toward the baseline. Structural transformations (for example, industrial transformation, deindustrialization or productivity shifts) may establish a new baseline and must not automatically be reversed to the old state.

### 9.3 Geography and exposure

`spatial_scope` is the typical scale of a scenario archetype, not the actual target. Each event instance must identify its target geography. Apply exposure based on:

- Sector composition and dependence.
- Import/export and commodity exposure.
- Household leverage and income structure.
- Financial-sector size and credit dependence.
- Fiscal capacity and public-debt burden.
- Asset location and hazard exposure.
- Infrastructure condition and network dependencies.
- Institutional capacity and ability to respond.

For city simulation, use local GVA and relevant local fiscal/economic variables. Do not give a city sovereign monetary, exchange-rate or trade-policy powers unless the simulated entity is a nation.

---

## 10. Economic transmission and causal relationships

Implement transparent, configurable and testable relationships. Do not scatter arbitrary multipliers throughout unrelated services.

Examples:

- Higher unemployment reduces labor income and usually weakens household consumption.
- Lower real disposable income reduces purchasing power.
- Lower consumption can reduce business revenue, investment and hiring.
- Business failures can increase unemployment and weaken the tax base.
- Inflation reduces real purchasing power when nominal income does not keep pace.
- Higher interest rates can reduce credit, housing demand and investment while raising debt-service costs.
- Currency depreciation can raise import prices and foreign-currency debt burdens; export competitiveness may improve after a lag.
- Public/private leverage increases sensitivity to interest rates and income shocks.
- Productivity gains can raise output and support real wages, subject to labor-market bargaining and distributional effects.
- Infrastructure reliability and investment can improve productivity after delivery lags, maintenance and financing costs are accounted for.
- Corruption can reduce investment efficiency, service quality and confidence.
- Commodity export booms can increase receipts but also create concentration, volatility and currency-appreciation risks.
- Trade disruption can propagate through input shortages, freight costs, delayed exports and higher retail prices.
- Disaster damage can reduce productive capacity immediately and create reconstruction demand later.

Each causal rule should document:
- Source variable and destination variable.
- Direction and functional form.
- Coefficient/elasticity and units.
- Lag or response time.
- Exposure condition.
- Bounds and saturation behavior.
- Whether the effect is direct, mediated or already represented by another field.
- Tests for sign, magnitude and stability.

Allow asymmetric and nonlinear responses where supported. Do not assume every variable moves in one direction for every geography.

---

## 11. Wealth and stock-flow accounting

The engine must distinguish wealth creation from income generation, valuation and transfers.

### 11.1 Balance-sheet concepts

Where the existing models support them, track separately:
- Household assets and liabilities.
- Business assets and liabilities.
- Public assets and public debt/liabilities.
- Land/property stocks and ownership.
- Productive capital and public infrastructure.

Net worth is assets minus liabilities at a consistent valuation date and currency. An aggregate increase in property values does not imply an equal gain for renters or non-owners.

### 11.2 Capital stock

Use a documented stock equation, for example:

\[K_{t} = K_{t-1} + I_{t} - D_{t} - L_{t}\]

where `K` is productive capital, `I` is gross capital formation, `D` is depreciation and `L` is direct physical loss/destruction. If `impact_effects.asset_stock.capital_stock_change_pct` is used as a deviation from baseline, map it to this equation once; do not add it on top of an already-shocked capital-stock result.

### 11.3 Double-counting safeguards

- Treat household income, public revenue, trade volume and investment as flows, not as direct wealth-stock increases.
- Keep property-market revaluation separate from construction and capital formation.
- Keep physical damage separate from depreciation and market-price changes.
- Track liabilities alongside asset values.
- Avoid adding GDP, income, investment, revenue, productivity and property-price changes into one wealth score.
- Ensure each output variable has one authoritative update path per simulation step.
- Store scenario assumptions, direct impacts, propagated effects, policy actions and realized outcomes separately for auditability.

---

## 12. Simulation cycle and determinism

Suggested economic processing order, adapted to the repository's existing lifecycle:

1. Load the current economic state and simulation clock.
2. Load and validate `economics.json` and its metadata version.
3. Load active economic event instances.
4. Resolve target geography, sector/asset exposure and event intensity.
5. Compute onset/active/recovery profile for the current time step.
6. Calculate direct scenario impacts relative to the baseline trajectory.
7. Update production, prices, employment, wages, firms, investment and public finance.
8. Publish approved cross-domain outputs such as the net-migration-rate deviation.
9. Propagate economic causal effects using explicit ordering and lag rules.
10. Reconcile asset values, capital stocks and liabilities owned by the economic domain.
11. Apply policy responses and constraints.
12. Persist state, event progress and impact audit records.

Requirements:

- Same initial state, catalog version, event instances, configuration and random seed must produce the same result.
- Use previous-period values for dependencies that should not update in-place during the same pass.
- Define an explicit dependency order; use bounded iterations only for feedback loops that require convergence.
- Define convergence tolerance and maximum iteration count.
- Event impact calculations must be idempotent for a given event and simulation period.
- Annual rates must be converted consistently for monthly/quarterly steps. Do not reapply a full annual shock as a fresh monthly shock.
- Preserve the distinction between a scenario's reference assumptions and the realized geography-specific result.

---

## 13. Seed loading, compatibility and migration

### 13.1 Required seed source

The target file is:

```text
data/seed/economics.json
```

This file is the single source of truth for the v3 scenario catalog. The
application loads it directly; do not maintain a duplicate seed file.

### 13.2 Loading rules

- Preserve the top-level record fields `name`, `recession_severity`, `metadata_json`.
- Require `metadata_version == "3.0"` for the v3 seed.
- Validate exactly 60 unique scenario names for this catalog release.
- Load `historical_reference: null` correctly.
- Load `historical_sources: []` correctly.
- Treat `risk_factors` as optional.
- Accept numeric metric values as JSON integers or floats, but reject booleans and strings in numeric fields.
- Require actual JSON integers for all month/year timing fields; do not accept `2.0` as a valid integer year field.
- Validate controlled vocabularies and wildcard-array rules.
- Validate exact `impact_effects` group/key sets.
- Fail with record/field-specific errors rather than silently substituting defaults for malformed required fields.

### 13.3 v2 to v3 migration

The v3 catalog retains the 60 top-level scenario identifiers and top-level record shape. Changes requiring consumer updates:

- `wealth_effects` is replaced by five grouped `impact_effects` sections.
- `capital_stock_damage_pct` is replaced by `asset_stock.capital_stock_change_pct`; v3 negative means net capital loss and positive means net formation/restoration.
- `scenario_family` values are normalized to controlled broad categories.
- `spatial_scope` uses the controlled enum in this spec.
- `sector_groups` and `affected_domains` are added; `affected_sectors` remains for detailed targeting/traceability.
- `affected_assets` now contains asset-stock exposure categories only.
- `historical_sources` is added for historical context/chronology references.
- `duration_years` is added as an integer display field; `recession_duration_years` remains a deprecated integer alias.
- Month fields are authoritative; integer year fields are ceiling conversions.
- Non-baseline scenarios have positive active durations; baseline alone has zero active duration.
- `metadata_version` is `3.0`.

Do not combine v2 and v3 rows in one active catalog. Update loader and consumers atomically or use a deliberate migration adapter. Never read both v2 `wealth_effects` and v3 `impact_effects` for one event.

---

## 14. Validation requirements

Run validation against the canonical `data/seed/economics.json` file that the application loads.

### 14.1 Catalog-level validation

- JSON root is an array of exactly 60 records for catalog v3.0.
- Exactly 60 unique `name` values.
- Names are lowercase `snake_case` and contain no year suffixes.
- Every record has exactly `name`, `recession_severity`, `metadata_json` at top level.
- `recession_severity` is numeric, not boolean, and in 0–100.
- Every record has `metadata_version == "3.0"`.
- Every record has `parameter_status == "synthetic_calibration_requires_localization"`.
- Required common metadata exists and has the correct type.
- `risk_factors` is optional.
- Historical reference may be `null`; historical sources may be empty.

### 14.2 Timing validation

- `duration_months`, `duration_years`, `recession_duration_years`, `recovery_months`, `recovery_years` are actual JSON integers (not floats or booleans).
- Month values are non-negative.
- `duration_years == ceil(duration_months / 12)`.
- `recession_duration_years == duration_years`.
- `recovery_years == ceil(recovery_months / 12)`.
- Only `baseline` has `duration_months == 0` and `onset_profile == "none"`.
- Every non-baseline record has positive `duration_months` and an onset profile other than `none`.

### 14.3 Metric and impact validation

- `unemployment_pct` and `business_closure_pct` are numeric and in 0–100.
- `gdp_growth_pct`, `inflation_pct`, `wage_growth_pct` and `investment_change_pct` are finite numeric values; do not reject valid negative values such as deflation or contraction.
- `impact_effects` has exactly the five documented groups.
- Each impact group contains exactly its documented numeric fields.
- All impact values are finite numbers; booleans are invalid.
- `scenario_family`, `spatial_scope` and `onset_profile` are valid enum values.
- `sector_groups`, `affected_domains`, `affected_assets` and `affected_sectors` are non-empty arrays.
- Wildcard `all`, when used, appears alone in its array.

### 14.4 Cross-record validation

- All canonical identifiers in Section 4 exist exactly once.
- No unexpected identifiers are introduced without a catalog-version change.
- Year fields are integers in the serialized JSON, not merely converted to integers after loading.
- Validate the canonical seed directly against the catalog and schema requirements.

---

## 15. Testing requirements

### 15.1 Seed and schema tests

- Load all 60 v3 records from `data/seed/economics.json`.
- Reject duplicate names, malformed slugs and year-based identifiers.
- Reject missing top-level keys and unexpected schema version.
- Reject fractional year fields such as `1.5` and float integer fields such as `2.0`.
- Accept integer month/year values and verify ceiling conversion.
- Accept `historical_reference: null`, empty `historical_sources` and absent `risk_factors`.
- Verify controlled enums and wildcard semantics.
- Verify exact `impact_effects` keys and finite numeric values.
- Verify optional metadata handling.

### 15.2 Economic scenario tests

- Baseline with zero scenario stress and zero impact-effect deviations.
- Economic expansion and productivity growth.
- Great Depression-type collapse.
- Asian financial and currency crisis.
- Banking-system crisis and credit crunch.
- Currency devaluation and imported inflation.
- Sovereign default and fiscal austerity.
- Commodity export boom and crash.
- Oil/energy supply shock.
- Housing bubble and land speculation.
- Industrial transformation and deindustrialization.
- AI productivity transition and labor disruption.
- Brain drain and skills mismatch as economic exposures.
- Public investment and infrastructure failure.
- Food, drought and water scarcity shocks.
- Flood and earthquake physical-asset damage.
- Trade war, sanctions and shipping disruption.
- Tourism collapse and pandemic economic shock.
- Productivity stagnation.
- Economic recovery and reconstruction.

### 15.3 Engine and accounting tests

- Active-shock, end-of-shock and recovery timing.
- Structural transition establishes a new baseline where configured.
- Multiple simultaneous events and overlapping recovery periods.
- Sector exposure weighting and geographic scope.
- Economic causal propagation and lag behavior.
- No repeated application of cumulative `business_closure_pct`.
- Aggregate investment and business investment remain distinct.
- Asset revaluation is separate from physical capital formation/loss.
- Liabilities are included in net-worth calculations.
- No GDP/flow/asset-price double counting.
- Migration-rate impact is emitted to the receiving interface but not converted into population by EconomicEngine.
- Determinism, idempotency and numerical stability.

---

## 16. Deliverables

The implementation task covered by this document must produce:

1. Updated `data/seed/economics.json` aligned to the v3 catalog.
2. Updated seed schema/model/loader validation.
3. Updated or reused EconomicEngine scenario-consumption logic.
4. Runtime economic event-instance support, if required by the existing architecture.
5. Time-dependent onset, active-duration and recovery behavior.
6. Sector/geography exposure and causal transmission rules.
7. Economic impact and stock-flow accounting safeguards.
8. A defined output interface for cross-domain impacts, including the migration-rate signal.
9. Unit/integration tests for the seed, event lifecycle and economic accounting.
10. Economics-specific documentation of equations, metric units, assumptions and calibration limitations.

Do not include updating `demographics.json` or implementing demographic simulation as a deliverable for this task.

Before implementation:
- Inspect the current `economics.json` loader and seed conventions.
- Verify whether the application already has event-instance tables or economic state models.
- Identify where macroeconomic and asset-stock state is currently owned.
- Preserve existing behavior unless an explicit migration is required.
- Validate the canonical JSON seed before and after changes.

After implementation:
- Run the full relevant test suite.
- Validate the exact `data/seed/economics.json` file used by the app.
- Report changed files, schema migration steps and test results.
- Report remaining synthetic assumptions that need local calibration.

---

## 17. Data quality statement and limitations

The supplied v3 catalog has been structurally checked for:

- 60 records and 60 unique stable identifiers.
- Exact top-level record shape.
- Consistent version 3.0 metadata.
- Valid numeric metric and impact-effect types.
- Valid scenario family, spatial scope, onset profile and exposure vocabularies.
- Exact impact-effect groups and keys.
- Integer month/year timing fields and ceiling-conversion consistency.
- Baseline-only zero active duration and `onset_profile = "none"`.

This confirms schema and internal consistency; it does **not** prove that synthetic GDP growth, inflation, unemployment, wage, closure, investment or impact-effect values are historically accurate. The historical references and `historical_sources` support context and chronology only. Calibrate numerical parameters against a selected city/country, time period and observed datasets before using the engine for predictive claims.

**Definition of success:** Eudapolis can apply a selected economic scenario to a specific geography over time, propagate its effects through explicit economic mechanisms, preserve sound stock-flow accounting, distinguish temporary shocks from structural transitions, track distributional impacts and recover without double-counting or treating synthetic catalog values as observed history.
