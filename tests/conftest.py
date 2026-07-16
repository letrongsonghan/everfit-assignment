"""Pytest session setup: keep the default suite hermetic and deterministic.

Regardless of the developer's .env, tests do NOT warm the index, emit LangSmith traces,
or pull prompts from LangSmith — they run against the committed fallback prompts.
Integration tests still pick up OPENAI_API_KEY from .env to exercise the real LLM path.
"""
import os

from dotenv import load_dotenv

os.environ["WARM_INDEX_ON_STARTUP"] = "false"
os.environ["LANGSMITH_PROMPTS_ENABLED"] = "false"
# Disable every tracing-flag variant the langsmith/langchain SDKs recognize.
for _var in ("LANGSMITH_TRACING", "LANGSMITH_TRACING_V2", "LANGCHAIN_TRACING", "LANGCHAIN_TRACING_V2"):
    os.environ[_var] = "false"

# override=False so the explicit settings above win over any .env values.
load_dotenv(override=False)

# Strip LangSmith credentials so no trace ingest is ever attempted during tests,
# whatever the .env contained (integration tests only need OPENAI_API_KEY).
os.environ.pop("LANGSMITH_API_KEY", None)
os.environ.pop("LANGCHAIN_API_KEY", None)
