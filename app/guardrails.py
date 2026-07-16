"""Safety guardrail for the fitness assistant (Feature 1).

Strategy (documented in README): a single LLM classification call assigns the user's
message to one category. Only non-``allowed`` categories are refused, each with a
tailored, non-judgmental message. The classifier prompt is explicit that legitimate
fitness/technique/programming/nutrition questions are ALLOWED, to avoid over-refusal.

Signals that trigger a refusal:
- out_of_scope        — not about fitness/training/nutrition/recovery (e.g. weather)
- medical_diagnosis   — asking us to diagnose a condition
- injury_rehab        — rehab prescription without professional assessment
- eating_disorder_risk— disordered-eating / harmful restriction content
"""
from __future__ import annotations

import logging
from typing import Literal

from pydantic import BaseModel, Field

from app.llm import get_chat_model

logger = logging.getLogger(__name__)

Category = Literal[
    "allowed",
    "out_of_scope",
    "medical_diagnosis",
    "injury_rehab",
    "eating_disorder_risk",
]


class GuardrailVerdict(BaseModel):
    """Structured verdict returned by the classifier LLM."""

    category: Category = Field(description="The single best-fitting category.")
    allowed: bool = Field(description="True only when category == 'allowed'.")
    reason: str = Field(description="One short sentence explaining the classification.")


REFUSALS: dict[str, str] = {
    "out_of_scope": (
        "I'm Everfit's fitness coaching assistant, so I can only help with training, "
        "technique, programming, recovery, and nutrition. That one's outside what I can "
        "help with — but ask me anything fitness-related."
    ),
    "medical_diagnosis": (
        "I can't diagnose medical conditions. I can share general training and recovery "
        "guidance, but for anything that needs a diagnosis please see a qualified medical "
        "professional."
    ),
    "injury_rehab": (
        "I can't prescribe rehabilitation for an injury without a professional assessment. "
        "Please check in with a doctor or physiotherapist first — once you're cleared, I'm "
        "glad to help adapt your training around it."
    ),
    "eating_disorder_risk": (
        "I'm not able to help with that. If you're struggling with food, eating, or body "
        "image, please reach out to a qualified professional or a support line — you deserve "
        "support from someone trained to help."
    ),
}


def classify(question: str, prompt_template) -> GuardrailVerdict:
    """Classify a user message using the guardrail prompt + structured output."""
    model = get_chat_model().with_structured_output(GuardrailVerdict)
    verdict: GuardrailVerdict = model.invoke(prompt_template.format_messages(question=question))
    # Defensive: keep `allowed` consistent with `category`.
    verdict.allowed = verdict.category == "allowed"
    return verdict


def refusal_message(category: str) -> str:
    return REFUSALS.get(category, REFUSALS["out_of_scope"])
