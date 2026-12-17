"""Unit and workflow tests for TripMate AI LangGraph agents."""

from langgraph.checkpoint.memory import MemorySaver

from app.agents.budget_agent import budget_estimation_agent
from app.agents.input_agent import travel_input_agent
from app.workflow.graph import build_travel_workflow


def test_input_agent_validates_good_request():
    state = {
        "thread_id": "test-thread-1",
        "raw_request": {
            "origin": "New York",
            "destination": "Paris",
            "departure_date": "2027-05-10",
            "return_date": "2027-05-14",
            "travelers": 2,
            "budget": 2500,
            "currency": "USD",
            "travel_style": "Cultural",
            "preferences": "Museums, Food",
        },
        "warnings": [],
        "progress": [],
    }
    out = travel_input_agent(state)
    assert out["is_valid"] is True
    assert out["validation_errors"] == []
    assert out["structured_request"]["duration_days"] == 5
    assert out["structured_request"]["preferences"] == ["Museums", "Food"]


def test_input_agent_rejects_invalid_date_order():
    state = {
        "thread_id": "test-thread-2",
        "raw_request": {
            "origin": "London",
            "destination": "Rome",
            "departure_date": "2027-06-15",
            "return_date": "2027-06-10",
            "travelers": 1,
            "budget": 1000,
        },
        "warnings": [],
        "progress": [],
    }
    out = travel_input_agent(state)
    assert out["is_valid"] is False
    assert len(out["validation_errors"]) >= 1


def test_budget_agent_calculates_totals():
    state = {
        "structured_request": {
            "origin": "NYC",
            "destination": "Paris",
            "duration_days": 4,
            "travelers": 2,
            "budget": 3000,
            "currency": "USD",
            "travel_style": "Balanced",
        },
        "warnings": [],
        "progress": [],
    }
    out = budget_estimation_agent(state)
    budget = out["budget"]
    expected_total = round(
        budget["flights"]
        + budget["accommodation"]
        + budget["food"]
        + budget["local_transport"]
        + budget["attractions"]
        + budget["miscellaneous"],
        2,
    )
    assert budget["total_estimated"] == expected_total
    assert "not confirmed booking prices" in budget["disclaimer"]


def test_langgraph_workflow_end_to_end():
    graph = build_travel_workflow(checkpointer=MemorySaver())
    result = graph.invoke(
        {
            "thread_id": "test-e2e-1",
            "raw_request": {
                "origin": "London",
                "destination": "Rome",
                "departure_date": "2027-07-01",
                "return_date": "2027-07-03",
                "travelers": 2,
                "budget": 2000,
                "currency": "USD",
                "travel_style": "Balanced",
                "preferences": ["History", "Food"],
            },
            "warnings": [],
            "progress": [],
        },
        config={"configurable": {"thread_id": "test-e2e-1"}},
    )
    assert result["is_valid"] is True
    assert len(result["itinerary"]) == 3
    assert len(result["hotels"]) >= 1
    assert result["budget"]["total_estimated"] > 0
    assert len(result["final_recommendation"]) > 20
    assert len(result["map_markers"]) >= 1
