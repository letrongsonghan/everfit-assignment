"""Feature 2 tests: pure-Python analysis (hermetic) + user isolation + gated integration."""
import os

import pytest

from app.generation.analysis_insight import insight_from_history
from app.processing.analysis import summarize
from app.processing.data_source import get_user_history
from app.processing.models import UserHistory

needs_key = pytest.mark.skipif(
    not os.getenv("OPENAI_API_KEY"), reason="requires OPENAI_API_KEY (integration)"
)

A_ONLY = {"Deadlift", "Romanian Deadlift", "Leg Press", "Face Pull"}
B_ONLY = {"Tricep Pushdown", "Bicep Curl", "Lateral Raise"}


def test_summary_basics_and_progressive_overload():
    summary = summarize(get_user_history("user_a"))
    assert summary.workout_count == 64
    assert summary.first_date.isoformat() == "2026-01-02"
    bench = next(e for e in summary.exercises if e.exercise == "Bench Press")
    assert bench.sessions == 12
    assert bench.trend == "increasing"  # user_a shows clear overload
    assert bench.est_1rm_kg and bench.est_1rm_kg > bench.best_weight_kg


def test_unit_normalization_note_for_mixed_units():
    summary = summarize(get_user_history("user_b"))
    assert summary.unit_note and "kg" in summary.unit_note


def test_zero_weight_and_bodyweight_handling():
    # Real data: user_a pull-ups start bodyweight then add load — must not crash, must progress.
    summary = summarize(get_user_history("user_a"))
    pullup = next(e for e in summary.exercises if e.exercise == "Pull-Up")
    assert pullup.total_reps > 0
    assert pullup.best_weight_kg > 0  # progressed to weighted pull-ups
    assert pullup.trend == "increasing"

    # Pure bodyweight (all sets weight 0): flagged bodyweight, trend from reps.
    bw = summarize(UserHistory(user_id="bw", workouts=[
        {"date": "2026-01-01", "exercise": "Pull-Up", "sets": [{"reps": 5, "weight": 0, "unit": "kg"}]},
        {"date": "2026-01-08", "exercise": "Pull-Up", "sets": [{"reps": 8, "weight": 0, "unit": "kg"}]},
    ]))
    pu = bw.exercises[0]
    assert pu.is_bodyweight and pu.best_weight_kg == 0
    assert pu.total_reps == 13 and pu.trend == "increasing"


def test_user_a_has_posterior_chain():
    patterns = {g.group for g in summarize(get_user_history("user_a")).movement_patterns}
    assert "hinge" in patterns  # deadlift + RDL present


def test_user_b_imbalances_detected():
    summary = summarize(get_user_history("user_b"))
    # chest-dominant, no deadlift, skips legs
    assert summary.muscle_groups[0].group == "chest"
    assert summary.legs_share_pct is not None and summary.legs_share_pct < 25
    assert any("hinge" in f.detail.lower() or "posterior" in f.detail.lower()
               for f in summary.flags if f.kind == "missing_pattern")


def test_sparse_and_deload_signals():
    a = summarize(get_user_history("user_a"))
    b = summarize(get_user_history("user_b"))
    assert a.deload_weeks  # user_a Jan 27-29 light week
    # user_b trains far less often; frequency uses distinct training days
    assert b.avg_sessions_per_week < a.avg_sessions_per_week
    assert any(f.kind == "low_frequency" for f in b.flags)


def test_user_data_isolation():
    a_ex = {e.exercise for e in summarize(get_user_history("user_a")).exercises}
    b_ex = {e.exercise for e in summarize(get_user_history("user_b")).exercises}
    # exercises unique to one user must never surface in the other's summary
    assert A_ONLY & b_ex == set()
    assert B_ONLY & a_ex == set()


def test_unknown_user_returns_none():
    assert get_user_history("does_not_exist") is None


def test_empty_history_is_graceful_without_llm():
    resp = insight_from_history(UserHistory(user_id="ghost", workouts=[]), "trend?", prompts=None)
    assert not resp.refused
    assert "no workout history" in resp.answer.lower()


@needs_key
def test_insight_end_to_end():
    from app.config import get_settings
    from app.generation.analysis_insight import analyze_user
    from app.prompts.registry import PromptRegistry

    registry = PromptRegistry(get_settings())
    registry.load()
    resp = analyze_user("user_a", "What's my bench press trend over the last month?", registry)
    assert not resp.refused
    assert resp.stats and resp.answer.strip()
