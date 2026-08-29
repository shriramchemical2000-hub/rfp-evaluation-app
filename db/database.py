"""
Database access layer for the Agentic RFP Evaluation app.

Every read/write to SQLite goes through this module so the rest of the
codebase (Streamlit UI, agents, tools) never writes raw SQL inline.
"""

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, date
from typing import Any

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "rfp_evaluation.db")
SCHEMA_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "schema.sql")


def _json_default(obj: Any):
    if isinstance(obj, (datetime, date)):
        return obj.isoformat()
    raise TypeError(f"Object of type {type(obj)} is not JSON serializable")


@contextmanager
def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    """Create tables if they do not already exist. Safe to call every app start."""
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    with open(SCHEMA_PATH, "r") as f:
        schema_sql = f.read()
    with get_connection() as conn:
        conn.executescript(schema_sql)


def seed_default_criteria(force: bool = False):
    """Insert the five example criteria from the project brief if the table is empty."""
    default_criteria = [
        ("Technical Capability", "Architecture, integrations, scalability, technical fit", 0.30, 10),
        ("Implementation Plan", "Timeline, milestones, staffing, risk plan", 0.20, 10),
        ("Commercial Value", "Pricing clarity, total cost, assumptions", 0.20, 10),
        ("Security & Compliance", "Controls, certifications, privacy, auditability", 0.20, 10),
        ("Support & Experience", "Support model, similar projects, references", 0.10, 10),
    ]
    with get_connection() as conn:
        if force:
            conn.execute("DELETE FROM evaluation_criteria")
        count = conn.execute("SELECT COUNT(*) AS c FROM evaluation_criteria").fetchone()["c"]
        if count == 0:
            conn.executemany(
                """INSERT INTO evaluation_criteria (name, description, weight, max_score, is_active)
                   VALUES (?, ?, ?, ?, 1)""",
                default_criteria,
            )


# ---------------------------------------------------------------------------
# Criteria
# ---------------------------------------------------------------------------

def get_active_criteria() -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM evaluation_criteria WHERE is_active = 1 ORDER BY criterion_id"
        ).fetchall()
        return [dict(r) for r in rows]


def get_all_criteria() -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM evaluation_criteria ORDER BY criterion_id").fetchall()
        return [dict(r) for r in rows]


def active_weights_total() -> float:
    criteria = get_active_criteria()
    return round(sum(c["weight"] for c in criteria), 4)


def upsert_criterion(criterion_id: int | None, name: str, description: str, weight: float,
                      max_score: int, is_active: bool):
    with get_connection() as conn:
        if criterion_id:
            conn.execute(
                """UPDATE evaluation_criteria
                   SET name=?, description=?, weight=?, max_score=?, is_active=?
                   WHERE criterion_id=?""",
                (name, description, weight, max_score, int(is_active), criterion_id),
            )
        else:
            conn.execute(
                """INSERT INTO evaluation_criteria (name, description, weight, max_score, is_active)
                   VALUES (?, ?, ?, ?, ?)""",
                (name, description, weight, max_score, int(is_active)),
            )


def set_criterion_active(criterion_id: int, is_active: bool):
    with get_connection() as conn:
        conn.execute(
            "UPDATE evaluation_criteria SET is_active=? WHERE criterion_id=?",
            (int(is_active), criterion_id),
        )


# ---------------------------------------------------------------------------
# RFP runs
# ---------------------------------------------------------------------------

def create_rfp_run(rfp_run_id: str, criteria_snapshot: list[dict]):
    with get_connection() as conn:
        conn.execute(
            """INSERT INTO rfp_runs (rfp_run_id, status, criteria_snapshot, warnings)
               VALUES (?, 'in_progress', ?, ?)""",
            (rfp_run_id, json.dumps(criteria_snapshot, default=_json_default), json.dumps([])),
        )


def update_run_status(rfp_run_id: str, status: str, warnings: list[str] | None = None):
    with get_connection() as conn:
        if warnings is not None:
            conn.execute(
                "UPDATE rfp_runs SET status=?, warnings=? WHERE rfp_run_id=?",
                (status, json.dumps(warnings), rfp_run_id),
            )
        else:
            conn.execute("UPDATE rfp_runs SET status=? WHERE rfp_run_id=?", (status, rfp_run_id))


def get_run(rfp_run_id: str) -> dict | None:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM rfp_runs WHERE rfp_run_id=?", (rfp_run_id,)).fetchone()
        return dict(row) if row else None


def list_runs() -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM rfp_runs ORDER BY created_at DESC").fetchall()
        return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# Supplier results
# ---------------------------------------------------------------------------

def save_supplier_result(rfp_run_id: str, supplier_name: str, submission_date: str,
                          experience_rating: float, absolute_score: float, ppi: float,
                          final_rank: int, result_detail: dict):
    with get_connection() as conn:
        conn.execute(
            """INSERT INTO supplier_results
               (rfp_run_id, supplier_name, submission_date, experience_rating,
                absolute_score, ppi, final_rank, result_json)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                rfp_run_id, supplier_name, submission_date, experience_rating,
                absolute_score, ppi, final_rank,
                json.dumps(result_detail, default=_json_default),
            ),
        )


def get_results_for_run(rfp_run_id: str) -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM supplier_results WHERE rfp_run_id=? ORDER BY final_rank ASC",
            (rfp_run_id,),
        ).fetchall()
        results = []
        for r in rows:
            d = dict(r)
            d["result_json"] = json.loads(d["result_json"])
            results.append(d)
        return results


def clear_results_for_run(rfp_run_id: str):
    with get_connection() as conn:
        conn.execute("DELETE FROM supplier_results WHERE rfp_run_id=?", (rfp_run_id,))
