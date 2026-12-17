"""AGENT 3: Hotel Research Agent — uses Tavily Search API + Groq LLM for hotel recommendations."""

from __future__ import annotations

import logging
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from app.agents.llm_helper import extract_json_from_text, geocode_place, get_groq_llm
from app.config import get_settings
from app.workflow.state import TravelWorkflowState

logger = logging.getLogger(__name__)


def _build_sample_hotels(destination: str, currency: str, travel_style: str) -> list[dict[str, Any]]:
    """Return explicitly labeled sample hotel guidance when Tavily is unavailable."""
    return [
        {
            "name": f"Central Heritage Stay ({destination})",
            "location": f"City Center, {destination}",
            "facilities": ["Free Wi-Fi", "Breakfast Included", "24/7 Reception", "Airport Shuttle"],
            "approximate_price": f"~120–180 {currency}/night",
            "price_note": "Sample estimate (Tavily API unavailable — not a confirmed booking price)",
            "source_url": f"https://www.google.com/travel/hotels?q=hotels+in+{destination.replace(' ', '+')}",
            "image_url": "",
            "rating": "4.4/5 (Sample)",
            "is_sample": True,
        },
        {
            "name": f"Boutique {travel_style} Suites ({destination})",
            "location": f"Historic District, {destination}",
            "facilities": ["Free Wi-Fi", "Fitness Center", "Concierge", "City View"],
            "approximate_price": f"~160–240 {currency}/night",
            "price_note": "Sample estimate (Tavily API unavailable — not a confirmed booking price)",
            "source_url": f"https://www.google.com/travel/hotels?q=boutique+hotels+in+{destination.replace(' ', '+')}",
            "image_url": "",
            "rating": "4.6/5 (Sample)",
            "is_sample": True,
        },
        {
            "name": f"Smart Comfort Inn ({destination})",
            "location": f"Transit Hub, {destination}",
            "facilities": ["Free Wi-Fi", "Express Check-in", "Workspace", "Cafe"],
            "approximate_price": f"~80–125 {currency}/night",
            "price_note": "Sample estimate (Tavily API unavailable — not a confirmed booking price)",
            "source_url": f"https://www.google.com/travel/hotels?q=budget+hotels+in+{destination.replace(' ', '+')}",
            "image_url": "",
            "rating": "4.2/5 (Sample)",
            "is_sample": True,
        },
    ]


def _structure_tavily_results(
    results: list[dict[str, Any]],
    destination: str,
    currency: str,
    travel_style: str,
) -> list[dict[str, Any]]:
    llm = get_groq_llm(temperature=0.2)
    if llm is not None and results:
        prompt = (
            f"Extract up to 4 real hotel recommendations in {destination} for a {travel_style} trip "
            f"from these Tavily search results. Return ONLY a JSON array of objects with keys: "
            f"name, location, facilities (list of 3-5 strings), approximate_price (string in {currency}), "
            f"source_url, rating. Always mark approximate_price as an estimate (e.g. '~150 {currency}/night').\n\n"
            f"Search results:\n{results[:5]}"
        )
        try:
            resp = llm.invoke(
                [
                    SystemMessage(content="Return only a valid JSON array. Never invent confirmed booking prices."),
                    HumanMessage(content=prompt),
                ]
            )
            parsed = extract_json_from_text(str(resp.content))
            if isinstance(parsed, list) and parsed:
                hotels: list[dict[str, Any]] = []
                for item in parsed[:4]:
                    if not isinstance(item, dict) or not item.get("name"):
                        continue
                    hotels.append(
                        {
                            "name": str(item.get("name")),
                            "location": str(item.get("location") or destination),
                            "facilities": list(item.get("facilities") or ["Wi-Fi", "Reception"]),
                            "approximate_price": str(item.get("approximate_price") or f"Check source ({currency})"),
                            "price_note": "Estimated price from Tavily web research (not a confirmed booking price)",
                            "source_url": str(item.get("source_url") or ""),
                            "image_url": "",
                            "rating": str(item.get("rating") or "4.3/5"),
                            "is_sample": False,
                        }
                    )
                if hotels:
                    return hotels
        except Exception as exc:
            logger.warning("Failed to structure Tavily hotel results via Groq: %s", exc)

    # Direct fallback from Tavily raw results
    hotels = []
    for item in results[:4]:
        hotels.append(
            {
                "name": item.get("title", f"Hotel in {destination}")[:80],
                "location": destination,
                "facilities": ["Wi-Fi", "Web-researched listing"],
                "approximate_price": f"See source ({currency} estimate)",
                "price_note": "Estimated price from Tavily web research (not a confirmed booking price)",
                "source_url": item.get("url", ""),
                "image_url": "",
                "rating": "Web Result",
                "is_sample": False,
            }
        )
    return hotels


def hotel_research_agent(state: TravelWorkflowState) -> dict[str, Any]:
    """Research hotels using Tavily Search API and geocode top matches."""
    settings = get_settings()
    req = state.get("structured_request") or {}
    warnings = list(state.get("warnings") or [])
    progress = list(state.get("progress") or [])

    destination = req.get("destination", "")
    currency = req.get("currency", "USD")
    travel_style = req.get("travel_style", "Balanced")

    hotels: list[dict[str, Any]] = []
    note = ""

    if not settings.has_tavily:
        hotels = _build_sample_hotels(destination, currency, travel_style)
        note = (
            "Tavily API key is not configured. Showing clearly labeled sample hotel guidance "
            "with estimated price ranges (not confirmed booking prices)."
        )
        warnings.append("Tavily API key missing — showing sample hotel recommendations.")
    else:
        try:
            from tavily import TavilyClient

            client = TavilyClient(api_key=settings.TAVILY_API_KEY)
            query = f"best {travel_style} hotels in {destination} prices amenities reviews"
            response = client.search(query=query, max_results=5, search_depth="basic")
            results = response.get("results") or []
            if results:
                hotels = _structure_tavily_results(results, destination, currency, travel_style)
                note = (
                    f"Found {len(hotels)} hotel recommendation(s) via Tavily Search. "
                    "Prices shown are estimates and not confirmed booking rates."
                )
            else:
                hotels = _build_sample_hotels(destination, currency, travel_style)
                note = "Tavily returned no hotel listings; showing sample hotel guidance."
        except Exception as exc:
            logger.warning("Tavily hotel search failed: %s", exc)
            hotels = _build_sample_hotels(destination, currency, travel_style)
            note = "Tavily Search is currently unavailable; showing labeled sample hotel guidance."
            warnings.append("Tavily Search failed — using sample hotel recommendations.")

    # Geocode top 2 hotels when possible for interactive map display
    for hotel in hotels[:2]:
        coords = geocode_place(f"{hotel['name']}, {destination}")
        if coords:
            hotel["latitude"], hotel["longitude"] = coords

    progress.append(f"Hotel Research Agent: Prepared {len(hotels)} hotel recommendations.")
    return {
        "hotels": hotels,
        "hotels_note": note,
        "warnings": warnings,
        "progress": progress,
    }
