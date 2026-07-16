"""Feature 3 — Coach Assist Agent endpoint."""
from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Request

from app.generation import agent
from app.schemas import CoachRequest, CoachResponse

logger = logging.getLogger(__name__)
router = APIRouter(tags=["agent"])


@router.post("/coach", response_model=CoachResponse)
def coach(req: CoachRequest, request: Request) -> CoachResponse:
    try:
        return agent.run_agent(req.question, request.app.state.prompts, user_id=req.user_id)
    except Exception as exc:
        logger.exception("/coach failed")
        raise HTTPException(status_code=502, detail=f"Agent backend error: {exc}") from exc
