"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


def _is_real_key(value: str | None) -> bool:
    if not value:
        return False
    cleaned = value.strip()
    if not cleaned:
        return False
    lowered = cleaned.lower()
    return not (
        lowered.startswith("your_")
        or lowered.endswith("_here")
        or lowered in {"changeme", "placeholder", "none", "null"}
    )


class Settings(BaseSettings):
    """Typed application settings."""

    APP_NAME: str = "TripMate AI"
    APP_ENV: str = "development"
    DEBUG: bool = True
    HOST: str = "127.0.0.1"
    PORT: int = 8000
    SECRET_KEY: str = "tripmate-dev-secret-key"

    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "llama-3.3-70b-versatile"

    AVIATIONSTACK_API_KEY: str = ""
    TAVILY_API_KEY: str = ""
    GOOGLE_MAPS_API_KEY: str = ""

    DATABASE_URL: str = "postgresql://tripmate:tripmate_pass@localhost:5432/tripmate_db"
    SQLITE_DB_PATH: str = str(BASE_DIR / "tripmate.db")

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def has_groq(self) -> bool:
        return _is_real_key(self.GROQ_API_KEY)

    @property
    def has_aviationstack(self) -> bool:
        return _is_real_key(self.AVIATIONSTACK_API_KEY)

    @property
    def has_tavily(self) -> bool:
        return _is_real_key(self.TAVILY_API_KEY)

    @property
    def has_google_maps(self) -> bool:
        return _is_real_key(self.GOOGLE_MAPS_API_KEY)

    def api_status(self) -> dict[str, bool]:
        return {
            "groq": self.has_groq,
            "aviationstack": self.has_aviationstack,
            "tavily": self.has_tavily,
            "google_maps": self.has_google_maps,
        }


@lru_cache
def get_settings() -> Settings:
    return Settings()
