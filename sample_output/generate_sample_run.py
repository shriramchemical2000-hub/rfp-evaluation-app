"""
Generates a sample completed RFP run WITHOUT calling a real LLM API.

This exercises the exact same Document Tool -> Validation Tool -> Ranking
Tool -> Persist pipeline that the orchestrator uses, but substitutes
hand-written "raw LLM output" strings in place of a real Gemini call. This
is useful for:
  - Producing the sample exported JSON required by the submission checklist
  - Demonstrating one successful run
  - Demonstrating at least one validation/error case (Orbit Digital's raw
    output below is deliberately malformed: wrapped in markdown fences,
    missing one criterion, and containing an out-of-range score, all of
    which the Validation Tool must catch and normalize with warnings)

Run: python sample_output/generate_sample_run.py
"""

import json
import os
import sys
import uuid

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from db import database
from agents import document_tool, validation_tool, ranking_tool

PDF_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "sample_pdfs")

# criterion_id assignment matches the seed order in db/database.py:
# 1=Technical Capability, 2=Implementation Plan, 3=Commercial Value,
# 4=Security & Compliance, 5=Support & Experience

MOCK_RAW_OUTPUTS = {
    "Apex Systems": json.dumps({
        "supplier_name": "Apex Systems",
        "criteria": [
            {"criterion_id": 1, "score": 9, "max_score": 10,
             "justification": "Detailed microservices architecture with strong scalability evidence.",
             "evidence": "Proposed Solution section, Kubernetes/scaling bullet"},
            {"criterion_id": 2, "score": 7, "max_score": 10,
             "justification": "Clear phased timeline with named team roles, moderate 22-week duration.",
             "evidence": "Timeline section, weeks 1-22 breakdown"},
            {"criterion_id": 3, "score": 5, "max_score": 10,
             "justification": "Highest priced option; pricing is clear but less competitive.",
             "evidence": "Price table, Year 1 total $301,000"},
            {"criterion_id": 4, "score": 9, "max_score": 10,
             "justification": "ISO 27001 and SOC 2 Type II with named pen-testing cadence.",
             "evidence": "Security section, certifications and pen-test bullet"},
            {"criterion_id": 5, "score": 7, "max_score": 10,
             "justification": "24/7 support with 1-hour SLA and relevant past projects cited.",
             "evidence": "Support section, SLA and prior client mention"},
        ],
        "risks": ["Legacy SCADA historian integration may need a custom adapter."],
        "overall_summary": "Technically strong and secure proposal at the highest price point in the batch.",
    }),

    "BrightPath Tech": json.dumps({
        "supplier_name": "BrightPath Tech",
        "criteria": [
            {"criterion_id": 1, "score": 5, "max_score": 10,
             "justification": "Simple SaaS tool with limited integration depth (CSV-based).",
             "evidence": "Proposed Solution section, CSV import/export bullet"},
            {"criterion_id": 2, "score": 6, "max_score": 10,
             "justification": "Fast 6-week timeline but thin on staffing detail.",
             "evidence": "Timeline section, 6-week plan"},
            {"criterion_id": 3, "score": 9, "max_score": 10,
             "justification": "Lowest total cost by a wide margin, clearly broken down.",
             "evidence": "Price table, Year 1 total $66,000"},
            {"criterion_id": 4, "score": 3, "max_score": 10,
             "justification": "No completed certifications or pen-testing; SOC 2 only in progress.",
             "evidence": "Security section, SOC 2 in-progress statement"},
            {"criterion_id": 5, "score": 4, "max_score": 10,
             "justification": "Limited relevant experience with only one small reference customer.",
             "evidence": "Support section, single warehousing reference"},
        ],
        "risks": ["No completed security certification.", "Limited experience at Meridian's scale."],
        "overall_summary": "Lowest-cost, fastest option but materially weaker on security and experience.",
    }),

    "NexaWorks": json.dumps({
        "supplier_name": "NexaWorks",
        "criteria": [
            {"criterion_id": 1, "score": 7, "max_score": 10,
             "justification": "Solid pre-built ERP connectors and documented API.",
             "evidence": "Proposed Solution section, SAP PM/Oracle EAM connectors"},
            {"criterion_id": 2, "score": 9, "max_score": 10,
             "justification": "Most detailed plan in the batch: RACI, weekly checkpoints, named roles.",
             "evidence": "Timeline section, RACI and steering checkpoint bullets"},
            {"criterion_id": 3, "score": 7, "max_score": 10,
             "justification": "Mid-range pricing with clear year-1 total and scope assumptions.",
             "evidence": "Price table, Year 1 total $235,000"},
            {"criterion_id": 4, "score": 8, "max_score": 10,
             "justification": "ISO 27001 and SOC 2 with a jointly maintained risk register.",
             "evidence": "Security section, risk register bullet"},
            {"criterion_id": 5, "score": 9, "max_score": 10,
             "justification": "Strongest support model: named CSM, hypercare, six comparable clients.",
             "evidence": "Support section, hypercare and reference bullets"},
        ],
        "risks": ["None specifically flagged beyond standard integration risk."],
        "overall_summary": "Balanced, well-documented proposal with the strongest implementation and support plan.",
    }),

    # Deliberately malformed to exercise the Validation Tool:
    # - wrapped in markdown fences (not pure JSON)
    # - missing criterion_id 2 (Implementation Plan) entirely
    # - criterion_id 4 score of 15 is out of range for max_score 10
    "Orbit Digital": (
        "```json\n"
        + json.dumps({
            "supplier_name": "Orbit Digital",
            "criteria": [
                {"criterion_id": 1, "score": 6, "max_score": 10,
                 "justification": "Adequate feature set but less technical depth than competitors.",
                 "evidence": "Proposed Solution section, module list"},
                {"criterion_id": 3, "score": 6, "max_score": 10,
                 "justification": "Reasonable mid-range estimate, but marked preliminary.",
                 "evidence": "Price table, estimated Year 1 total $188,000"},
                {"criterion_id": 4, "score": 15, "max_score": 10,
                 "justification": "Mentions industry-standard practices but gives no certification detail.",
                 "evidence": "Security section, generic statement"},
                {"criterion_id": 5, "score": 8, "max_score": 10,
                 "justification": "Strong track record with 40+ customers and five references offered.",
                 "evidence": "Support section, customer count and references"},
            ],
            "risks": ["Integration approach not finalized, creating schedule uncertainty."],
            "overall_summary": "Experienced vendor but the proposal lacks technical and security specificity.",
        })
        + "\n```"
    ),
}


def main():
    database.init_db()
    database.seed_default_criteria()
    active_criteria = database.get_active_criteria()

    proposal_texts = {}
    for name, filename in [
        ("Apex Systems", "Apex_Systems_Proposal.pdf"),
        ("BrightPath Tech", "BrightPath_Tech_Proposal.pdf"),
        ("NexaWorks", "NexaWorks_Proposal.pdf"),
        ("Orbit Digital", "Orbit_Digital_Proposal.pdf"),
    ]:
        proposal_texts[name] = document_tool.extract_text_from_path(os.path.join(PDF_DIR, filename))
        print(f"Extracted {len(proposal_texts[name])} characters from {filename}")

    meta_by_supplier = {
        "Apex Systems": {"submission_date": "2026-08-10", "experience_rating": 8.0},
        "BrightPath Tech": {"submission_date": "2026-08-12", "experience_rating": 4.5},
        "NexaWorks": {"submission_date": "2026-08-09", "experience_rating": 8.5},
        "Orbit Digital": {"submission_date": "2026-08-11", "experience_rating": 8.5},
    }

    rfp_run_id = str(uuid.uuid4())
    database.create_rfp_run(rfp_run_id, active_criteria)

    all_warnings = []
    validated_by_supplier = {}
    for name, raw_output in MOCK_RAW_OUTPUTS.items():
        normalized, warnings = validation_tool.validate_and_normalize(raw_output, active_criteria, name)
        validated_by_supplier[name] = normalized
        all_warnings.extend(warnings)
        if warnings:
            print(f"\nValidation warnings for {name}:")
            for w in warnings:
                print(f"  - {w}")

    ranked_results = ranking_tool.run_full_ranking(validated_by_supplier, meta_by_supplier, active_criteria)

    for r in ranked_results:
        from agents.orchestrator import _tie_break_note
        result_detail = {
            "criterion_detail": r["criterion_detail"],
            "risks": r["risks"],
            "overall_summary": r["overall_summary"],
            "tie_break_note": _tie_break_note(r, ranked_results),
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

    export = {"rfp_run_id": rfp_run_id, "results": ranked_results, "warnings": all_warnings}
    out_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sample_run.json")
    with open(out_path, "w") as f:
        json.dump(export, f, indent=2, default=str)

    print(f"\nRFP_RUN_ID: {rfp_run_id}")
    print("\nFinal leaderboard:")
    for r in ranked_results:
        print(f"  #{r['final_rank']} {r['supplier_name']:20s} "
              f"Absolute={r['absolute_score']:.2f}  PPI={r['ppi']:.2f}")
    print(f"\nSample JSON export written to: {out_path}")
    print(f"Total warnings raised: {len(all_warnings)}")


if __name__ == "__main__":
    main()
