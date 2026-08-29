"""
Evaluation Agent
----------------
Responsibility: use the active criteria to score ONE supplier's proposal
text and cite evidence, returning JSON only. This agent may judge
proposal *content* - it must never compute the final arithmetic,
benchmarks, tie-breaks, or rank. That is strictly the Ranking Tool's job.

Uses the Google Gemini API (google-genai SDK) with JSON-mode structured output.
"""

import json
import os
from google import genai
from google.genai import types

MODEL_NAME = os.environ.get("RFP_GEMINI_MODEL", "gemini-3.6-flash")

SYSTEM_PROMPT = """You are an impartial procurement evaluation assistant.
You will be given the full text of ONE supplier's RFP proposal and a list of
active evaluation criteria. Score the proposal against every listed criterion.

Rules you MUST follow:
1. Use ONLY evidence present in the supplier document text provided. Never invent
   facts, prices, dates, or certifications that are not written in the document.
2. Return exactly one result for every active criterion listed - do not skip any
   and do not add extra criteria.
3. Each score must be an integer or decimal within [0, max_score] for that criterion.
4. If the document does not address a criterion at all, give it a low score (0-2)
   and say so in the justification rather than guessing.
5. "evidence" must be a short direct paraphrase or reference to where in the
   document you found support (e.g. "Section 3, pricing table"), not a long quote.
6. Output JSON only. No markdown fences, no commentary, no text before or after
   the JSON object.

Output must match exactly this JSON shape:
{
  "supplier_name": "<string>",
  "criteria": [
    {
      "criterion_id": <int>,
      "score": <number>,
      "max_score": <number>,
      "justification": "<string, 1-3 sentences>",
      "evidence": "<string, short reference>"
    }
  ],
  "risks": ["<short risk statement>", "..."],
  "overall_summary": "<2-4 sentence neutral summary>"
}
"""


def _build_user_prompt(supplier_name: str, proposal_text: str, active_criteria: list[dict]) -> str:
    criteria_lines = []
    for c in active_criteria:
        criteria_lines.append(
            f"- criterion_id={c['criterion_id']} | name=\"{c['name']}\" | "
            f"max_score={c['max_score']} | what to inspect: {c['description']}"
        )
    criteria_block = "\n".join(criteria_lines)

    # Guard against extremely long documents blowing the context window.
    max_chars = 20000
    truncated_note = ""
    if len(proposal_text) > max_chars:
        proposal_text = proposal_text[:max_chars]
        truncated_note = "\n\n[NOTE: proposal text was truncated to fit the context window.]"

    return f"""Supplier name: {supplier_name}

Active evaluation criteria:
{criteria_block}

Supplier proposal document text:
---
{proposal_text}
---{truncated_note}

Score this supplier against every active criterion listed above, following all rules
in the system prompt. Output JSON only.
"""


def evaluate_supplier(supplier_name: str, proposal_text: str, active_criteria: list[dict],
                       client: "genai.Client | None" = None) -> str:
    """
    Calls the Gemini API and returns the RAW JSON string response.
    The caller (orchestrator) is responsible for passing this straight
    into the Validation Tool - this function does no validation itself.
    """
    if client is None:
        client = genai.Client()  # reads GEMINI_API_KEY from environment

    user_prompt = _build_user_prompt(supplier_name, proposal_text, active_criteria)

    response = client.models.generate_content(
        model=MODEL_NAME,
        contents=user_prompt,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            response_mime_type="application/json",
        ),
    )
    return response.text


def evaluate_supplier_safe(supplier_name: str, proposal_text: str, active_criteria: list[dict],
                            client: "genai.Client | None" = None) -> str:
    """
    Same as evaluate_supplier, but never raises - on any API error it
    returns a JSON string describing the failure so the Validation Tool
    can normalize it into a defaulted, warning-flagged scorecard instead
    of crashing the whole batch run.
    """
    try:
        return evaluate_supplier(supplier_name, proposal_text, active_criteria, client)
    except Exception as e:  # noqa: BLE001 - deliberately broad, this is a resilience boundary
        return json.dumps({
            "supplier_name": supplier_name,
            "criteria": [],
            "risks": [f"LLM call failed: {e}"],
            "overall_summary": "Evaluation could not be completed due to an API error.",
        })
