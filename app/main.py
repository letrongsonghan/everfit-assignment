"""FastAPI application entrypoint.

Lifespan wires runtime config (secrets + tracing), loads prompts, and warms the FAISS
vector store so the cold-start cost is paid at boot rather than on the first /ask.
Feature endpoints are registered as thin routers; each delegates to its layer.
"""
from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import routes_admin, routes_agent, routes_analysis, routes_rag
from app.config import get_settings
from app.observability import configure_runtime
from app.prompts.registry import PromptRegistry
from app.retrieval.vectorstore import get_vectorstore

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()

    runtime = configure_runtime(settings)
    logger.info("runtime configured: %s", runtime)

    registry = PromptRegistry(settings)
    app.state.prompts = registry
    logger.info("prompts loaded: %s", registry.load())

    # Warm the FAISS index at startup so the cold start is paid here, not on first /ask.
    if settings.warm_index_on_startup:
        try:
            started = time.perf_counter()
            get_vectorstore()
            logger.info("vectorstore warmed in %.2fs", time.perf_counter() - started)
        except Exception:
            logger.exception("vectorstore warm-up failed; will build lazily on first /ask")
    else:
        logger.info("vectorstore warm-up disabled (WARM_INDEX_ON_STARTUP=false)")

    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name, version=settings.app_version, lifespan=lifespan)
    app.include_router(routes_admin.router)
    app.include_router(routes_rag.router)
    app.include_router(routes_analysis.router)
    app.include_router(routes_agent.router)
    return app


app = create_app()
