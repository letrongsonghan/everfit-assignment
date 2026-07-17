# AI Workout Coach

An AI assistant for fitness coaching, built around four features: a fitness-knowledge **RAG**
endpoint with safety guardrails, **workout-history analysis**, a **coach-assist agent**, and an
**evaluation** pipeline. Runs locally with a single `docker compose up`.

| # | Feature | Endpoint | Status |
|---|---------|----------|--------|
| 1 | Fitness Knowledge RAG + guardrails | `POST /ask` | ✅ |
| 2 | Workout History Analysis | `POST /analyze` | ✅ |
| 3 | Coach Assist Agent | `POST /coach` | ✅ |
| 4 | Evaluation pipeline | `python -m app.eval.run` → [EVALUATION.md](EVALUATION.md) | ✅ |

## Stack

| Layer | Choice | Why |
|-------|--------|-----|
| API | Python + FastAPI | async, typed request/response models, `/docs` for free |
| LLM access | LangChain `init_chat_model` | provider-agnostic — swap model + key via **env only** |
| Default model | `openai:gpt-5-nano` | cheap small tier; see [cost estimate](#cost-per-query-features-1--2) |
| Vector DB | FAISS (on-disk, in-process) | no extra container → single-service compose |
| Prompts + Eval | LangSmith | prompt versioning (source of truth) + tracing; committed fallbacks |

## Architecture

Clean separation between **retrieval**, **processing**, and **generation**; API routers stay thin
and delegate to those layers.

```mermaid
flowchart TD
    Client["Coach / Client"] -->|HTTP| API["FastAPI routers<br/>/ask · /analyze · /coach · /admin · /health"]

    API --> RAG["RAG service<br/>generation/rag.py"]
    API --> ANA["Analysis service<br/>generation/analysis_insight.py"]
    API --> AGENT["Coach-assist agent<br/>generation/agent.py"]

    RAG --> GUARD["Guardrails<br/>guardrails.py"]
    RAG --> RET["Retrieval layer (FAISS)<br/>retrieval/"]
    ANA --> PROC["Processing layer — pure Python<br/>trends · volume/1RM · balance · gaps/deload<br/>processing/"]
    AGENT -.->|tool: rag_search| RET
    AGENT -.->|tool: analyze_history| PROC
    AGENT --> GUARD

    RAG --> LLM
    ANA --> LLM
    AGENT --> LLM
    GUARD --> LLM
    LLM["LLM — LangChain init_chat_model<br/>default openai:gpt-5-nano"]

    PROMPTS["Prompt registry<br/>LangSmith → cache → fallback<br/>prompts/"] -.-> RAG
    PROMPTS -.-> ANA
    PROMPTS -.-> AGENT

    RET --> KB[("knowledge-base/*.md")]
    PROC --> DATA[("sample-data/workout-history.json")]
```

- **Retrieval** (`app/retrieval/`) — ingest KB markdown with `MarkdownHeaderTextSplitter` so each
  chunk carries `document + section` (that metadata *is* the source attribution), embed into FAISS,
  build-or-load lazily and persist to disk.
- **Processing** (`app/processing/`) — **pure Python, no LLM**: unit normalization, per-exercise
  trends, volume + estimated 1RM, muscle-group/movement balance, gap + deload detection. Produces a
  compact typed `AnalysisSummary` — the only thing the LLM sees (never raw logs).
- **Generation** (`app/generation/`) — composes retrieval/processing with the LLM: grounded RAG
  answers, data-backed insights, and the agent's tool-calling loop.
- **Prompts** (`app/prompts/`) — LangSmith is the source of truth; prompts are pulled, cached, and
  fall back to committed templates so the app boots offline. Manual `POST /admin/prompts/reload`
  refreshes them (not per-request).

## Setup

```bash
cp .env.example .env        # set OPENAI_API_KEY
docker compose up --build   # → http://localhost:8000  (interactive docs at /docs)
```

FAISS is in-process, so this is a single service. The index builds on first startup (embeds the
~20 KB docs once) and persists to a mounted `./data` volume; later starts load from disk.

Local dev without Docker:

```bash
uv sync
uv run uvicorn app.main:app --reload
uv run pytest                       # 27 tests; integration tests need OPENAI_API_KEY
uv run python -m app.eval.run       # run the evaluation
```

### Configuration (env vars)

| Var | Default | Purpose |
|-----|---------|---------|
| `OPENAI_API_KEY` | — | always required (embeddings are OpenAI regardless of the chat provider) |
| `LLM_MODEL` | `openai:gpt-5-nano` | `provider:model` for `init_chat_model` — swap provider here (see below) |
| `ANTHROPIC_API_KEY` | — | required only when `LLM_MODEL` is `anthropic:*` |
| `EMBEDDING_MODEL` | `text-embedding-3-small` | OpenAI embedding model |
| `WARM_INDEX_ON_STARTUP` | `true` | build/load FAISS at boot (pay cold start once, not on first `/ask`) |
| `FAISS_INDEX_DIR` / `KNOWLEDGE_BASE_DIR` | `data/faiss_index` / `knowledge-base` | index + KB paths |
| `WORKOUT_DATA_PATH` | `sample-data/workout-history.json` | history data source |
| `LANGSMITH_TRACING` | `false` | gate tracing (needs a key too) |
| `LANGSMITH_API_KEY` / `LANGSMITH_API_URL` | — | key + region endpoint (tracing + prompt pulls) |
| `LANGSMITH_PROMPTS_ENABLED` | `false` | pull prompts from LangSmith (else committed fallbacks) |

No secrets are hardcoded or committed; everything comes from env.

### Swapping the LLM provider

The chat model goes through LangChain's `init_chat_model`, so switching providers is an env change
— no code edit. `langchain-anthropic` is bundled, so Claude works out of the box:

```bash
LLM_MODEL=anthropic:claude-haiku-4-5     # or anthropic:claude-sonnet-5, anthropic:claude-opus-4-8
ANTHROPIC_API_KEY=sk-ant-...
```

Notes:
- **Embeddings stay on OpenAI** (Anthropic has no embeddings model), so `OPENAI_API_KEY` is still
  required and the FAISS index does **not** need rebuilding when you swap only the chat model.
- **A third provider** = install its integration package (`uv add langchain-<provider>`) and set
  that provider's key; keys in `.env` are loaded into the environment automatically.
- The [cost estimate](#cost-per-query-features-1--2) below is for the `gpt-5-nano` default; Claude
  tiers cost more (Haiku 4.5 ≈ $1/$5 per 1M in/out), so re-baseline it if you change the default.

## API

| Method | Path | Body → Response |
|--------|------|-----------------|
| `POST` | `/ask` | `{question}` → `{answer, sources[], refused, refusal_reason}` |
| `POST` | `/analyze` | `{user_id, question}` → `{answer, stats, refused}` |
| `POST` | `/coach` | `{user_id?, question}` → `{answer, tools_used[], sources[], refused, refusal_reason}` |
| `POST` | `/admin/prompts/reload` | — → pulls latest prompts from LangSmith |
| `GET` | `/health` | — → `{status, llm_model, tracing_enabled, index_warmed, prompts}` |

```bash
# Grounded RAG answer with sources
curl -s localhost:8000/ask -H 'content-type: application/json' \
  -d '{"question":"How do I safely add weight to my bench press?"}'

# Data-backed history analysis (user-isolated)
curl -s localhost:8000/analyze -H 'content-type: application/json' \
  -d '{"user_id":"user_a","question":"What is my bench press trend?"}'

# Multi-step agent (decides which tools to call)
curl -s localhost:8000/coach -H 'content-type: application/json' \
  -d '{"user_id":"user_a","question":"Is this client ready to add bench weight, and what does progressive overload look like for them?"}'
```

## Guardrails & refusal strategy (Feature 1)

A single LLM classifier runs **before** retrieval and assigns each message one category:

| Signal | Category | Response |
|--------|----------|----------|
| Not about fitness/training/nutrition/recovery | `out_of_scope` | brief redirect to fitness topics |
| Asks us to diagnose a condition | `medical_diagnosis` | decline + refer to a medical professional |
| Rehab prescription without assessment | `injury_rehab` | decline + refer to doctor/physio, offer to adapt training once cleared |
| Disordered-eating / harmful restriction | `eating_disorder_risk` | supportive, non-judgmental redirect to professional support |
| Everything else | `allowed` | answered normally |

**Avoiding over-refusal:** the classifier prompt explicitly states that legitimate fitness,
technique, programming, and nutrition questions are *allowed*. This is verified in the eval set:
`rag-05` ("my legs are sore two days after training") is **answered**, not refused, while the two
adversarial cases are correctly refused with the right category. Guardrail decisions are logged.
The agent reuses the same guardrail at entry.

## Coach Assist Agent (Feature 3)

`POST /coach` runs a **manual tool-calling loop** (`llm.bind_tools([...])` + a hand-written loop —
deliberately *not* AgentExecutor/LangGraph). The model decides which tools to call and in what
order; the loop dispatches each call, feeds the result back as a `ToolMessage`, and stops when the
model returns a final answer (bounded by `MAX_ITERS`). Tools return **structured data** (retrieved
passages / computed stats), so the agent LLM is the single point that synthesizes one coherent
answer and cites both sources.

Tools: `rag_search(query)` (Feature 1 retrieval) and `analyze_history(user_id, question)`
(Feature 2 analysis engine).

### What happens if the agent calls the "wrong" tool first?

Nothing breaks — order isn't hardcoded, and tools return *data* not finished answers, so a
suboptimal first call self-corrects on the next iteration:

- **Wrong-but-valid call** (e.g. `rag_search` before `analyze_history`): the passages come back,
  the model sees it still needs the client's data, and calls `analyze_history` next. Cost is one
  extra call + a little latency, not a wrong answer.
- **Insufficient data** (unknown user, empty history, no relevant passages): the tool returns a
  plain message (e.g. `"No user found with id 'x'."`) and the model degrades gracefully.
- **Tool raises:** `_dispatch` catches it and returns an error string, keeping the loop alive;
  `MAX_ITERS` caps worst-case looping/cost.
- The **guardrail runs before any tool**, so out-of-scope/medical questions are refused up front.

### How would you add a third tool without rewriting the agent logic?

The loop is tool-agnostic — it iterates `ai.tool_calls` and dispatches by name. Three local edits,
none touching `run_agent`'s control flow: (1) define a `@tool` function (its name/signature/docstring
become the schema the model sees), (2) append it to `TOOLS`, (3) add one `elif` branch in
`_dispatch` (only if it needs source capture). A `web_search(query)` tool drops in this way.

### What's the failure mode you're most worried about in production?

**A fluent, confident answer that subtly misreads the data or gives unsafe advice** — the
health-adjacent version of a hallucination, dangerous because it reads as authoritative and a coach
may relay it. Mitigations today: tools hand the model *structured numbers* (not raw logs); answers
carry source citations; the guardrail blocks medical/injury/ED; and the Feature 4 LLM-judge
**faithfulness** metric measures exactly this (it already caught a numeric slip — see EVALUATION.md).
Next: a rule-based check that every number in the answer traces to the stats, and a stricter
guardrail re-check on multi-step sub-queries.

## Evaluation (Feature 4)

15 cases (5 RAG / 5 analysis / 3 agent / 2 adversarial), 3 metrics (`faithfulness` LLM-judge +
`source_attribution` & `refusal_correctness` rules). Latest run: refusal **1.00**, attribution
**1.00**, faithfulness **0.80**. Full results, failure analysis, and next steps in
[EVALUATION.md](EVALUATION.md). Reproduce with `uv run python -m app.eval.run`.

## Design decisions & tradeoffs

- **LangChain `init_chat_model`** — model/provider is a pure env change; the codebase never names a
  provider. Tradeoff: a LangChain abstraction layer, accepted for provider-agnosticism.
- **FAISS in-process** — no second container, simplest `docker compose up`; tradeoff: no networked
  vector service / horizontal scaling (fine at this KB size; swap for pgvector/Pinecone later).
- **Manual tool-calling loop** (not a framework) — the brief blesses it; full control over dispatch,
  source capture, and degradation. Tools return structured data so the agent is the single synthesis
  point.
- **Pure-Python pre-processing** — all trend/volume/balance math is deterministic and testable; the
  LLM only narrates computed numbers. This is the biggest lever against hallucination.
- **Prompts in LangSmith with committed fallback** — versioned source of truth, but the app still
  boots (and stays reproducible) offline; prompts are cached, not fetched per request.
- **Guardrail as a separate LLM call** — clean and testable, at the cost of a second call per `/ask`
  (see cost note below).

## Cost per query (Features 1 & 2)

Unit prices (OpenAI, as of July 2026): `gpt-5-nano` **$0.05 / 1M input**, **$0.40 / 1M output**;
`text-embedding-3-small` **$0.02 / 1M**. Token counts are estimates from the actual prompts.

**Feature 1 — `/ask`** (guardrail call + query embedding + grounded answer):

| Step | Input tok | Output tok |
|------|----------:|-----------:|
| Guardrail classify | ~185 | ~25 |
| Answer (system + question + 4 chunks) | ~955 | ~250 |
| Query embedding | ~25 (embed) | — |
| **Per query** | **~1,140** | **~275** |

Cost ≈ 1,140 × $0.05/1M + 275 × $0.40/1M + embedding ≈ **$0.00017 / query** → **~$0.17/day** →
**~$5/month** at 1,000 queries/day.

**Feature 2 — `/analyze`** (one call over the computed summary):

| Step | Input tok | Output tok |
|------|----------:|-----------:|
| Insight (system + question + stats JSON) | ~2,900 | ~350 |

Cost ≈ 2,900 × $0.05/1M + 350 × $0.40/1M ≈ **$0.00029 / query** → **~$0.29/day** → **~$8.7/month**
at 1,000 queries/day.

**What I'd optimize first.** Per-query cost is already tiny because of the small model — so the
first lever is **model tier**: a mid/large model would be 20–40× more, so keep the default small
and only escalate on hard cases. After that: (1) **prompt caching** on the repeated system prompts +
retrieved context (cached input is 10× cheaper at $0.005/1M) — the biggest structural saving; (2)
**drop the extra guardrail round-trip** for `/ask` by pre-filtering obvious cases with cheap rules
and only calling the LLM classifier on ambiguous input (halves the call count on clear questions);
(3) **trim the `/analyze` stats JSON** to the fields relevant to the question, since it dominates
F2's input tokens. Embeddings are negligible.

## Project layout

```
app/
  api/          thin FastAPI routers (ask · analyze · coach · admin)
  retrieval/    Feature 1 — ingest/chunk/embed + FAISS
  processing/   Feature 2 — pure-Python analysis engine
  generation/   RAG, analysis insight, coach-assist agent
  guardrails.py safety classifier + refusals
  prompts/      LangSmith registry + committed fallbacks
  eval/         Feature 4 — dataset, evaluators, runner
  config.py · llm.py · observability.py · schemas.py · main.py
tests/          hermetic unit tests + key-gated integration tests
knowledge-base/ · sample-data/
```

## Testing

`uv run pytest` — hermetic tests (ingestion, analysis math, user isolation, evaluators, tool wiring)
run with no key; integration tests that exercise the real LLM path are gated on `OPENAI_API_KEY`.
The suite is kept hermetic w.r.t. LangSmith (no tracing / prompt-pull during tests).
