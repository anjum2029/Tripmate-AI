"""Pydantic schemas for requests, agent outputs, and API responses."""

from datetime import date, datetime
from typing import Any, Optional
from pydantic import BaseModel, Field, field_validator, model_validator


class TripRequest(BaseModel):
    """User travel planning request."""

    origin: str = Field(..., min_length=2, max_length=120, description="Starting city or airport")
    destination: str = Field(..., min_length=2, max_length=120, description="Destination city or country")
    departure_date: str = Field(..., description="Departure date in YYYY-MM-DD format")
    return_date: str = Field(..., description="Return date in YYYY-MM-DD format")
    travelers: int = Field(default=2, ge=1, le=20, description="Number of travelers")
    budget: float = Field(default=2000.0, gt=0, le=1_000_000, description="Total trip budget")
    currency: str = Field(default="USD", min_length=3, max_length=5)
    travel_style: str = Field(default="Balanced", max_length=60)
    preferences: list[str] = Field(default_factory=list)
    additional_requirements: str = Field(default="", max_length=1000)
    natural_language_prompt: str = Field(default="", max_length=2000)
    thread_id: Optional[str] = Field(default=None, max_length=100)

    @field_validator("origin", "destination", mode="before")
    @classmethod
    def strip_places(cls, value: Any) -> str:
        if not isinstance(value, str):
            raise ValueError("Location must be a string")
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Location must be at least 2 characters")
        return cleaned

    @field_validator("departure_date", "return_date")
    @classmethod
    def validate_iso_date(cls, value: str) -> str:
        try:
            date.fromisoformat(value.strip())
        except ValueError as exc:
            raise ValueError(f"Invalid date '{value}'. Expected YYYY-MM-DD.") from exc
        return value.strip()

    @model_validator(mode="after")
    def validate_date_order(self) -> "TripRequest":
        dep = date.fromisoformat(self.departure_date)
        ret = date.fromisoformat(self.return_date)
        if ret < dep:
            raise ValueError("Return date must be on or after departure date.")
        if (ret - dep).days > 30:
            raise ValueError("Trip duration cannot exceed 30 days.")
        return self

    @property
    def duration_days(self) -> int:
        dep = date.fromisoformat(self.departure_date)
        ret = date.fromisoformat(self.return_date)
        return max(1, (ret - dep).days + 1)


class FlightInfo(BaseModel):
    """Flight information card."""

    airline: str
    flight_number: str
    departure_airport: str
    arrival_airport: str
    departure_time: str
    arrival_time: str = "N/A"
    status: str = "Scheduled"
    source: str = "AviationStack"
    is_sample: bool = False


class HotelRecommendation(BaseModel):
    """Hotel recommendation card."""

    name: str
    location: str
    facilities: list[str] = Field(default_factory=list)
    approximate_price: str
    price_note: str = "Estimated price from web research (not a confirmed booking rate)"
    source_url: str = ""
    image_url: str = ""
    rating: str = "4.3/5"
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    is_sample: bool = False


class MapMarker(BaseModel):
    """Interactive map marker for destination, hotels, or attractions."""

    name: str
    category: str  # "destination", "hotel", "attraction", "restaurant"
    description: str = ""
    latitude: float
    longitude: float
    google_maps_url: str
    directions_url: str


class DayItinerary(BaseModel):
    """Single day schedule."""

    day_number: int
    title: str
    date: str = ""
    morning: str
    afternoon: str
    evening: str
    dining_suggestions: list[str] = Field(default_factory=list)


class BudgetBreakdown(BaseModel):
    """Estimated trip budget breakdown."""

    flights: float
    accommodation: float
    food: float
    local_transport: float
    attractions: float
    miscellaneous: float
    total_estimated: float
    user_budget: float
    difference: float
    within_budget: bool
    currency: str = "USD"
    disclaimer: str = (
        "All figures are AI-generated estimates for planning purposes only and are not confirmed booking prices."
    )


class TripSummary(BaseModel):
    """High-level summary of the trip."""

    origin: str
    destination: str
    departure_date: str
    return_date: str
    duration_days: int
    travelers: int
    budget: float
    currency: str
    travel_style: str
    preferences: list[str] = Field(default_factory=list)


class TripPlanResponse(BaseModel):
    """Complete travel plan returned to the dashboard."""

    thread_id: str
    status: str = "completed"
    summary: TripSummary
    flights: list[FlightInfo] = Field(default_factory=list)
    flights_note: str = ""
    hotels: list[HotelRecommendation] = Field(default_factory=list)
    hotels_note: str = ""
    itinerary: list[DayItinerary] = Field(default_factory=list)
    budget: BudgetBreakdown
    final_recommendation: str
    map_center: dict[str, float] = Field(default_factory=lambda: {"lat": 48.8566, "lng": 2.3522})
    map_markers: list[MapMarker] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    created_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat())


class ChatRequest(BaseModel):
    """Chatbot message request."""

    thread_id: str = Field(..., min_length=3, max_length=100)
    message: str = Field(..., min_length=1, max_length=2000)


class ChatMessage(BaseModel):
    """Single chat message."""

    role: str
    content: str
    timestamp: str


class ChatResponse(BaseModel):
    """Chatbot response payload."""

    thread_id: str
    reply: str
    timestamp: str
    history: list[ChatMessage] = Field(default_factory=list)


class TripListItem(BaseModel):
    """Saved trip summary for My Trips list."""

    thread_id: str
    origin: str
    destination: str
    departure_date: str
    return_date: str
    travelers: int
    budget: float
    currency: str
    created_at: str


class HealthResponse(BaseModel):
    """Health check response."""

    status: str
    app_name: str
    database: str
    checkpointer: str
    apis_configured: dict[str, bool]
