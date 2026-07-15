# Time Estimate — AI Workout Coach

**My estimate: 8 hours, hard-capped, including the 15–20 min video walkthrough.**

Everfit's stated range is 6–8h. I'm committing to the top of that range *with the video
included*, and I'm treating it as a hard cap rather than a target. The plan below is what I
intend to execute against: each section is time-boxed, and if a box overruns, the overflow is
absorbed by the explicit cut-list at the bottom — not by extending the total.

## Approach

- **Time-boxed, not "until done."** Every section has a fixed budget. When it's spent, I ship
  what I have and move on. This is the single biggest lever for hitting 8h.
- **Required-first.** Features 1, 2, and 4 are marked *Required*. Feature 3 (agent) is *not*
  marked required, but it's scored separately under "Agent design," so it gets a
  minimal-but-real implementation rather than a cut.
- **AI-assisted throughout** (expected by the brief). Codegen for boilerplate and first drafts,
  with review/correction captured live in `AI_WORKFLOW.md` so that deliverable is free at the
  end instead of a reconstruction job.

## Stack decisions (full justification in README)

| Layer | Choice | Why (one line) |
|-------|--------|----------------|
| Language / API | Python + FastAPI | Async, typed request/response models, fast to stand up |
| LLM access | LangChain `init_chat_model` | Provider-agnostic — swap model + API key via env, no code change |
| Vector DB | FAISS | Prior experience; in-process, so **no extra container** → simpler `docker compose up` |
| Prompts + Eval | LangSmith | Prompt versioning + built-in datasets/evaluators, incl. LLM-as-judge |

Default model for the cost estimate: a small tier (e.g. `gpt-4o-mini` / Haiku), swappable via
env. Cost/latency tradeoffs are detailed in the README.

## Time breakdown (8:00 total)

| # | Section | Box | Cumulative | Notes |
|---|---------|-----|-----------|-------|
| 0 | Setup & scaffolding | 0:45 | 0:45 | FastAPI + `init_chat_model` wrapper (model/key from env), FAISS on disk, single-service compose, LangSmith tracing behind an env flag, **prompt loader (LangSmith pull → local cache, committed fallback) + `POST /admin/prompts/reload` refresh endpoint** |
| 1a | **F1** RAG core | 1:00 | 1:45 | `DirectoryLoader` + `MarkdownHeaderTextSplitter` → `FAISS.from_documents` (persisted), retriever, `/ask`, source refs from chunk metadata |
| 1b | **F1** Guardrails + out-of-scope | 0:30 | 2:15 | Input classifier (medical/injury/ED/out-of-scope) + 2 adversarial cases; tuned against over-refusal |
| 2a | **F2** Preprocessing engine | 1:00 | 3:15 | **Pure Python, no LLM**: kg/lb normalization, per-exercise trend, volume/est-1RM, muscle-group + gap/deload detection |
| 2b | **F2** Analysis endpoint | 0:30 | 3:45 | `/analyze` over the *computed summary*, empty/insufficient/unknown handling, user-isolation test |
| 3 | **F3** Coach Assist Agent | 1:00 | 4:45 | `llm.bind_tools([rag_search, analyze_history])` + manual loop (not `AgentExecutor`); dual-source synthesis; graceful degradation |
| 4 | **F4** Evaluation (LangSmith) | 1:15 | 6:00 | 15+ dataset, 3 evaluators (LLM-judge faithfulness/tone + rule-based attribution/data-ref + retrieval-hit / refusal-accuracy), run `evaluate()`, export results |
| 5 | Docs | 1:00 | 7:00 | README (diagram, setup, API, cost/query), `AI_WORKFLOW.md` (captured live), `EVALUATION.md` (from run), bonus metering write-up |
| 6 | Video walkthrough | 1:00 | 8:00 | Outline + one take, 15–20 min |

## How the stack buys back time

- **`init_chat_model`** is purpose-built for provider swapping — satisfies "change model + key"
  with zero bespoke code.
- **FAISS in-process** removes the vector-DB container, so `docker compose up` is a single
  service.
- **LangSmith `evaluate()`** with built-in LLM-judge evaluators is the biggest saver — F4 drops
  from ~2.5h hand-rolled to ~1.25h.

## Risks & cut-list (what gives if I slip)

1. **LangSmith + "run locally."** "Run locally" means no deployment target is required — the app
   still has internet access — so prompts are pulled from LangSmith (source of truth) and cached
   locally, with a **committed fallback** so the app boots even if LangSmith is unreachable. A
   manual `POST /admin/prompts/reload` endpoint pulls the latest version on demand (not
   per-request, so the hot path stays fast and offline-tolerant). Eval results are still
   **exported** (CSV/screenshots) into `EVALUATION.md`, since graders can't open my LangSmith
   project. Tracing stays behind an env flag so the app boots without a key.
2. **LangChain counts as a "framework."** The brief wants that justified. `bind_tools` + a manual
   loop is defensible as clean tool-calling (not an agent framework); one README paragraph
   covers it. No `AgentExecutor` / LangGraph.
3. **Zero buffer.** 8h-with-video has no slack. If I overrun, the casualties in order are:
   eval *depth* (hold at exactly 15 cases / 3 metrics — no gold-plating), then video retakes
   (one take), then docs polish. Feature 3 stays minimal rather than being cut, because it's
   separately scored.
