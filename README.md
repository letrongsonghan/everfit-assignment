# AI Workout Coach

An AI assistant for fitness coaching: a fitness-knowledge RAG endpoint, workout-history
analysis, a coach-assist agent, and an evaluation pipeline.

> Full architecture, API docs, design tradeoffs, and the cost-per-query estimate are filled in
> during the docs phase (see `TIME_ESTIMATE.md`). This is a scaffold README.

## Stack

| Layer | Choice |
|-------|--------|
| API | Python + FastAPI |
| LLM access | LangChain `init_chat_model` (default `openai:gpt-5-nano`, swap via env) |
| Vector DB | FAISS (on-disk, in-process) |
| Prompts + Eval | LangSmith (source of truth + fallback; datasets/evaluators) |

## Quickstart

```bash
cp .env.example .env      # add OPENAI_API_KEY
docker compose up --build # serves on http://localhost:8000
```

Local dev without Docker:

```bash
uv sync
uv run uvicorn app.main:app --reload
uv run pytest
```

## Endpoints (current)

| Method | Path | Feature |
|--------|------|---------|
| GET | `/health` | Service + config status |
| POST | `/admin/prompts/reload` | Pull latest prompts from LangSmith |
| POST | `/ask` | Feature 1 — RAG + guardrails |
| POST | `/analyze` | Feature 2 — workout-history analysis |
| POST | `/coach` | Feature 3 — coach-assist agent |

Interactive docs at `/docs`.

## Coach Assist Agent (Feature 3)

`POST /coach` runs a **manual tool-calling loop** (`llm.bind_tools([...])` + a hand-written
loop — deliberately *not* AgentExecutor/LangGraph). The model is given two tools and decides
which to call and in what order; the loop dispatches each call, feeds the result back as a
`ToolMessage`, and stops when the model returns a final answer (bounded by `MAX_ITERS`). Tools
return **structured data** (retrieved passages / computed stats), so the agent LLM is the
single point that synthesizes one coherent answer and cites both sources.

Tools: `rag_search(query)` (Feature 1 retrieval) and `analyze_history(user_id, question)`
(Feature 2 analysis engine).

### What happens if the agent calls the "wrong" tool first?

Nothing breaks — the call order isn't hardcoded, and tools return *data* rather than finished
answers, so a suboptimal first call self-corrects on the next iteration:

- **Wrong-but-valid call** (e.g. `rag_search` before `analyze_history`): the passages come
  back, the model sees it still needs the client's data, and calls `analyze_history` next. The
  cost is one extra call + a little latency, not a wrong answer.
- **Tool returns insufficient data** (unknown user, empty history, no relevant passages): the
  tool returns a plain message (e.g. `"No user found with id 'x'."`) and the model degrades
  gracefully — answers from the other source or states what's missing — rather than crashing.
- **Tool raises:** `_dispatch` catches it and returns an error string to the model, keeping the
  loop alive; `MAX_ITERS` caps worst-case looping and cost.
- The safety **guardrail runs before any tool**, so out-of-scope/medical questions are refused
  up front regardless of tool choice.

### How would you add a third tool without rewriting the agent logic?

The loop is tool-agnostic — it iterates `ai.tool_calls` and dispatches by name. Adding a tool is
three local edits, none touching `run_agent`'s control flow:

1. Define a `@tool`-decorated function — its name, signature, and docstring become the schema
   the model sees (that's how it learns when to use the tool).
2. Append it to the `TOOLS` list (what `bind_tools` binds).
3. Add one `elif name == "..."` branch in `_dispatch` (only if it needs source capture;
   otherwise the `@tool` body alone runs).

A `web_search(query)` or `get_program_template(goal)` tool drops in exactly this way. The system
prompt doesn't enumerate tools, so it needs no change either (optionally add a usage hint).

### What's the failure mode you're most worried about in production?

**A fluent, confident answer that subtly misreads the data or gives unsafe advice** — the
health-adjacent version of a hallucination. It's more dangerous than an obvious error because it
reads as authoritative and a coach may relay it to a client. Current mitigations: tools hand the
model *structured numbers* (not raw logs) to reduce fabrication; every data-backed answer carries
source citations for traceability; the guardrail blocks medical/injury/ED requests; and the
Feature 4 LLM-as-judge **faithfulness** metric measures exactly this. What I'd add next: a
post-hoc check that every numeric claim traces to a value in the tool output, and a stricter
guardrail re-check on multi-step questions (a benign top-level question can still spawn a medical
sub-query).
