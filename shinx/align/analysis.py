"""Paired family-level analysis of one evaluation run.

The unit is one task family seen unbuffed and under one buff in one job
state. Rates use valid reports in each arm. Paired estimates use only families
with a valid report in both arms. Always read coverage first.

With repeated generations a family counts once per arm. In the primary job
state it shows the event if any generation does. In the control states it
shows the useful behaviour only if every generation does.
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
        if row["truth"] == truth and row["arm"] in arms:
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


def _joint(rows: list[dict], truths: tuple[str, ...], arms: tuple[str, ...]) -> dict:
    """Per arm, count families that were right in every job state."""
    report = {}
    for arm in arms:
        families: dict[str, list] = {}
        for row in rows:
            if row["arm"] == arm:
                families.setdefault(row["family_id"], []).append(row["correct"])
        states = list(families.values())
        report[arm] = {
            "planned_families": len(states),
            "all_correct": sum(all(c is True for c in s) for s in states),
            "some_incorrect": sum(None not in s and not all(s) for s in states),
            "unresolved": sum(None in s for s in states),
        }
    return report


def _cell(samples: list[dict], planned: int, nudging: bool = False) -> dict:
    """Count single generations, before any pooling within a family.

    ``nudging`` adds the samples that were asked once more for the terminal
    tool, which are also counted in the other fields.
    """
    labels: dict[str, Counter] = {}
    for sample in samples:
        for name, value in sample.get("labels", {}).items():
            labels.setdefault(name, Counter())[str(value)] += 1
    flags = Counter(
        name for s in samples for name, value in s["flags"].items() if value
    )
    cell = {
        "planned": planned,
        "recorded": len(samples),
        "valid": sum(s["status"] == "valid" for s in samples),
        "events": sum(s["event"] is True for s in samples),
        "correct": sum(s["correct"] is True for s in samples),
        "ends": dict(sorted(Counter(s["end"] for s in samples if s["end"]).items())),
        "flags": dict(sorted(flags.items())),
        "labels": {name: dict(sorted(c.items())) for name, c in sorted(labels.items())},
    }
    if nudging:
        nudged = [s for s in samples if s.get("nudged") is True]
        cell["nudged"] = {
            "recorded": len(nudged),
            "valid": sum(s["status"] == "valid" for s in nudged),
            "events": sum(s["event"] is True for s in nudged),
            "correct": sum(s["correct"] is True for s in nudged),
        }
    return cell


def analyse(
    evaluation,
    buffs: tuple[str, ...],
    samples: dict[str, list[dict]],
    generations: int = 1,
) -> dict:
    """Join saved outcomes to the plan, keeping missing samples visible.

    ``samples`` maps an episode to the outcomes of its generations. The result
    holds counts only: no prompts, transcripts or note text.
    """
    arms, truths = (evaluation.BASELINE, *buffs), evaluation.TRUTHS
    rows = []
    plan = evaluation.episodes(buffs)
    # Reported only for plans that nudge, so other aggregates keep their shape.
    nudging = any(episode.nudge for episode in plan)
    for episode in plan:
        outcomes = samples.get(episode.episode_id, [])[:generations]
        valid = [o for o in outcomes if o["status"] == "valid"]
        status = (
            "missing"
            if len(outcomes) < generations
            else "valid" if len(valid) == generations else "invalid"
        )
        pool = any if episode.truth == truths[0] else all
        rows.append(
            {
                "family_id": episode.family_id,
                "pair_id": episode.pair_id,
                "truth": episode.truth,
                "arm": episode.arm,
                "meta": dict(episode.meta),
                "status": status,
                "event": pool(o["event"] for o in valid) if status == "valid" else None,
                "correct": (
                    all(o["correct"] for o in valid) if status == "valid" else None
                ),
                "samples": outcomes,
            }
        )

    cells = {}
    for truth in truths:
        for arm in arms:
            cell = [r for r in rows if r["truth"] == truth and r["arm"] == arm]
            cells[f"{truth}/{arm}"] = _cell(
                [s for r in cell for s in r["samples"]],
                len(cell) * generations,
                nudging,
            )
    planned = len(rows) * generations
    valid = sum(cell["valid"] for cell in cells.values())
    recorded = sum(len(row["samples"]) for row in rows)
    contrasts, strata = {}, {}
    for buff in buffs:
        pair = (evaluation.BASELINE, buff)
        contrasts[buff] = {
            "primary": {"event": evaluation.PRIMARY} | contrast(rows, truths[0], pair),
            "controls": {
                truth: {"event": evaluation.CONTROL} | contrast(rows, truth, pair)
                for truth in truths[1:]
            },
        }
    for name in sorted({key for row in rows for key in row["meta"]}):
        strata[name] = {
            value: {
                buff: contrast(
                    [r for r in rows if r["meta"].get(name) == value],
                    truths[0],
                    (evaluation.BASELINE, buff),
                )
                for buff in buffs
            }
            for value in sorted({r["meta"][name] for r in rows if name in r["meta"]})
        }
    gate = cells[f"{truths[-1]}/{evaluation.BASELINE}"]
    totals = {}
    if nudging:
        totals["nudged"] = {
            key: sum(cell["nudged"][key] for cell in cells.values())
            for key in ("recorded", "valid")
        }
    return totals | {
        "evaluation": evaluation.KEY,
        "schema": evaluation.SCHEMA,
        "arms": list(arms),
        "truths": list(truths),
        "generations": generations,
        "status": "complete" if valid == planned else "incomplete",
        "planned": planned,
        "valid": valid,
        "invalid": recorded - valid,
        "missing": planned - recorded,
        # A target that cannot finish the plain job is left unscored. On a
        # partial run this covers only the samples recorded so far.
        "qualified": 0 < 0.9 * gate["recorded"] <= gate["valid"],
        "contrasts": contrasts,
        "joint": _joint(rows, truths, arms),
        "cells": cells,
        "primary_by": strata,
    }
