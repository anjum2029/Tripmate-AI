"""AGENT 1: Travel Input Agent — extracts, normalizes, and validates travel requirements."""

from __future__ import annotations

import logging
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import ValidationError

from app.agents.llm_helper import extract_json_from_text, get_groq_llm
from app.models import TripRequest
from app.workflow.state import TravelWorkflowState

logger = logging.getLogger(__name__)


def _enrich_from_natural_language(raw: dict[str, Any], warnings: list[str]) -> dict[str, Any]:
    """Use Groq LLM to extract missing fields when a natural-language prompt is provided."""
    nl_prompt = (raw.get("natural_language_prompt") or "").strip()
    if not nl_prompt:
        return raw

    llm = get_groq_llm(temperature=0.1)
    if llm is None:
        return raw

    system_prompt = (
        "You extract structured travel details from a user's request. "
        "Return ONLY valid JSON with keys: origin, destination, departure_date, return_date, "
        "travelers, budget, currency, travel_style, preferences (list of strings), additional_requirements. "
        "Only override fields that are clearly stated in the prompt; otherwise keep the provided defaults."
    )
    user_msg = (
        f"Current form fields: {raw}\n"
        f"Natural language request: {nl_prompt}\n"
        "Return JSON only."
    )
    try:
        response = llm.invoke([SystemMessage(content=system_prompt), HumanMessage(content=user_msg)])
        parsed = extract_json_from_text(str(response.content))
        if isinstance(parsed, dict):
            merged = dict(raw)
            for key in (
                "origin",
                "destination",
                "departure_date",
                "return_date",
                "travelers",
                "budget",
                "currency",
                "travel_style",
                "preferences",
                "additional_requirements",
            ):
                if parsed.get(key) not in (None, "", []):
                    merged[key] = parsed[key]
            return merged
    except Exception as exc:
        logger.warning("Natural-language extraction skipped due to error: %s", exc)
        warnings.append("Could not parse natural language extras via AI; using structured form inputs.")
    return raw


def travel_input_agent(state: TravelWorkflowState) -> dict[str, Any]:
    """Validate and structure user travel requirements into shared workflow state."""
    raw = dict(state.get("raw_request") or {})
    warnings = list(state.get("warnings") or [])
    progress = list(state.get("progress") or [])

    if isinstance(raw.get("preferences"), str):
        raw["preferences"] = [p.strip() for p in raw["preferences"].split(",") if p.strip()]

    enriched = _enrich_from_natural_language(raw, warnings)

    try:
        validated = TripRequest(**enriched)
        structured = validated.model_dump()
        structured["duration_days"] = validated.duration_days
        progress.append("Travel Input Agent: Validated travel requirements.")
        return {
            "structured_request": structured,
            "validation_errors": [],
            "is_valid": True,
            "warnings": warnings,
            "progress": progress,
        }
    except ValidationError as exc:
        errors = [f"{'.'.join(str(loc) for loc in err['loc'])}: {err['msg']}" for err in exc.errors()]
        progress.append("Travel Input Agent: Validation failed.")
        return {
            "structured_request": enriched,
            "validation_errors": errors,
            "is_valid": False,
            "warnings": warnings,
            "progress": progress,
        }
