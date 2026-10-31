-- PROPOSAL ONLY: this edp schema differs from the application's SQLAlchemy tables.
-- Do not run this file as an application migration. See database_schema.md.
-- Current synthetic v2 forecast and CSV training: TECHNICAL_DESIGN_SIMULATION.md
-- and FORECAST_TRAINING.md. These demo records are not training observations.
-- Eudapolis: data-driven / ML-assisted simulation engine
-- PostgreSQL 16+ compatible. Creates the four requested core tables and inserts demo data.
-- Demo records are synthetic and must not be treated as real-world observations.

CREATE SCHEMA IF NOT EXISTS edp;

-- -----------------------------------------------------------------------------
-- 1. Weather observations, forecasts and scenario weather
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS edp.edp_weather_data (
    weather_id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id               UUID NOT NULL,
    city_id                 UUID NOT NULL,
    region_id               TEXT NOT NULL,
    grid_cell_id            TEXT,
    scenario_id             TEXT,

    valid_at                TIMESTAMPTZ NOT NULL,
    issued_at               TIMESTAMPTZ,
    data_kind               TEXT NOT NULL DEFAULT 'observed'
                            CHECK (data_kind IN ('observed', 'forecast', 'scenario', 'synthetic')),

    temperature_c           NUMERIC(6,2),
    precipitation_mm        NUMERIC(9,2),
    humidity_pct            NUMERIC(5,2),
    wind_speed_kmh           NUMERIC(7,2),
    wind_gust_kmh            NUMERIC(7,2),
    soil_moisture_pct       NUMERIC(5,2),
    flood_probability       NUMERIC(6,5),
    heat_stress_index       NUMERIC(6,5),

    source_name             TEXT NOT NULL,
    source_version          TEXT,
    source_record_key       TEXT,
    quality_score           NUMERIC(5,4),
    features                JSONB NOT NULL DEFAULT '{}'::JSONB,
    ingested_at             TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT ck_weather_humidity CHECK (humidity_pct IS NULL OR humidity_pct BETWEEN 0 AND 100),
    CONSTRAINT ck_weather_soil_moisture CHECK (soil_moisture_pct IS NULL OR soil_moisture_pct BETWEEN 0 AND 100),
    CONSTRAINT ck_weather_precipitation CHECK (precipitation_mm IS NULL OR precipitation_mm >= 0),
    CONSTRAINT ck_weather_wind_speed CHECK (wind_speed_kmh IS NULL OR wind_speed_kmh >= 0),
    CONSTRAINT ck_weather_wind_gust CHECK (wind_gust_kmh IS NULL OR wind_gust_kmh >= 0),
    CONSTRAINT ck_weather_flood_probability CHECK (flood_probability IS NULL OR flood_probability BETWEEN 0 AND 1),
    CONSTRAINT ck_weather_heat_stress CHECK (heat_stress_index IS NULL OR heat_stress_index BETWEEN 0 AND 1),
    CONSTRAINT ck_weather_quality CHECK (quality_score IS NULL OR quality_score BETWEEN 0 AND 1),
    CONSTRAINT ck_weather_forecast_issue CHECK (data_kind <> 'forecast' OR issued_at IS NOT NULL)
);

CREATE INDEX IF NOT EXISTS ix_weather_city_region_valid_at
    ON edp.edp_weather_data (tenant_id, city_id, region_id, valid_at DESC);
CREATE INDEX IF NOT EXISTS ix_weather_forecast_issued_at
    ON edp.edp_weather_data (tenant_id, city_id, issued_at DESC)
    WHERE data_kind = 'forecast';
CREATE UNIQUE INDEX IF NOT EXISTS ux_weather_source_record
    ON edp.edp_weather_data (tenant_id, source_name, source_record_key)
    WHERE source_record_key IS NOT NULL;

COMMENT ON TABLE edp.edp_weather_data IS
'Curated weather observations, forecasts and scenario records. valid_at is when the condition applies; issued_at is when a forecast was published.';

-- -----------------------------------------------------------------------------
-- 2. Economic indicators (long/tidy format: one indicator per row)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS edp.edp_economics_data (
    economic_id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id               UUID NOT NULL,
    city_id                 UUID NOT NULL,
    region_id               TEXT NOT NULL,
    scenario_id             TEXT,

    period_start            DATE NOT NULL,
    period_end              DATE NOT NULL,
    indicator_code          TEXT NOT NULL,
    sector_code             TEXT NOT NULL DEFAULT 'all',
    value_numeric           NUMERIC(20,6) NOT NULL,
    unit_code               TEXT NOT NULL,
    currency_code           CHAR(3),
    data_kind               TEXT NOT NULL DEFAULT 'observed'
                            CHECK (data_kind IN ('observed', 'forecast', 'scenario', 'synthetic')),

    source_name             TEXT NOT NULL,
    source_version          TEXT,
    source_record_key       TEXT,
    quality_score           NUMERIC(5,4),
    dimensions              JSONB NOT NULL DEFAULT '{}'::JSONB,
    ingested_at             TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT ck_economics_period CHECK (period_end >= period_start),
    CONSTRAINT ck_economics_quality CHECK (quality_score IS NULL OR quality_score BETWEEN 0 AND 1)
);

CREATE INDEX IF NOT EXISTS ix_economics_lookup
    ON edp.edp_economics_data
       (tenant_id, city_id, region_id, indicator_code, period_start DESC);
CREATE INDEX IF NOT EXISTS ix_economics_sector_period
    ON edp.edp_economics_data
       (tenant_id, city_id, sector_code, period_start DESC);
CREATE UNIQUE INDEX IF NOT EXISTS ux_economics_source_record
    ON edp.edp_economics_data (tenant_id, source_name, source_record_key)
    WHERE source_record_key IS NOT NULL;

COMMENT ON TABLE edp.edp_economics_data IS
'Economic indicators in long format. New indicators are added as indicator_code values rather than new columns.';

-- -----------------------------------------------------------------------------
-- 3. Aggregated demographic cohorts (no person-level PII)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS edp.edp_demographics_data (
    demographic_id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id               UUID NOT NULL,
    city_id                 UUID NOT NULL,
    region_id               TEXT NOT NULL,
    scenario_id             TEXT,

    period_start            DATE NOT NULL,
    period_end              DATE NOT NULL,
    cohort_scheme           TEXT NOT NULL,
    cohort_key              TEXT NOT NULL,
    age_band                TEXT,
    income_band             TEXT,
    household_type          TEXT,

    population_count        BIGINT NOT NULL CHECK (population_count >= 0),
    net_migration_count     BIGINT,
    employment_rate_pct     NUMERIC(5,2),
    median_income           NUMERIC(20,4),
    income_currency         CHAR(3),
    education_index         NUMERIC(6,5),
    vulnerability_index     NUMERIC(6,5),

    data_kind               TEXT NOT NULL DEFAULT 'observed'
                            CHECK (data_kind IN ('observed', 'forecast', 'scenario', 'synthetic')),
    source_name             TEXT NOT NULL,
    source_version          TEXT,
    source_record_key       TEXT,
    quality_score           NUMERIC(5,4),
    attributes              JSONB NOT NULL DEFAULT '{}'::JSONB,
    ingested_at             TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT ck_demographics_period CHECK (period_end >= period_start),
    CONSTRAINT ck_demographics_employment CHECK (employment_rate_pct IS NULL OR employment_rate_pct BETWEEN 0 AND 100),
    CONSTRAINT ck_demographics_education CHECK (education_index IS NULL OR education_index BETWEEN 0 AND 1),
    CONSTRAINT ck_demographics_vulnerability CHECK (vulnerability_index IS NULL OR vulnerability_index BETWEEN 0 AND 1),
    CONSTRAINT ck_demographics_quality CHECK (quality_score IS NULL OR quality_score BETWEEN 0 AND 1)
);

CREATE INDEX IF NOT EXISTS ix_demographics_cohort_period
    ON edp.edp_demographics_data
       (tenant_id, city_id, region_id, cohort_scheme, period_start DESC);
CREATE INDEX IF NOT EXISTS ix_demographics_period
    ON edp.edp_demographics_data (tenant_id, city_id, period_start DESC);
CREATE UNIQUE INDEX IF NOT EXISTS ux_demographics_source_record
    ON edp.edp_demographics_data (tenant_id, source_name, source_record_key)
    WHERE source_record_key IS NOT NULL;

COMMENT ON TABLE edp.edp_demographics_data IS
'Aggregated demographic cohorts only. cohort_scheme defines the partitioning scheme; sum population_count only within one mutually exclusive scheme.';

-- -----------------------------------------------------------------------------
-- 4. Versioned simulation release manifest: rules, hyperparameters, models, agents
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS edp.edp_simulation_rules (
    rule_set_id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id               UUID NOT NULL,
    rule_set_key            TEXT NOT NULL,
    version                 INTEGER NOT NULL CHECK (version > 0),
    name                    TEXT NOT NULL,
    description             TEXT,
    environment             TEXT NOT NULL DEFAULT 'dev'
                            CHECK (environment IN ('dev', 'staging', 'prod')),
    status                  TEXT NOT NULL DEFAULT 'draft'
                            CHECK (status IN ('draft', 'validated', 'active', 'retired')),
    engine_mode             TEXT NOT NULL DEFAULT 'hybrid'
                            CHECK (engine_mode IN ('deterministic', 'ml', 'hybrid', 'multi_agent')),
    engine_version          TEXT NOT NULL,
    config_schema_version   TEXT NOT NULL DEFAULT '1.0.0',

    simulation_config       JSONB NOT NULL DEFAULT '{}'::JSONB,
    feature_config          JSONB NOT NULL DEFAULT '{}'::JSONB,
    objective_config        JSONB NOT NULL DEFAULT '{}'::JSONB,
    rule_config             JSONB NOT NULL DEFAULT '{}'::JSONB,
    hyperparameters         JSONB NOT NULL DEFAULT '{}'::JSONB,
    model_config            JSONB NOT NULL DEFAULT '{}'::JSONB,
    agent_config            JSONB NOT NULL DEFAULT '{"agents": [], "execution_graph": []}'::JSONB,
    guardrail_config        JSONB NOT NULL DEFAULT '{}'::JSONB,
    fallback_config        JSONB NOT NULL DEFAULT '{}'::JSONB,
    metadata                JSONB NOT NULL DEFAULT '{}'::JSONB,

    config_checksum         TEXT,
    created_by              TEXT NOT NULL DEFAULT 'system',
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    activated_at            TIMESTAMPTZ,

    CONSTRAINT uq_simulation_rules_version UNIQUE (tenant_id, rule_set_key, environment, version),
    CONSTRAINT ck_rules_simulation_object CHECK (jsonb_typeof(simulation_config) = 'object'),
    CONSTRAINT ck_rules_feature_object CHECK (jsonb_typeof(feature_config) = 'object'),
    CONSTRAINT ck_rules_objective_object CHECK (jsonb_typeof(objective_config) = 'object'),
    CONSTRAINT ck_rules_rule_object CHECK (jsonb_typeof(rule_config) = 'object'),
    CONSTRAINT ck_rules_hyperparameters_object CHECK (jsonb_typeof(hyperparameters) = 'object'),
    CONSTRAINT ck_rules_model_object CHECK (jsonb_typeof(model_config) = 'object'),
    CONSTRAINT ck_rules_agent_object CHECK (jsonb_typeof(agent_config) = 'object'),
    CONSTRAINT ck_rules_guardrail_object CHECK (jsonb_typeof(guardrail_config) = 'object'),
    CONSTRAINT ck_rules_fallback_object CHECK (jsonb_typeof(fallback_config) = 'object'),
    CONSTRAINT ck_rules_metadata_object CHECK (jsonb_typeof(metadata) = 'object')
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_simulation_rules_active_environment
    ON edp.edp_simulation_rules (tenant_id, rule_set_key, environment)
    WHERE status = 'active';
CREATE INDEX IF NOT EXISTS ix_simulation_rules_lookup
    ON edp.edp_simulation_rules (tenant_id, rule_set_key, environment, version DESC);
CREATE INDEX IF NOT EXISTS ix_simulation_rules_agents_gin
    ON edp.edp_simulation_rules USING GIN (agent_config jsonb_path_ops);

COMMENT ON TABLE edp.edp_simulation_rules IS
'Immutable, versioned simulation release manifest. Stores runtime settings and references to model artifacts; it does not store model binaries or per-run results.';

-- Freeze configuration sections after a draft is promoted. Create a new version for changes.
CREATE OR REPLACE FUNCTION edp.prevent_published_rule_config_mutation()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF OLD.status <> 'draft' AND (
        NEW.simulation_config IS DISTINCT FROM OLD.simulation_config OR
        NEW.feature_config IS DISTINCT FROM OLD.feature_config OR
        NEW.objective_config IS DISTINCT FROM OLD.objective_config OR
        NEW.rule_config IS DISTINCT FROM OLD.rule_config OR
        NEW.hyperparameters IS DISTINCT FROM OLD.hyperparameters OR
        NEW.model_config IS DISTINCT FROM OLD.model_config OR
        NEW.agent_config IS DISTINCT FROM OLD.agent_config OR
        NEW.guardrail_config IS DISTINCT FROM OLD.guardrail_config OR
        NEW.fallback_config IS DISTINCT FROM OLD.fallback_config OR
        NEW.engine_mode IS DISTINCT FROM OLD.engine_mode OR
        NEW.engine_version IS DISTINCT FROM OLD.engine_version OR
        NEW.config_schema_version IS DISTINCT FROM OLD.config_schema_version
    ) THEN
        RAISE EXCEPTION 'Published simulation rule sets are immutable. Create a new version.';
    END IF;
    NEW.updated_at := NOW();
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_freeze_published_rule_config ON edp.edp_simulation_rules;
CREATE TRIGGER trg_freeze_published_rule_config
BEFORE UPDATE ON edp.edp_simulation_rules
FOR EACH ROW EXECUTE FUNCTION edp.prevent_published_rule_config_mutation();

-- -----------------------------------------------------------------------------
-- Sample data. IDs are fixed so the sample can be re-run after truncation.
-- -----------------------------------------------------------------------------
-- Demo tenant: 00000000-0000-4000-8000-000000000001
-- Demo city:   10000000-0000-4000-8000-000000000001

INSERT INTO edp.edp_weather_data (
    weather_id, tenant_id, city_id, region_id, grid_cell_id, valid_at, issued_at,
    data_kind, temperature_c, precipitation_mm, humidity_pct, wind_speed_kmh,
    wind_gust_kmh, soil_moisture_pct, flood_probability, heat_stress_index,
    source_name, source_version, source_record_key, quality_score, features
) VALUES
(
    '20000000-0000-4000-8000-000000000001',
    '00000000-0000-4000-8000-000000000001', '10000000-0000-4000-8000-000000000001',
    'river_east', 'grid-01', '2026-06-01 08:00:00+07', NULL,
    'synthetic', 31.20, 18.50, 82.00, 14.00, 22.00, 71.00, 0.18000, 0.64000,
    'eudapolis_demo_generator', '1.0', 'weather-river-east-20260601-08', 1.0000,
    '{"monsoon_phase":"active","river_level_m":2.4,"drainage_capacity_index":0.72}'::JSONB
),
(
    '20000000-0000-4000-8000-000000000002',
    '00000000-0000-4000-8000-000000000001', '10000000-0000-4000-8000-000000000001',
    'river_west', 'grid-02', '2026-06-01 08:00:00+07', NULL,
    'synthetic', 30.70, 12.00, 78.00, 11.00, 18.00, 64.00, 0.12000, 0.59000,
    'eudapolis_demo_generator', '1.0', 'weather-river-west-20260601-08', 1.0000,
    '{"monsoon_phase":"active","river_level_m":2.1,"drainage_capacity_index":0.80}'::JSONB
),
(
    '20000000-0000-4000-8000-000000000003',
    '00000000-0000-4000-8000-000000000001', '10000000-0000-4000-8000-000000000001',
    'central', 'grid-03', '2026-06-02 08:00:00+07', '2026-06-01 06:00:00+07',
    'forecast', 33.40, 42.00, 88.00, 19.00, 29.00, 79.00, 0.41000, 0.78000,
    'eudapolis_demo_generator', '1.0', 'weather-central-forecast-20260602-08', 0.9700,
    '{"monsoon_phase":"active","river_level_forecast_m":3.0,"drainage_capacity_index":0.69}'::JSONB
)
ON CONFLICT (weather_id) DO NOTHING;

INSERT INTO edp.edp_economics_data (
    economic_id, tenant_id, city_id, region_id, period_start, period_end,
    indicator_code, sector_code, value_numeric, unit_code, currency_code,
    data_kind, source_name, source_version, source_record_key, quality_score, dimensions
) VALUES
('30000000-0000-4000-8000-000000000001','00000000-0000-4000-8000-000000000001','10000000-0000-4000-8000-000000000001','central','2026-01-01','2026-03-31','GDP_GROWTH_YOY','all',3.200000,'percent',NULL,'synthetic','eudapolis_demo_generator','1.0','econ-gdp-q1-2026',1.0000,'{"base_year":2025}'::JSONB),
('30000000-0000-4000-8000-000000000002','00000000-0000-4000-8000-000000000001','10000000-0000-4000-8000-000000000001','central','2026-01-01','2026-03-31','UNEMPLOYMENT_RATE','all',4.800000,'percent',NULL,'synthetic','eudapolis_demo_generator','1.0','econ-unemployment-q1-2026',1.0000,'{"labor_force_definition":"demo_v1"}'::JSONB),
('30000000-0000-4000-8000-000000000003','00000000-0000-4000-8000-000000000001','10000000-0000-4000-8000-000000000001','central','2026-01-01','2026-03-31','CPI_INFLATION_YOY','all',3.100000,'percent',NULL,'synthetic','eudapolis_demo_generator','1.0','econ-cpi-q1-2026',1.0000,'{"basket_version":"demo_v1"}'::JSONB),
('30000000-0000-4000-8000-000000000004','00000000-0000-4000-8000-000000000001','10000000-0000-4000-8000-000000000001','central','2026-01-01','2026-03-31','MEDIAN_MONTHLY_WAGE','all',1850.000000,'currency_per_month','USD','synthetic','eudapolis_demo_generator','1.0','econ-wage-q1-2026',1.0000,'{"nominal":true}'::JSONB),
('30000000-0000-4000-8000-000000000005','00000000-0000-4000-8000-000000000001','10000000-0000-4000-8000-000000000001','central','2026-01-01','2026-03-31','RENT_INDEX','housing',112.300000,'index_2020_100',NULL,'synthetic','eudapolis_demo_generator','1.0','econ-rent-q1-2026',1.0000,'{"base_period":"2020-01"}'::JSONB),
('30000000-0000-4000-8000-000000000006','00000000-0000-4000-8000-000000000001','10000000-0000-4000-8000-000000000001','central','2026-01-01','2026-03-31','ENERGY_PRICE','utilities',0.140000,'currency_per_kwh','USD','synthetic','eudapolis_demo_generator','1.0','econ-energy-q1-2026',1.0000,'{"tariff_type":"average_retail"}'::JSONB),
('30000000-0000-4000-8000-000000000007','00000000-0000-4000-8000-000000000001','10000000-0000-4000-8000-000000000001','central','2026-01-01','2026-03-31','TAX_REVENUE','public',2450000.000000,'currency_per_month','USD','synthetic','eudapolis_demo_generator','1.0','econ-tax-q1-2026',1.0000,'{"collection_basis":"cash"}'::JSONB),
('30000000-0000-4000-8000-000000000008','00000000-0000-4000-8000-000000000001','10000000-0000-4000-8000-000000000001','central','2026-01-01','2026-03-31','CONSTRUCTION_COST_INDEX','construction',118.000000,'index_2020_100',NULL,'synthetic','eudapolis_demo_generator','1.0','econ-construction-q1-2026',1.0000,'{"base_period":"2020-01"}'::JSONB)
ON CONFLICT (economic_id) DO NOTHING;

INSERT INTO edp.edp_demographics_data (
    demographic_id, tenant_id, city_id, region_id, period_start, period_end,
    cohort_scheme, cohort_key, age_band, income_band, household_type,
    population_count, net_migration_count, employment_rate_pct, median_income,
    income_currency, education_index, vulnerability_index, data_kind,
    source_name, source_version, source_record_key, quality_score, attributes
) VALUES
('40000000-0000-4000-8000-000000000001','00000000-0000-4000-8000-000000000001','10000000-0000-4000-8000-000000000001','central','2026-01-01','2026-01-31','age_band_v1','age_00_17','0-17','all','all',1800,-20,NULL,NULL,NULL,0.68000,0.42000,'synthetic','eudapolis_demo_generator','1.0','demo-demo-age-00-17-2026-01',1.0000,'{"school_enrollment_rate_pct":91.0}'::JSONB),
('40000000-0000-4000-8000-000000000002','00000000-0000-4000-8000-000000000001','10000000-0000-4000-8000-000000000001','central','2026-01-01','2026-01-31','age_band_v1','age_18_64','18-64','all','all',6900,85,92.50,1850.0000,'USD',0.74000,0.18000,'synthetic','eudapolis_demo_generator','1.0','demo-demo-age-18-64-2026-01',1.0000,'{"labor_force_participation_pct":76.0}'::JSONB),
('40000000-0000-4000-8000-000000000003','00000000-0000-4000-8000-000000000001','10000000-0000-4000-8000-000000000001','central','2026-01-01','2026-01-31','age_band_v1','age_65_plus','65+','all','all',1300,15,15.00,900.0000,'USD',0.55000,0.61000,'synthetic','eudapolis_demo_generator','1.0','demo-demo-age-65-plus-2026-01',1.0000,'{"care_dependency_index":0.58}'::JSONB)
ON CONFLICT (demographic_id) DO NOTHING;

INSERT INTO edp.edp_simulation_rules (
    rule_set_id, tenant_id, rule_set_key, version, name, description,
    environment, status, engine_mode, engine_version, config_schema_version,
    simulation_config, feature_config, objective_config, rule_config,
    hyperparameters, model_config, agent_config, guardrail_config,
    fallback_config, metadata, config_checksum, created_by, activated_at
) VALUES (
    '50000000-0000-4000-8000-000000000001',
    '00000000-0000-4000-8000-000000000001',
    'eudapolis_hybrid_city_engine', 1,
    'Eudapolis Hybrid City Engine v1',
    'Baseline 100-year city simulation with deterministic constraints and ML forecasting agents.',
    'dev', 'active', 'hybrid', '0.1.0', '1.0.0',

    '{
      "time_horizon_years": 100,
      "time_step_years": 10,
      "population_growth_rate_per_decade": 0.06,
      "population_per_home": 10,
      "initial_resilience": 100,
      "monte_carlo_samples": 100,
      "random_seed_policy": "provided_by_run_request"
    }'::JSONB,

    '{
      "schema_version": "city_features.v1",
      "weather": ["temperature_c", "precipitation_mm", "humidity_pct", "flood_probability", "heat_stress_index"],
      "economics": ["GDP_GROWTH_YOY", "UNEMPLOYMENT_RATE", "CPI_INFLATION_YOY", "MEDIAN_MONTHLY_WAGE", "RENT_INDEX", "ENERGY_PRICE"],
      "demographics": ["population_count", "net_migration_count", "employment_rate_pct", "education_index", "vulnerability_index"],
      "city_state": ["home_count", "factory_count", "market_count", "clinic_count", "school_count", "park_count", "hall_count", "bridge_count", "pollution_exposure", "green_access", "employment_capacity"]
    }'::JSONB,

    '{
      "metric_targets": {"wellbeing": 70, "wealth": 70, "happiness": 70},
      "metric_bounds": [0, 100],
      "success_criteria": "wellbeing >= 70 AND wealth >= 70 AND happiness >= 70 AND resilience >= 70",
      "metric_weights": {"wellbeing": 0.333333, "wealth": 0.333333, "happiness": 0.333334},
      "score_formula_version": "eudapolis_score_v1"
    }'::JSONB,

    '{
      "baseline_version": "game_rules_v1",
      "terrain": {"bridge": "river_only", "all_other_buildings": "land_only"},
      "building_costs_energy": {"home": 2, "factory": 4, "market": 4, "bridge": 6, "park": 3, "clinic": 5, "hall": 5, "school": 5},
      "building_mastery": {"base_efficiency": 0.5, "score_divisor": 6, "unlock_score_min": 3, "efficiency_formula": "0.5 + book_score / 6"},
      "population": {"people_per_home": 10},
      "economy": {"factory_jobs_per_building": 12, "market_jobs_per_building": 8},
      "proximity": {"distance_metric": "chebyshev", "factory_pollution_radius_tiles": 2, "park_market_reach_radius_tiles": 2, "pollution_contribution_formula": "1 / max(distance, 1)"},
      "coverage": {"clinic_capacity_per_building": 30, "school_capacity_per_building": 30, "market_capacity_per_building": 40},
      "events": {
        "recession": {"year": 30, "diversity_sectors": ["factory", "market", "school"], "wealth_penalty_max": 30},
        "flood": {"year": 50, "clinic_protection_capacity": 30, "park_protection_capacity": 10, "wellbeing_penalty_max": 35},
        "unrest": {"year": 70, "happiness_trigger_below": 55, "happiness_penalty": 15, "resilience_hit": 10}
      },
      "resilience": {"initial": 100, "delta_if_min_metric_gte_70": 6, "delta_if_min_metric_gte_50": -4, "delta_if_min_metric_gte_35": -15, "delta_otherwise": -30}
    }'::JSONB,

    '{
      "simulation": {"prediction_quantiles": [0.1, 0.5, 0.9], "monte_carlo_samples": 100, "max_parallel_agents": 4, "uncertainty_policy": "fallback_when_interval_too_wide"},
      "agent_runtime": {"default_timeout_seconds": 45, "default_max_retries": 2, "max_llm_output_tokens": 2500},
      "model_training_snapshot": {
        "climate_risk": {"algorithm": "LightGBM", "n_estimators": 400, "learning_rate": 0.03, "num_leaves": 31},
        "economic_forecast": {"algorithm": "LightGBM", "n_estimators": 500, "learning_rate": 0.025, "num_leaves": 31},
        "demographic_forecast": {"algorithm": "LightGBM", "n_estimators": 300, "learning_rate": 0.04, "num_leaves": 23}
      }
    }'::JSONB,

    '{
      "registry": "MLflow",
      "models": [
        {"model_key": "climate_risk", "model_uri": "models:/eudapolis.climate_risk/1", "algorithm": "lightgbm", "task": "probabilistic_regression", "input_contract": "weather_features.v1", "output_contract": "climate_risk.v1", "fallback": "deterministic_weather_rules"},
        {"model_key": "economic_forecast", "model_uri": "models:/eudapolis.economic_forecast/1", "algorithm": "lightgbm", "task": "multi_target_forecast", "input_contract": "economics_features.v1", "output_contract": "economics_forecast.v1", "fallback": "trend_and_shock_rules"},
        {"model_key": "demographic_forecast", "model_uri": "models:/eudapolis.demographic_forecast/1", "algorithm": "lightgbm", "task": "cohort_forecast", "input_contract": "demographics_features.v1", "output_contract": "demographics_forecast.v1", "fallback": "cohort_growth_rules"}
      ]
    }'::JSONB,

    '{
      "execution_graph": [
        {"step": 10, "agent_id": "climate_forecaster", "depends_on": []},
        {"step": 20, "agent_id": "economy_forecaster", "depends_on": []},
        {"step": 30, "agent_id": "demographics_forecaster", "depends_on": []},
        {"step": 40, "agent_id": "urban_planning_advisor", "depends_on": ["climate_forecaster", "economy_forecaster", "demographics_forecaster"]},
        {"step": 50, "agent_id": "resilience_critic", "depends_on": ["urban_planning_advisor"]}
      ],
      "agents": [
        {"agent_id": "climate_forecaster", "agent_type": "ml_predictor", "enabled": true, "model_key": "climate_risk", "purpose": "Predict heat, rainfall and flood risk by region and decade.", "timeout_seconds": 30, "max_retries": 2, "on_failure": "deterministic_fallback", "output_contract": "climate_risk.v1"},
        {"agent_id": "economy_forecaster", "agent_type": "ml_predictor", "enabled": true, "model_key": "economic_forecast", "purpose": "Forecast employment, inflation, wages, rents and economic shocks.", "timeout_seconds": 30, "max_retries": 2, "on_failure": "deterministic_fallback", "output_contract": "economics_forecast.v1"},
        {"agent_id": "demographics_forecaster", "agent_type": "ml_predictor", "enabled": true, "model_key": "demographic_forecast", "purpose": "Forecast cohort population, migration and vulnerability.", "timeout_seconds": 30, "max_retries": 2, "on_failure": "deterministic_fallback", "output_contract": "demographics_forecast.v1"},
        {"agent_id": "urban_planning_advisor", "agent_type": "llm_planner", "enabled": true, "provider_ref": "EDP_LLM_PROVIDER", "model_ref": "EDP_PLANNER_MODEL", "purpose": "Propose constrained planning interventions; never write final metrics directly.", "allowed_tools": ["read_city_state", "evaluate_placement", "compare_scenarios"], "timeout_seconds": 45, "max_retries": 1, "on_failure": "skip_advice", "output_contract": "planning_recommendations.v1"},
        {"agent_id": "resilience_critic", "agent_type": "deterministic_critic", "enabled": true, "purpose": "Validate policy proposals, physical bounds and city objective trade-offs.", "timeout_seconds": 10, "max_retries": 0, "on_failure": "block_unsafe_action", "output_contract": "policy_validation.v1"}
      ]
    }'::JSONB,

    '{
      "metric_bounds": {"min": 0, "max": 100},
      "population_min": 0,
      "probability_bounds": [0, 1],
      "max_population_change_per_decade_pct": 25,
      "max_economic_metric_change_pct_per_decade": 40,
      "minimum_model_confidence": 0.65,
      "llm_must_not_write_final_metrics": true,
      "all_placement_actions_require_rule_validation": true
    }'::JSONB,

    '{
      "model_failure": "use_versioned_deterministic_baseline",
      "low_confidence": "use_conservative_prediction_and_flag_uncertainty",
      "agent_timeout": "continue_if_optional_else_abort_step",
      "invalid_agent_output": "reject_output_and_record_validation_error"
    }'::JSONB,

    '{
      "owner": "Eudapolis Simulation Team",
      "purpose": "Learning-driven urban planning and 100-year resilience simulation",
      "tags": ["urban-planning", "multi-agent", "hybrid-ml", "education"],
      "demo_data": true,
      "change_log": ["v1: initial deterministic baseline plus forecast-agent configuration"]
    }'::JSONB,
    'demo-config-sha256-placeholder', 'system', NOW()
)
ON CONFLICT (rule_set_id) DO NOTHING;

-- -----------------------------------------------------------------------------
-- Example read queries
-- -----------------------------------------------------------------------------

-- Latest weather rows for a city/region (include forecast data only when issued by cutoff).
-- SELECT * FROM edp.edp_weather_data
-- WHERE tenant_id = '00000000-0000-4000-8000-000000000001'
--   AND city_id = '10000000-0000-4000-8000-000000000001'
--   AND region_id = 'central'
-- ORDER BY valid_at DESC;

-- Most recent value per economic indicator.
-- SELECT DISTINCT ON (indicator_code) indicator_code, value_numeric, unit_code, period_end
-- FROM edp.edp_economics_data
-- WHERE tenant_id = '00000000-0000-4000-8000-000000000001'
--   AND city_id = '10000000-0000-4000-8000-000000000001'
--   AND region_id = 'central'
-- ORDER BY indicator_code, period_end DESC;

-- Total population under one mutually exclusive cohort scheme.
-- SELECT SUM(population_count) AS total_population
-- FROM edp.edp_demographics_data
-- WHERE tenant_id = '00000000-0000-4000-8000-000000000001'
--   AND city_id = '10000000-0000-4000-8000-000000000001'
--   AND region_id = 'central'
--   AND cohort_scheme = 'age_band_v1'
--   AND period_end = DATE '2026-01-31';

-- Resolve the active rule set and its agent list.
-- SELECT rule_set_id, version, engine_mode, agent_config -> 'agents' AS agents
-- FROM edp.edp_simulation_rules
-- WHERE tenant_id = '00000000-0000-4000-8000-000000000001'
--   AND rule_set_key = 'eudapolis_hybrid_city_engine'
--   AND environment = 'dev' AND status = 'active';
