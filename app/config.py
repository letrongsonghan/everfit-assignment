"""Application settings, driven entirely by environment variables (12-factor).

No secrets are hardcoded. `.env` is read for local dev; in Docker the same vars come
from the compose `env_file`. `get_settings()` is cached so config is read once.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- LLM (provider-agnostic via LangChain init_chat_model) ---
    # "<provider>:<model>", e.g. "openai:gpt-5-nano" or "anthropic:claude-haiku-4-5".
    llm_model: str = "openai:gpt-5-nano"
    embedding_model: str = "text-embedding-3-small"
    openai_api_key: str | None = None

    # --- Workout history data source (Feature 2) ---
    workout_data_path: Path = Path("sample-data/workout-history.json")

    # --- Vector store (FAISS on disk) ---
    faiss_index_dir: Path = Path("data/faiss_index")
    knowledge_base_dir: Path = Path("knowledge-base")
    # Warm (build/load) the index at startup so the cold start is paid at boot, not on
    # the first /ask. Disabled in the hermetic test suite (see tests/conftest.py).
    warm_index_on_startup: bool = True

    # --- LangSmith: tracing + prompt registry ---
    langsmith_tracing: bool = False
    langsmith_api_key: str | None = None
    langsmith_endpoint: str | None = "https://apac.api.smith.langchain.com"
    langsmith_project: str = "ai-workout-coach"
    langsmith_prompts_enabled: bool = False

    # --- Meta ---
    app_name: str = "AI Workout Coach"
    app_version: str = "0.1.0"


@lru_cache
def get_settings() -> Settings:
    return Settings()
