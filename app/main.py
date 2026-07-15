"""FastAPI application entrypoint.

Lifespan wires runtime config (secrets + tracing) and loads prompts once at startup.
Feature endpoints are registered as thin routers; each delegates to its layer.
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import routes_admin, routes_agent, routes_analysis, routes_rag
from app.config import get_settings
from app.observability import configure_runtime
from app.prompts.registry import PromptRegistry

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

    # FAISS index is built/loaded in Feature 1.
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
