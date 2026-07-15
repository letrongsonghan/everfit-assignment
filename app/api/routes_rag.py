"""Feature 1 — Fitness Knowledge RAG endpoint."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.schemas import AskRequest, AskResponse

router = APIRouter(tags=["rag"])


@router.post("/ask", response_model=AskResponse)
def ask(req: AskRequest) -> AskResponse:
    # Implemented in Feature 1 (RAG core + guardrails).
    raise HTTPException(status_code=501, detail="Feature 1 (RAG) not implemented yet.")
