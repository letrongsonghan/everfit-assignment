# Bonus — usage metering to charge coaches per AI query

A thin metering layer supports both billing models with the same instrumentation — no
feature-code changes.

**What to meter.** One billable unit per *user-facing* request — `/ask`, `/analyze`, `/coach` —
where the agent's internal tool/LLM fan-out counts as a single query. Log token usage too, for
cost-based tiers.

**Where to enforce.** A FastAPI dependency at the API boundary resolves `coach_id` from auth,
checks balance, and rejects *before* any model call. Redis holds fast atomic counters (`INCR`);
each accepted call emits an async event to a Postgres ledger (coach_id, endpoint, tokens,
timestamp) — the durable billing source of truth. Increment on success only.

**Two models, one meter.**
- **Subscription:** a plan grants a monthly query quota; the dependency checks remaining and resets each cycle.
- **Pay-as-you-go:** a prepaid credit balance decremented per query (or postpaid, billed from the ledger), with an optional spend cap.

**Hitting the limit.** Over quota/credits → `429`/`402` with an upgrade or top-up path, and an
`X-Quota-Remaining` header warns early. The charge is decided once at request entry, so a coach is
never cut off mid agent-loop; in-flight requests finish and it degrades gracefully — never a crash.

*(~180 words)*
