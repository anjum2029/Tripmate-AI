"""AGENT 4: Itinerary Planning Agent — generates day-by-day plans and interactive map markers."""

from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from app.agents.llm_helper import (
    build_google_directions_url,
    build_google_maps_url,
    extract_json_from_text,
    geocode_place,
    get_groq_llm,
)
from app.workflow.state import TravelWorkflowState

logger = logging.getLogger(__name__)


def _fallback_itinerary(req: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Generate a structured, realistic itinerary when Groq LLM is unavailable."""
    destination = req.get("destination", "your destination")
    dep_date = date.fromisoformat(req["departure_date"])
    days = int(req.get("duration_days", 3))
    style = req.get("travel_style", "Balanced")
    prefs = req.get("preferences") or ["Sightseeing", "Local Food"]

    itinerary: list[dict[str, Any]] = []
    for i in range(days):
        cur_date = (dep_date + timedelta(days=i)).isoformat()
        if i == 0:
            title = f"Arrival & {destination} Orientation"
            morning = f"Arrive in {destination}, transfer to your hotel, and settle in."
            afternoon = f"Take a gentle walking tour around the central district of {destination} to get oriented."
            evening = f"Enjoy a welcome dinner featuring regional specialties in {destination}."
        elif i == days - 1:
            title = f"Local Markets & Departure from {destination}"
            morning = f"Breakfast at a local cafe followed by souvenir shopping at a popular market."
            afternoon = f"Visit a final nearby landmark or park before airport/station transfer."
            evening = f"Depart {destination} for your return journey."
        else:
            focus = prefs[(i - 1) % len(prefs)] if prefs else "Culture & Sightseeing"
            title = f"{destination} {focus} Discovery (Day {i + 1})"
            morning = f"Explore a top-rated historical landmark or museum in {destination} ({style} pace)."
            afternoon = f"Guided neighborhood walk, local artisan stops, and scenic viewpoints."
            evening = f"Relaxed dinner at a recommended local restaurant and evening promenade."

        itinerary.append(
            {
                "day_number": i + 1,
                "title": title,
                "date": cur_date,
                "morning": morning,
                "afternoon": afternoon,
                "evening": evening,
                "dining_suggestions": [
                    f"Local Heritage Bistro in {destination}",
                    f"Central Market Street Food in {destination}",
                ],
            }
        )

    attractions = [
        {"name": f"{destination} Old Town & Historic Center", "category": "attraction", "description": "Iconic central district"},
        {"name": f"{destination} National Museum", "category": "attraction", "description": "Top cultural museum"},
        {"name": f"{destination} Central Market", "category": "restaurant", "description": "Popular local food & crafts"},
    ]
    return itinerary, attractions


def itinerary_planning_agent(state: TravelWorkflowState) -> dict[str, Any]:
    """Generate day-by-day itinerary via Groq LLM and build geocoded map markers."""
    req = state.get("structured_request") or {}
    hotels = state.get("hotels") or []
    warnings = list(state.get("warnings") or [])
    progress = list(state.get("progress") or [])

    destination = req.get("destination", "")
    origin = req.get("origin", "")
    days = int(req.get("duration_days", 3))
    dep_date = date.fromisoformat(req["departure_date"])

    itinerary: list[dict[str, Any]] = []
    attractions: list[dict[str, Any]] = []

    llm = get_groq_llm(temperature=0.4)
    if llm is None:
        warnings.append("GROQ_API_KEY not configured — using structured template itinerary.")
        itinerary, attractions = _fallback_itinerary(req)
    else:
        prompt = (
            f"Create a realistic, well-paced {days}-day travel itinerary for {destination} "
            f"(traveling from {origin}, {req.get('travelers')} traveler(s), budget {req.get('budget')} "
            f"{req.get('currency')}, style: {req.get('travel_style')}, preferences: {req.get('preferences')}, "
            f"extra notes: {req.get('additional_requirements')}).\n\n"
            f"Return ONLY valid JSON with two keys:\n"
            f'1. "days": list of {days} objects, each with: day_number (int), title (str), '
            f'morning (str), afternoon (str), evening (str), dining_suggestions (list of 2 strings).\n'
            f'2. "attractions": list of 4 to 6 real tourist attractions/restaurants in {destination}, each with: '
            f'name (str), category ("attraction" or "restaurant"), description (short str).'
        )
        try:
            resp = llm.invoke(
                [
                    SystemMessage(
                        content="You are an expert travel planner. Return ONLY valid JSON with no markdown or commentary."
                    ),
                    HumanMessage(content=prompt),
                ]
            )
            parsed = extract_json_from_text(str(resp.content))
            raw_days = parsed.get("days") if isinstance(parsed, dict) else None
            raw_attractions = parsed.get("attractions") if isinstance(parsed, dict) else []

            if isinstance(raw_days, list) and raw_days:
                for idx, d in enumerate(raw_days[:days]):
                    cur_date = (dep_date + timedelta(days=idx)).isoformat()
                    itinerary.append(
                        {
                            "day_number": int(d.get("day_number") or (idx + 1)),
                            "title": str(d.get("title") or f"Day {idx + 1} in {destination}"),
                            "date": cur_date,
                            "morning": str(d.get("morning") or "Morning exploration."),
                            "afternoon": str(d.get("afternoon") or "Afternoon sightseeing."),
                            "evening": str(d.get("evening") or "Evening dining & leisure."),
                            "dining_suggestions": list(d.get("dining_suggestions") or []),
                        }
                    )
                if isinstance(raw_attractions, list):
                    attractions = [a for a in raw_attractions if isinstance(a, dict) and a.get("name")]
            else:
                raise ValueError("LLM returned empty days array")
        except Exception as exc:
            logger.warning("Groq itinerary generation failed: %s", exc)
            warnings.append("AI itinerary generation encountered an issue; using structured fallback schedule.")
            itinerary, attractions = _fallback_itinerary(req)

    # Geocode destination center & markers for interactive map
    dest_coords = geocode_place(destination) or (48.8566, 2.3522)
    map_center = {"lat": dest_coords[0], "lng": dest_coords[1]}
    map_markers: list[dict[str, Any]] = [
        {
            "name": destination,
            "category": "destination",
            "description": f"Primary destination ({days} days)",
            "latitude": dest_coords[0],
            "longitude": dest_coords[1],
            "google_maps_url": build_google_maps_url(destination, dest_coords[0], dest_coords[1]),
            "directions_url": build_google_directions_url(destination, origin),
        }
    ]

    for hotel in hotels[:3]:
        if hotel.get("latitude") is not None and hotel.get("longitude") is not None:
            lat, lng = float(hotel["latitude"]), float(hotel["longitude"])
            map_markers.append(
                {
                    "name": hotel["name"],
                    "category": "hotel",
                    "description": hotel.get("location", destination),
                    "latitude": lat,
                    "longitude": lng,
                    "google_maps_url": build_google_maps_url(f"{hotel['name']} {destination}", lat, lng),
                    "directions_url": build_google_directions_url(f"{hotel['name']}, {destination}", origin),
                }
            )

    for idx, attr in enumerate(attractions[:5]):
        name = str(attr.get("name", ""))
        coords = geocode_place(f"{name}, {destination}")
        if coords is None:
            # Slight offset around destination center only if geocoding rate-limits, labeled clearly
            offset = (idx + 1) * 0.008
            coords = (dest_coords[0] + offset, dest_coords[1] - offset)
        map_markers.append(
            {
                "name": name,
                "category": str(attr.get("category") or "attraction"),
                "description": str(attr.get("description") or f"Recommended in {destination}"),
                "latitude": coords[0],
                "longitude": coords[1],
                "google_maps_url": build_google_maps_url(f"{name}, {destination}", coords[0], coords[1]),
                "directions_url": build_google_directions_url(f"{name}, {destination}", destination),
            }
        )

    progress.append(f"Itinerary Planning Agent: Built {len(itinerary)}-day itinerary and {len(map_markers)} map markers.")
    return {
        "itinerary": itinerary,
        "map_center": map_center,
        "map_markers": map_markers,
        "warnings": warnings,
        "progress": progress,
    }
