"""Typed models for workout history (input) and computed analysis (output).

The analysis models are what get serialized to JSON and handed to the LLM — never the
raw workout logs. Keeping them typed makes the "pre-process before the prompt" boundary
explicit and testable.
"""
from __future__ import annotations

from datetime import date

from pydantic import BaseModel


# --- Input (parsed from the data source) ---
class WorkoutSet(BaseModel):
    reps: int
    weight: float
    unit: str


class Workout(BaseModel):
    date: date
    exercise: str
    sets: list[WorkoutSet]


class UserHistory(BaseModel):
    user_id: str
    name: str | None = None
    profile: str | None = None
    workouts: list[Workout] = []


# --- Output (computed, pure-Python) ---
class ExerciseTrend(BaseModel):
    exercise: str
    muscle_group: str
    movement: str
    sessions: int
    first_date: date
    last_date: date
    total_volume_kg: float
    total_reps: int
    best_weight_kg: float
    est_1rm_kg: float | None
    first_top_weight_kg: float
    last_top_weight_kg: float
    weight_change_pct: float | None
    trend: str  # increasing | decreasing | flat | insufficient
    is_bodyweight: bool
    note: str | None = None


class GroupStat(BaseModel):
    group: str
    sets: int
    volume_kg: float
    share_pct: float  # share of working sets (fairly counts bodyweight work)


class Flag(BaseModel):
    kind: str  # insufficient | imbalance | neglect | missing_pattern | gap | deload | unknown_exercise
    detail: str


class AnalysisSummary(BaseModel):
    user_id: str
    workout_count: int
    training_days: int
    first_date: date | None
    last_date: date | None
    weeks_active: float
    avg_sessions_per_week: float
    exercises: list[ExerciseTrend]
    muscle_groups: list[GroupStat]
    movement_patterns: list[GroupStat]
    push_pull_ratio: float | None
    chest_back_ratio: float | None
    legs_share_pct: float | None
    gaps: list[str]
    deload_weeks: list[str]
    unknown_exercises: list[str]
    flags: list[Flag]
    unit_note: str | None = None
