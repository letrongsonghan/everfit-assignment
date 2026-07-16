"""RAG answer generation (Feature 1): guardrail → retrieve → grounded generation.

Layer boundary: this module composes the retrieval layer (FAISS) and the generation
layer (LLM). Source attribution comes straight from retrieved chunk metadata.
"""
from __future__ import annotations

import logging

from langchain_core.documents import Document

from app.guardrails import classify, refusal_message
from app.llm import get_chat_model
from app.retrieval.vectorstore import search
from app.schemas import AskResponse, Source

logger = logging.getLogger(__name__)

TOP_K = 4


def _format_context(results: list[tuple[Document, float]]) -> tuple[str, list[Source]]:
    """Build the labelled context string and the deduped source list."""
    blocks: list[str] = []
    sources: list[Source] = []
    seen: set[tuple[str, str | None]] = set()
    for i, (doc, score) in enumerate(results, start=1):
        meta = doc.metadata
        document = meta.get("source", "unknown")
        section = meta.get("section") or meta.get("subsection") or meta.get("title")
        label = document + (f" > {section}" if section else "")
        blocks.append(f"[Source {i}: {label}]\n{doc.page_content}")
        key = (document, section)
        if key not in seen:
            seen.add(key)
            sources.append(Source(document=document, section=section, score=round(float(score), 4)))
    return "\n\n".join(blocks), sources


def answer_question(question: str, prompts) -> AskResponse:
    # 1) Guardrail (pre-retrieval): out-of-scope + medical / injury / ED.
    verdict = classify(question, prompts.get("guardrail_classify"))
    if not verdict.allowed:
        logger.info("guardrail refusal [%s]: %s", verdict.category, verdict.reason)
        return AskResponse(
            answer=refusal_message(verdict.category),
            sources=[],
            refused=True,
            refusal_reason=verdict.category,
        )

    # 2) Retrieve.
    results = search(question, k=TOP_K)
    if not results:
        return AskResponse(
            answer="I don't have information on that in my knowledge base.",
            sources=[],
            refused=False,
        )
    context, sources = _format_context(results)

    # 3) Grounded generation. The prompt instructs the model to answer only from context.
    messages = prompts.get("rag_answer").format_messages(question=question, context=context)
    answer = get_chat_model().invoke(messages).content
    return AskResponse(answer=answer, sources=sources, refused=False)
