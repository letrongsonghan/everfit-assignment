"""Run the evaluation over the committed dataset and export results.

Usage:  uv run python -m app.eval.run

Writes eval_results.csv (per-case scores) + eval_results.json (aggregates) to the repo
root and prints a summary. EVALUATION.md is authored from these artifacts.
"""
from __future__ import annotations

import csv
import json
import logging
from collections import defaultdict
from pathlib import Path

from app.config import get_settings
from app.eval.dataset import CASES
from app.eval.evaluators import METRICS, evaluate_case
from app.eval.targets import run_case
from app.observability import configure_runtime
from app.prompts.registry import PromptRegistry

logger = logging.getLogger(__name__)


def _mean(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 3) if values else None


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    settings = get_settings()
    if not settings.openai_api_key:
        raise SystemExit("OPENAI_API_KEY is required to run the evaluation.")
    configure_runtime(settings)  # push key + tracing into os.environ for the SDKs

    registry = PromptRegistry(settings)
    registry.load()

    rows: list[dict] = []
    for case in CASES:
        out = run_case(case, registry)
        scores = evaluate_case(case, out)
        rows.append({"case": case, "out": out, "scores": scores})
        printable = " ".join(
            f"{m}={'-' if scores[m] is None else scores[m]}" for m in METRICS
        )
        print(f"[{case.id}] {case.category:11s} refused={str(out['refused']):5s} {printable}")

    # Aggregate per metric (overall + by category), excluding N/A (None).
    overall: dict[str, list[float]] = defaultdict(list)
    by_cat: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for row in rows:
        cat = row["case"].category
        for metric, score in row["scores"].items():
            if score is not None:
                overall[metric].append(score)
                by_cat[cat][metric].append(score)

    summary = {
        "n_cases": len(CASES),
        "overall": {m: _mean(overall[m]) for m in METRICS},
        "by_category": {
            cat: {m: _mean(by_cat[cat][m]) for m in METRICS} for cat in sorted(by_cat)
        },
        "n_scored": {m: len(overall[m]) for m in METRICS},
    }

    root = Path.cwd()
    with (root / "eval_results.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["id", "category", "refused", "expect_refused", *METRICS, "refusal_reason"])
        for row in rows:
            c, out, sc = row["case"], row["out"], row["scores"]
            writer.writerow([
                c.id, c.category, out["refused"], c.expect_refused,
                *["" if sc[m] is None else sc[m] for m in METRICS], out.get("refusal_reason"),
            ])
    (root / "eval_results.json").write_text(json.dumps(summary, indent=2))

    print("\n=== SUMMARY ===")
    print("overall:", summary["overall"], f"(n_scored={summary['n_scored']})")
    for cat, metrics in summary["by_category"].items():
        print(f"  {cat:11s}", metrics)
    print("\nWrote eval_results.csv and eval_results.json")


if __name__ == "__main__":
    main()
