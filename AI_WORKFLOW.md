# AI Workflow

How I used AI tools to build this project — and, more importantly, where I had to direct,
correct, and overrule them.

## Tools used, by stage

| Stage | Tool | What for |
|-------|------|----------|
| Scoping | Claude Code | Read the brief + data, produced the committed `TIME_ESTIMATE.md` (per-feature 8h budget) before any code |
| Rules / context | `CLAUDE.md` (committed) | Encoded the locked stack + hard constraints so the agent didn't relitigate decisions each turn |
| Implementation | Claude Code | Scaffolding, per-feature code, tests, debugging |
| Prompt iteration | LangSmith | Prompt versioning (source of truth) + tracing of every LLM call |
| Research | Claude Code web tools | Fetched current OpenAI pricing for the cost estimate |

## Prompting strategy (and how it evolved)

- **Scope before code.** My first prompt wasn't "build this" — it was "read the PDF and estimate
  the work." Getting a per-feature time budget committed up front kept the 8h cap honest.
- **A rules file, not repeated context.** I put the stack decisions and non-negotiable constraints
  in `CLAUDE.md` so I didn't have to re-explain them; the agent read them every turn. This is what
  stopped it from, e.g., reaching for `AgentExecutor` or dumping raw JSON into prompts.
- **Small, verified loops — not one giant prompt.** Each feature was its own cycle: implement →
  run tests → run it live against real data → review the diff → commit. I never accepted generated
  code without running it; the interesting bugs (below) only surfaced when I ran it against the
  actual sample data.
- **I owned the commits.** I committed in logical units myself with my own messages, so the history
  reflects review, not a blind dump.

The approach tightened over time: broad planning early → narrow per-feature prompts → very targeted
debugging prompts ("the trace spam is a 403 — find which env var enables it").

## Where the AI was wrong, and how I corrected it

### 1. Counting exercise *entries* as training *sessions* (Feature 2)

The first analysis engine computed `avg_sessions_per_week` from `len(workouts)` and reported
**~2.8 sessions/week** for user_b. That's wrong: in this data each `workouts[]` element is a single
*exercise* (date, exercise, sets), and one training day logs several of them. user_b actually
trains ~**1.2 days/week** — and "sparse / low frequency" is exactly the insight the data was
designed to test, which 2.8/wk hid.

I caught it because a test expecting user_b to show training gaps failed; inspecting the raw dates
showed 12 distinct training days over 10 weeks. **Fix:** compute `training_days` from distinct
dates, base frequency on that, and add a `low_frequency` flag. The number now reads ~1.2/wk and is
flagged.

### 2. Bodyweight pull-ups treated as never-loaded (Feature 2)

The generated trend logic set `is_bodyweight = (best_weight == 0)` and derived the trend from the
first-vs-last top weight. For user_a's pull-ups it produced a **"flat"** trend — wrong, because
those pull-ups *progress* from bodyweight (weight 0) to added load (5 → 10 kg). Two problems: the
exercise isn't purely bodyweight (so the flag was misapplied), and `first_top_weight = 0` made the
percent-change undefined, defaulting to "flat" for a clearly improving lift. The AI's own test even
asserted `is_bodyweight` was `True`, which failed against the real data.

**Fix:** use the first *non-zero* top weight as the trend baseline, treat a 0→loaded transition as
"increasing," annotate it, and rewrite the test to cover both the real mixed case and a synthetic
pure-bodyweight case.

*(A third, smaller one: I planned LangChain at `0.3.x`; `uv` resolved `1.x`. Imports held, but it's
a reminder that pinned-in-a-plan ≠ what actually resolves — I verified before building on it.)*

## Where I rejected an AI suggestion entirely

**Prompt management.** Claude recommended keeping prompts committed in-repo and **never** fetching
from LangSmith at runtime, arguing a runtime pull would add a network dependency and break "run
locally." I rejected that reasoning outright: "run locally" means *no deployment target* — the app
still has internet. Serving stale committed prompts as the only option would defeat the point of
using LangSmith for prompt versioning.

Instead I had it make **LangSmith the source of truth**: prompts are pulled and cached locally, with
the committed templates as a *fallback* (so the app still boots if LangSmith is down), plus a manual
`POST /admin/prompts/reload` endpoint to pull the latest version on demand — not per request. I also
had to correct the region: the initial config assumed the default US endpoint, but my key is APAC,
so I added `LANGSMITH_API_URL` and routed both prompt pulls and tracing through it (which is what
finally killed a batch of 403/401 trace errors). I also swapped the FAISS retrieval from raw L2
`similarity_search_with_score` to `similarity_search_with_relevance_scores` for a normalized 0–1
score.

## Reflection: AI and the guardrails

AI **helped** with the scaffolding of the guardrail: it proposed a clean four-category taxonomy
(`out_of_scope`, `medical_diagnosis`, `injury_rehab`, `eating_disorder_risk`) with structured-output
classification and per-category refusal messages, fast.

Where it needed pushback was the **over-refusal bias**. Left to its defaults, an AI-written refusal
classifier flags anything that mentions pain, soreness, or injury — and the agent examples sit right
on that boundary ("my client has shoulder tightness, what should I tell them?"). That question
should be *answered* with training guidance, not refused as medical. The AI's instinct was to be
too broad.

So I did two things: made the classifier prompt explicitly state that legitimate
fitness/technique/programming/nutrition questions are *allowed*, and — because I don't trust a
guardrail I can't measure — added a deliberate non-over-refusal case to the eval set (`rag-05`,
"my legs are sore two days after training"). The evaluation confirms the balance holds: `rag-05` is
answered, while the two genuinely unsafe adversarial cases are refused with the correct category.
The lesson: AI is great at generating a refusal taxonomy quickly, but its default is to over-refuse,
and the fix isn't more prompt-wrangling — it's encoding the boundary you actually want as a test.
