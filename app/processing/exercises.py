"""Exercise → (muscle group, movement pattern) mapping.

Covers every exercise present in the sample data plus common synonyms. Unknown
exercises are classified as ``other`` and flagged so the analysis acknowledges them
rather than silently dropping them.
"""
from __future__ import annotations

# name (lowercased) -> (muscle_group, movement_pattern)
_MAP: dict[str, tuple[str, str]] = {
    "bench press": ("chest", "push"),
    "incline dumbbell press": ("chest", "push"),
    "overhead press": ("shoulders", "push"),
    "tricep pushdown": ("triceps", "push"),
    "lateral raise": ("shoulders", "push"),
    "barbell row": ("back", "pull"),
    "pull-up": ("back", "pull"),
    "pull up": ("back", "pull"),
    "chin-up": ("back", "pull"),
    "face pull": ("rear_delts", "pull"),
    "bicep curl": ("biceps", "pull"),
    "squat": ("quads", "squat"),
    "leg press": ("quads", "squat"),
    "deadlift": ("posterior_chain", "hinge"),
    "romanian deadlift": ("hamstrings", "hinge"),
}


def classify_exercise(name: str) -> tuple[str, str, bool]:
    """Return (muscle_group, movement_pattern, known)."""
    group_pattern = _MAP.get(name.strip().lower())
    if group_pattern is None:
        return "other", "other", False
    return group_pattern[0], group_pattern[1], True
