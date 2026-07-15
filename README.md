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
| POST | `/ask` | Feature 1 — RAG (WIP) |
| POST | `/analyze` | Feature 2 — history analysis (WIP) |
| POST | `/coach` | Feature 3 — coach-assist agent (WIP) |

Interactive docs at `/docs`.
