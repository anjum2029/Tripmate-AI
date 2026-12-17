"""FastAPI application entrypoint for TripMate AI."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.config import get_settings
from app.database import db_manager
from app.routes.chat_routes import router as chat_router
from app.routes.trip_routes import router as trip_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)

BASE_APP_DIR = Path(__file__).resolve().parent


@asynccontextmanager
async def lifespan(app: FastAPI):
    db_manager.initialize()
    yield
    db_manager.close()


settings = get_settings()
app = FastAPI(
    title=settings.APP_NAME,
    description="Intelligent Multi-Agent Travel Planning and Recommendation System",
    version="1.0.0",
    lifespan=lifespan,
)

app.mount("/static", StaticFiles(directory=str(BASE_APP_DIR / "static")), name="static")
templates = Jinja2Templates(directory=str(BASE_APP_DIR / "templates"))

app.include_router(trip_router)
app.include_router(chat_router)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=500,
        content={"detail": "An unexpected server error occurred. Please try again."},
    )


@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    """Render the TripMate AI landing page."""
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "app_name": settings.APP_NAME,
            "api_status": settings.api_status(),
        },
    )


@app.get("/dashboard/{thread_id}", response_class=HTMLResponse)
async def dashboard(request: Request, thread_id: str):
    """Render the TripMate AI dashboard for a given trip thread_id."""
    record = db_manager.get_trip(thread_id)
    if not record:
        return templates.TemplateResponse(
            request=request,
            name="dashboard.html",
            context={
                "app_name": settings.APP_NAME,
                "thread_id": thread_id,
                "plan": None,
                "chat_history": [],
                "error_message": f"No travel plan found for session '{thread_id}'.",
            },
            status_code=404,
        )

    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={
            "app_name": settings.APP_NAME,
            "thread_id": thread_id,
            "plan": record["plan"],
            "chat_history": db_manager.get_chat_history(thread_id),
            "error_message": None,
        },
    )
