"""Workout-history insight generation (Feature 2): computed summary → LLM answer.

The LLM only ever sees the compact ``AnalysisSummary`` (typed aggregates), never the raw
logs. Empty/insufficient cases short-circuit without an LLM call.
"""
from __future__ import annotations

import json
import logging

from app.llm import get_chat_model
from app.processing.analysis import summarize
from app.processing.data_source import get_user_history
from app.processing.models import UserHistory
from app.schemas import AnalyzeResponse

logger = logging.getLogger(__name__)

_EMPTY_MSG = (
    "There's no workout history on file for this user yet, so there's nothing to analyze. "
    "Once a few sessions are logged I can break down trends, volume, and muscle-group balance."
)


def insight_from_history(history: UserHistory, question: str, prompts) -> AnalyzeResponse:
    if not history.workouts:
        return AnalyzeResponse(answer=_EMPTY_MSG, stats={}, refused=False)

    summary = summarize(history)
    stats = summary.model_dump(mode="json")
    messages = prompts.get("analysis_insight").format_messages(
        question=question, analysis=json.dumps(stats, default=str)
    )
    answer = get_chat_model().invoke(messages).content
    return AnalyzeResponse(answer=answer, stats=stats, refused=False)


def analyze_user(user_id: str, question: str, prompts) -> AnalyzeResponse:
    """Agent-facing entry point: load by user_id (isolated) and analyze, degrading gracefully."""
    history = get_user_history(user_id)
    if history is None:
        return AnalyzeResponse(answer=f"No user found with id '{user_id}'.", stats={}, refused=False)
    return insight_from_history(history, question, prompts)
