"""User workout-history data access, with strict per-user isolation.

``get_user_history`` only ever materializes the requested user's records — the enforced
boundary behind the "User A's data must never appear in User B's context" requirement.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from app.config import get_settings
from app.processing.models import UserHistory


@lru_cache
def _raw() -> dict:
    path = Path(get_settings().workout_data_path)
    return json.loads(path.read_text(encoding="utf-8"))


def list_user_ids() -> list[str]:
    return list(_raw().get("users", {}).keys())


def get_user_history(user_id: str) -> UserHistory | None:
    """Return exactly one user's history, or None if unknown. No cross-user data crosses here."""
    user = _raw().get("users", {}).get(user_id)
    if user is None:
        return None
    return UserHistory(
        user_id=user_id,
        name=user.get("name"),
        profile=user.get("profile"),
        workouts=user.get("workouts", []),
    )
