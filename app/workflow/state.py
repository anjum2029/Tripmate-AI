"""Shared state schema for the TripMate AI LangGraph workflow."""

from typing import Any, TypedDict


class TravelWorkflowState(TypedDict, total=False):
    """Shared state passed across all six agents in the LangGraph workflow."""

    thread_id: str
    raw_request: dict[str, Any]
    structured_request: dict[str, Any]
    validation_errors: list[str]
    is_valid: bool

    flights: list[dict[str, Any]]
    flights_note: str

    hotels: list[dict[str, Any]]
    hotels_note: str

    itinerary: list[dict[str, Any]]
    map_center: dict[str, float]
    map_markers: list[dict[str, Any]]

    budget: dict[str, Any]
    final_recommendation: str

    warnings: list[str]
    progress: list[str]
