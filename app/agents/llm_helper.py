"""Shared LLM, JSON parsing, and geocoding/maps utilities for agents."""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Optional
from urllib.parse import quote_plus

import httpx
from langchain_groq import ChatGroq

from app.config import get_settings

logger = logging.getLogger(__name__)


def get_groq_llm(temperature: float = 0.3) -> Optional[ChatGroq]:
    """Return a configured ChatGroq instance or None if GROQ_API_KEY is missing."""
    settings = get_settings()
    if not settings.has_groq:
        return None
    return ChatGroq(
        api_key=settings.GROQ_API_KEY,
        model=settings.GROQ_MODEL,
        temperature=temperature,
        timeout=30,
        max_retries=2,
    )


def extract_json_from_text(text: str) -> Any:
    """Extract JSON object or array from LLM text output."""
    if not text:
        raise ValueError("Empty LLM response")
    cleaned = text.strip()
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", cleaned)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        obj_match = re.search(r"(\{[\s\S]*\}|\[[\s\S]*\])", cleaned)
        if obj_match:
            return json.loads(obj_match.group(1))
        raise


def build_google_maps_url(query: str, lat: Optional[float] = None, lng: Optional[float] = None) -> str:
    """Create a clickable Google Maps search URL."""
    if lat is not None and lng is not None:
        return f"https://www.google.com/maps/search/?api=1&query={lat},{lng}"
    return f"https://www.google.com/maps/search/?api=1&query={quote_plus(query)}"


def build_google_directions_url(destination: str, origin: str = "") -> str:
    """Create a clickable Google Maps directions URL."""
    base = f"https://www.google.com/maps/dir/?api=1&destination={quote_plus(destination)}"
    if origin:
        base += f"&origin={quote_plus(origin)}"
    return base


def geocode_place(query: str) -> Optional[tuple[float, float]]:
    """Geocode a place name using Google Maps Geocoding API (if configured) or Nominatim."""
    settings = get_settings()
    if settings.has_google_maps:
        try:
            with httpx.Client(timeout=6.0) as client:
                resp = client.get(
                    "https://maps.googleapis.com/maps/api/geocode/json",
                    params={"address": query, "key": settings.GOOGLE_MAPS_API_KEY},
                )
                data = resp.json()
                if data.get("status") == "OK" and data.get("results"):
                    loc = data["results"][0]["geometry"]["location"]
                    return float(loc["lat"]), float(loc["lng"])
        except Exception as exc:
            logger.debug("Google Maps geocoding failed for '%s': %s", query, exc)

    try:
        with httpx.Client(
            timeout=6.0,
            headers={"User-Agent": "TripMateAI/1.0 (travel-planner)"},
        ) as client:
            resp = client.get(
                "https://nominatim.openstreetmap.org/search",
                params={"q": query, "format": "json", "limit": 1},
            )
            results = resp.json()
            if isinstance(results, list) and results:
                return float(results[0]["lat"]), float(results[0]["lon"])
    except Exception as exc:
        logger.debug("Nominatim geocoding failed for '%s': %s", query, exc)

    return None
