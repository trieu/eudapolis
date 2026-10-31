-- PROPOSAL ONLY: this edp run ledger is not the application's implemented run table.
-- Do not run it as an application migration; see database_schema.md.
-- OPTIONAL PHASE 2: run ledger for deterministic replay, audit, comparison and debugging.
-- The four core tables describe source data and the release manifest. They do not store run history.

CREATE TABLE IF NOT EXISTS edp.edp_simulation_runs (
    run_id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id               UUID NOT NULL,
    city_id                 UUID NOT NULL,
    rule_set_id             UUID NOT NULL REFERENCES edp.edp_simulation_rules(rule_set_id),
    scenario_id             TEXT,
    run_type                TEXT NOT NULL DEFAULT 'hybrid'
                            CHECK (run_type IN ('baseline', 'ml', 'hybrid', 'multi_agent')),
    status                  TEXT NOT NULL DEFAULT 'queued'
                            CHECK (status IN ('queued', 'running', 'succeeded', 'failed', 'cancelled')),
    random_seed             BIGINT NOT NULL,
    requested_horizon_years INTEGER NOT NULL CHECK (requested_horizon_years > 0),

    -- Immutable lineage snapshot: exact versions, data cutoffs and fingerprints used by this run.
    resolved_model_versions JSONB NOT NULL DEFAULT '{}'::JSONB,
    input_manifest          JSONB NOT NULL DEFAULT '{}'::JSONB,
    rule_snapshot           JSONB NOT NULL DEFAULT '{}'::JSONB,

    final_metrics           JSONB NOT NULL DEFAULT '{}'::JSONB,
    outcome                 TEXT CHECK (outcome IN ('flourishing', 'fragile', 'collapsed')),
    weakest_index           TEXT,
    collapse_year           INTEGER,
    artifact_uri            TEXT,
    error_detail            JSONB NOT NULL DEFAULT '{}'::JSONB,
    started_at              TIMESTAMPTZ,
    completed_at            TIMESTAMPTZ,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT ck_run_completion CHECK (completed_at IS NULL OR started_at IS NOT NULL)
);

CREATE INDEX IF NOT EXISTS ix_simulation_runs_city_created
    ON edp.edp_simulation_runs (tenant_id, city_id, created_at DESC);
CREATE INDEX IF NOT EXISTS ix_simulation_runs_rule_set
    ON edp.edp_simulation_runs (rule_set_id, created_at DESC);
CREATE INDEX IF NOT EXISTS ix_simulation_runs_status
    ON edp.edp_simulation_runs (status, created_at DESC);

-- Optional step trace: one row per agent execution / simulation timestep.
CREATE TABLE IF NOT EXISTS edp.edp_simulation_run_steps (
    run_step_id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id                  UUID NOT NULL REFERENCES edp.edp_simulation_runs(run_id) ON DELETE CASCADE,
    simulation_year         INTEGER,
    step_number             INTEGER NOT NULL,
    agent_id                TEXT NOT NULL,
    status                  TEXT NOT NULL CHECK (status IN ('queued', 'running', 'succeeded', 'failed', 'skipped')),
    model_uri               TEXT,
    input_payload           JSONB NOT NULL DEFAULT '{}'::JSONB,
    output_payload          JSONB NOT NULL DEFAULT '{}'::JSONB,
    validation_result       JSONB NOT NULL DEFAULT '{}'::JSONB,
    latency_ms              INTEGER,
    token_usage              JSONB NOT NULL DEFAULT '{}'::JSONB,
    error_detail            JSONB NOT NULL DEFAULT '{}'::JSONB,
    started_at              TIMESTAMPTZ,
    completed_at            TIMESTAMPTZ,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_run_step_latency CHECK (latency_ms IS NULL OR latency_ms >= 0)
);

CREATE INDEX IF NOT EXISTS ix_run_steps_trace
    ON edp.edp_simulation_run_steps (run_id, step_number, created_at);
CREATE INDEX IF NOT EXISTS ix_run_steps_agent
    ON edp.edp_simulation_run_steps (agent_id, created_at DESC);
