"""Feature 3 tests: tool wiring (hermetic) + key-gated agent behavior."""
import json
import os

import pytest

from app.generation.agent import TOOLS, _analyze_history

needs_key = pytest.mark.skipif(
    not os.getenv("OPENAI_API_KEY"), reason="requires OPENAI_API_KEY (integration)"
)


def test_tools_exposed_with_expected_names():
    assert {t.name for t in TOOLS} == {"rag_search", "analyze_history"}


def test_analyze_history_tool_returns_stats():
    text, found = _analyze_history("user_a", "bench trend")
    assert found
    data = json.loads(text)
    assert data["user_id"] == "user_a" and data["exercises"]


def test_analyze_history_tool_degrades_on_unknown_user():
    text, found = _analyze_history("nobody", "x")
    assert not found and "No user" in text


@pytest.fixture
def prompts():
    from app.config import get_settings
    from app.prompts.registry import PromptRegistry

    registry = PromptRegistry(get_settings())
    registry.load()
    return registry


@needs_key
def test_agent_calls_history_tool_for_user_question(prompts):
    from app.generation.agent import run_agent

    resp = run_agent("Summarize user_a's squat progress.", prompts, user_id="user_a")
    assert not resp.refused
    assert "analyze_history" in resp.tools_used
    assert resp.answer.strip()


@needs_key
def test_agent_combines_both_tools_and_cites_sources(prompts):
    from app.generation.agent import run_agent

    question = (
        "Based on user_a's recent workout history, are they ready to increase bench press "
        "weight? And what does proper progressive overload look like for their level?"
    )
    resp = run_agent(question, prompts, user_id="user_a")
    assert not resp.refused
    assert "analyze_history" in resp.tools_used
    assert "rag_search" in resp.tools_used
    assert resp.sources  # at least a KB source is cited
