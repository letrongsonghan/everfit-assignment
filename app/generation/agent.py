"""Coach Assist Agent (Feature 3): a manual tool-calling loop.

Design: ``llm.bind_tools([...])`` + a hand-written while-loop — deliberately NOT
AgentExecutor/LangGraph (the brief blesses plain tool-calling). The LLM decides which
tools to call and in what order; we never hardcode the sequence.

Tools return structured data (retrieved passages / computed stats), and the agent LLM is
the single point that synthesizes one coherent answer citing both sources. Adding a third
tool = append one ``@tool`` to TOOLS and one dispatch branch; the loop itself is generic.
"""
from __future__ import annotations

import json
import logging

from langchain_core.messages import HumanMessage, ToolMessage
from langchain_core.tools import tool

from app.generation.rag import _format_context
from app.guardrails import classify, refusal_message
from app.llm import get_chat_model
from app.processing.analysis import summarize
from app.processing.data_source import get_user_history
from app.retrieval.vectorstore import search
from app.schemas import CoachResponse, Source

logger = logging.getLogger(__name__)

MAX_ITERS = 5
TOP_K = 4


# --- Tool implementations (also called directly by the loop, so we can capture sources) ---
def _rag_search(query: str) -> tuple[str, list[Source]]:
    results = search(query, k=TOP_K)
    if not results:
        return "No relevant passages found in the knowledge base.", []
    return _format_context(results)


def _analyze_history(user_id: str, question: str) -> tuple[str, bool]:
    """Return (tool_output, found). found=False for the graceful-degradation cases."""
    history = get_user_history(user_id)
    if history is None:
        return f"No user found with id '{user_id}'.", False
    if not history.workouts:
        return f"No workout history on file for user '{user_id}'.", False
    stats = summarize(history).model_dump(mode="json")
    return json.dumps(stats, default=str), True


# --- Tool schemas exposed to the model (bodies delegate to the impls above) ---
@tool
def rag_search(query: str) -> str:
    """Search the fitness knowledge base for guidance on training, technique, programming,
    nutrition, or recovery. Use for general fitness knowledge, not user-specific data."""
    text, _ = _rag_search(query)
    return text


@tool
def analyze_history(user_id: str, question: str) -> str:
    """Analyze a specific client's workout history — trends, volume, estimated 1RM,
    muscle-group balance, gaps, and deloads. Use when the question is about a specific
    user's own training data."""
    text, _ = _analyze_history(user_id, question)
    return text


TOOLS = [rag_search, analyze_history]


def _dispatch(name: str, args: dict, default_user_id: str | None,
              sources: list[Source]) -> str:
    """Run one tool call, capturing sources as a side effect. Never raises."""
    try:
        if name == "rag_search":
            text, srcs = _rag_search(args.get("query", ""))
            sources.extend(srcs)
            return text
        if name == "analyze_history":
            uid = args.get("user_id") or default_user_id or ""
            text, found = _analyze_history(uid, args.get("question", ""))
            if found:  # surface the user's history as a cited data source
                sources.append(Source(document="workout-history", section=uid))
            return text
        return f"Unknown tool '{name}'."
    except Exception as exc:  # keep the loop alive; let the agent degrade gracefully
        logger.exception("tool %s failed", name)
        return f"Tool '{name}' failed: {exc}"


def run_agent(question: str, prompts, user_id: str | None = None) -> CoachResponse:
    # Entry guardrail (same policy as /ask): refuse medical/ED/out-of-scope up front.
    verdict = classify(question, prompts.get("guardrail_classify"))
    if not verdict.allowed:
        logger.info("agent guardrail refusal [%s]", verdict.category)
        return CoachResponse(answer=refusal_message(verdict.category), tools_used=[],
                             sources=[], refused=True, refusal_reason=verdict.category)

    llm = get_chat_model().bind_tools(TOOLS)
    user_note = f"\n\n(Context: the client's user_id is '{user_id}'.)" if user_id else ""
    messages = prompts.get("agent_system").format_messages(
        messages=[HumanMessage(content=question + user_note)]
    )

    tools_used: list[str] = []
    sources: list[Source] = []
    ai = None
    for _ in range(MAX_ITERS):
        ai = llm.invoke(messages)
        messages.append(ai)
        if not ai.tool_calls:
            break
        for call in ai.tool_calls:
            tools_used.append(call["name"])
            result = _dispatch(call["name"], call["args"], user_id, sources)
            messages.append(ToolMessage(content=result, tool_call_id=call["id"]))

    answer = (ai.content if ai else "") or "I couldn't produce an answer from the available tools."

    # Dedupe sources, preserving first-seen order.
    seen: set[tuple[str, str | None]] = set()
    unique_sources = []
    for s in sources:
        key = (s.document, s.section)
        if key not in seen:
            seen.add(key)
            unique_sources.append(s)

    return CoachResponse(answer=answer, tools_used=tools_used, sources=unique_sources, refused=False)
