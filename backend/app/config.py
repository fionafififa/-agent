from pydantic import field_validator
from pydantic_settings import BaseSettings
from typing import List
import json


class Settings(BaseSettings):
    """Application settings loaded from environment / .env file."""

    # Database
    DATABASE_URL: str = "sqlite+aiosqlite:///../data/app.db"

    # JWT
    JWT_SECRET_KEY: str = "dev-secret-change-me"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRATION_SECONDS: int = 86400  # 24 hours

    # Application
    APP_NAME: str = "璇剧▼瀛︿範鍔╂墜 Agent"
    APP_VERSION: str = "0.1.0"
    DEBUG: bool = False

    @field_validator("DEBUG", mode="before")
    @classmethod
    def parse_debug(cls, value):
        if isinstance(value, str):
            normalized = value.strip().lower()
            if normalized in {"release", "prod", "production"}:
                return False
            if normalized in {"dev", "development"}:
                return True
        return value
    CORS_ORIGINS: List[str] = ["http://localhost:5173"]

    # Embedding API (OpenAI-compatible)
    EMBEDDING_API_KEY: str = ""
    EMBEDDING_BASE_URL: str = "https://api.deepseek.com/v1"
    EMBEDDING_MODEL: str = "text-embedding-3-small"

    # LLM API (OpenAI-compatible)
    LLM_API_KEY: str = ""
    LLM_BASE_URL: str = "https://api.deepseek.com/v1"
    LLM_MODEL: str = "deepseek-chat"

    # ChromaDB
    CHROMA_PERSIST_DIR: str = "../data/chroma_db"
    CHROMA_COLLECTION_NAME: str = "course_materials"

    # File upload
    UPLOAD_DIR: str = "../data/uploads"
    MAX_UPLOAD_SIZE_MB: int = 20

    # RAG
    RAG_TOP_K: int = 5
    RAG_CHUNK_SIZE: int = 500
    RAG_CHUNK_OVERLAP: int = 50

    # Conversation
    CHAT_MAX_HISTORY_TURNS: int = 5

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
    }

    @classmethod
    def parse_env_var(cls, field_name: str, raw_val: str):
        """Parse CORS_ORIGINS as JSON array or comma-separated string."""
        if field_name == "CORS_ORIGINS":
            try:
                return json.loads(raw_val)
            except (json.JSONDecodeError, TypeError):
                return [origin.strip() for origin in raw_val.split(",")]
        return raw_val


settings = Settings()

