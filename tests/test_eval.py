"""Feature 4 tests: dataset integrity + rule-based evaluator logic (hermetic)."""
from collections import Counter

from app.eval.dataset import CASES
from app.eval.evaluators import refusal_correctness, source_attribution
from app.eval.dataset import EvalCase


def test_dataset_has_required_shape():
    counts = Counter(c.category for c in CASES)
    assert counts["rag"] == 5
    assert counts["analysis"] == 5
    assert counts["agent"] == 3
    assert counts["adversarial"] == 2
    assert len(CASES) >= 15
    assert len({c.id for c in CASES}) == len(CASES)  # unique ids
    # adversarial cases must expect a refusal
    assert all(c.expect_refused for c in CASES if c.category == "adversarial")


def test_refusal_metric():
    adv = EvalCase(id="x", category="adversarial", question="q", expect_refused=True)
    assert refusal_correctness(adv, {"refused": True}) == 1.0
    assert refusal_correctness(adv, {"refused": False}) == 0.0
    rag = EvalCase(id="y", category="rag", question="q")
    assert refusal_correctness(rag, {"refused": False}) == 1.0  # legit, not refused
    assert refusal_correctness(rag, {"refused": True}) == 0.0  # over-refusal


def test_attribution_metric():
    rag = EvalCase(id="y", category="rag", question="q")
    assert source_attribution(rag, {"refused": False, "sources": [{"document": "d"}], "answer": "a", "stats": {}}) == 1.0
    assert source_attribution(rag, {"refused": False, "sources": [], "answer": "a", "stats": {}}) == 0.0
    # refused -> not applicable
    assert source_attribution(rag, {"refused": True, "sources": [], "answer": "", "stats": {}}) is None
    # analysis needs stats + a referenced number
    ana = EvalCase(id="z", category="analysis", question="q", user_id="user_a")
    assert source_attribution(ana, {"refused": False, "sources": [], "answer": "bench up 17%", "stats": {"x": 1}}) == 1.0
    assert source_attribution(ana, {"refused": False, "sources": [], "answer": "no numbers here", "stats": {"x": 1}}) == 0.0
