from functools import lru_cache
from pathlib import Path
import tempfile
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_file=(str(ROOT_DIR / ".env"), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    app_name: str = "Data Lens"
    api_v1_prefix: str = "/api/v1"
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Session security
    session_secret: str = "dev-only-change-in-production"
    session_cookie_name: str = "datalens_session_token"
    session_ttl_minutes: int = 120
    cookie_secure: bool = False

    # Ephemeral & metadata storage
    session_storage_dir: str = ""
    metadata_db_path: str = str(ROOT_DIR / "data" / "datalens_meta.db")
    max_upload_mb: int = 25
    max_session_mb: int = 100
    max_zip_files: int = 50

    # AI configuration (backend-only)
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    ai_rate_limit_per_min: int = 30

    @property
    def effective_cookie_secure(self) -> bool:
        return self.cookie_secure or self.app_env.strip().lower() == "production"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def resolved_session_dir(self) -> Path:
        if self.session_storage_dir.strip():
            base = Path(self.session_storage_dir)
        else:
            base = Path(tempfile.gettempdir()) / "datalens_sessions"
        base.mkdir(parents=True, exist_ok=True)
        return base

    @property
    def resolved_db_path(self) -> Path:
        db_path = Path(self.metadata_db_path)
        db_path.parent.mkdir(parents=True, exist_ok=True)
        return db_path

    @property
    def cleaned_gemini_api_key(self) -> str:
        return self.gemini_api_key.strip().strip('"').strip("'").strip()

    @property
    def cleaned_gemini_model(self) -> str:
        return self.gemini_model.strip().strip('"').strip("'").strip() or "gemini-3.5-flash-lite"

    @property
    def ai_mode(self) -> Literal["gemini", "builtin"]:
        return "gemini" if self.cleaned_gemini_api_key else "builtin"


@lru_cache
def get_settings() -> Settings:
    return Settings()
