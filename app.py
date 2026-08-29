"""
Agentic RFP Evaluation and Supplier Ranking - Streamlit app.

Screens:
  - Criteria           : view/manage active evaluation criteria & weights
  - Supplier Input      : upload PDFs, enter metadata, run a batch evaluation
  - Leaderboard          : rank, supplier, absolute score, PPI, dates, experience
  - Detailed Scorecard   : per-criterion score, benchmark, gap, relative %, evidence
  - Run Details           : RFP_RUN_ID, warnings, tie-break explanation, JSON download
"""

import json
import os
import sys

import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from google import genai

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from db import database
from agents import orchestrator

load_dotenv()

st.set_page_config(page_title="Agentic RFP Evaluation", page_icon="\U0001F4CB", layout="wide")

database.init_db()
database.seed_default_criteria()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def get_gemini_client():
    api_key = os.environ.get("GEMINI_API_KEY") or st.secrets.get("GEMINI_API_KEY", None) \
        if hasattr(st, "secrets") else os.environ.get("GEMINI_API_KEY")
    if not api_key:
        st.error("No GEMINI_API_KEY found. Set it as an environment variable or in "
                 "Streamlit secrets (.streamlit/secrets.toml) before running an evaluation.")
        st.stop()
    return genai.Client(api_key=api_key)


def init_session_state():
    st.session_state.setdefault("last_run_id", None)
    st.session_state.setdefault("last_results", None)
    st.session_state.setdefault("last_warnings", None)
    st.session_state.setdefault("supplier_rows", [{"name": "", "date": None, "experience": 5.0, "file": None}])


init_session_state()


# ---------------------------------------------------------------------------
# Sidebar navigation
# ---------------------------------------------------------------------------

st.sidebar.title("\U0001F4CB RFP Evaluation")
screen = st.sidebar.radio(
    "Navigate",
    ["Criteria", "Supplier Input", "Leaderboard", "Detailed Scorecard", "Run Details"],
)

past_runs = database.list_runs()
if past_runs:
    st.sidebar.divider()
    st.sidebar.caption("Load a past run")
    run_options = {f"{r['rfp_run_id'][:8]}... ({r['status']}, {r['created_at']})": r["rfp_run_id"]
                   for r in past_runs}
    chosen_label = st.sidebar.selectbox("RFP Run", list(run_options.keys()))
    if st.sidebar.button("Load this run"):
        chosen_id = run_options[chosen_label]
        loaded = orchestrator.load_run_for_display(chosen_id)
        st.session_state["last_run_id"] = chosen_id
        st.session_state["last_results"] = _db_results_to_display(loaded["results"]) if loaded["results"] else []
        run_row = loaded["run"]
        st.session_state["last_warnings"] = json.loads(run_row["warnings"]) if run_row and run_row["warnings"] else []
        st.sidebar.success("Loaded.")


def _db_results_to_display(db_results: list[dict]) -> list[dict]:
    """Convert rows straight from SQLite (result_json already parsed) into the
    same shape run_batch_evaluation returns, so both code paths can share
    the Leaderboard / Detailed Scorecard rendering code."""
    display = []
    for r in db_results:
        rj = r["result_json"]
        display.append({
            "supplier_name": r["supplier_name"],
            "submission_date": r["submission_date"],
            "experience_rating": r["experience_rating"],
            "absolute_score": r["absolute_score"],
            "ppi": r["ppi"],
            "final_rank": r["final_rank"],
            "criterion_detail": rj["criterion_detail"],
            "risks": rj["risks"],
            "overall_summary": rj["overall_summary"],
            "tie_break_note": rj.get("tie_break_note", ""),
        })
    return display


# ---------------------------------------------------------------------------
# Screen: Criteria
# ---------------------------------------------------------------------------

if screen == "Criteria":
    st.header("Active Evaluation Criteria")
    st.caption("Criteria and weights are loaded fresh from SQLite before every evaluation run. "
               "Deactivate, edit, or add criteria below without touching any prompt code.")

    all_criteria = database.get_all_criteria()
    df = pd.DataFrame(all_criteria)
    if not df.empty:
        df_display = df[["criterion_id", "name", "description", "weight", "max_score", "is_active"]].copy()
        df_display["weight"] = (df_display["weight"] * 100).round(1).astype(str) + "%"
        df_display["is_active"] = df_display["is_active"].map({1: "Active", 0: "Inactive"})
        st.dataframe(df_display, use_container_width=True, hide_index=True)

    active_total = database.active_weights_total()
    if abs(active_total - 1.0) < 1e-6:
        st.success(f"Active criteria weights total {active_total*100:.0f}% - ready to evaluate.")
    else:
        st.warning(f"Active criteria weights total {active_total*100:.1f}%, not 100%. "
                   f"Adjust weights below before running an evaluation.")

    st.divider()
    st.subheader("Add / Edit a criterion")
    with st.form("criterion_form"):
        edit_id = st.selectbox(
            "Edit existing (optional)",
            [None] + [c["criterion_id"] for c in all_criteria],
            format_func=lambda x: "New criterion" if x is None else
                next(c["name"] for c in all_criteria if c["criterion_id"] == x),
        )
        existing = next((c for c in all_criteria if c["criterion_id"] == edit_id), None)

        name = st.text_input("Name", value=existing["name"] if existing else "")
        description = st.text_area("Description (what the LLM should inspect)",
                                    value=existing["description"] if existing else "")
        col1, col2, col3 = st.columns(3)
        weight_pct = col1.number_input("Weight (%)", min_value=0.0, max_value=100.0,
                                        value=(existing["weight"] * 100) if existing else 10.0, step=5.0)
        max_score = col2.number_input("Max score", min_value=1, max_value=100,
                                       value=existing["max_score"] if existing else 10, step=1)
        is_active = col3.checkbox("Active", value=bool(existing["is_active"]) if existing else True)

        if st.form_submit_button("Save criterion"):
            if not name.strip():
                st.error("Name is required.")
            else:
                database.upsert_criterion(edit_id, name.strip(), description.strip(),
                                           weight_pct / 100.0, int(max_score), is_active)
                st.success(f"Saved '{name}'.")
                st.rerun()


# ---------------------------------------------------------------------------
# Screen: Supplier Input
# ---------------------------------------------------------------------------

elif screen == "Supplier Input":
    st.header("Upload Supplier Proposals")
    active_criteria = database.get_active_criteria()

    if not active_criteria:
        st.error("No active criteria configured. Go to the Criteria screen first.")
    else:
        total_weight = database.active_weights_total()
        if abs(total_weight - 1.0) > 1e-6:
            st.error(f"Active criteria weights total {total_weight*100:.1f}%, not 100%. "
                     f"Fix this on the Criteria screen before evaluating.")

        st.caption(f"Evaluating against {len(active_criteria)} active criteria: " +
                   ", ".join(c["name"] for c in active_criteria))

        uploaded_files = st.file_uploader(
            "Upload supplier RFP PDFs (you can select multiple files at once)",
            type=["pdf"], accept_multiple_files=True,
        )

        st.subheader("Supplier metadata")
        st.caption("Enter one row per uploaded file, in the same order as uploaded.")

        supplier_inputs = []
        validation_messages = []

        if uploaded_files:
            for i, uf in enumerate(uploaded_files):
                with st.container(border=True):
                    st.markdown(f"**File {i+1}: {uf.name}**")
                    c1, c2, c3 = st.columns(3)
                    supplier_name = c1.text_input("Supplier name", key=f"name_{i}",
                                                   value=os.path.splitext(uf.name)[0].replace("_", " "))
                    submission_date = c2.date_input("Submission date", key=f"date_{i}")
                    experience_rating = c3.number_input("Historical experience rating (0-10)", key=f"exp_{i}",
                                                          min_value=0.0, max_value=10.0, value=5.0, step=0.5)

                    if not supplier_name.strip():
                        validation_messages.append(f"File {i+1} ({uf.name}): supplier name is required.")

                    supplier_inputs.append({
                        "supplier_name": supplier_name.strip(),
                        "submission_date": str(submission_date),
                        "experience_rating": experience_rating,
                        "file_bytes": uf.getvalue(),
                    })

            names = [s["supplier_name"] for s in supplier_inputs]
            if len(names) != len(set(names)):
                validation_messages.append("Supplier names must be unique within a batch.")

        for msg in validation_messages:
            st.warning(msg)

        can_evaluate = bool(uploaded_files) and not validation_messages and active_criteria \
            and abs(database.active_weights_total() - 1.0) < 1e-6

        if st.button("Evaluate batch", type="primary", disabled=not can_evaluate):
            client = get_gemini_client()
            progress_area = st.empty()
            log_lines = []

            def progress_callback(msg):
                log_lines.append(msg)
                progress_area.info("\n\n".join(log_lines[-6:]))

            with st.spinner("Running agentic evaluation pipeline..."):
                try:
                    outcome = orchestrator.run_batch_evaluation(
                        supplier_inputs, client=client, progress_callback=progress_callback
                    )
                    st.session_state["last_run_id"] = outcome["rfp_run_id"]
                    st.session_state["last_results"] = outcome["results"]
                    st.session_state["last_warnings"] = outcome["warnings"]
                    st.success(f"Evaluation complete. RFP_RUN_ID = {outcome['rfp_run_id']}")
                    st.info("Go to the Leaderboard tab to see results.")
                except Exception as e:
                    st.error(f"Evaluation failed: {e}")


# ---------------------------------------------------------------------------
# Screen: Leaderboard
# ---------------------------------------------------------------------------

elif screen == "Leaderboard":
    st.header("Leaderboard")
    results = st.session_state.get("last_results")

    if not results:
        st.info("No run loaded yet. Run a batch evaluation on the Supplier Input screen, "
                "or load a past run from the sidebar.")
    else:
        st.caption(f"RFP_RUN_ID: `{st.session_state.get('last_run_id')}`")
        rows = []
        for r in sorted(results, key=lambda x: x["final_rank"]):
            rows.append({
                "Rank": r["final_rank"],
                "Supplier": r["supplier_name"],
                "Absolute Score": round(r["absolute_score"], 2),
                "PPI": round(r["ppi"], 2),
                "Submission Date": r["submission_date"],
                "Experience Rating": r["experience_rating"],
            })
        df = pd.DataFrame(rows)
        st.dataframe(df, use_container_width=True, hide_index=True)

        st.bar_chart(df.set_index("Supplier")[["Absolute Score", "PPI"]])


# ---------------------------------------------------------------------------
# Screen: Detailed Scorecard
# ---------------------------------------------------------------------------

elif screen == "Detailed Scorecard":
    st.header("Detailed Scorecard")
    results = st.session_state.get("last_results")

    if not results:
        st.info("No run loaded yet. Run a batch evaluation on the Supplier Input screen, "
                "or load a past run from the sidebar.")
    else:
        results_sorted = sorted(results, key=lambda x: x["final_rank"])
        supplier_names = [r["supplier_name"] for r in results_sorted]
        chosen = st.selectbox("Select supplier", supplier_names)
        r = next(x for x in results_sorted if x["supplier_name"] == chosen)

        col1, col2, col3 = st.columns(3)
        col1.metric("Final Rank", r["final_rank"])
        col2.metric("Absolute Score", f"{r['absolute_score']:.2f}")
        col3.metric("PPI", f"{r['ppi']:.2f}")

        st.subheader("Overall summary")
        st.write(r.get("overall_summary") or "-")

        if r.get("risks"):
            st.subheader("Risks flagged")
            for risk in r["risks"]:
                st.write(f"- {risk}")

        st.subheader("Per-criterion breakdown")
        rows = []
        for c in r["criterion_detail"]:
            rows.append({
                "Criterion": c["criterion_name"],
                "Score": f"{c['score']}/{c['max_score']}",
                "Weight": f"{c['weight']*100:.0f}%",
                "Benchmark": c["benchmark"],
                "Gap": c["gap"],
                "Relative %": f"{c['relative_pct']:.1f}%",
            })
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

        st.subheader("Evidence & justification")
        for c in r["criterion_detail"]:
            with st.expander(f"{c['criterion_name']} - score {c['score']}/{c['max_score']}"):
                st.markdown(f"**Justification:** {c['justification'] or '-'}")
                st.markdown(f"**Evidence:** {c['evidence'] or '-'}")


# ---------------------------------------------------------------------------
# Screen: Run Details
# ---------------------------------------------------------------------------

elif screen == "Run Details":
    st.header("Run Details")
    run_id = st.session_state.get("last_run_id")
    results = st.session_state.get("last_results")
    warnings = st.session_state.get("last_warnings") or []

    if not run_id:
        st.info("No run loaded yet. Run a batch evaluation on the Supplier Input screen, "
                "or load a past run from the sidebar.")
    else:
        st.write(f"**RFP_RUN_ID:** `{run_id}`")

        st.subheader("Validation / evaluation warnings")
        if warnings:
            for w in warnings:
                st.warning(w)
        else:
            st.success("No warnings were raised during this run.")

        st.subheader("Tie-break explanations")
        for r in sorted(results, key=lambda x: x["final_rank"]):
            st.write(f"**#{r['final_rank']} {r['supplier_name']}:** {r.get('tie_break_note', '-')}")

        st.subheader("Download complete result as JSON")
        export = {
            "rfp_run_id": run_id,
            "results": results,
            "warnings": warnings,
        }
        json_str = json.dumps(export, indent=2, default=str)
        st.download_button(
            "Download run_result.json",
            data=json_str,
            file_name=f"rfp_run_{run_id[:8]}.json",
            mime="application/json",
        )
        with st.expander("Preview JSON"):
            st.json(export)
