"""LangGraph multi-agent workflow orchestration for TripMate AI."""

from __future__ import annotations

from typing import Literal

from langgraph.graph import END, START, StateGraph

from app.agents.budget_agent import budget_estimation_agent
from app.agents.flight_agent import flight_search_agent
from app.agents.hotel_agent import hotel_research_agent
from app.agents.input_agent import travel_input_agent
from app.agents.itinerary_agent import itinerary_planning_agent
from app.agents.recommendation_agent import recommendation_agent
from app.database import db_manager
from app.workflow.state import TravelWorkflowState


def _route_after_validation(state: TravelWorkflowState) -> Literal["flight_search", "__end__"]:
    """Conditional routing: stop early if travel input validation fails."""
    if state.get("is_valid", False):
        return "flight_search"
    return "__end__"


def build_travel_workflow(checkpointer=None):
    """Build and compile the 6-agent LangGraph travel planning workflow."""
    builder = StateGraph(TravelWorkflowState)

    builder.add_node("travel_input", travel_input_agent)
    builder.add_node("flight_search", flight_search_agent)
    builder.add_node("hotel_research", hotel_research_agent)
    builder.add_node("itinerary_planning", itinerary_planning_agent)
    builder.add_node("budget_estimation", budget_estimation_agent)
    builder.add_node("recommendation", recommendation_agent)

    builder.add_edge(START, "travel_input")
    builder.add_conditional_edges(
        "travel_input",
        _route_after_validation,
        {
            "flight_search": "flight_search",
            "__end__": END,
        },
    )
    builder.add_edge("flight_search", "hotel_research")
    builder.add_edge("hotel_research", "itinerary_planning")
    builder.add_edge("itinerary_planning", "budget_estimation")
    builder.add_edge("budget_estimation", "recommendation")
    builder.add_edge("recommendation", END)

    active_checkpointer = checkpointer if checkpointer is not None else db_manager.checkpointer
    return builder.compile(checkpointer=active_checkpointer)
