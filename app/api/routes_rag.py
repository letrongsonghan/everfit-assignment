"""Feature 1 — Fitness Knowledge RAG endpoint."""
from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Request

from app.generation import rag
from app.schemas import AskRequest, AskResponse

logger = logging.getLogger(__name__)
router = APIRouter(tags=["rag"])


@router.post("/ask", response_model=AskResponse)
def ask(req: AskRequest, request: Request) -> AskResponse:
    try:
        return rag.answer_question(req.question, request.app.state.prompts)
    except Exception as exc:  # surface backend failures cleanly rather than a bare 500
        logger.exception("/ask failed")
        raise HTTPException(status_code=502, detail=f"RAG backend error: {exc}") from exc
