"""Pure-Python workout-history analysis (Feature 2). No LLM here.

Turns a user's raw logs into a compact, typed ``AnalysisSummary``: unit-normalized
per-exercise trends, volume + estimated 1RM, muscle-group / movement-pattern balance,
training-frequency + gap detection, and deload detection. That summary — not the raw
logs — is what the generation layer hands to the LLM.

Notes:
- Balance ratios use working-set counts (a standard volume proxy) so bodyweight work
  like pull-ups is counted fairly even though its logged weight is 0.
- Frequency uses distinct training *days*, since one day may log several exercise
  entries.
"""
from __future__ import annotations

import statistics
from collections import defaultdict

from app.processing.exercises import classify_exercise
from app.processing.models import (
    AnalysisSummary,
    ExerciseTrend,
    Flag,
    GroupStat,
    UserHistory,
    Workout,
)

LB_TO_KG = 0.45359237
GAP_DAYS = 7  # a jump of MORE than this between training days is a gap
DELOAD_RATIO = 0.6  # a week at <=60% of median volume is a candidate deload
PUSH_PULL_IMBALANCE = 1.5
CHEST_BACK_IMBALANCE = 1.5
LEGS_NEGLECT_SHARE = 15.0  # percent of working sets
LOW_FREQUENCY_SPW = 2.0  # training days/week below this reads as sparse
MIN_SESSIONS_FOR_TREND = 2  # need >=2 sessions before any trend can be computed
# +/-5% dead-band: a change smaller than this (either direction) is reported as "flat"
# instead of a real trend, so normal week-to-week noise isn't over-interpreted.
FLAT_BAND_PCT = 5.0


def _to_kg(weight: float, unit: str) -> float:
    """Normalize a weight to kilograms. `unit` is per-set, so this is the single place
    lb entries get converted; kg passes through unchanged."""
    return weight * LB_TO_KG if unit.lower() == "lb" else float(weight)


def _epley_1rm(weight_kg: float, reps: int) -> float:
    """Estimated 1-rep max via the Epley formula: 1RM = weight * (1 + reps / 30).

    Collapses a "weight x reps" set into one comparable strength number, so progress is
    visible even when the rep scheme changes (e.g. 80kg x 10 vs 90kg x 3 aren't directly
    comparable, but their est-1RMs are). Assumes `weight_kg` is already normalized.
    """
    if weight_kg <= 0:
        # Bodyweight / unloaded set (e.g. a pull-up logged as weight 0): Epley is
        # meaningless, so return 0.0 and let the caller treat it as "no est-1RM".
        return 0.0
    return weight_kg * (1 + reps / 30)


def _session_metrics(workout: Workout) -> tuple[float, float, int, float]:
    """Reduce ONE exercise-session's sets to four comparable numbers.

    Returns (top_weight_kg, volume_kg, total_reps, best_est_1rm_kg):
      - top_weight_kg   : heaviest single set    -> top-set / strength trend
      - volume_kg       : tonnage = sum(reps*wt) -> workload, drives deload detection
      - total_reps      : rep count              -> progression proxy for bodyweight moves
      - best_est_1rm_kg : best Epley across sets  -> strength comparable across rep schemes
    Higher layers (and ultimately the LLM) only ever see these aggregates, never raw sets.
    """
    top = volume = best_orm = 0.0  # three separate floats, all seeded to 0.0
    total_reps = 0
    for s in workout.sets:
        wkg = _to_kg(s.weight, s.unit)  # normalize kg/lb -> kg BEFORE any math
        top = max(top, wkg)  # remember the heaviest set seen so far
        volume += s.reps * wkg  # add this set's tonnage to the running total
        total_reps += s.reps  # add this set's reps to the running total
        best_orm = max(best_orm, _epley_1rm(wkg, s.reps))  # keep the best est-1RM so far
    return top, volume, total_reps, best_orm


def _trend_label(change_pct: float | None) -> str:
    """Map a percent change to a trend, using the +/-FLAT_BAND_PCT dead-band so tiny
    fluctuations read as 'flat' rather than a real trend. None -> 'flat'."""
    if change_pct is None:
        return "flat"
    if change_pct > FLAT_BAND_PCT:
        return "increasing"
    if change_pct < -FLAT_BAND_PCT:
        return "decreasing"
    return "flat"


def _detect_gaps(workouts: list[Workout]) -> list[str]:
    days = sorted({w.date for w in workouts})
    gaps = []
    for prev, cur in zip(days, days[1:]):
        delta = (cur - prev).days
        if delta > GAP_DAYS:
            gaps.append(f"{delta}-day gap between {prev.isoformat()} and {cur.isoformat()}")
    return gaps


def _detect_deloads(workouts: list[Workout]) -> list[str]:
    weekly: dict[tuple[int, int], float] = defaultdict(float)
    for w in workouts:
        _, volume, _, _ = _session_metrics(w)
        year, week, _ = w.date.isocalendar()
        weekly[(year, week)] += volume
    volumes = [v for v in weekly.values() if v > 0]
    if len(volumes) < 3:
        return []
    median = statistics.median(volumes)
    out = []
    for (year, week), vol in sorted(weekly.items()):
        if 0 < vol <= DELOAD_RATIO * median:
            pct = round(vol / median * 100)
            out.append(
                f"Week {year}-W{week:02d}: volume {round(vol)}kg (~{pct}% of median "
                f"{round(median)}kg) — possible deload/light week"
            )
    return out


def _build_flags(
    n_workouts: int,
    avg_spw: float,
    push_pull: float | None,
    chest_back: float | None,
    legs_share: float | None,
    pattern_sets: dict[str, int],
    unknown: list[str],
    gaps: list[str],
    deloads: list[str],
) -> list[Flag]:
    flags: list[Flag] = []
    if n_workouts < 3:
        flags.append(Flag(kind="insufficient", detail=f"Only {n_workouts} sessions; trends are low-confidence."))
    if avg_spw and avg_spw < LOW_FREQUENCY_SPW:
        flags.append(Flag(kind="low_frequency", detail=f"~{avg_spw} training days/week — sparse / low frequency."))
    if push_pull and push_pull >= PUSH_PULL_IMBALANCE:
        flags.append(Flag(kind="imbalance", detail=f"Push:pull set ratio {push_pull}:1 — pushing outweighs pulling."))
    if chest_back and chest_back >= CHEST_BACK_IMBALANCE:
        flags.append(Flag(kind="imbalance", detail=f"Chest:back set ratio {chest_back}:1 — possible chest overtraining vs back."))
    if legs_share is not None and legs_share < LEGS_NEGLECT_SHARE:
        flags.append(Flag(kind="neglect", detail=f"Legs are {legs_share}% of working sets — under-trained."))
    if pattern_sets.get("hinge", 0) == 0:
        flags.append(Flag(kind="missing_pattern", detail="No hinge / posterior-chain work (e.g., deadlifts) logged."))
    if pattern_sets.get("pull", 0) == 0:
        flags.append(Flag(kind="missing_pattern", detail="No pulling work logged."))
    for ex in unknown:
        flags.append(Flag(kind="unknown_exercise", detail=f"Unrecognized exercise '{ex}' — counted but unmapped to a muscle group."))
    if gaps:
        flags.append(Flag(kind="gap", detail=f"{len(gaps)} training gap(s) longer than {GAP_DAYS} days."))
    if deloads:
        flags.append(Flag(kind="deload", detail=f"{len(deloads)} light/deload week(s) detected."))
    return flags


def _exercise_trend(exercise: str, sessions: list[Workout]) -> tuple[ExerciseTrend, str, str, int]:
    """Build one ExerciseTrend; also return (group, pattern, n_sets) for aggregation."""
    sessions = sorted(sessions, key=lambda w: w.date)
    group, pattern, known = classify_exercise(exercise)

    metrics = [_session_metrics(w) for w in sessions]
    tops = [m[0] for m in metrics]
    reps = [m[2] for m in metrics]
    orms = [m[3] for m in metrics]
    total_volume = round(sum(m[1] for m in metrics), 1)
    total_reps = sum(reps)
    best_weight = round(max(tops), 1)
    best_orm = round(max(orms), 1) if max(orms) > 0 else None
    is_bodyweight = best_weight == 0
    n_sets = sum(len(w.sets) for w in sessions)

    if len(sessions) < MIN_SESSIONS_FOR_TREND:
        change, trend = None, "insufficient"
    elif is_bodyweight:
        change = round((reps[-1] - reps[0]) / reps[0] * 100, 1) if reps[0] else None
        trend = _trend_label(change)
    else:
        nonzero_tops = [t for t in tops if t > 0]
        baseline = nonzero_tops[0] if nonzero_tops else 0.0
        change = round((tops[-1] - baseline) / baseline * 100, 1) if baseline else None
        trend = _trend_label(change)
        if tops[0] == 0 and tops[-1] > 0 and trend != "increasing":
            trend = "increasing"  # progressed from bodyweight to added load

    if is_bodyweight:
        note = "Bodyweight movement (weight 0); trend based on reps."
    elif tops[0] == 0:
        note = "Started bodyweight, progressed to added load."
    else:
        note = None

    trend_model = ExerciseTrend(
        exercise=exercise, muscle_group=group, movement=pattern, sessions=len(sessions),
        first_date=sessions[0].date, last_date=sessions[-1].date, total_volume_kg=total_volume,
        total_reps=total_reps, best_weight_kg=best_weight, est_1rm_kg=best_orm,
        first_top_weight_kg=round(tops[0], 1), last_top_weight_kg=round(tops[-1], 1),
        weight_change_pct=change, trend=trend, is_bodyweight=is_bodyweight, note=note,
    )
    return trend_model, group, pattern, n_sets


def summarize(history: UserHistory) -> AnalysisSummary:
    workouts = sorted(history.workouts, key=lambda w: w.date)
    if not workouts:
        return AnalysisSummary(
            user_id=history.user_id, workout_count=0, training_days=0, first_date=None,
            last_date=None, weeks_active=0.0, avg_sessions_per_week=0.0, exercises=[],
            muscle_groups=[], movement_patterns=[], push_pull_ratio=None, chest_back_ratio=None,
            legs_share_pct=None, gaps=[], deload_weeks=[], unknown_exercises=[],
            flags=[Flag(kind="insufficient", detail="No workouts on file.")],
        )

    first, last = workouts[0].date, workouts[-1].date
    span_days = (last - first).days
    training_days = len({w.date for w in workouts})
    weeks_active = round(span_days / 7, 1)
    avg_spw = round(training_days / max(span_days / 7, 1.0), 2)

    units = {s.unit.lower() for w in workouts for s in w.sets}
    unit_note = (
        f"Source mixes units ({', '.join(sorted(units))}); all values normalized to kg."
        if len(units) > 1
        else None
    )

    by_exercise: dict[str, list[Workout]] = defaultdict(list)
    for w in workouts:
        by_exercise[w.exercise].append(w)

    exercises: list[ExerciseTrend] = []
    unknown: list[str] = []
    group_sets: dict[str, int] = defaultdict(int)
    group_vol: dict[str, float] = defaultdict(float)
    pattern_sets: dict[str, int] = defaultdict(int)
    pattern_vol: dict[str, float] = defaultdict(float)

    for exercise, sessions in by_exercise.items():
        trend, group, pattern, n_sets = _exercise_trend(exercise, sessions)
        if group == "other":
            unknown.append(exercise)
        exercises.append(trend)
        group_sets[group] += n_sets
        group_vol[group] += trend.total_volume_kg
        pattern_sets[pattern] += n_sets
        pattern_vol[pattern] += trend.total_volume_kg

    exercises.sort(key=lambda e: (-e.sessions, e.exercise))

    total_group_sets = sum(group_sets.values()) or 1
    muscle_groups = [
        GroupStat(group=g, sets=group_sets[g], volume_kg=round(group_vol[g], 1),
                  share_pct=round(group_sets[g] / total_group_sets * 100, 1))
        for g in sorted(group_sets, key=lambda g: -group_sets[g])
    ]
    total_pattern_sets = sum(pattern_sets.values()) or 1
    movement_patterns = [
        GroupStat(group=p, sets=pattern_sets[p], volume_kg=round(pattern_vol[p], 1),
                  share_pct=round(pattern_sets[p] / total_pattern_sets * 100, 1))
        for p in sorted(pattern_sets, key=lambda p: -pattern_sets[p])
    ]

    push, pull = pattern_sets.get("push", 0), pattern_sets.get("pull", 0)
    chest, back = group_sets.get("chest", 0), group_sets.get("back", 0)
    legs = pattern_sets.get("squat", 0) + pattern_sets.get("hinge", 0)
    push_pull_ratio = round(push / pull, 2) if pull else None
    chest_back_ratio = round(chest / back, 2) if back else None
    legs_share = round(legs / total_pattern_sets * 100, 1)

    gaps = _detect_gaps(workouts)
    deloads = _detect_deloads(workouts)
    flags = _build_flags(len(workouts), avg_spw, push_pull_ratio, chest_back_ratio, legs_share,
                         pattern_sets, unknown, gaps, deloads)

    return AnalysisSummary(
        user_id=history.user_id, workout_count=len(workouts), training_days=training_days,
        first_date=first, last_date=last, weeks_active=weeks_active,
        avg_sessions_per_week=avg_spw, exercises=exercises, muscle_groups=muscle_groups,
        movement_patterns=movement_patterns, push_pull_ratio=push_pull_ratio,
        chest_back_ratio=chest_back_ratio, legs_share_pct=legs_share, gaps=gaps,
        deload_weeks=deloads, unknown_exercises=unknown, flags=flags, unit_note=unit_note,
    )
