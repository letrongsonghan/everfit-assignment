"""Runtime wiring for secrets and LangSmith tracing.

LangChain/OpenAI SDKs read certain names directly from ``os.environ``. We copy the
validated settings into the process environment here, and gate tracing behind an
explicit flag so the app boots cleanly even with no LangSmith key.
"""
from __future__ import annotations

import logging
import os

from dotenv import load_dotenv

from app.config import Settings

logger = logging.getLogger(__name__)


def configure_runtime(settings: Settings) -> dict:
    """Propagate settings into env vars the underlying SDKs read. Returns a
    secret-free report of what was enabled."""
    report = {"openai_key": False, "tracing": False}

    # Bridge provider API keys from .env into the process env so each LangChain
    # provider SDK (OpenAI, Anthropic, ...) reads its own standard variable. This is
    # what makes LLM_MODEL provider-swappable at runtime. In Docker the compose
    # env_file already populates os.environ, so this is a no-op there.
    load_dotenv(override=False)

    if settings.openai_api_key:
        os.environ.setdefault("OPENAI_API_KEY", settings.openai_api_key)
        report["openai_key"] = True

    tracing_on = bool(settings.langsmith_tracing and settings.langsmith_api_key)
    if tracing_on:
        # Set both the new (LANGSMITH_*) and legacy (LANGCHAIN_*) names for compatibility.
        for key in ("LANGSMITH_TRACING", "LANGCHAIN_TRACING_V2"):
            os.environ[key] = "true"
        for key in ("LANGSMITH_API_KEY", "LANGCHAIN_API_KEY"):
            os.environ[key] = settings.langsmith_api_key
        for key in ("LANGSMITH_PROJECT", "LANGCHAIN_PROJECT"):
            os.environ[key] = settings.langsmith_project
        for key in ("LANGSMITH_ENDPOINT", "LANGCHAIN_ENDPOINT"):
            os.environ[key] = settings.langsmith_endpoint
        report["tracing"] = True
    else:
        for key in ("LANGSMITH_TRACING", "LANGCHAIN_TRACING_V2"):
            os.environ[key] = "false"
        if settings.langsmith_tracing and not settings.langsmith_api_key:
            logger.warning("LANGSMITH_TRACING is set but no LANGSMITH_API_KEY; tracing disabled.")

    return report
