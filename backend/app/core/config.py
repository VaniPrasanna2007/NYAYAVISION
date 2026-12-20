from pathlib import Path
import secrets
from typing import List
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_INSECURE_JWT_VALUES = {
    "",
    "nyaya-vision-local-dev-secret-change-in-prod",
    "replace-with-a-random-64-char-local-secret-before-deployment",
    "changeme",
    "secret",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(Path(__file__).resolve().parents[2] / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "NYAYA VISION"
    APP_ENV: str = "development"
    ENABLE_DEV_USER_SEED: bool = False
    ENABLE_DEMO_LOGIN_HINT: bool = False
    DEMO_CREDENTIALS_JSON: str = ""
    API_V1_PREFIX: str = "/api/v1"
    MONGODB_URI: str = "mongodb://localhost:27017"
    MONGODB_DB: str = "nyaya_vision"
    JWT_SECRET_KEY: str = ""
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480
    CORS_ORIGINS: List[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    BASE_DIR: Path = Path(__file__).resolve().parents[2]
    KNOWLEDGE_BASE_DIR: Path = BASE_DIR / "app" / "knowledge_base"
    SOURCES_DIR: Path = KNOWLEDGE_BASE_DIR / "sources"
    STORAGE_ROOT: Path = BASE_DIR / "storage"
    MAX_IMAGE_SIZE_BYTES: int = 15 * 1024 * 1024  # 15 MB
    MIN_IMAGE_DIMENSION_PX: int = 200
    MAX_IMAGE_DIMENSION_PX: int = 8000
    MAX_IMAGES_PER_SCAN: int = 6
    TESSERACT_CMD: str = ""
    OCR_LOW_CONFIDENCE_THRESHOLD: float = 85.0

    # Generative AI Provider Configuration (Cloud LLM with deterministic local fallback)
    LLM_PROVIDER: str = "none"  # "none" | "openai" | "gemini"
    LLM_API_KEY: str = ""
    OPENAI_API_KEY: str = ""
    GEMINI_API_KEY: str = ""
    R1_GEMINI_ENABLED: bool = False
    R1_GEMINI_MODEL: str = "gemini-2.5-flash-lite"
    LLM_MODEL: str = ""
    LLM_BASE_URL: str = ""
    LLM_TIMEOUT_SECONDS: float = 25.0
    LLM_STREAMING_ENABLED: bool = True

    # Sliding-window API rate limits (requests per minute; HTTP 429 on excess)
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_WINDOW_SECONDS: int = 60
    RATE_LIMIT_AUTH_PER_MIN: int = 25
    RATE_LIMIT_SCAN_PER_MIN: int = 20
    RATE_LIMIT_REPORT_PER_MIN: int = 30
    RATE_LIMIT_CONSUMER_PER_MIN: int = 20
    RATE_LIMIT_SAHAYAK_PER_MIN: int = 40

    @model_validator(mode="after")
    def _validate_security_config(self) -> "Settings":
        env = self.APP_ENV.strip().lower()
        secret = self.JWT_SECRET_KEY.strip()
        if env in {"production", "prod", "staging"}:
            if secret in _INSECURE_JWT_VALUES or len(secret) < 32:
                raise ValueError(
                    "JWT_SECRET_KEY must be explicitly set to a strong non-placeholder secret (>=32 characters) "
                    "when APP_ENV is production or staging."
                )
            if self.ENABLE_DEV_USER_SEED:
                raise ValueError("ENABLE_DEV_USER_SEED must be false in production or staging environments.")
            if self.ENABLE_DEMO_LOGIN_HINT:
                raise ValueError("ENABLE_DEMO_LOGIN_HINT must be false in production or staging environments.")
        elif secret in _INSECURE_JWT_VALUES:
            # Generate an ephemeral per-process secret for unconfigured local dev rather than a static fallback
            self.JWT_SECRET_KEY = secrets.token_urlsafe(48)
        return self


settings = Settings()
