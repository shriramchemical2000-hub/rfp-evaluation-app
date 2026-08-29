"""
Validation Tool
----------------
Responsibility: check the LLM's JSON output against a strict schema,
fill in any missing active criteria, clip out-of-range scores, and
record every correction as a warning. Nothing here calls the LLM and
nothing here does the final arithmetic - it only makes sure the
Evaluation Agent's output is safe for the deterministic Ranking Tool
to consume.
"""

import json
from typing import Any
from pydantic import BaseModel, Field, ValidationError, field_validator


class CriterionResult(BaseModel):
    criterion_id: int
    score: float
    max_score: float = 10
    justification: str = ""
    evidence: str = ""

    @field_validator("score")
    @classmethod
    def score_must_be_numeric(cls, v):
        return float(v)


class EvaluationResult(BaseModel):
    supplier_name: str
    criteria: list[CriterionResult] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    overall_summary: str = ""


def validate_and_normalize(raw_llm_output: str, active_criteria: list[dict],
                            supplier_name: str) -> tuple[dict, list[str]]:
    """
    Parse and normalize one supplier's raw LLM JSON string.

    Returns (normalized_dict, warnings). normalized_dict always contains
    exactly one entry per active criterion, with scores clipped into
    [0, max_score] and missing criteria filled with score=0 and a
    warning explaining why.
    """
    warnings: list[str] = []
    active_ids = {c["criterion_id"]: c for c in active_criteria}

    # 1. Parse JSON -------------------------------------------------------
    parsed: dict[str, Any] | None = None
    try:
        parsed = json.loads(raw_llm_output)
    except (json.JSONDecodeError, TypeError):
        # try to salvage a JSON object embedded in extra text (e.g. markdown fences)
        start = raw_llm_output.find("{") if isinstance(raw_llm_output, str) else -1
        end = raw_llm_output.rfind("}") if isinstance(raw_llm_output, str) else -1
        if start != -1 and end != -1 and end > start:
            try:
                parsed = json.loads(raw_llm_output[start:end + 1])
                warnings.append("LLM output was not pure JSON; recovered a JSON object from surrounding text.")
            except json.JSONDecodeError:
                parsed = None

    if parsed is None:
        warnings.append(f"Could not parse any JSON from the LLM for '{supplier_name}'. "
                         f"All criteria defaulted to score 0.")
        parsed = {"supplier_name": supplier_name, "criteria": [], "risks": [], "overall_summary": ""}

    # 2. Validate against schema ------------------------------------------
    try:
        evaluation = EvaluationResult(**parsed)
    except ValidationError as e:
        warnings.append(f"Schema validation failed for '{supplier_name}': {e.errors()[:3]}. "
                         f"Falling back to an empty scorecard.")
        evaluation = EvaluationResult(supplier_name=supplier_name)

    # 3. Normalize: exactly one entry per active criterion -----------------
    seen_ids = set()
    normalized_criteria = {}
    for cr in evaluation.criteria:
        if cr.criterion_id not in active_ids:
            warnings.append(f"LLM returned criterion_id {cr.criterion_id} which is not an active "
                             f"criterion for '{supplier_name}'; ignored.")
            continue
        if cr.criterion_id in seen_ids:
            warnings.append(f"Duplicate criterion_id {cr.criterion_id} returned for '{supplier_name}'; "
                             f"kept the first occurrence.")
            continue
        seen_ids.add(cr.criterion_id)

        active_def = active_ids[cr.criterion_id]
        max_score = active_def["max_score"]

        score = cr.score
        clipped = False
        if score < 0:
            score = 0.0
            clipped = True
        elif score > max_score:
            score = float(max_score)
            clipped = True
        if clipped:
            warnings.append(f"Score for criterion_id {cr.criterion_id} ('{active_def['name']}') on "
                             f"'{supplier_name}' was out of range and clipped to {score}.")

        normalized_criteria[cr.criterion_id] = {
            "criterion_id": cr.criterion_id,
            "criterion_name": active_def["name"],
            "score": score,
            "max_score": max_score,
            "justification": cr.justification.strip(),
            "evidence": cr.evidence.strip(),
        }

    # 4. Fill any missing active criteria with a defaulted zero score ------
    for cid, active_def in active_ids.items():
        if cid not in normalized_criteria:
            warnings.append(f"LLM did not return criterion_id {cid} ('{active_def['name']}') for "
                             f"'{supplier_name}'; defaulted to score 0.")
            normalized_criteria[cid] = {
                "criterion_id": cid,
                "criterion_name": active_def["name"],
                "score": 0.0,
                "max_score": active_def["max_score"],
                "justification": "Not returned by LLM - defaulted by validation tool.",
                "evidence": "",
            }

    normalized = {
        "supplier_name": evaluation.supplier_name or supplier_name,
        "criteria": [normalized_criteria[cid] for cid in sorted(normalized_criteria)],
        "risks": evaluation.risks,
        "overall_summary": evaluation.overall_summary,
    }

    return normalized, warnings
