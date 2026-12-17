"""AGENT 2: Flight Search Agent — integrates AviationStack API without fabricating live data."""

from __future__ import annotations

import logging
import re
from typing import Any

import httpx

from app.config import get_settings
from app.workflow.state import TravelWorkflowState

logger = logging.getLogger(__name__)

# Common city-to-IATA mapping for convenience; users may also enter 3-letter IATA codes directly.
CITY_TO_IATA: dict[str, str] = {
    "new york": "JFK",
    "nyc": "JFK",
    "london": "LHR",
    "paris": "CDG",
    "tokyo": "HND",
    "dubai": "DXB",
    "singapore": "SIN",
    "los angeles": "LAX",
    "san francisco": "SFO",
    "chicago": "ORD",
    "toronto": "YYZ",
    "rome": "FCO",
    "barcelona": "BCN",
    "madrid": "MAD",
    "amsterdam": "AMS",
    "frankfurt": "FRA",
    "berlin": "BER",
    "istanbul": "IST",
    "bangkok": "BKK",
    "bali": "DPS",
    "denpasar": "DPS",
    "sydney": "SYD",
    "melbourne": "MEL",
    "mumbai": "BOM",
    "delhi": "DEL",
    "new delhi": "DEL",
    "bengaluru": "BLR",
    "bangalore": "BLR",
    "seoul": "ICN",
    "hong kong": "HKG",
    "zurich": "ZRH",
    "vienna": "VIE",
    "athens": "ATH",
    "cairo": "CAI",
    "cape town": "CPT",
}


def _resolve_iata(location: str) -> str | None:
    cleaned = location.strip()
    match = re.search(r"\b([A-Z]{3})\b", cleaned.upper())
    if len(cleaned) == 3 and cleaned.isalpha():
        return cleaned.upper()
    lowered = cleaned.lower()
    for city, code in CITY_TO_IATA.items():
        if city in lowered:
            return code
    if match:
        return match.group(1)
    return None


def flight_search_agent(state: TravelWorkflowState) -> dict[str, Any]:
    """Query AviationStack for flight schedules when supported; never fabricate live prices/availability."""
    settings = get_settings()
    req = state.get("structured_request") or {}
    warnings = list(state.get("warnings") or [])
    progress = list(state.get("progress") or [])

    origin = req.get("origin", "")
    destination = req.get("destination", "")
    dep_iata = _resolve_iata(origin)
    arr_iata = _resolve_iata(destination)

    if not settings.has_aviationstack:
        note = (
            "AviationStack API key is not configured. Live flight schedules are unavailable; "
            "no fake live availability or prices have been generated. Configure AVIATIONSTACK_API_KEY in .env "
            "to fetch real flight data."
        )
        warnings.append("AviationStack API key missing — live flight lookup skipped.")
        progress.append("Flight Search Agent: Skipped live lookup (API key not configured).")
        return {
            "flights": [],
            "flights_note": note,
            "warnings": warnings,
            "progress": progress,
        }

    params: dict[str, Any] = {
        "access_key": settings.AVIATIONSTACK_API_KEY,
        "limit": 6,
    }
    if dep_iata:
        params["dep_iata"] = dep_iata
    if arr_iata:
        params["arr_iata"] = arr_iata

    flights: list[dict[str, Any]] = []
    note = ""

    try:
        # AviationStack free tier uses HTTP; paid tiers support HTTPS.
        with httpx.Client(timeout=10.0) as client:
            resp = client.get("http://api.aviationstack.com/v1/flights", params=params)
            data = resp.json()

        if "error" in data:
            err_msg = data["error"].get("message", "Unknown AviationStack API error")
            note = f"AviationStack API returned an error: {err_msg}"
            warnings.append(note)
        else:
            raw_flights = data.get("data") or []
            for item in raw_flights[:6]:
                airline = (item.get("airline") or {}).get("name") or "Unknown Airline"
                flight_num = (item.get("flight") or {}).get("iata") or (item.get("flight") or {}).get("number") or "N/A"
                dep = item.get("departure") or {}
                arr = item.get("arrival") or {}
                flights.append(
                    {
                        "airline": airline,
                        "flight_number": str(flight_num),
                        "departure_airport": dep.get("airport") or dep.get("iata") or origin,
                        "arrival_airport": arr.get("airport") or arr.get("iata") or destination,
                        "departure_time": dep.get("scheduled") or "Scheduled",
                        "arrival_time": arr.get("scheduled") or "N/A",
                        "status": (item.get("flight_status") or "scheduled").title(),
                        "source": "AviationStack API",
                        "is_sample": False,
                    }
                )
            if not flights:
                note = (
                    f"No live flights were returned by AviationStack for {dep_iata or origin} → "
                    f"{arr_iata or destination} on this tier/query. Try using 3-letter IATA airport codes."
                )
            else:
                note = f"Retrieved {len(flights)} flight record(s) from AviationStack API."
    except Exception as exc:
        logger.warning("AviationStack request failed: %s", exc)
        note = "Unable to reach AviationStack API at the moment. Live flight data unavailable."
        warnings.append(note)

    progress.append(f"Flight Search Agent: Completed ({len(flights)} flights found).")
    return {
        "flights": flights,
        "flights_note": note,
        "warnings": warnings,
        "progress": progress,
    }
