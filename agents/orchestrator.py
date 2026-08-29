"""
Orchestrator Agent
------------------
Controls the workflow and calls the required tools in order:

  1. Load active criteria (fresh, at evaluation time)
  2. Document Tool      -> extract text from each supplier's PDF
  3. Evaluation Agent    -> LLM scores each supplier independently
  4. Validation Tool     -> parse/normalize/clip each raw LLM result
  5. Ranking Tool         -> deterministic scoring, benchmarking, PPI, tie-breaks
  6. Persist              -> write everything to SQLite under one RFP_RUN_ID

This module contains no arithmetic and no LLM prompt text of its own -
it only sequences calls to the other modules, which keeps the
separation between "LLM judgment" and "deterministic business rules"
auditable and easy to test independently.
"""

import uuid
from datetime import date

from db import database
from agents import document_tool, evaluation_agent, validation_tool, ranking_tool


def run_batch_evaluation(supplier_inputs: list[dict], client=None,
                          progress_callback=None) -> dict:
    """
    supplier_inputs: list of dicts, each:
        {
            "supplier_name": str,
            "submission_date": "YYYY-MM-DD",
            "experience_rating": float,
            "file_bytes": bytes,   # raw uploaded PDF bytes
        }
    client: a Gemini (google-genai) client instance (optional - a default one is created if omitted)
    progress_callback: optional callable(str) for UI progress messages

    Returns {
        "rfp_run_id": str,
        "results": [ranked result dicts, richest form, ready for the UI],
        "warnings": [str, ...],
    }
    """
    def notify(msg: str):
        if progress_callback:
            progress_callback(msg)

    # Step 1: load active criteria fresh, at evaluation time -----------------
    active_criteria = database.get_active_criteria()
    if not active_criteria:
        raise ValueError("No active evaluation criteria found. Configure criteria before evaluating.")
    total_weight = round(sum(c["weight"] for c in active_criteria), 4)
    if abs(total_weight - 1.0) > 1e-6:
        raise ValueError(f"Active criteria weights sum to {total_weight*100:.1f}%, not 100%. "
                          f"Fix weights before running an evaluation.")

    rfp_run_id = str(uuid.uuid4())
    database.create_rfp_run(rfp_run_id, active_criteria)
    notify(f"Created RFP run {rfp_run_id}")

    all_warnings: list[str] = []
    validated_by_supplier: dict[str, dict] = {}
    meta_by_supplier: dict[str, dict] = {}

    try:
        for supplier in supplier_inputs:
            name = supplier["supplier_name"]
            notify(f"Extracting text for {name}...")
            proposal_text = document_tool.extract_text_from_pdf(supplier["file_bytes"])

            if not proposal_text.strip():
                all_warnings.append(f"No extractable text found in the PDF for '{name}'.")

            notify(f"Calling LLM to evaluate {name}...")
            raw_output = evaluation_agent.evaluate_supplier_safe(
                name, proposal_text, active_criteria, client=client
            )

            notify(f"Validating and normalizing {name}'s scorecard...")
            normalized, warnings = validation_tool.validate_and_normalize(
                raw_output, active_criteria, name
            )
            all_warnings.extend(warnings)

            validated_by_supplier[name] = normalized
            meta_by_supplier[name] = {
                "submission_date": supplier["submission_date"],
                "experience_rating": supplier["experience_rating"],
            }

        # Steps 6-8: deterministic scoring, benchmarking, PPI, tie-breaks ------
        notify("Running deterministic scoring, benchmarking, and ranking...")
        ranked_results = ranking_tool.run_full_ranking(
            validated_by_supplier, meta_by_supplier, active_criteria
        )

        # Step 9: persist --------------------------------------------------
        notify("Persisting results to SQLite...")
        for r in ranked_results:
            r["tie_break_note"] = _tie_break_note(r, ranked_results)
            result_detail = {
                "criterion_detail": r["criterion_detail"],
                "risks": r["risks"],
                "overall_summary": r["overall_summary"],
                "tie_break_note": r["tie_break_note"],
            }
            database.save_supplier_result(
                rfp_run_id=rfp_run_id,
                supplier_name=r["supplier_name"],
                submission_date=str(r["submission_date"]),
                experience_rating=r["experience_rating"],
                absolute_score=r["absolute_score"],
                ppi=r["ppi"],
                final_rank=r["final_rank"],
                result_detail=result_detail,
            )

        database.update_run_status(rfp_run_id, "completed", all_warnings)
        notify("Run completed.")

    except Exception:
        database.update_run_status(rfp_run_id, "failed", all_warnings)
        raise

    return {
        "rfp_run_id": rfp_run_id,
        "results": ranked_results,
        "warnings": all_warnings,
    }


def _tie_break_note(result: dict, all_results: list[dict]) -> str:
    """Human-readable explanation of why this supplier landed at this rank,
    for the Run Details screen. Purely explanatory - does not affect ranking."""
    same_ppi = [r for r in all_results if abs(r["ppi"] - result["ppi"]) < 1e-6
                and r["supplier_name"] != result["supplier_name"]]
    if not same_ppi:
        return f"Rank {result['final_rank']} determined by PPI alone (no ties)."
    return (f"Rank {result['final_rank']}: tied on PPI with {[s['supplier_name'] for s in same_ppi]}; "
            f"resolved by submission date, then experience rating, then supplier name.")


def load_run_for_display(rfp_run_id: str) -> dict:
    """Reload a previously completed run from SQLite for the Run Details / Leaderboard screens."""
    run = database.get_run(rfp_run_id)
    results = database.get_results_for_run(rfp_run_id)
    return {"run": run, "results": results}
