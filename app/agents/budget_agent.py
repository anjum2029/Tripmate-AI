"""AGENT 5: Budget Estimation Agent — estimates trip expenses and compares against user budget."""

from __future__ import annotations

import logging
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from app.agents.llm_helper import extract_json_from_text, get_groq_llm
from app.workflow.state import TravelWorkflowState

logger = logging.getLogger(__name__)


def _deterministic_budget(req: dict[str, Any]) -> dict[str, float]:
    days = int(req.get("duration_days", 3))
    travelers = int(req.get("travelers", 1))
    style = (req.get("travel_style") or "Balanced").lower()

    multiplier = 1.0
    if "budget" in style or "backpack" in style:
        multiplier = 0.65
    elif "luxury" in style:
        multiplier = 1.85

    flights = round(380.0 * travelers * multiplier, 2)
    accommodation = round(130.0 * max(1, days - 1) * max(1, (travelers + 1) // 2) * multiplier, 2)
    food = round(55.0 * days * travelers * multiplier, 2)
    local_transport = round(22.0 * days * travelers * multiplier, 2)
    attractions = round(30.0 * days * travelers * multiplier, 2)
    miscellaneous = round(20.0 * days * travelers, 2)
    return {
        "flights": flights,
        "accommodation": accommodation,
        "food": food,
        "local_transport": local_transport,
        "attractions": attractions,
        "miscellaneous": miscellaneous,
    }


def budget_estimation_agent(state: TravelWorkflowState) -> dict[str, Any]:
    """Estimate categorized trip costs and compare with the user's target budget."""
    req = state.get("structured_request") or {}
    warnings = list(state.get("warnings") or [])
    progress = list(state.get("progress") or [])

    user_budget = float(req.get("budget", 2000.0))
    currency = req.get("currency", "USD")
    days = int(req.get("duration_days", 3))
    travelers = int(req.get("travelers", 1))

    costs = _deterministic_budget(req)

    llm = get_groq_llm(temperature=0.2)
    if llm is not None:
        prompt = (
            f"Estimate realistic travel expenses in {currency} for {travelers} traveler(s) going from "
            f"{req.get('origin')} to {req.get('destination')} for {days} days "
            f"(style: {req.get('travel_style')}, target budget: {user_budget} {currency}).\n"
            "Return ONLY a JSON object with numeric keys: flights, accommodation, food, "
            "local_transport, attractions, miscellaneous."
        )
        try:
            resp = llm.invoke(
                [
                    SystemMessage(content="Return ONLY valid JSON with positive numbers."),
                    HumanMessage(content=prompt),
                ]
            )
            parsed = extract_json_from_text(str(resp.content))
            if isinstance(parsed, dict):
                candidate = {}
                for k in ("flights", "accommodation", "food", "local_transport", "attractions", "miscellaneous"):
                    val = float(parsed.get(k, costs[k]))
                    candidate[k] = round(max(0.0, val), 2)
                costs = candidate
        except Exception as exc:
            logger.warning("Groq budget estimation fallback triggered: %s", exc)

    total = round(sum(costs.values()), 2)
    diff = round(user_budget - total, 2)

    budget_data = {
        **costs,
        "total_estimated": total,
        "user_budget": round(user_budget, 2),
        "difference": diff,
        "within_budget": total <= user_budget,
        "currency": currency,
        "disclaimer": (
            "All figures are AI-generated estimates for planning purposes only and are not confirmed booking prices."
        ),
    }

    progress.append(f"Budget Estimation Agent: Estimated total {total} {currency} vs budget {user_budget} {currency}.")
    return {
        "budget": budget_data,
        "warnings": warnings,
        "progress": progress,
    }
