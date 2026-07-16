"""Feature 2 — Workout History Analysis endpoint."""
from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Request

from app.generation import analysis_insight
from app.processing.data_source import get_user_history
from app.schemas import AnalyzeRequest, AnalyzeResponse

logger = logging.getLogger(__name__)
router = APIRouter(tags=["analysis"])


@router.post("/analyze", response_model=AnalyzeResponse)
def analyze(req: AnalyzeRequest, request: Request) -> AnalyzeResponse:
    history = get_user_history(req.user_id)
    if history is None:  # 404 rather than leaking whether other users exist
        raise HTTPException(status_code=404, detail=f"No user found with id '{req.user_id}'.")
    try:
        return analysis_insight.insight_from_history(history, req.question, request.app.state.prompts)
    except Exception as exc:
        logger.exception("/analyze failed")
        raise HTTPException(status_code=502, detail=f"Analysis backend error: {exc}") from exc
