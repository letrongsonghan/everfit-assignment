# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repo is

A take-home exercise for Everfit's AI Engineer role: build an **AI Workout Coach**. As of now the
repo contains only the brief, the provided materials, and a committed plan — **no application code
has been scaffolded yet**. When implementing, follow the committed plan in `TIME_ESTIMATE.md` and
the hard requirements in the brief (`AI_Engineer Exercise_Everfit.pdf`); both are the source of
truth for scope and constraints.

The exercise is **time-boxed to 8 hours (hard cap, video included)**. `TIME_ESTIMATE.md` defines
the per-section budget and an explicit cut-list. When a section overruns, ship what exists and
absorb the overflow from the cut-list — do not extend the total. Do not gold-plate: eval holds at
exactly 15 cases / 3 metrics, not more.

## Committed stack (from `TIME_ESTIMATE.md`)

These decisions are already made — implement against them, don't relitigate:

| Layer | Choice | Rationale |
|-------|--------|-----------|
| API | Python + FastAPI | async, typed request/response models |
| LLM access | LangChain `init_chat_model` | provider-agnostic — swap model + key via **env only**, no code change |
| Vector DB | FAISS (on-disk, in-process) | no extra container → single-service `docker compose up` |
| Prompts + Eval | LangSmith | prompt versioning + built-in datasets / LLM-as-judge evaluators |

Key constraints baked into these choices:
- **Prompts live in LangSmith (source of truth), pulled and cached locally, with a committed
  fallback** so the app still boots if LangSmith is unreachable. A manual `POST /admin/prompts/reload`
  endpoint pulls the latest version on demand — prompts are **not** re-fetched per request.
  ("Run locally" means no deployment target is required, not that the app must be offline — it has
  internet access.)
- **Tracing is gated behind an env flag** so the app boots without a LangSmith key.
- **Agent = `llm.bind_tools([...])` + a manual tool-calling loop**, not `AgentExecutor` / LangGraph.
  The brief allows a framework only if justified; the committed choice is plain tool-calling.
- Default model is a small tier (e.g. `gpt-4.1-mini` / Haiku), swappable via env.

## The four features (spec — these requirements are non-negotiable)

1. **Fitness Knowledge RAG** (Required) — ingest/chunk/embed the knowledge base, answer NL
   questions via API with **source references from chunk metadata**, and refuse out-of-scope
   questions ("what's the weather"). Plus a **guardrails** layer that refuses/redirects medical
   advice, injury rehab, eating-disorder-risk, and diagnosis requests — **without over-refusing
   legitimate fitness questions**. Refusal strategy must be documented; ≥2 adversarial test cases.
2. **Workout History Analysis** (Required) — `/analyze` over a user's history. **Pre-process in pure
   Python before the LLM — never dump raw JSON into the prompt.** Compute per-exercise trends,
   volume/est-1RM, muscle-group balance, gaps/deload detection. Responses must cite specific
   numbers/dates. Handle empty/insufficient/unknown-exercise cases. **User data isolation is a hard
   requirement** — User A's data must never leak into User B's context; include a test proving it.
3. **Coach Assist Agent** — manual tool-calling loop with ≥2 tools: `rag_search(query)` and
   `analyze_history(user_id, question)`. The LLM decides **which tools and in what order — do not
   hardcode the sequence**. Single coherent response citing both sources when both are used; degrade
   gracefully when a tool returns poor data.
4. **Evaluation Pipeline** (Required) — LangSmith dataset of **≥15 cases (5 RAG / 5 analysis / 3
   agent / 2 adversarial)** and **≥3 metrics** (≥1 LLM-as-judge, ≥1 rule-based). Run it and export
   results (CSV/screenshots) into `EVALUATION.md` — graders cannot open the LangSmith project.

Architecture must keep **clean separation between retrieval, processing, and generation layers**
(an explicit grading criterion).

## Provided materials & data contracts

- `knowledge-base/*.md` — ~20 fitness docs (`NN-topic.md`). Structured with `##` headers
  (Overview, Muscles Worked, Proper Form, Programming Recommendations, Safety, etc.). The plan uses
  `MarkdownHeaderTextSplitter`, so **preserve header structure** — chunk metadata / source
  attribution depends on it. May be supplemented, but document additions and why.
- `sample-data/workout-history.json` — 3 months (Jan–Mar 2026) for `user_a` (Alex) and `user_b`.
  Shape: `users.<id>.workouts[]`, each `{ date, exercise, sets: [{ reps, weight, unit }] }`.
  **`unit` is per-set, not per-workout.** Intentional edge cases (see `edge_cases_notes` in the
  file) that the analysis engine must handle:
  - mixed kg/lb across sessions, and User B switching lb→kg for bench mid-February → **unit
    normalization required**
  - bodyweight pull-ups with `weight: 0` → handle zero-weight entries
  - User B: only 3 squat sessions, no deadlifts, chest almost every session → detect neglect /
    imbalance / overtraining
  - week-long gaps (sparse data) and User A's Jan 27–29 deload week → detect these patterns

## Deliverables

`README.md` (architecture + diagram, `docker compose up` setup, API docs, tradeoffs, and a
**cost-per-query estimate at 1,000 queries/day for Features 1 & 2**), `AI_WORKFLOW.md`,
`EVALUATION.md`. **AI adoption is weighted equally with technical output** — `AI_WORKFLOW.md` must
capture real examples where AI output was wrong/rejected and how it was corrected, so **capture it
live while working, not as an end reconstruction**. Commit history must be iterative with meaningful
messages, not a few giant commits.

## Secrets

API keys via environment variables only — no hardcoded secrets, and none committed.
