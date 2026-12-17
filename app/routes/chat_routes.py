"""AI Travel Assistant chatbot routes."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from app.agents.llm_helper import get_groq_llm
from app.database import db_manager
from app.models import ChatMessage, ChatRequest, ChatResponse

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["Chatbot"])


def _fallback_chat_reply(user_message: str, plan: dict[str, Any] | None) -> str:
    msg = user_message.lower()
    if plan:
        summary = plan.get("summary", {})
        dest = summary.get("destination", "your destination")
        budget = plan.get("budget", {})
        if "budget" in msg or "cost" in msg or "price" in msg:
            return (
                f"For your trip to {dest}, the estimated total is {budget.get('total_estimated')} "
                f"{budget.get('currency', 'USD')} against your {budget.get('user_budget')} budget. "
                "To reduce costs, consider shifting to mid-range transit passes or booking accommodation earlier. "
                "(Note: Configure GROQ_API_KEY in .env for full conversational AI responses.)"
            )
        if "hotel" in msg or "stay" in msg:
            hotels = plan.get("hotels") or []
            names = ", ".join(h.get("name", "") for h in hotels[:2]) or f"central stays in {dest}"
            return (
                f"Your current hotel recommendations for {dest} include: {names}. "
                "All prices are planning estimates—check the source links for live rates."
            )
        return (
            f"I'm your TripMate AI Assistant for your {summary.get('duration_days', '')}-day trip to {dest}. "
            "Ask me about your itinerary, budget breakdown, or alternative attractions. "
            "(Tip: Set GROQ_API_KEY in .env for full Groq LLM answers.)"
        )
    return (
        "Hello! I'm TripMate AI. Submit a travel plan first or ask general travel questions. "
        "(Tip: Set GROQ_API_KEY in .env for full Groq LLM answers.)"
    )


@router.post("/chat", response_model=ChatResponse)
async def chat_with_assistant(request: ChatRequest) -> ChatResponse:
    """Process a chatbot message and continue the conversation for a given thread_id."""
    trip_record = db_manager.get_trip(request.thread_id)
    if not trip_record:
        raise HTTPException(
            status_code=404,
            detail=f"Thread '{request.thread_id}' not found. Please generate a trip plan first.",
        )

    plan = trip_record.get("plan") or {}
    history = db_manager.get_chat_history(request.thread_id, limit=20)

    db_manager.append_chat_message(request.thread_id, "user", request.message)

    llm = get_groq_llm(temperature=0.5)
    reply = ""

    if llm is not None:
        summary = plan.get("summary", {})
        budget = plan.get("budget", {})
        itinerary_brief = [
            f"Day {d.get('day_number')}: {d.get('title')}" for d in (plan.get("itinerary") or [])
        ]
        system_prompt = (
            "You are TripMate AI, a friendly, practical travel assistant. "
            "Use the user's saved trip context below to answer questions, explain itinerary details, "
            "suggest schedule adjustments, or recommend attractions/budget optimizations. "
            "Never claim unconfirmed live flight or hotel prices.\n\n"
            f"Trip Summary: {summary}\n"
            f"Budget Estimate: {budget}\n"
            f"Itinerary Overview: {itinerary_brief}\n"
            f"Hotels: {[h.get('name') for h in (plan.get('hotels') or [])]}"
        )
        messages: list[Any] = [SystemMessage(content=system_prompt)]
        for item in history[-10:]:
            if item["role"] == "user":
                messages.append(HumanMessage(content=item["content"]))
            else:
                messages.append(AIMessage(content=item["content"]))
        messages.append(HumanMessage(content=request.message))

        try:
            resp = llm.invoke(messages)
            reply = str(resp.content).strip()
        except Exception as exc:
            logger.warning("Groq chat failed: %s", exc)
            reply = _fallback_chat_reply(request.message, plan)
    else:
        reply = _fallback_chat_reply(request.message, plan)

    ts = db_manager.append_chat_message(request.thread_id, "assistant", reply)
    updated_history = [ChatMessage(**m) for m in db_manager.get_chat_history(request.thread_id, limit=50)]

    return ChatResponse(
        thread_id=request.thread_id,
        reply=reply,
        timestamp=ts,
        history=updated_history,
    )
