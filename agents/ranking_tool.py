"""
Ranking Tool
------------
Responsibility: ALL arithmetic, peer benchmarking, and final ranking.
This module is 100% deterministic Python - the LLM never touches
anything in here. Given the same validated inputs, it always produces
the same output.

Formulas (see project brief section 5):

  absolute_score   = sum over criteria of (score / max_score) * weight * 100
  benchmark[c]      = max valid score observed for criterion c across all suppliers
  gap[c]            = supplier_score[c] - benchmark[c]   (0 for the leader, else <= 0)
  relative_pct[c]   = (supplier_score[c] / benchmark[c]) * 100   (0 if benchmark is 0)
  PPI               = sum over criteria of relative_pct[c] * weight   (weighted average, 0-100 scale)

Tie-break order (highest priority first):
  1) Higher PPI
  2) Earlier submission_date
  3) Higher experience_rating
  4) Supplier name, ascending (A-Z)
"""

from datetime import date, datetime


def calculate_absolute_score(normalized_criteria: list[dict], weights_by_id: dict[int, float]) -> float:
    """Weighted absolute score on a 0-100 scale."""
    total = 0.0
    for c in normalized_criteria:
        weight = weights_by_id[c["criterion_id"]]
        total += (c["score"] / c["max_score"]) * weight * 100
    return round(total, 4)


def compute_benchmarks(all_suppliers_criteria: dict[str, list[dict]]) -> dict[int, float]:
    """
    Given {supplier_name: [normalized_criteria...]}, return
    {criterion_id: highest score observed for that criterion across all suppliers}.
    """
    benchmarks: dict[int, float] = {}
    for criteria_list in all_suppliers_criteria.values():
        for c in criteria_list:
            cid = c["criterion_id"]
            if cid not in benchmarks or c["score"] > benchmarks[cid]:
                benchmarks[cid] = c["score"]
    return benchmarks


def build_criterion_detail(normalized_criteria: list[dict], benchmarks: dict[int, float],
                            weights_by_id: dict[int, float]) -> list[dict]:
    """
    Attach benchmark, gap, relative percentage, and weight to every
    criterion for one supplier. Handles the zero-benchmark edge case
    safely (defines relative % as 0 rather than dividing by zero).
    """
    detail = []
    for c in normalized_criteria:
        cid = c["criterion_id"]
        benchmark = benchmarks.get(cid, 0.0)
        gap = round(c["score"] - benchmark, 4)
        if benchmark > 0:
            relative_pct = round((c["score"] / benchmark) * 100, 4)
        else:
            # No supplier scored above zero on this criterion - define as 0% for everyone.
            relative_pct = 0.0
        detail.append({
            **c,
            "weight": weights_by_id[cid],
            "benchmark": benchmark,
            "gap": gap,
            "relative_pct": relative_pct,
        })
    return detail


def calculate_ppi(criterion_detail: list[dict]) -> float:
    """Peer Performance Index: weighted average of criterion relative percentages (0-100 scale)."""
    return round(sum(c["relative_pct"] * c["weight"] for c in criterion_detail), 4)


def _parse_date(d) -> date:
    if isinstance(d, date):
        return d
    return datetime.strptime(str(d), "%Y-%m-%d").date()


def rank_suppliers(supplier_summaries: list[dict]) -> list[dict]:
    """
    supplier_summaries: list of dicts each containing at least
        supplier_name, ppi, submission_date (YYYY-MM-DD str or date), experience_rating
    Applies the mandatory tie-break order via a stable sort, then
    assigns sequential final_rank starting at 1.

    Tie-break order: 1) higher PPI, 2) earlier submission_date,
    3) higher experience_rating, 4) supplier_name ascending.
    """
    def sort_key(s):
        return (
            -s["ppi"],                                  # higher PPI first
            _parse_date(s["submission_date"]),           # earlier date first
            -s["experience_rating"],                     # higher experience first
            s["supplier_name"].lower(),                  # A-Z
        )

    ranked = sorted(supplier_summaries, key=sort_key)
    for i, s in enumerate(ranked, start=1):
        s["final_rank"] = i
    return ranked


def run_full_ranking(validated_by_supplier: dict[str, dict], meta_by_supplier: dict[str, dict],
                      active_criteria: list[dict]) -> list[dict]:
    """
    End-to-end deterministic pipeline used by the orchestrator.

    validated_by_supplier: {supplier_name: normalized evaluation dict from validation_tool}
    meta_by_supplier:      {supplier_name: {"submission_date": ..., "experience_rating": ...}}
    active_criteria:       list of criterion dict rows from the DB

    Returns a fully ranked list of per-supplier result dicts ready to persist.
    """
    weights_by_id = {c["criterion_id"]: c["weight"] for c in active_criteria}

    all_suppliers_criteria = {
        name: val["criteria"] for name, val in validated_by_supplier.items()
    }
    benchmarks = compute_benchmarks(all_suppliers_criteria)

    summaries = []
    detail_by_supplier = {}
    for name, val in validated_by_supplier.items():
        criterion_detail = build_criterion_detail(val["criteria"], benchmarks, weights_by_id)
        absolute_score = calculate_absolute_score(val["criteria"], weights_by_id)
        ppi = calculate_ppi(criterion_detail)
        detail_by_supplier[name] = {
            "criterion_detail": criterion_detail,
            "risks": val.get("risks", []),
            "overall_summary": val.get("overall_summary", ""),
        }
        summaries.append({
            "supplier_name": name,
            "absolute_score": absolute_score,
            "ppi": ppi,
            "submission_date": meta_by_supplier[name]["submission_date"],
            "experience_rating": meta_by_supplier[name]["experience_rating"],
        })

    ranked_summaries = rank_suppliers(summaries)

    results = []
    for s in ranked_summaries:
        name = s["supplier_name"]
        results.append({
            **s,
            **detail_by_supplier[name],
        })
    return results
