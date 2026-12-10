"""Application settings for POWERGRID SmartOps."""

# CODEX-FIX: align settings with Railway/Vercel/Convex/LanceDB production contract.

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # App
    ENVIRONMENT: str = Field(default="development")
    SECRET_KEY: str = Field(default="change-me-in-production")
    LOG_LEVEL: str = Field(default="INFO")
    BACKEND_API_KEY: str | None = Field(default=None)
    # Maps SHA-256 hashes of individual access tokens to a stable user ID and role.
    ACCESS_TOKENS: dict[str, tuple[str, str]] = Field(default_factory=dict)
    FRONTEND_URL: str = Field(default="http://localhost:3000")

    # Convex
    CONVEX_URL: str | None = Field(default=None)
    CONVEX_ADMIN_KEY: str | None = Field(default=None)

    # LanceDB
    LANCEDB_PATH: str = Field(default="./data/lancedb")

    # Embedding
    EMBEDDING_MODEL: str = Field(default="BAAI/bge-m3")
    EMBEDDING_DEVICE: str = Field(default="cpu")

    # Vision
    VISION_MODEL: str = Field(default="florence-community/Florence-2-base")
    VISION_REVISION: str = "00921df66db728a9ceb750f5eca43e5c203a2051"
    ENABLE_VISION: bool = Field(default=True)

    LOCAL_READER_PATH: str | None = None
    RERANKER_PATH: str | None = None

    # LLM
    REMOTE_FALLBACK_PROVIDERS: list[str] = Field(default_factory=list)
    DEFAULT_LLM_PROVIDER: str = Field(default="local")
    DEFAULT_LLM_MODEL: str = Field(default="")
    GEMINI_MODEL: str = ""
    GROQ_MODEL: str = ""
    HF_MODEL: str = ""
    GOOGLE_API_KEY: str | None = Field(default=None)
    GROQ_API_KEY: str | None = Field(default=None)
    HF_API_TOKEN: str | None = Field(default=None)

    # Document ingestion
    PADDLE_LAYOUT_URL: str | None = None
    SARVAM_API_KEY: str | None = None
    MODAL_OCR_KEY: str = ""
    MODAL_OCR_SECRET: str = ""
    SARVAM_MAX_PAGES_PER_DOCUMENT: int = Field(default=0, ge=0)
    MAX_UPLOAD_SIZE_MB: int = Field(default=150)
    MAX_CONCURRENT_QUERIES: int = Field(default=4, ge=1)
    MAX_CONCURRENT_UPLOADS: int = Field(default=2, ge=1)
    MAX_REQUEST_BODY_MB: int = Field(default=155)
    ENABLE_BROWSER_INGESTION: bool = Field(default=False)
    URL_CACHE_TTL_HOURS: int = Field(default=24)

    # Security
    ENABLE_RATE_LIMITING: bool = Field(default=True)
    RATE_LIMIT_REQUESTS: int = Field(default=100)
    RATE_LIMIT_WINDOW: int = Field(default=3600)
    ENABLE_SECURITY_HEADERS: bool = Field(default=True)
    ENABLE_HSTS: bool = Field(default=True)
    TRUST_PROXY_HEADERS: bool = Field(default=False)

    model_config = SettingsConfigDict(env_file=".env", case_sensitive=True, extra="ignore")


_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings
