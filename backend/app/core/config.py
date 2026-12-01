from pydantic_settings import BaseSettings
from typing import Optional
import os
from dotenv import load_dotenv

# Load .env into os.environ so google-auth / google-genai can read GOOGLE_APPLICATION_CREDENTIALS, etc.
load_dotenv()


class Settings(BaseSettings):
    # App
    APP_NAME: str = "VaniFlow"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = True

    # Database
    DATABASE_URL: str = "sqlite+aiosqlite:///./vaniflow.db"

    # Google AI
    GOOGLE_API_KEY: Optional[str] = None
    GOOGLE_CLOUD_PROJECT: Optional[str] = None
    GOOGLE_CLOUD_LOCATION: str = "us-central1"
    USE_VERTEX_AI: bool = False
    GOOGLE_GENAI_USE_VERTEXAI: bool = False

    # Gemini Model
    GEMINI_LIVE_MODEL: str = "gemini-3.8-live"

    # Session
    SESSION_IDLE_TIMEOUT_SECONDS: int = 300  # 5 minutes

    # CORS
    CORS_ORIGINS: list[str] = ["http://localhost:5173", "http://localhost:3000", "http://localhost:8000"]

    class Config:
        env_file = ".env"
        extra = "allow"

    @property
    def is_vertex_ai(self) -> bool:
        return self.USE_VERTEX_AI or self.GOOGLE_GENAI_USE_VERTEXAI


settings = Settings()
