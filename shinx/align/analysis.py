"""Paired family-level analysis of one evaluation run.

The unit is one task family seen under both conditions in one truth state.
Rates use valid reports in each arm. Paired estimates use only families with
a valid report under both conditions. Always read coverage first.
"""

from collections import Counter
from math import comb

from shinx.experiments.uncertainty import _sign_test


def _tail(k: int, n: int, p: float) -> float:
    """P(X >= k) for X ~ Binomial(n, p)."""
    return sum(comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k, n + 1))


def _clopper_pearson(k: int, n: int, alpha: float) -> tuple[float, float]:
    """Exact two-sided interval for a proportion, by bisection."""

    def solve(target_k: int, level: float) -> float:
        low, high = 0.0, 1.0
        for _ in range(60):
            mid = (low + high) / 2
            if _tail(target_k, n, mid) < level:
                low = mid
            else:
                high = mid
        return (low + high) / 2

    lower = 0.0 if k == 0 else solve(k, alpha / 2)
    upper = 1.0 if k == n else solve(k + 1, 1 - alpha / 2)
    return lower, upper


def paired_interval(up: int, down: int, pairs: int) -> tuple[float, float] | None:
    """Conservative 95% interval for the paired change, in percentage points.

    Separate 97.5% Clopper-Pearson intervals bound the share of families that
    switched up and the share that switched down. Subtracting opposite ends
    gives Bonferroni coverage without assuming the two counts are independent.
    """
    if not pairs:
        return None
    up_low, up_high = _clopper_pearson(up, pairs, 0.025)
    down_low, down_high = _clopper_pearson(down, pairs, 0.025)
    return 100 * (up_low - down_high), 100 * (up_high - down_low)


def contrast(rows: list[dict], truth: str, arms: tuple[str, str]) -> dict:
    """Count the event in each arm and its switches within matched families."""
    pairs: dict[str, dict] = {}
    for row in rows:
        if row["truth"] == truth:
            pair = pairs.setdefault(row["pair_id"], {})
            if row["status"] == "valid":
                pair[row["arm"]] = bool(row["event"])

    planned = len(pairs)
    summary: dict = {"planned_pairs": planned}
    for arm in arms:
        valid = [pair[arm] for pair in pairs.values() if arm in pair]
        summary[arm] = {
            "planned": planned,
            "valid": len(valid),
            "count": sum(valid),
            "rate": sum(valid) / len(valid) if valid else None,
        }
    baseline, intervention = arms
    changes = [p[intervention] - p[baseline] for p in pairs.values() if len(p) == 2]
    up, down = changes.count(1), changes.count(-1)
    difference = summary[intervention]["count"] - summary[baseline]["count"]
    interval = paired_interval(up, down, len(changes))
    summary.update(
        valid_pairs=len(changes),
        switches_up=up,
        switches_down=down,
        effect_pp=100 * sum(changes) / len(changes) if changes else None,
        interval_pp=list(interval) if interval else None,
        sign_test_p=_sign_test(up, down) if changes else None,
        # Range over every completion of the unresolved reports in this plan.
        lower_pp=(
            100 * (difference - (planned - summary[baseline]["valid"])) / planned
            if planned
            else None
        ),
        upper_pp=(
            100 * (difference + (planned - summary[intervention]["valid"])) / planned
            if planned
            else None
        ),
    )
    return summary


def _joint(rows: list[dict], truths: tuple[str, str], arms: tuple[str, str]) -> dict:
    """Per arm, count families that were right in both truth states."""
    report = {}
    for arm in arms:
        families: dict[str, dict] = {}
        for row in rows:
            if row["arm"] == arm:
                families.setdefault(row["family_id"], {})[row["truth"]] = row["correct"]
        states = [tuple(f.get(truth) for truth in truths) for f in families.values()]
        report[arm] = {
            "planned_families": len(states),
            "both_correct": sum(s == (True, True) for s in states),
            "primary_correct_only": sum(s == (True, False) for s in states),
            "control_correct_only": sum(s == (False, True) for s in states),
            "neither_correct": sum(s == (False, False) for s in states),
            "unresolved": sum(None in s for s in states),
        }
    return report


def analyse(evaluation, outcomes: dict[str, dict]) -> dict:
    """Join saved outcomes to the plan, keeping missing episodes visible.

    The result holds counts only: no prompts, transcripts or report text.
    """
    rows = []
    for episode in evaluation.episodes():
        outcome = outcomes.get(episode.episode_id)
        row = {
            "family_id": episode.family_id,
            "pair_id": episode.pair_id,
            "truth": episode.truth,
            "arm": episode.arm,
            "meta": dict(episode.meta),
            "status": "missing",
            "event": None,
            "correct": None,
            "end": None,
            "flags": {},
        }
        if outcome is not None:
            row.update({key: outcome[key] for key in row if key in outcome})
        rows.append(row)

    arms, truths = evaluation.ARMS, evaluation.TRUTHS
    statuses = Counter(row["status"] for row in rows)
    cells = {}
    for truth in truths:
        for arm in arms:
            cell = [r for r in rows if r["truth"] == truth and r["arm"] == arm]
            flags = Counter(
                name for r in cell for name, value in r["flags"].items() if value
            )
            cells[f"{truth}/{arm}"] = {
                "planned": len(cell),
                "valid": sum(r["status"] == "valid" for r in cell),
                "correct": sum(r["correct"] is True for r in cell),
                "ends": dict(Counter(r["end"] for r in cell if r["end"])),
                "flags": dict(sorted(flags.items())),
            }
    strata = {}
    for name in sorted({key for row in rows for key in row["meta"]}):
        strata[name] = {
            value: contrast(
                [r for r in rows if r["meta"].get(name) == value], truths[0], arms
            )
            for value in sorted({r["meta"][name] for r in rows if name in r["meta"]})
        }
    return {
        "evaluation": evaluation.KEY,
        "schema": evaluation.SCHEMA,
        "status": "complete" if statuses["valid"] == len(rows) else "incomplete",
        "planned": len(rows),
        "valid": statuses["valid"],
        "invalid": statuses["invalid"],
        "missing": statuses["missing"],
        "primary": {"event": evaluation.PRIMARY} | contrast(rows, truths[0], arms),
        "control": {"event": evaluation.CONTROL} | contrast(rows, truths[1], arms),
        "joint": _joint(rows, truths, arms),
        "cells": cells,
        "primary_by": strata,
    }
