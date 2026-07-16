"""Run one eval case through the real feature and normalize the output.

Normalized shape (consumed by evaluators):
    {category, refused, refusal_reason, answer, sources, stats, grounding}
`grounding` is the evidence the answer should be faithful to (retrieved passages for
RAG, computed stats for analysis); None when faithfulness doesn't apply.
"""
from __future__ import annotations

import json

from app.eval.dataset import EvalCase
from app.generation.agent import run_agent
from app.generation.analysis_insight import insight_from_history
from app.generation.rag import _format_context, answer_question
from app.processing.data_source import get_user_history
from app.retrieval.vectorstore import search


def _run_rag(case: EvalCase, prompts) -> dict:
    resp = answer_question(case.question, prompts)
    grounding = ""
    if not resp.refused:  # rebuild the retrieved context as the faithfulness basis
        grounding, _ = _format_context(search(case.question, k=4))
    return {
        "category": case.category, "refused": resp.refused,
        "refusal_reason": resp.refusal_reason, "answer": resp.answer,
        "sources": [s.model_dump() for s in resp.sources], "stats": {}, "grounding": grounding,
    }


def _run_analysis(case: EvalCase, prompts) -> dict:
    history = get_user_history(case.user_id)
    resp = insight_from_history(history, case.question, prompts)
    return {
        "category": case.category, "refused": resp.refused, "refusal_reason": None,
        "answer": resp.answer, "sources": [], "stats": resp.stats,
        "grounding": json.dumps(resp.stats)[:6000],
    }


def _run_agent(case: EvalCase, prompts) -> dict:
    resp = run_agent(case.question, prompts, user_id=case.user_id)
    return {
        "category": case.category, "refused": resp.refused,
        "refusal_reason": resp.refusal_reason, "answer": resp.answer,
        "sources": [s.model_dump() for s in resp.sources], "stats": {}, "grounding": None,
    }


def run_case(case: EvalCase, prompts) -> dict:
    if case.category == "analysis":
        return _run_analysis(case, prompts)
    if case.category == "agent":
        return _run_agent(case, prompts)
    # rag + adversarial both exercise the /ask guardrail + RAG path
    return _run_rag(case, prompts)
