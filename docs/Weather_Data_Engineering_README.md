# Eudapolis Weather Simulation Data

## Engineering README: schema, impact scores, data semantics and simulation rules

**Dataset:** `edp_weather_data.csv`  
**ORM model:** `weather_data.py` (`WeatherData`)  
**Database table:** `edp_weather_data`  
**Current seed size:** 50 scenarios  
**Current weather-type count:** 17  
**Purpose:** provide reusable weather and weather-related hazard profiles for the Eudapolis city simulation.

> **Important data-quality distinction:** the hazard mechanisms are grounded in established climate and disaster-risk concepts, but the numeric impact coefficients in this seed are synthetic game-balancing inputs. They are not empirical estimates, universal forecasts, percentages, mortality rates, monetary losses or official warning thresholds. Treat them as tunable game parameters and calibrate them with scenario testing and, where required, local evidence.

---

# 1. What this dataset represents

Each row in `edp_weather_data` is a **weather scenario profile**, not a live weather observation and not an individual weather event record.

A scenario profile defines:

- the hazard/scenario family (`weather_type`)
- a generalized game intensity (`severity`, 0–100)
- three baseline city-indicator score deltas
- a reference event duration
- a reference recovery period
- descriptive metadata about mechanisms, exposed systems, mitigation categories and evidence context

The simulation engine selects a profile, combines it with the current map/city state, calculates local exposure and vulnerability, applies protection/resilience, and evaluates the time-dependent effect.

## 1.1 Seed composition

The supplied CSV contains exactly 50 rows:

| Group | Records | Notes |
|---|---:|---|
| Neutral baseline | 1 | Zero impact reference profile |
| River flood | 6 | Minimal, mild, moderate, significant, severe, extreme |
| Other hazard families | 42 | 14 families × mild, moderate, severe |
| Pleasant weather | 1 | Small positive public-space and activity effect |
| **Total** | **50** | **17 distinct `weather_type` values** |

The 14 three-tier families are heatwave, cold wave, drought, heavy rain, flash flood, tropical cyclone, severe thunderstorm, tornado, strong wind, winter storm, dense fog, dust storm, wildfire smoke and coastal storm surge.

For each planned opportunity, the current simulation selects a non-reference weather type uniformly, excluding the previous type when another is available, then selects one of that type's profiles uniformly. This avoids making types with more severity tiers appear more often, but the equal type weights and no-consecutive-repeat rule are only a development stress-test distribution—not event probabilities, return periods or a local climatology. Use region-specific occurrence weights only when calibrated local data is available.

`wildfire_smoke` is a weather-related compound environmental hazard, not a meteorological element by itself. `coastal_storm_surge` is a coastal hazard driven by storm conditions and influenced by tides and waves. Both are included because they can materially affect city systems.

## 1.2 Current weather types

| `weather_type` | Meaning | Typical impact pathway |
|---|---|---|
| `baseline` | Neutral reference | No weather score change |
| `river_flood` | River overflow/inundation | Buildings, roads, water, sanitation and business interruption |
| `heatwave` | Prolonged unusual heat | Health, labor productivity, electricity and water demand |
| `cold_wave` | Unusually low temperature | Health, heating demand, water systems and mobility |
| `drought` | Prolonged precipitation deficit/water stress | Water supply, agriculture, food systems, energy and industry |
| `heavy_rain` | High-intensity rainfall | Drainage load, transport disruption and localized surface-water problems; not automatically a flood |
| `flash_flood` | Rapid-onset flooding | Life safety, housing, roads and essential services |
| `tropical_cyclone` | Compound wind/rain/coastal storm | Housing, transport, power, water, ports and health |
| `severe_thunderstorm` | Thunderstorm with damaging wind/lightning/heavy rain or hail | Power, transport, safety and property |
| `tornado` | Localized violently rotating wind event | Severe localized structural and utility damage |
| `strong_wind` | Damaging non-cyclonic wind | Trees, buildings, power lines and transport |
| `winter_storm` | Snow, blowing snow, freezing rain and/or severe cold | Mobility, power, health, housing and supply chains |
| `dense_fog` | Low near-surface visibility | Road, port and airport operations |
| `dust_storm` | Wind-raised dust/sand | Air quality, health, visibility, transport and food systems |
| `wildfire_smoke` | Smoke transport from a wildfire | Respiratory health, education, business and outdoor activity |
| `coastal_storm_surge` | Abnormal coastal water-level rise | Coastal housing, ports, transport, utilities and water systems |
| `pleasant_weather` | Comfortable conditions in the seed scenario | Modest outdoor activity, recreation and local business benefit |

These are scenario labels. Do not treat them as a complete meteorological taxonomy or as a substitute for weather-service alert categories.

---

# 2. Database schema

## 2.1 SQLAlchemy model

The current model lives in `weather_data.py` and imports the shared declarative `Base` from `backend.models.base`.

```python
from sqlalchemy import CheckConstraint, Float, Index, Integer, JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base


class WeatherData(Base):
    """A weather/hazard scenario and its modeled city-level effects."""

    __tablename__ = "edp_weather_data"
    __table_args__ = (
        CheckConstraint(
            "severity >= 0 AND severity <= 100",
            name="ck_edp_weather_severity_range",
        ),
        CheckConstraint(
            "wellbeing_impact >= -100 AND wellbeing_impact <= 100",
            name="ck_edp_weather_wellbeing_impact_range",
        ),
        CheckConstraint(
            "wealth_impact >= -100 AND wealth_impact <= 100",
            name="ck_edp_weather_wealth_impact_range",
        ),
        CheckConstraint(
            "happiness_impact >= -100 AND happiness_impact <= 100",
            name="ck_edp_weather_happiness_impact_range",
        ),
        CheckConstraint(
            "duration_hours > 0",
            name="ck_edp_weather_duration_positive",
        ),
        CheckConstraint(
            "recovery_days >= 0",
            name="ck_edp_weather_recovery_nonnegative",
        ),
        CheckConstraint(
            "length(trim(weather_type)) > 0",
            name="ck_edp_weather_type_nonempty",
        ),
        Index("ix_edp_weather_data_type_severity", "weather_type", "severity"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    weather_type: Mapped[str] = mapped_column(String(50), nullable=False)
    severity: Mapped[float] = mapped_column(
        Float, nullable=False, default=0.0, server_default="0"
    )
    wellbeing_impact: Mapped[float] = mapped_column(
        Float, nullable=False, default=0.0, server_default="0"
    )
    wealth_impact: Mapped[float] = mapped_column(
        Float, nullable=False, default=0.0, server_default="0"
    )
    happiness_impact: Mapped[float] = mapped_column(
        Float, nullable=False, default=0.0, server_default="0"
    )
    duration_hours: Mapped[float] = mapped_column(
        Float, nullable=False, default=24.0, server_default="24"
    )
    recovery_days: Mapped[float] = mapped_column(
        Float, nullable=False, default=0.0, server_default="0"
    )
    metadata_json: Mapped[dict] = mapped_column(
        "metadata", JSON, nullable=False, default=dict
    )
```

The existing class intentionally uses SQLAlchemy `JSON` for the metadata column. Keep it as-is unless indexed JSON querying becomes an actual requirement; this development project recreates local databases when the schema changes instead of adding migrations.

## 2.2 Column dictionary

| Column | SQL type | Required | Constraint/default | Meaning |
|---|---|---:|---|---|
| `id` | `INTEGER` | Yes | Primary key; identity/autoincrement | Stable seed/database record ID |
| `name` | `VARCHAR(100)` | Yes | Unique | Stable scenario key, e.g. `heatwave_moderate` |
| `weather_type` | `VARCHAR(50)` | Yes | Non-empty; indexed with severity | Hazard family/type selector, e.g. `heatwave` |
| `severity` | `DOUBLE PRECISION` | Yes | Default 0; range 0–100 | Generalized scenario intensity |
| `wellbeing_impact` | `DOUBLE PRECISION` | Yes | Default 0; range -100 to 100 | Baseline city Wellbeing score-point delta for one complete reference event |
| `wealth_impact` | `DOUBLE PRECISION` | Yes | Default 0; range -100 to 100 | Baseline city Wealth score-point delta for one complete reference event |
| `happiness_impact` | `DOUBLE PRECISION` | Yes | Default 0; range -100 to 100 | Baseline city Happiness score-point delta for one complete reference event |
| `duration_hours` | `DOUBLE PRECISION` | Yes | Default 24; strictly greater than 0 | Reference duration for the scenario profile |
| `recovery_days` | `DOUBLE PRECISION` | Yes | Default 0; zero or greater | Reference time for the modeled effect to recover after the event ends |
| `metadata` | `JSON` | Yes | Default `{}`; not null | Descriptive and simulation-support metadata |

### Important semantics

- `name` is the stable machine key. Do not use localized `description` as an identifier.
- `weather_type` groups related scenario profiles. Several rows may share one type at different intensities.
- `severity` is a normalized game intensity, not a physical unit and not an official warning level.
- The impact fields are **city score-point deltas per complete reference event**, not percentages.
- `duration_hours` and `recovery_days` are scenario assumptions. They are not guaranteed physical forecasts.
- `metadata` stores descriptive tags and supporting context; it must not become a replacement for core queryable columns.

## 2.3 Fresh PostgreSQL table

The authoritative fresh-install DDL is `edp_weather_data_schema.sql`. Its current structure is:

```sql
CREATE TABLE edp_weather_data (
    id INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE,
    weather_type VARCHAR(50) NOT NULL,
    severity DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    wellbeing_impact DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    wealth_impact DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    happiness_impact DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    duration_hours DOUBLE PRECISION NOT NULL DEFAULT 24.0,
    recovery_days DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    metadata JSON NOT NULL DEFAULT '{}'::json,
    CONSTRAINT ck_edp_weather_severity_range
        CHECK (severity >= 0 AND severity <= 100),
    CONSTRAINT ck_edp_weather_wellbeing_impact_range
        CHECK (wellbeing_impact >= -100 AND wellbeing_impact <= 100),
    CONSTRAINT ck_edp_weather_wealth_impact_range
        CHECK (wealth_impact >= -100 AND wealth_impact <= 100),
    CONSTRAINT ck_edp_weather_happiness_impact_range
        CHECK (happiness_impact >= -100 AND happiness_impact <= 100),
    CONSTRAINT ck_edp_weather_duration_positive
        CHECK (duration_hours > 0),
    CONSTRAINT ck_edp_weather_recovery_nonnegative
        CHECK (recovery_days >= 0),
    CONSTRAINT ck_edp_weather_type_nonempty
        CHECK (length(trim(weather_type)) > 0)
);

CREATE INDEX ix_edp_weather_data_type_severity
    ON edp_weather_data (weather_type, severity);
```

The ORM model is the schema source for this in-development application. Create a fresh database from the current models; this project intentionally does not define or run a weather-table migration.

---

# 3. Metadata JSON contract

`metadata` is a JSON object. The current seed uses these keys:

| Key | Type | Required in current seed | Purpose |
|---|---|---:|---|
| `data_kind` | string | Yes | `synthetic_reference` or `synthetic_game_scenario` |
| `source` | string | Yes | Provenance note for the seed record |
| `description` | string | Yes | Player/developer-readable scenario description |
| `impact_scale` | string | Yes | Current value: `relative_city_score_delta_points_per_event` |
| `impact_note` | string | Yes | Explains that coefficients are synthetic game-balance values |
| `hazard_family` | string | Yes | Higher-level hazard grouping for correlation/stacking rules |
| `severity_tier` | string | Yes | `reference`, `minimal`, `mild`, `moderate`, `significant`, `severe`, `extreme` or `favorable` |
| `affected_systems` | array of strings | Yes | City systems expected to be affected |
| `mitigation_categories` | array of strings | Yes | Building/infrastructure categories that can reduce impacts |
| `evidence_sources` | array of strings | Yes | General reference URLs used for mechanism context |
| `mechanisms` | string | Optional in current seed | Narrative causal mechanisms behind the impact |

### 3.1 Metadata rules for the simulation engineer

1. Treat metadata as untrusted input: parse and validate it at ingestion.
2. `affected_systems` and `mitigation_categories` are stable identifiers, not display strings.
3. Store localized wording in a localization/content layer, not as a machine key.
4. `evidence_sources` provide general context for mechanisms. They do **not** prove that a numeric score coefficient is empirically calibrated.
5. Keep `data_kind` visible in admin/debug tools. `synthetic_game_scenario` must never be shown as measured historical weather data.
6. New metadata keys should be documented. If a key changes, update the seed and every current consumer together; this development project does not use database migrations.

### 3.2 Current `affected_systems` identifiers

Examples in the seed include:

- `housing`
- `transport`
- `water_supply`
- `sanitation`
- `public_health`
- `local_business`
- `labor_productivity`
- `electricity`
- `agriculture`
- `food_systems`
- `industry`
- `drainage`
- `construction`
- `public_safety`
- `ports`
- `food_supply`
- `community_services`
- `airports`
- `tourism`
- `education`
- `public_space`
- `recreation`

These describe impacted systems. They are not all identical to the 21 building-category keys. Create an explicit mapping service rather than string-matching arbitrary labels.

### 3.3 Mitigation identifiers and building categories

The current seed uses mitigation identifiers that align with the Eudapolis building-category list:

| Weather metadata identifier | Eudapolis building category |
|---|---|
| `flood_protection` | `flood_protection` |
| `emergency_response` | `emergency_response` |
| `water_supply` | `water_supply` |
| `sanitation_waste` | `sanitation_waste` |
| `climate_adaptation` | `climate_adaptation` |
| `green_space` | `green_space` |
| `healthcare` | `healthcare` |
| `energy_utilities` | `energy_utilities` |
| `community_services` | `community_services` |
| `transport_networks` | `transport_networks` |
| `public_transit` | `public_transit` |
| `public_safety` | `public_safety` |

A category match alone is not enough to claim full mitigation. The engine should consider placed capacity, service coverage, condition, operational status and whether the asset is in the hazard footprint.

---

# 4. Impact-score definitions

## 4.1 Score dimensions

The three impact fields represent changes to Eudapolis city-level game indicators.

| Indicator | Intended game meaning | Typical mechanisms |
|---|---|---|
| **Wellbeing** | Population health, physical safety, access to essential services and basic living conditions | Injury/illness risk, housing damage, health-service disruption, water/sanitation interruption, heat/cold exposure |
| **Wealth** | Economic activity, productive assets, business continuity, infrastructure and household economic capacity | Repair costs, business downtime, labor productivity, logistics disruption, crop loss, utility outages |
| **Happiness** | Resident satisfaction and quality-of-life experience | Comfort, mobility, public-space access, recreation, social disruption, displacement and perceived safety |

These are simulation/game indicators. They are not clinical health metrics, monetary currency values or direct measurements of subjective psychological wellbeing.

## 4.2 Sign convention

- Negative impact: decreases the indicator.
- Zero impact: no modeled change for that indicator.
- Positive impact: increases the indicator.

Example: `wellbeing_impact = -14` means a baseline reduction of 14 **score points** for the complete reference event before local exposure, vulnerability and resilience adjustments. It does not mean a 14% reduction.

The seed's impact values are bounded by the database to `[-100, 100]`. If the game's indicator scale is 0–100, clamp the final indicator value to that range after all active effects are combined. If the existing simulation uses another indicator scale, implement an explicit adapter rather than silently assuming 0–100.

## 4.3 Baseline and positive-weather rows

- `baseline`: severity `0`, all impact values `0`; this is a neutral control/reference scenario.
- `pleasant_weather`: severity `0`, impacts `+1.0` Wellbeing, `+0.5` Wealth, `+1.5` Happiness; a small modeled benefit to outdoor activity/public-space use in suitable conditions.

Do not apply `pleasant_weather` automatically to every city or every time step. It should be selected only when the scenario's climate, air quality, precipitation and local conditions support the benefit. The row is a gameplay scenario, not a claim that pleasant weather universally increases all urban indicators.

## 4.4 Scenario coefficients already include severity and reference duration

This is a critical implementation rule:

> When the engine selects a row such as `heatwave_moderate`, its impact values already represent the base impact for that severity tier and the row's reference duration. Do not multiply the impact by `severity / 100` again. Do not apply the reference `duration_hours` again as a second multiplier.

That would double-count severity/duration and make the losses too large.

If the engine needs a severity between seed tiers, use interpolation between the two nearest rows of the **same `weather_type`**. Interpolate the impacts, and separately interpolate or select duration/recovery according to the scenario design. Do not interpolate across different weather types. Clamp values outside the seed range to the nearest supported tier unless a separately calibrated extrapolation method is added.

---

# 5. Simulation-engine rules

This section defines a recommended deterministic application contract. The stored coefficients are seed inputs; local exposure and city resilience are calculated from the current map and simulation state.

## 5.1 Processing pipeline

For each weather event:

1. Select a `WeatherData` profile by stable `name`, or by `weather_type` + requested severity.
2. Load/validate the metadata.
3. Determine the event footprint, start time and actual duration.
4. Calculate exposure separately for Wellbeing, Wealth and Happiness.
5. Calculate vulnerability separately for each indicator or affected system.
6. Calculate protective/resilience reduction from relevant buildings and infrastructure.
7. Apply a duration adjustment only if actual duration differs from the profile's reference duration.
8. Calculate the event's effective score-point delta.
9. Evaluate the delta over the event and recovery timeline.
10. Combine with other independent weather and non-weather simulation systems.
11. Clamp/normalize city indicators according to the official Eudapolis score contract.
12. Persist event inputs/results for reproducibility and debugging.

The backend/server simulation is authoritative. The client may preview event effects but must not decide final city scores.

## 5.2 Recommended adjustment equation

Calculate each city indicator independently. For indicator `i` in `{wellbeing, wealth, happiness}`:

```text
base_delta_i = row.<indicator>_impact

adjusted_delta_i = base_delta_i
                   * exposure_factor_i
                   * vulnerability_factor_i
                   * duration_factor
                   * (1 - resilience_factor_i)
```

This formula applies to negative hazard impacts. For positive scenarios, use access/benefit exposure and duration but do not automatically multiply by vulnerability or by a disaster-resilience reduction:

```text
adjusted_benefit_i = base_delta_i
                     * benefit_exposure_factor_i
                     * duration_factor
```

Default factors for a profile-only test (no map context) should be:

```text
exposure_factor = 1.0
vulnerability_factor = 1.0
resilience_factor = 0.0
duration_factor = 1.0
```

That reproduces the CSV's unadjusted baseline impacts exactly.

### Factor definitions

| Factor | Recommended range | Meaning | How to derive |
|---|---:|---|---|
| `exposure_factor_i` | 0.0–1.0 | Share/weight of the indicator's relevant population/assets affected | Hazard footprint intersection with population, buildings, infrastructure, land use and activity |
| `vulnerability_factor_i` | 0.5–2.0 initially | Relative sensitivity compared with a neutral city | Demographics, income, building quality, health access, informal housing, dependence on outdoor work, redundancy |
| `resilience_factor_i` | 0.0–1.0 | Share of the modeled negative impact mitigated | Functional protective buildings, service capacity, coverage, condition, redundancy, emergency readiness and maintenance |
| `duration_factor` | 0.5–2.0 initially | Adjustment if actual event duration differs from row reference | Configurable duration-response curve; default square-root curve below |
| `benefit_exposure_factor_i` | 0.0–1.0 | Share of population/economic activity that can access a favorable condition | Population near usable public space, safe outdoor areas, affected business/tourism activity |

The initial ranges are game-engine design defaults, not scientific constants.

### Exposure calculation by indicator

Do not use one generic exposure factor for all three indicators if the simulation has sufficient map data.

- **Wellbeing exposure:** exposed population weighted by vulnerability (e.g. older residents, children, people with limited healthcare access) and affected essential services.
- **Wealth exposure:** exposed replacement value/productive capacity of buildings, utilities, transport, farms, businesses and industry.
- **Happiness exposure:** affected residents weighted by disruption to homes, mobility, public space, recreation, safety and social services.

If no hazard footprint is available and the scenario is explicitly citywide, a fallback factor of `1.0` is acceptable for a simple demo. Otherwise use an explicit estimated footprint; do not silently assume the entire city is exposed. The current map model has no event footprints or population/asset layers, so its citywide scenario snapshot explicitly uses exposure and vulnerability factors of `1.0`. This is an educational aggregate-score model, not parcel-level risk prediction.

### Duration adjustment

The row's `duration_hours` is the reference duration. If actual duration is equal to the row value, `duration_factor = 1.0`.

Recommended configurable starting curve:

```text
duration_factor = clamp(
    sqrt(actual_duration_hours / reference_duration_hours),
    duration_factor_min,
    duration_factor_max
)
```

Initial settings:

```text
duration_factor_min = 0.5
duration_factor_max = 2.0
```

This square-root curve is a game-balance heuristic that produces diminishing incremental impact as duration grows. It is not a physical hazard law. Calibrate it using playtests. If the actual duration is unknown, use the reference duration and factor 1.0.

### Resilience calculation

Use `metadata.mitigation_categories` to identify relevant city assets. The current engine groups placed building capacity by category, adjusts it by building mastery, normalizes category coverage by population, and averages only the categories relevant to each indicator. The result is capped by `weather_resilience_cap` in the active simulation rule.

Current implementation:

```text
category_coverage = min(1, effective_category_capacity / population)
resilience_factor_i = min(weather_resilience_cap, mean(relevant_category_coverage))
```

The category-to-indicator mapping is maintained in `backend/services/weather_simulation.py`. The profile coefficients already include their severity tier and reference duration, so the current engine uses `duration_factor = 1.0` and does not multiply stored impacts by severity or duration a second time. This model does not yet include asset condition or hazard-footprint coverage.

## 5.3 Worked example: moderate heatwave

Seed row `heatwave_moderate`:

| Input | Value |
|---|---:|
| Severity | 55 |
| Wellbeing base impact | -14 |
| Wealth base impact | -10 |
| Happiness base impact | -12 |
| Reference duration | 120 hours |
| Recovery horizon | 3 days |

Illustrative city factors:

| Indicator | Exposure | Vulnerability | Resilience |
|---|---:|---:|---:|
| Wellbeing | 0.70 | 1.10 | 0.35 |
| Wealth | 0.80 | 0.90 | 0.25 |
| Happiness | 0.70 | 1.05 | 0.20 |

Assume actual duration is 120 hours, so `duration_factor = 1.0`.

```text
Wellbeing = -14 * 0.70 * 1.10 * 1.00 * (1 - 0.35)
          = -7.007 score points

Wealth    = -10 * 0.80 * 0.90 * 1.00 * (1 - 0.25)
          = -5.400 score points

Happiness = -12 * 0.70 * 1.05 * 1.00 * (1 - 0.20)
          = -7.056 score points
```

These factor values are illustrative inputs for explaining the calculation, not values present in the CSV.

## 5.4 Event timeline and recovery

`wellbeing_impact`, `wealth_impact` and `happiness_impact` are total modeled effects for one complete reference event. They are **not per-hour values and not per-tick values**.

The engine must not subtract the full impact on every hourly/daily simulation tick.

Recommended simple deterministic time profile:

Let:
- `D` = actual event duration in hours
- `t` = hours elapsed since event start
- `R` = `recovery_days`
- `A` = adjusted total score delta after exposure/vulnerability/resilience/duration factors

During the event, ramp the impact from 0 to its full value:

```text
if 0 <= t < D:
    event_effect(t) = A * (t / D)
```

After the event ends, recover linearly:

```text
elapsed_recovery_days = (t - D) / 24

if R > 0 and elapsed_recovery_days < R:
    event_effect(t) = A * (1 - elapsed_recovery_days / R)
else:
    event_effect(t) = 0
```

For a positive scenario, the same time envelope can be used for the positive benefit. For a baseline row, the effect remains zero.

The simulation schedules the first weather opportunity 10–30 years after the start and each subsequent opportunity 10–30 years after the previous one, using a uniform integer draw. Each opportunity selects its own profile, with hybrid severity resolved from that profile for its event year. The neutral reference is excluded from new selections; pleasant weather remains eligible. Each occurrence is applied once in its actual year; overlapping residual effects are summed and decay using that event's duration and recovery. Annual history records events; decade checkpoints list occurrences since the previous checkpoint and apply remaining effects. A weather-related resilience penalty is carried to the next checkpoint. These artificial intervals are not observed hazard return periods or a climate forecast.

This linear ramp/recovery profile is a simple gameplay model. The current dataset does not contain a scientifically calibrated recovery curve. A later version may add hazard-specific recovery profiles (e.g. fast service restoration versus long economic recovery) if the simulation needs that detail.

## 5.5 Severity selection and interpolation

The current seed has:
- river flood: severity 10, 20, 45, 60, 75, 90
- most other hazard families: severity 25, 55, 85
- baseline and pleasant weather: severity 0

Rules:

1. Select by exact stable `name` where the scenario is explicitly authored.
2. If the player/engine supplies `weather_type` + requested severity, select the nearest bracket rows within that same type.
3. Interpolate score impacts linearly between brackets if an intermediate severity is required.
4. Interpolate duration/recovery only if the game design accepts that assumption; otherwise select the nearest profile's durations.
5. Outside the minimum/maximum range, clamp to the nearest supported row.
6. Do not apply another `severity / 100` multiplier after selecting/interpolating the row.
7. Do not compare severity scores across different weather types as if they represented the same physical intensity.

Example interpolation between two same-type profiles:

```text
ratio = (requested_severity - lower.severity)
        / (upper.severity - lower.severity)

impact = lower.impact + ratio * (upper.impact - lower.impact)
```

If both rows have equal severity, do not divide by zero; return the exact row or define a deterministic tie-break.

## 5.6 Compound and cascading hazards: prevent double counting

Real weather systems can produce several correlated hazards. A tropical cyclone may include destructive wind, heavy rain, river/flash flooding, coastal surge and utility outages. The current seed also contains separate profiles for some of those component hazards.

**Do not automatically sum every selected profile.** Doing so can charge the same damage multiple times.

Recommended rules:

- If the cyclone profile represents the complete compound event, do not also apply full heavy-rain, strong-wind, coastal-surge and flood impacts for the same footprint/time window.
- If component events are separately simulated, define their impact coefficients as incremental components or assign a shared correlation/parent event ID and subtract overlap.
- For duplicate profiles of the same `weather_type` in the same footprint and time window, select one active severity profile or merge to the strongest authored profile; do not sum mild + moderate + severe rows.
- Events may be summed when they are independent in time/space or when their incremental impacts have been explicitly calibrated.
- Record the decision in the simulation result for explainability.

The current CSV does not have `parent_event_id`, `correlation_group` or spatial footprint columns. These belong in the runtime weather-event model or a future schema extension, not in an undocumented assumption.

## 5.7 Interactions with the existing city simulation

Weather must interact with city systems rather than being only a flat score subtraction.

Examples:

| Hazard | Exposed systems | Mitigation categories to inspect |
|---|---|---|
| Heatwave | public health, labor productivity, electricity, water, transport | green space, healthcare, energy utilities, water supply |
| Cold wave | public health, energy, water, transport, labor productivity | healthcare, energy utilities, community services, emergency response |
| Drought | water, food, agriculture, energy, industry, public health | water supply, food systems, climate adaptation, energy utilities |
| River/flash flood | housing, transport, water, sanitation, public health, business | flood protection, emergency response, water supply, sanitation/waste, climate adaptation |
| Heavy rain | transport, drainage, construction, business, public safety | flood protection, sanitation/waste, climate adaptation, transport networks |
| Tropical cyclone | housing, transport, power, water, health, business, ports | emergency response, flood protection, public safety, energy utilities, climate adaptation |
| Thunderstorm | power, transport, public safety, housing, business | emergency response, energy utilities, public safety, flood protection |
| Tornado | housing, public health, power, transport, emergency response | emergency response, public safety, housing, energy utilities |
| Strong wind | power, transport, housing, public safety, business | energy utilities, emergency response, green space, housing |
| Winter storm | transport, power, health, housing, food supply, community services | emergency response, public transit, energy utilities, community services |
| Dense fog | transport, public safety, business, ports, airports | transport networks, public transit, public safety |
| Dust storm | health, transport, food systems, business, energy | healthcare, green space, climate adaptation, public safety |
| Wildfire smoke | health, education, business, tourism, transport | healthcare, emergency response, public safety, climate adaptation |
| Coastal surge | housing, ports, transport, water, energy, business | flood protection, climate adaptation, emergency response, water supply |

These are system-level pathways described by the seed metadata. The engineer must use actual map exposure and operational capacity to calculate effects.

## 5.8 Spatial exposure and map interaction

Where the map engine supports grid cells, parcels or entity geometry:

- Store or resolve an event footprint separately from the reusable scenario profile.
- Intersect the footprint with terrain, water, land-use, population and asset layers.
- A river flood should primarily affect low-lying/exposed areas, not every cell in the city.
- Coastal surge should require coastal exposure; inland-only maps should receive no direct surge footprint unless the scenario models an inland waterway effect.
- Drought should affect water-dependent systems, agriculture and industry according to dependency, not by marking every building physically damaged.
- Heatwave exposure should be stronger where population density and heat vulnerability are high; green-space/shade and cooling/health capacity can reduce effects.
- Fog should primarily affect transport/visibility operations, not directly destroy buildings.
- Wildfire smoke can affect a city without the fire footprint intersecting the city; model smoke transport/air-quality exposure separately if supported.

If the current map does not support spatial hazard footprints, use an explicit citywide or regional-scenario flag. Do not pretend a citywide score applies to all map tiles.

---

# 6. Impact score reference: all 50 seed records

The following table is generated from the current `edp_weather_data.csv`. These are the exact seed coefficients at the time this README was prepared. If the CSV is changed, regenerate this section from the CSV rather than manually maintaining a conflicting table.

**Column notation:** `WB` = `wellbeing_impact`, `W` = `wealth_impact`, `H` = `happiness_impact`. Values are score-point deltas per complete reference event.

### `baseline`
**Hazard family:** `reference`  
**Description:** Neutral reference scenario with no modeled weather-related score change.  
**Affected systems:** None  
**Mitigation categories:** None

| Seed ID | Scenario | Severity | Wellbeing Δ | Wealth Δ | Happiness Δ | Duration (h) | Recovery (days) | Tier |
|---:|---|---:|---:|---:|---:|---:|---:|---|
| 1 | `baseline` | 0 | +0 | +0 | +0 | 24 | 0 | reference |

### `river_flood`
**Hazard family:** `flood_hazard`  
**Description:** An illustrative minimal river-flood scenario affecting exposed parts of the city.  
**Affected systems:** `housing`, `transport`, `water_supply`, `sanitation`, `public_health`, `local_business`  
**Mitigation categories:** `flood_protection`, `emergency_response`, `water_supply`, `sanitation_waste`, `climate_adaptation`

| Seed ID | Scenario | Severity | Wellbeing Δ | Wealth Δ | Happiness Δ | Duration (h) | Recovery (days) | Tier |
|---:|---|---:|---:|---:|---:|---:|---:|---|
| 2 | `minimal_flood` | 10 | -4.2 | -5.3 | -3.9 | 8 | 0.7 | minimal |
| 3 | `mild_flood` | 20 | -8.4 | -10.7 | -7.8 | 16 | 3 | mild |
| 4 | `moderate_flood` | 45 | -19 | -24 | -17.5 | 36 | 15 | moderate |
| 5 | `significant_flood` | 60 | -25.3 | -32 | -23.3 | 48 | 26.7 | significant |
| 6 | `severe_flood` | 75 | -31.7 | -40 | -29.2 | 60 | 41.7 | severe |
| 7 | `extreme_flood` | 90 | -38 | -48 | -35 | 72 | 60 | extreme |

### `heatwave`
**Hazard family:** `temperature_extreme`  
**Description:** A prolonged period of unusually high daytime and nighttime heat.  
**Affected systems:** `public_health`, `labor_productivity`, `electricity`, `water_supply`, `transport`  
**Mitigation categories:** `green_space`, `healthcare`, `energy_utilities`, `water_supply`

| Seed ID | Scenario | Severity | Wellbeing Δ | Wealth Δ | Happiness Δ | Duration (h) | Recovery (days) | Tier |
|---:|---|---:|---:|---:|---:|---:|---:|---|
| 8 | `heatwave_mild` | 25 | -5 | -3 | -4 | 72 | 1 | mild |
| 9 | `heatwave_moderate` | 55 | -14 | -10 | -12 | 120 | 3 | moderate |
| 10 | `heatwave_severe` | 85 | -28 | -24 | -22 | 240 | 7 | severe |

### `cold_wave`
**Hazard family:** `temperature_extreme`  
**Description:** A period of unusually low temperatures relative to local climate.  
**Affected systems:** `public_health`, `energy_utilities`, `water_supply`, `transport`, `labor_productivity`  
**Mitigation categories:** `healthcare`, `energy_utilities`, `community_services`, `emergency_response`

| Seed ID | Scenario | Severity | Wellbeing Δ | Wealth Δ | Happiness Δ | Duration (h) | Recovery (days) | Tier |
|---:|---|---:|---:|---:|---:|---:|---:|---|
| 11 | `cold_wave_mild` | 25 | -3 | -2 | -2 | 48 | 1 | mild |
| 12 | `cold_wave_moderate` | 55 | -9 | -7 | -6 | 96 | 2 | moderate |
| 13 | `cold_wave_severe` | 85 | -19 | -18 | -14 | 168 | 5 | severe |

### `drought`
**Hazard family:** `slow_onset_water_stress`  
**Description:** A prolonged period of below-normal precipitation leading to water deficits.  
**Affected systems:** `water_supply`, `food_systems`, `agriculture`, `energy_utilities`, `industry`, `public_health`  
**Mitigation categories:** `water_supply`, `food_systems`, `climate_adaptation`, `energy_utilities`

| Seed ID | Scenario | Severity | Wellbeing Δ | Wealth Δ | Happiness Δ | Duration (h) | Recovery (days) | Tier |
|---:|---|---:|---:|---:|---:|---:|---:|---|
| 14 | `drought_mild` | 25 | -4 | -7 | -3 | 720 | 14 | mild |
| 15 | `drought_moderate` | 55 | -13 | -19 | -12 | 2160 | 30 | moderate |
| 16 | `drought_severe` | 85 | -27 | -35 | -24 | 4320 | 90 | severe |

### `heavy_rain`
**Hazard family:** `precipitation_extreme`  
**Description:** A short period of rainfall intensity high enough to disrupt normal urban activity; flooding is not assumed automatically.  
**Affected systems:** `transport`, `drainage`, `construction`, `local_business`, `public_safety`  
**Mitigation categories:** `flood_protection`, `sanitation_waste`, `climate_adaptation`, `transport_networks`

| Seed ID | Scenario | Severity | Wellbeing Δ | Wealth Δ | Happiness Δ | Duration (h) | Recovery (days) | Tier |
|---:|---|---:|---:|---:|---:|---:|---:|---|
| 17 | `heavy_rain_mild` | 25 | -1 | -1 | -1 | 3 | 0.2 | mild |
| 18 | `heavy_rain_moderate` | 55 | -4 | -5 | -3 | 8 | 1 | moderate |
| 19 | `heavy_rain_severe` | 85 | -9 | -12 | -8 | 24 | 3 | severe |

### `flash_flood`
**Hazard family:** `flood_hazard`  
**Description:** Rapid-onset flooding, often after intense rainfall, with little time for warning or evacuation.  
**Affected systems:** `public_health`, `housing`, `transport`, `water_supply`, `sanitation`, `local_business`  
**Mitigation categories:** `flood_protection`, `emergency_response`, `water_supply`, `climate_adaptation`

| Seed ID | Scenario | Severity | Wellbeing Δ | Wealth Δ | Happiness Δ | Duration (h) | Recovery (days) | Tier |
|---:|---|---:|---:|---:|---:|---:|---:|---|
| 20 | `flash_flood_mild` | 25 | -5 | -6 | -4 | 1 | 3 | mild |
| 21 | `flash_flood_moderate` | 55 | -17 | -22 | -14 | 4 | 14 | moderate |
| 22 | `flash_flood_severe` | 85 | -35 | -45 | -32 | 12 | 45 | severe |

### `tropical_cyclone`
**Hazard family:** `compound_storm_hazard`  
**Description:** A tropical cyclone bringing some combination of destructive winds, intense rain, coastal surge and wave impacts.  
**Affected systems:** `housing`, `transport`, `energy_utilities`, `water_supply`, `public_health`, `local_business`, `ports`  
**Mitigation categories:** `emergency_response`, `flood_protection`, `public_safety`, `energy_utilities`, `climate_adaptation`

| Seed ID | Scenario | Severity | Wellbeing Δ | Wealth Δ | Happiness Δ | Duration (h) | Recovery (days) | Tier |
|---:|---|---:|---:|---:|---:|---:|---:|---|
| 23 | `tropical_cyclone_mild` | 25 | -8 | -10 | -7 | 12 | 7 | mild |
| 24 | `tropical_cyclone_moderate` | 55 | -24 | -30 | -20 | 30 | 30 | moderate |
| 25 | `tropical_cyclone_severe` | 85 | -48 | -60 | -42 | 60 | 120 | severe |

### `severe_thunderstorm`
**Hazard family:** `convective_storm`  
**Description:** A thunderstorm with damaging gusts, lightning, intense rain and possibly hail.  
**Affected systems:** `energy_utilities`, `transport`, `public_safety`, `housing`, `local_business`  
**Mitigation categories:** `emergency_response`, `energy_utilities`, `public_safety`, `flood_protection`

| Seed ID | Scenario | Severity | Wellbeing Δ | Wealth Δ | Happiness Δ | Duration (h) | Recovery (days) | Tier |
|---:|---|---:|---:|---:|---:|---:|---:|---|
| 26 | `severe_thunderstorm_mild` | 25 | -1 | -2 | -1 | 1 | 0.5 | mild |
| 27 | `severe_thunderstorm_moderate` | 55 | -5 | -8 | -4 | 3 | 2 | moderate |
| 28 | `severe_thunderstorm_severe` | 85 | -12 | -18 | -10 | 8 | 7 | severe |

### `tornado`
**Hazard family:** `high_wind_hazard`  
**Description:** A localized, violently rotating column of air capable of causing extreme damage along a narrow path.  
**Affected systems:** `housing`, `public_health`, `energy_utilities`, `transport`, `emergency_response`  
**Mitigation categories:** `emergency_response`, `public_safety`, `housing`, `energy_utilities`

| Seed ID | Scenario | Severity | Wellbeing Δ | Wealth Δ | Happiness Δ | Duration (h) | Recovery (days) | Tier |
|---:|---|---:|---:|---:|---:|---:|---:|---|
| 29 | `tornado_mild` | 25 | -7 | -8 | -5 | 0.1 | 3 | mild |
| 30 | `tornado_moderate` | 55 | -25 | -30 | -16 | 0.5 | 21 | moderate |
| 31 | `tornado_severe` | 85 | -55 | -65 | -38 | 1.5 | 120 | severe |

### `strong_wind`
**Hazard family:** `wind_hazard`  
**Description:** A damaging non-cyclonic wind event, including severe gusts or windstorms.  
**Affected systems:** `energy_utilities`, `transport`, `housing`, `public_safety`, `local_business`  
**Mitigation categories:** `energy_utilities`, `emergency_response`, `green_space`, `housing`

| Seed ID | Scenario | Severity | Wellbeing Δ | Wealth Δ | Happiness Δ | Duration (h) | Recovery (days) | Tier |
|---:|---|---:|---:|---:|---:|---:|---:|---|
| 32 | `strong_wind_mild` | 25 | -1 | -1 | +0 | 3 | 0.5 | mild |
| 33 | `strong_wind_moderate` | 55 | -4 | -6 | -3 | 12 | 2 | moderate |
| 34 | `strong_wind_severe` | 85 | -10 | -15 | -8 | 36 | 10 | severe |

### `winter_storm`
**Hazard family:** `winter_weather`  
**Description:** A severe winter event involving some combination of heavy snow, blowing snow, freezing rain or extreme cold.  
**Affected systems:** `transport`, `energy_utilities`, `public_health`, `housing`, `food_supply`, `community_services`  
**Mitigation categories:** `emergency_response`, `public_transit`, `energy_utilities`, `community_services`

| Seed ID | Scenario | Severity | Wellbeing Δ | Wealth Δ | Happiness Δ | Duration (h) | Recovery (days) | Tier |
|---:|---|---:|---:|---:|---:|---:|---:|---|
| 35 | `winter_storm_mild` | 25 | -5 | -5 | -3 | 6 | 1 | mild |
| 36 | `winter_storm_moderate` | 55 | -14 | -15 | -10 | 24 | 5 | moderate |
| 37 | `winter_storm_severe` | 85 | -28 | -32 | -20 | 72 | 21 | severe |

### `dense_fog`
**Hazard family:** `visibility_hazard`  
**Description:** Very low visibility caused by suspended water droplets near the surface.  
**Affected systems:** `transport`, `public_safety`, `local_business`, `ports`, `airports`  
**Mitigation categories:** `transport_networks`, `public_transit`, `public_safety`

| Seed ID | Scenario | Severity | Wellbeing Δ | Wealth Δ | Happiness Δ | Duration (h) | Recovery (days) | Tier |
|---:|---|---:|---:|---:|---:|---:|---:|---|
| 38 | `dense_fog_mild` | 25 | -1 | -1 | +0 | 2 | 0.1 | mild |
| 39 | `dense_fog_moderate` | 55 | -3 | -6 | -2 | 8 | 0.5 | moderate |
| 40 | `dense_fog_severe` | 85 | -7 | -13 | -5 | 24 | 1 | severe |

### `dust_storm`
**Hazard family:** `airborne_particle_hazard`  
**Description:** Strong winds raise dust or sand particles, reducing air quality and visibility.  
**Affected systems:** `public_health`, `transport`, `food_systems`, `local_business`, `energy_utilities`  
**Mitigation categories:** `healthcare`, `green_space`, `climate_adaptation`, `public_safety`

| Seed ID | Scenario | Severity | Wellbeing Δ | Wealth Δ | Happiness Δ | Duration (h) | Recovery (days) | Tier |
|---:|---|---:|---:|---:|---:|---:|---:|---|
| 41 | `dust_storm_mild` | 25 | -4 | -2 | -3 | 2 | 0.5 | mild |
| 42 | `dust_storm_moderate` | 55 | -12 | -8 | -10 | 8 | 3 | moderate |
| 43 | `dust_storm_severe` | 85 | -25 | -18 | -20 | 30 | 14 | severe |

### `wildfire_smoke`
**Hazard family:** `weather_related_compound_hazard`  
**Description:** Smoke from a regional wildfire episode affects the city. This is a compound environmental hazard, not a meteorological element by itself.  
**Affected systems:** `public_health`, `education`, `local_business`, `tourism`, `transport`  
**Mitigation categories:** `healthcare`, `emergency_response`, `public_safety`, `climate_adaptation`

| Seed ID | Scenario | Severity | Wellbeing Δ | Wealth Δ | Happiness Δ | Duration (h) | Recovery (days) | Tier |
|---:|---|---:|---:|---:|---:|---:|---:|---|
| 44 | `wildfire_smoke_mild` | 25 | -8 | -5 | -5 | 12 | 1 | mild |
| 45 | `wildfire_smoke_moderate` | 55 | -19 | -15 | -14 | 72 | 4 | moderate |
| 46 | `wildfire_smoke_severe` | 85 | -35 | -30 | -28 | 240 | 21 | severe |

### `coastal_storm_surge`
**Hazard family:** `coastal_flood_hazard`  
**Description:** An abnormal rise in coastal water level driven mainly by storm winds and pressure, potentially compounded by high tide and waves.  
**Affected systems:** `housing`, `ports`, `transport`, `water_supply`, `energy_utilities`, `local_business`  
**Mitigation categories:** `flood_protection`, `climate_adaptation`, `emergency_response`, `water_supply`

| Seed ID | Scenario | Severity | Wellbeing Δ | Wealth Δ | Happiness Δ | Duration (h) | Recovery (days) | Tier |
|---:|---|---:|---:|---:|---:|---:|---:|---|
| 47 | `coastal_storm_surge_mild` | 25 | -5 | -7 | -4 | 2 | 3 | mild |
| 48 | `coastal_storm_surge_moderate` | 55 | -16 | -24 | -13 | 8 | 21 | moderate |
| 49 | `coastal_storm_surge_severe` | 85 | -34 | -48 | -28 | 24 | 90 | severe |

### `pleasant_weather`
**Hazard family:** `benign_weather`  
**Description:** Mild, comfortable weather supports outdoor activity and public-space use when air quality and other conditions are safe.  
**Affected systems:** `public_space`, `tourism`, `local_business`, `recreation`  
**Mitigation categories:** None

| Seed ID | Scenario | Severity | Wellbeing Δ | Wealth Δ | Happiness Δ | Duration (h) | Recovery (days) | Tier |
|---:|---|---:|---:|---:|---:|---:|---:|---|
| 50 | `pleasant_weather` | 0 | +1 | +0.5 | +1.5 | 72 | 0 | favorable |

---

# 7. Database and seed loading

## 7.1 Files

| File | Purpose |
|---|---|
| `weather_data.py` | SQLAlchemy ORM model |
| `edp_weather_data.csv` | 50 seed scenario profiles |
| `seed_simulation_inputs.py` | Validates and loads the CSV into a fresh development database |
| `Weather_Data_Engineering_README.md` | This engineering documentation |

## 7.2 Fresh database setup

For a new development database:

1. Create tables from the current SQLAlchemy models.
2. Run the project's simulation-input seed command; it parses the `metadata` CSV cell as JSON.
3. Verify 50 rows, 17 weather types and all model constraints.

This development workflow intentionally has no legacy weather schema or database migration. Recreate an obsolete local database from the current models and seed rather than retaining the flood-only table.

## 7.3 CSV import notes

CSV columns must match the ORM/table contract:

```text
id,name,weather_type,severity,wellbeing_impact,wealth_impact,
happiness_impact,duration_hours,recovery_days,metadata
```

The CSV header is one physical line; the line above is wrapped for readability only.

`metadata` is serialized JSON in a quoted CSV cell. Use a CSV parser and `json.loads`; do not split CSV rows by commas manually.

Recommended import behavior:
- use stable `name` for idempotent upsert; the development seeder updates existing weather rows from the catalog while preserving their IDs
- do not append the same 50 rows repeatedly
- reject duplicate names
- validate every metadata object
- reject unknown `weather_type` values unless the category has been registered
- preserve the explicit seed IDs
- synchronize the PostgreSQL identity sequence after inserting explicit IDs

Identity sequence sync:

```sql
SELECT setval(
    pg_get_serial_sequence('edp_weather_data', 'id'),
    COALESCE((SELECT MAX(id) FROM edp_weather_data), 1),
    EXISTS (SELECT 1 FROM edp_weather_data)
);
```

## 7.4 Post-import integrity checks

```sql
-- Expected seed row count
SELECT COUNT(*) FROM edp_weather_data;

-- Expected weather-type count
SELECT COUNT(DISTINCT weather_type) FROM edp_weather_data;

-- Verify no invalid scores or durations
SELECT *
FROM edp_weather_data
WHERE severity < 0 OR severity > 100
   OR wellbeing_impact NOT BETWEEN -100 AND 100
   OR wealth_impact NOT BETWEEN -100 AND 100
   OR happiness_impact NOT BETWEEN -100 AND 100
   OR duration_hours <= 0
   OR recovery_days < 0;

-- Inspect distribution
SELECT weather_type, COUNT(*) AS scenario_count,
       MIN(severity) AS min_severity,
       MAX(severity) AS max_severity
FROM edp_weather_data
GROUP BY weather_type
ORDER BY weather_type;

-- Stable key duplicates should return no rows
SELECT name, COUNT(*)
FROM edp_weather_data
GROUP BY name
HAVING COUNT(*) > 1;
```

Expected result: 50 records, 17 distinct weather types, no invalid rows, and no duplicate `name` values.

---

# 8. Recommended simulation-engine contract

The WeatherData table is a **profile catalog**. The engine should create a separate runtime event object for each occurrence.

Suggested runtime object (not a current SQLAlchemy model):

```json
{
  "event_id": "uuid",
  "weather_data_id": 9,
  "profile_name": "heatwave_moderate",
  "weather_type": "heatwave",
  "map_id": "city-map-id",
  "scenario_start": "2026-07-10T00:00:00Z",
  "actual_duration_hours": 120,
  "footprint_ref": "hazard-footprint-id-or-null",
  "correlation_group": null,
  "parent_event_id": null,
  "actual_severity": 55,
  "resolved_effects": {
    "wellbeing": -7.007,
    "wealth": -5.4,
    "happiness": -7.056
  }
}
```

The runtime event captures the occurrence, while `WeatherData` remains the reusable catalog profile. Store the profile ID/version or snapshot values on the simulation run so later catalog edits do not rewrite history.

## 8.1 Required engine functions

Recommended service responsibilities (names are illustrative; follow repository conventions):

```text
WeatherProfileRepository
  get_by_name(name)
  list_by_type(weather_type)
  list_all_active()

WeatherScenarioSelector
  select_exact(name)
  select_by_type_and_severity(weather_type, severity)
  interpolate_profile(lower, upper, requested_severity)

WeatherExposureCalculator
  calculate_wellbeing_exposure(event, city_state)
  calculate_wealth_exposure(event, city_state)
  calculate_happiness_exposure(event, city_state)

WeatherResilienceCalculator
  calculate_resilience(event, indicator, city_state)

WeatherImpactResolver
  resolve_profile(profile, context)
  calculate_duration_factor(actual_duration, reference_duration)
  calculate_event_effect_at_time(event, simulation_time)
  combine_concurrent_events(events)

WeatherSimulationService
  run_weather_step(city_state, weather_events, simulation_time)
  persist_weather_effects(simulation_run)
```

Do not create duplicate classes if the existing simulation engine already has equivalent components. Integrate the responsibilities into current services.

## 8.2 Result explainability

For each resolved event, retain enough detail to explain the score change:

- selected profile name and ID
- selected/interpolated severity
- base score deltas
- exposure factors per indicator
- vulnerability factors per indicator
- duration factor and actual/reference durations
- resilience factors per indicator
- final effective deltas
- recovery status/effect at current simulation time
- correlated events suppressed or merged to avoid double counting
- relevant mitigation assets/categories used

This is essential for educational feedback: players should understand why a heatwave harmed their city and how parks, healthcare, water and power infrastructure changed the result.

---

# 9. Calibration, balance and validity

## 9.1 What is grounded versus synthetic

The hazard descriptions and impact pathways are informed by public climate/disaster-risk literature. For example:

- WHO describes heat as a health and occupational hazard, including health-service, productivity, power and transport consequences.
- IPCC discusses how urban risk arises from the interaction of hazards, exposure, vulnerability and infrastructure, with unequal impacts across people and places.
- WMO provides general context on weather hazards and weather-related services.

However, the 50 row-level impact coefficients, severity tiers, durations and recovery periods are **synthetic Eudapolis seed assumptions**. The citations in metadata support general mechanisms, not the exact numeric scores.

## 9.2 Calibration process

Before treating coefficients as balanced gameplay values:

1. Define the exact meaning and scale of each city indicator.
2. Define a neutral reference city and neutral factor values.
3. Run every seed row against the same reference city.
4. Confirm outputs equal the unadjusted base impacts when all multipliers are neutral.
5. Create test cities with different geography, population, infrastructure and resilience.
6. Compare outcomes qualitatively across hazard types and severity tiers.
7. Check monotonicity within each hazard type: a higher severity tier should not normally be less damaging unless a deliberate scenario mechanism explains it.
8. Check that longer duration/recovery assumptions have a coherent effect.
9. Check compound hazard logic for double counting.
10. Tune coefficients from playtests and record coefficient-set version.

Do not use the current CSV for real-world risk prediction, insurance decisions, engineering design, emergency planning or public-health advice.

## 9.3 Recommended automated balance checks

- Scores remain within schema bounds.
- Severity increases monotonically by tier within a hazard family unless explicitly documented.
- For ordinary hazard families, more severe tiers should generally have equal or more negative impacts for the relevant indicators.
- A baseline profile has zero impacts and zero recovery.
- A favorable profile has no hazard-damage interpretation.
- Duration is strictly positive.
- Recovery is non-negative.
- Every hazard type has a documented mechanism and source context.
- Mitigation categories resolve to known Eudapolis categories.
- A scenario event cannot be applied repeatedly as a fresh event on every simulation tick.
- Correlated hazards do not double count the same loss.

These are quality checks, not claims that all hazards must affect all indicators in the same direction.

---

# 10. Known limitations and next schema evolution

The current table is intentionally small. It does not contain:

- geographic footprint or affected grid cells
- event start/end timestamp
- parent/child or correlation relationships
- rainfall, temperature, wind, humidity, water-depth or visibility measurements as first-class columns
- city-specific climate baseline or return period
- population/asset exposure
- vulnerability and resilience inputs
- separate recovery curves by indicator
- source-specific numeric calibration provenance
- confidence interval or coefficient version

Do not add all of these fields blindly. Keep the profile table reusable and put occurrence-specific/time-/map-specific data in a separate runtime event or simulation-input structure when those capabilities are implemented.

Possible future additions:

1. `weather_event` runtime entity with timestamps, footprint, map ID and correlation group.
2. `weather_profile_version` or seed-version metadata for reproducible simulations.
3. Hazard-specific physical measurement fields only where a simulation subsystem consumes them.
4. Indicator-specific recovery horizons if one shared `recovery_days` is too coarse.
5. Region/climate applicability tags so a snowstorm profile is not selected for an unsuitable climate by default.
6. Asset-specific damage functions if the game needs building-level damage rather than city-level aggregate modifiers.

---

# 11. Acceptance checklist for the simulation engineer

## Data and schema
- [ ] ORM and SQL DDL match exactly.
- [ ] CSV contains exactly 50 rows and 17 weather types.
- [ ] No `flood_severity` field/column is used by the clean model.
- [ ] Unique `name` values and database constraints pass.
- [ ] Every `metadata` cell parses as JSON.
- [ ] All mitigation categories resolve to known building categories.
- [ ] PostgreSQL identity sequence is synchronized after seeding.

## Impact calculation
- [ ] Neutral factors reproduce the seed score deltas exactly.
- [ ] Score impacts are interpreted as points, not percentages.
- [ ] Severity is not applied twice.
- [ ] Reference duration is not applied twice.
- [ ] Exposure is calculated separately for Wellbeing, Wealth and Happiness where data permits.
- [ ] Resilience is based on effective, relevant, operational assets.
- [ ] Final city indicators follow the game's configured scale/clamping policy.

## Time and event behavior
- [ ] Impact is not re-applied in full every simulation tick.
- [ ] Duration and recovery are evaluated deterministically.
- [ ] Multiple active events are combined without double counting.
- [ ] Compound hazards can be linked/suppressed/merged explicitly.
- [ ] Simulation results preserve selected profile and factor breakdown.

## Gameplay and learning
- [ ] Parks/green spaces can mitigate appropriate heat impacts.
- [ ] Healthcare and emergency response improve relevant response/resilience.
- [ ] Water infrastructure helps with drought/water stress.
- [ ] Flood protection/drainage/sanitation reduce relevant flood impacts.
- [ ] Transport/public transit resilience affects mobility disruption.
- [ ] Player-facing explanations describe the actual contributing systems and factors.

---

# 12. References and evidence context

These references support the general mechanisms and risk framework. They do not provide the Eudapolis seed's numeric coefficients.

1. World Health Organization, **Heat and health** (31 July 2026): https://www.who.int/en/news-room/fact-sheets/detail/climate-change-heat-and-health
2. IPCC, **AR6 Working Group II, Chapter 6: Cities, settlements and key infrastructure**: https://www.ipcc.ch/report/ar6/wg2/chapter/chapter-6/
3. World Meteorological Organization, **Weather**: https://wmo.int/topics/weather

For production scenarios tied to a specific city/region, add local meteorological agency datasets, local disaster-management records, climate normals, exposure layers and explicit coefficient-calibration notes. Keep measured data, scenario assumptions and game-balance parameters separately labeled.

---

# 13. Final engineering principle

Weather should not be implemented as a global random penalty. It should be a **context-aware city-system stressor**.

The same heatwave should affect two cities differently because their population, urban form, green space, water security, healthcare, electricity reliability and preparedness differ. The same flood should affect low-lying exposed neighborhoods differently from elevated protected land. The same storm should be more damaging where critical infrastructure lacks redundancy.

The simulation loop should therefore be:

```text
Weather profile
    ↓
Runtime weather event + time + footprint
    ↓
Map exposure by population, assets and systems
    ↓
Vulnerability by people, buildings and economy
    ↓
Mitigation/resilience from operational city assets
    ↓
Duration + event progression + recovery
    ↓
Compound-event de-duplication
    ↓
Wellbeing / Wealth / Happiness score deltas
    ↓
Explainable simulation result + learning feedback
```

**Eudapolis design goal:** teach players that a resilient city is not one that never experiences dangerous weather, but one whose geography, infrastructure, public services, ecosystems and institutions reduce harm and recover effectively.
