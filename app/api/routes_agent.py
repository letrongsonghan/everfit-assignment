"""Feature 3 — Coach Assist Agent endpoint."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.schemas import CoachRequest, CoachResponse

router = APIRouter(tags=["agent"])


@router.post("/coach", response_model=CoachResponse)
def coach(req: CoachRequest) -> CoachResponse:
    # Implemented in Feature 3 (tool-calling loop over rag_search + analyze_history).
    raise HTTPException(status_code=501, detail="Feature 3 (agent) not implemented yet.")
