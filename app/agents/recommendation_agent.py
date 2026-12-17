"""AGENT 6: Recommendation Agent — synthesizes all agent outputs into a final travel recommendation."""

from __future__ import annotations

import logging
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from app.agents.llm_helper import get_groq_llm
from app.workflow.state import TravelWorkflowState

logger = logging.getLogger(__name__)


def _fallback_recommendation(state: TravelWorkflowState) -> str:
    req = state.get("structured_request") or {}
    budget = state.get("budget") or {}
    hotels = state.get("hotels") or []
    flights = state.get("flights") or []

    dest = req.get("destination", "your destination")
    origin = req.get("origin", "your origin")
    days = req.get("duration_days", 3)
    currency = budget.get("currency", req.get("currency", "USD"))
    total = budget.get("total_estimated", 0)
    user_budget = budget.get("user_budget", req.get("budget", 0))
    within = budget.get("within_budget", True)

    hotel_name = hotels[0]["name"] if hotels else f"central accommodations in {dest}"
    flight_summary = (
        f"Live flight data shows {len(flights)} matching schedule(s) via AviationStack."
        if flights
        else "Live flight availability was not retrieved from AviationStack; verify direct/connecting fares before booking."
    )
    budget_status = (
        f"Your estimated total of {total} {currency} fits within your {user_budget} {currency} budget."
        if within
        else f"Your estimated total of {total} {currency} exceeds your {user_budget} {currency} budget — consider shifting to budget stays or off-peak dates."
    )

    return (
        f"Your {days}-day {req.get('travel_style', 'Balanced')} trip from {origin} to {dest} is ready! "
        f"{flight_summary} For lodging, {hotel_name} aligns well with your itinerary. "
        f"{budget_status} All prices and schedules are planning estimates—confirm live rates directly with airlines and hotels."
    )


def recommendation_agent(state: TravelWorkflowState) -> dict[str, Any]:
    """Collect outputs from all agents and generate the final personalized travel recommendation."""
    req = state.get("structured_request") or {}
    flights = state.get("flights") or []
    hotels = state.get("hotels") or []
    itinerary = state.get("itinerary") or []
    budget = state.get("budget") or {}
    progress = list(state.get("progress") or [])

    recommendation = ""
    llm = get_groq_llm(temperature=0.4)

    if llm is not None:
        prompt = (
            "You are TripMate AI's lead travel advisor. Summarize and synthesize a personalized final "
            "recommendation based on these multi-agent outputs:\n"
            f"- Trip: {req}\n"
            f"- Flights found: {len(flights)} ({state.get('flights_note')})\n"
            f"- Top Hotels: {[h.get('name') for h in hotels[:3]]}\n"
            f"- Itinerary Days: {len(itinerary)}\n"
            f"- Budget Estimate: {budget}\n\n"
            "Write a concise, helpful 2-3 paragraph recommendation covering: "
            "1) overall trip fit & highlights, 2) accommodation & logistics advice, "
            "3) budget optimization & a reminder that estimates are not confirmed prices."
        )
        try:
            resp = llm.invoke(
                [
                    SystemMessage(content="Be practical, clear, accurate, and never invent confirmed prices."),
                    HumanMessage(content=prompt),
                ]
            )
            recommendation = str(resp.content).strip()
        except Exception as exc:
            logger.warning("Groq final recommendation fallback triggered: %s", exc)

    if not recommendation:
        recommendation = _fallback_recommendation(state)

    progress.append("Recommendation Agent: Generated final personalized travel plan.")
    return {
        "final_recommendation": recommendation,
        "progress": progress,
    }
