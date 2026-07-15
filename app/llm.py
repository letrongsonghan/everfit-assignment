"""Provider-agnostic LLM + embeddings factories.

Everything goes through LangChain's ``init_chat_model``, so switching models/providers
is a pure env change (``LLM_MODEL="anthropic:claude-haiku-4-5"``) with no code edits.
Instances are cached so we don't rebuild clients per request.
"""
from __future__ import annotations

from functools import lru_cache

from langchain.chat_models import init_chat_model
from langchain_openai import OpenAIEmbeddings

from app.config import get_settings


@lru_cache
def get_chat_model():
    """Chat model selected by env (``LLM_MODEL``). Provider is encoded in the string."""
    settings = get_settings()
    return init_chat_model(settings.llm_model)


@lru_cache
def get_embeddings():
    """Embedding model selected by env (``EMBEDDING_MODEL``)."""
    settings = get_settings()
    return OpenAIEmbeddings(model=settings.embedding_model)
