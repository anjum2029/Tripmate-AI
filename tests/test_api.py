"""FastAPI endpoint integration tests for TripMate AI."""

from fastapi.testclient import TestClient

from app.main import app


def test_health_and_homepage():
    with TestClient(app) as client:
        health_resp = client.get("/api/health")
        assert health_resp.status_code == 200
        data = health_resp.json()
        assert data["status"] == "healthy"
        assert data["app_name"] == "TripMate AI"

        home_resp = client.get("/")
        assert home_resp.status_code == 200
        assert "Your Journey, Powered by AI" in home_resp.text


def test_plan_trip_chat_and_dashboard_flow():
    with TestClient(app) as client:
        payload = {
            "origin": "New York",
            "destination": "Paris",
            "departure_date": "2027-08-10",
            "return_date": "2027-08-12",
            "travelers": 2,
            "budget": 2400,
            "currency": "USD",
            "travel_style": "Cultural",
            "preferences": ["Museums", "Cafes"],
        }
        plan_resp = client.post("/api/plan-trip", json=payload)
        assert plan_resp.status_code == 200
        plan = plan_resp.json()
        thread_id = plan["thread_id"]
        assert plan["summary"]["destination"] == "Paris"
        assert len(plan["itinerary"]) == 3

        # Fetch saved trip by thread_id
        get_resp = client.get(f"/api/trip/{thread_id}")
        assert get_resp.status_code == 200
        assert get_resp.json()["thread_id"] == thread_id

        # Render dashboard HTML
        dash_resp = client.get(f"/dashboard/{thread_id}")
        assert dash_resp.status_code == 200
        assert "Travel Summary" in dash_resp.text

        # Chat on the same thread_id
        chat_resp = client.post(
            "/api/chat",
            json={"thread_id": thread_id, "message": "What is my estimated budget?"},
        )
        assert chat_resp.status_code == 200
        chat_data = chat_resp.json()
        assert chat_data["thread_id"] == thread_id
        assert len(chat_data["reply"]) > 10


def test_invalid_trip_dates_returns_422():
    with TestClient(app) as client:
        resp = client.post(
            "/api/plan-trip",
            json={
                "origin": "Boston",
                "destination": "Tokyo",
                "departure_date": "2027-09-20",
                "return_date": "2027-09-15",
                "travelers": 1,
                "budget": 1800,
            },
        )
        assert resp.status_code == 422
