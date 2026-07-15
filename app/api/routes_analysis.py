"""Feature 2 — Workout History Analysis endpoint."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.schemas import AnalyzeRequest, AnalyzeResponse

router = APIRouter(tags=["analysis"])


@router.post("/analyze", response_model=AnalyzeResponse)
def analyze(req: AnalyzeRequest) -> AnalyzeResponse:
    # Implemented in Feature 2 (pure-Python preprocessing + LLM insight).
    raise HTTPException(status_code=501, detail="Feature 2 (analysis) not implemented yet.")
