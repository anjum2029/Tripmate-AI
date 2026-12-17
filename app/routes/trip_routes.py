"""Trip planning and session management API routes."""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException

from app.config import get_settings
from app.database import db_manager
from app.models import (
    BudgetBreakdown,
    HealthResponse,
    TripListItem,
    TripPlanResponse,
    TripRequest,
    TripSummary,
)
from app.workflow.graph import build_travel_workflow

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["Trips"])


@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """Return application, database, checkpointer, and API key status."""
    settings = get_settings()
    return HealthResponse(
        status="healthy",
        app_name=settings.APP_NAME,
        database=db_manager.backend,
        checkpointer=db_manager.checkpointer_type,
        apis_configured=settings.api_status(),
    )


@router.get("/trips", response_model=list[TripListItem])
async def list_saved_trips() -> list[TripListItem]:
    """List recent saved travel planning sessions."""
    return [TripListItem(**item) for item in db_manager.list_trips(limit=20)]


@router.get("/trip/{thread_id}")
async def get_trip_by_thread(thread_id: str) -> dict:
    """Retrieve a saved travel session and its chat history by thread_id."""
    record = db_manager.get_trip(thread_id)
    if not record:
        raise HTTPException(status_code=404, detail=f"No travel session found for thread_id '{thread_id}'.")
    history = db_manager.get_chat_history(thread_id)
    return {
        "thread_id": record["thread_id"],
        "status": record["status"],
        "plan": record["plan"],
        "chat_history": history,
        "created_at": record["created_at"],
    }


@router.post("/plan-trip", response_model=TripPlanResponse)
async def plan_trip(request: TripRequest) -> TripPlanResponse:
    """Run the 6-agent LangGraph workflow and persist the resulting travel plan."""
    thread_id = request.thread_id or f"trip-{uuid.uuid4().hex[:12]}"
    workflow = build_travel_workflow()

    initial_state = {
        "thread_id": thread_id,
        "raw_request": request.model_dump(),
        "warnings": [],
        "progress": [],
    }

    try:
        result = workflow.invoke(
            initial_state,
            config={"configurable": {"thread_id": thread_id}},
        )
    except Exception as exc:
        logger.exception("Workflow execution failed for thread %s", thread_id)
        raise HTTPException(status_code=500, detail=f"Travel planning workflow failed: {exc}") from exc

    if not result.get("is_valid", False):
        errors = result.get("validation_errors") or ["Invalid travel input."]
        raise HTTPException(status_code=422, detail="; ".join(errors))

    structured = result["structured_request"]
    summary = TripSummary(
        origin=structured["origin"],
        destination=structured["destination"],
        departure_date=structured["departure_date"],
        return_date=structured["return_date"],
        duration_days=structured["duration_days"],
        travelers=structured["travelers"],
        budget=structured["budget"],
        currency=structured["currency"],
        travel_style=structured["travel_style"],
        preferences=structured.get("preferences") or [],
    )

    plan_response = TripPlanResponse(
        thread_id=thread_id,
        status="completed",
        summary=summary,
        flights=result.get("flights") or [],
        flights_note=result.get("flights_note") or "",
        hotels=result.get("hotels") or [],
        hotels_note=result.get("hotels_note") or "",
        itinerary=result.get("itinerary") or [],
        budget=BudgetBreakdown(**result["budget"]),
        final_recommendation=result.get("final_recommendation") or "",
        map_center=result.get("map_center") or {"lat": 48.8566, "lng": 2.3522},
        map_markers=result.get("map_markers") or [],
        warnings=result.get("warnings") or [],
        created_at=datetime.now(timezone.utc).isoformat(),
    )

    db_manager.save_trip(
        thread_id=thread_id,
        request_data=structured,
        plan_data=plan_response.model_dump(),
        status="completed",
    )

    return plan_response
