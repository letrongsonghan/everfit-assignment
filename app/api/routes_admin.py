"""Admin / ops endpoints: health check and manual prompt reload."""
from __future__ import annotations

from fastapi import APIRouter, Request

from app.config import get_settings
from app.retrieval.vectorstore import is_warmed
from app.schemas import HealthResponse, PromptReloadResponse

router = APIRouter(tags=["admin"])


@router.get("/health", response_model=HealthResponse)
def health(request: Request) -> HealthResponse:
    settings = get_settings()
    registry = request.app.state.prompts
    return HealthResponse(
        status="ok",
        app=settings.app_name,
        version=settings.app_version,
        llm_model=settings.llm_model,
        tracing_enabled=bool(settings.langsmith_tracing and settings.langsmith_api_key),
        index_warmed=is_warmed(),
        prompts=registry.info(),
    )


@router.post("/admin/prompts/reload", response_model=PromptReloadResponse)
def reload_prompts(request: Request) -> PromptReloadResponse:
    """Manually pull the latest prompt versions from LangSmith (source of truth)."""
    registry = request.app.state.prompts
    return PromptReloadResponse(status="ok", detail=registry.reload())
