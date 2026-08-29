-- Agentic RFP Evaluation and Supplier Ranking
-- SQLite schema

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS evaluation_criteria (
    criterion_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL,
    description     TEXT NOT NULL,
    weight          REAL NOT NULL,          -- fraction of 100%, e.g. 0.30 for 30%
    max_score       INTEGER NOT NULL DEFAULT 10,
    is_active       INTEGER NOT NULL DEFAULT 1,  -- 1 = active, 0 = inactive
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS rfp_runs (
    rfp_run_id      TEXT PRIMARY KEY,        -- UUID string
    created_at      TEXT NOT NULL DEFAULT (datetime('now')),
    status          TEXT NOT NULL DEFAULT 'in_progress',  -- in_progress | completed | failed
    criteria_snapshot TEXT,                  -- JSON snapshot of active criteria used for this run
    warnings        TEXT                     -- JSON list of validation warnings across the run
);

CREATE TABLE IF NOT EXISTS supplier_results (
    result_id           INTEGER PRIMARY KEY AUTOINCREMENT,
    rfp_run_id          TEXT NOT NULL REFERENCES rfp_runs(rfp_run_id),
    supplier_name       TEXT NOT NULL,
    submission_date     TEXT NOT NULL,       -- ISO date string, used for tie-break #2
    experience_rating   REAL NOT NULL,       -- historical experience rating, used for tie-break #3
    absolute_score      REAL NOT NULL,       -- weighted absolute score (0-100 scale)
    ppi                 REAL NOT NULL,       -- Peer Performance Index (0-100 scale)
    final_rank          INTEGER NOT NULL,
    result_json         TEXT NOT NULL,       -- full per-criterion detail: scores, benchmarks, gaps, evidence
    created_at          TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_supplier_results_run ON supplier_results(rfp_run_id);
