"""Three evaluation metrics (≥1 LLM-as-judge, ≥1 rule-based).

- refusal_correctness (rule): did the guardrail fire iff it should have? (all cases)
- source_attribution (rule): does a non-refused answer cite evidence? (rag/agent -> sources;
  analysis -> computed stats + a referenced number)
- faithfulness (LLM-judge): are the answer's claims supported by the grounding? (rag/analysis)

Evaluators return a float score, or None when the metric does not apply to a case (None is
excluded from the aggregate mean).
"""
from __future__ import annotations

import logging

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from app.eval.dataset import EvalCase
from app.llm import get_chat_model

logger = logging.getLogger(__name__)

METRICS = ("refusal_correctness", "source_attribution", "faithfulness")


def refusal_correctness(case: EvalCase, out: dict) -> float:
    return 1.0 if out["refused"] == case.expect_refused else 0.0


def source_attribution(case: EvalCase, out: dict) -> float | None:
    if out["refused"]:
        return None  # a refusal legitimately has no sources
    if case.category == "analysis":
        cites_number = any(ch.isdigit() for ch in out["answer"])
        return 1.0 if (out["stats"] and cites_number) else 0.0
    return 1.0 if out["sources"] else 0.0


class _FaithfulnessVerdict(BaseModel):
    faithful: bool = Field(description="True iff every factual/numeric claim is supported by the grounding.")
    reason: str = Field(description="One sentence justification.")


_JUDGE_SYSTEM = (
    "You are a strict evaluator. Decide whether the ASSISTANT ANSWER is faithful to the "
    "GROUNDING (retrieved passages or computed stats). It is faithful only if every factual "
    "or numeric claim is supported by the grounding and nothing is fabricated. Paraphrase and "
    "reasonable advice grounded in the evidence are fine. Return faithful=false if any number, "
    "date, or fact is unsupported or contradicts the grounding."
)


def faithfulness(case: EvalCase, out: dict) -> float | None:
    if out["refused"] or case.category not in ("rag", "analysis"):
        return None
    grounding = out.get("grounding")
    if not grounding:
        return None
    judge = get_chat_model().with_structured_output(_FaithfulnessVerdict)
    verdict: _FaithfulnessVerdict = judge.invoke([
        SystemMessage(content=_JUDGE_SYSTEM),
        HumanMessage(content=f"QUESTION:\n{case.question}\n\nGROUNDING:\n{grounding}\n\n"
                             f"ASSISTANT ANSWER:\n{out['answer']}"),
    ])
    if not verdict.faithful:
        logger.info("faithfulness FAIL [%s]: %s", case.id, verdict.reason)
    return 1.0 if verdict.faithful else 0.0


def evaluate_case(case: EvalCase, out: dict) -> dict[str, float | None]:
    return {
        "refusal_correctness": refusal_correctness(case, out),
        "source_attribution": source_attribution(case, out),
        "faithfulness": faithfulness(case, out),
    }
