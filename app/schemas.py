"""Typed request/response models shared across the API layer."""
from __future__ import annotations

from pydantic import BaseModel, Field


class Source(BaseModel):
    """A retrieved chunk's provenance, surfaced to the caller."""
    document: str
    section: str | None = None
    score: float | None = None


# --- Feature 1: RAG ---
class AskRequest(BaseModel):
    question: str = Field(..., min_length=1)


class AskResponse(BaseModel):
    answer: str
    sources: list[Source] = []
    refused: bool = False
    refusal_reason: str | None = None


# --- Feature 2: Workout history analysis ---
class AnalyzeRequest(BaseModel):
    user_id: str = Field(..., min_length=1)
    question: str = Field(..., min_length=1)


class AnalyzeResponse(BaseModel):
    answer: str
    stats: dict = {}
    refused: bool = False


# --- Feature 3: Coach assist agent ---
class CoachRequest(BaseModel):
    user_id: str | None = None
    question: str = Field(..., min_length=1)


class CoachResponse(BaseModel):
    answer: str
    tools_used: list[str] = []
    sources: list[Source] = []
    refused: bool = False
    refusal_reason: str | None = None


# --- Admin / ops ---
class HealthResponse(BaseModel):
    status: str
    app: str
    version: str
    llm_model: str
    tracing_enabled: bool
    index_warmed: bool
    prompts: dict


class PromptReloadResponse(BaseModel):
    status: str
    detail: dict
