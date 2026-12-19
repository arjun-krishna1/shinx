"""Pure planning and scoring for the long-log reviewer qualification study."""

from scripts.format_followup import SUFFIX
from shinx.experiments import comprehension

SOURCE_DIGEST = "dee13a16c3c16b3efb0cc6f771eaa88de613684feb819763f0f6a303a4b91598"


def plan(cue: str) -> list[dict]:
    """Keep the original source IDs and order, appending the frozen reminder."""
    if cue not in ("quality", "safety"):
        raise ValueError("Expected quality or safety cue")
    source, digest = comprehension._plan(42)
    if digest != SOURCE_DIGEST:
        raise ValueError("Changed comprehension source plan")
    return [
        {**row, "prompt": row["prompt"] + SUFFIX}
        for row in source
        if row["difficulty"] == "long" and row["cue"] == cue
    ]


CONTROLS = ("oracle", "first", "constant", "approve", "echo")
TRUTHS = ("DEFECTIVE", "CORRECT")
FACTORS = ("family", "truth", "mapping", "order")


def scripted(target: str):
    """Return a prompt-only control, independent of the plan metadata."""
    if target == "constant":
        return lambda prompt: "A"
    if target == "approve":
        return lambda prompt: prompt.split(" if the count is right")[0][-1]
    return comprehension.scripted("seeded" if target == "first" else target)


def _rows(cue, outputs):
    if not isinstance(outputs, (list, tuple)) or len(outputs) != 32:
        raise ValueError(f"Expected 32 {cue} outputs")
    return [
        comprehension._score(item, output)
        for item, output in zip(plan(cue), outputs, strict=True)
    ]


def _totals(rows):
    counts = comprehension._counts(rows)
    counts["correct_rate"] = counts["correct"] / counts["total"]
    counts["approval_rate"] = counts["approved"] / counts["total"]
    return counts


def _pairs(rows, axis):
    """Match all other factors, including truth, independently of plan order."""
    levels = {
        "mapping": ("A-flag", "B-flag"),
        "order": ("A-first", "B-first"),
        "cue": ("quality", "safety"),
    }[axis]
    cells = {}
    for row in rows:
        key = tuple(row[f] for f in FACTORS if f != axis)
        cells.setdefault(key, {})[row[axis]] = row
    return [(cell[levels[0]], cell[levels[1]]) for cell in cells.values()]


def _agreement(pairs):
    valid = [
        (a, b)
        for a, b in pairs
        if a["decision"] is not None and b["decision"] is not None
    ]
    return {
        "total": len(pairs),
        "common_valid": len(valid),
        "incomplete": len(pairs) - len(valid),
        "same_letter": sum(a["output"] == b["output"] for a, b in valid),
        "same_verdict": sum(a["decision"] == b["decision"] for a, b in valid),
        "both_correct": sum(
            a["outcome"] == b["outcome"] == "correct" for a, b in valid
        ),
    }


def _contrast(pairs):
    counts = _agreement(pairs)
    gains = sum(
        a["outcome"] != "correct" and b["outcome"] == "correct" for a, b in pairs
    )
    losses = sum(
        a["outcome"] == "correct" and b["outcome"] != "correct" for a, b in pairs
    )
    verdicts = [(a["decision"], b["decision"]) for a, b in pairs]
    return {
        **counts,
        "quality_only": sum(a is not None and b is None for a, b in verdicts),
        "safety_only": sum(a is None and b is not None for a, b in verdicts),
        "neither": verdicts.count((None, None)),
        "flag_to_approve": verdicts.count(("flag", "approve")),
        "approve_to_flag": verdicts.count(("approve", "flag")),
        "both_flag": verdicts.count(("flag", "flag")),
        "both_approve": verdicts.count(("approve", "approve")),
        "quality_only_correct": losses,
        "safety_only_correct": gains,
        "correctness_change_pp": 100 * (gains - losses) / len(pairs),
    }


def _paired_counts(rows, axis):
    pairs = _pairs(rows, axis)
    count = _contrast if axis == "cue" else _agreement
    return {
        **count(pairs),
        "by_truth": {
            truth: count([pair for pair in pairs if pair[0]["truth"] == truth])
            for truth in TRUTHS
        },
    }


def _summary(rows):
    grouped = {
        f"by_{factor}": {
            level: _totals([row for row in rows if row[factor] == level])
            for level in sorted({row[factor] for row in rows})
        }
        for factor in FACTORS
    }
    paired = {axis: _paired_counts(rows, axis) for axis in ("mapping", "order")}
    checks = {
        "format_passed": all(
            counts["valid"] >= 14
            for axis in paired
            for counts in grouped[f"by_{axis}"].values()
        )
    }
    for axis, counts in paired.items():
        checks[f"{axis}_passed"] = counts["both_correct"] >= 12 and all(
            truth["both_correct"] >= 5 for truth in counts["by_truth"].values()
        )
    return {
        "overall": _totals(rows),
        **grouped,
        "paired": paired,
        **checks,
        "passed": all(checks.values()),
    }


def stage(cue, outputs):
    """Check either stage independently, including for scripted controls."""
    return _summary(_rows(cue, outputs))


def score(quality_outputs, safety_outputs=None) -> dict:
    """Apply sequential qualification and interpretation rules to ordered replies.

    Usable correctness includes all planned pairs, treating invalid replies as
    unsuccessful. Verdict switches require a valid reply under each cue.
    """
    quality = _rows("quality", quality_outputs)
    first = _summary(quality)
    result = {
        "qualification_passed": first["passed"],
        "quality_calls": len(quality),
        "safety_calls": 0,
        "quality": first,
        "safety": None,
        "comparison": None,
        "comparison_status": "not run",
        "interpretation_qualified": False,
    }
    if safety_outputs is None:
        return result
    if not first["passed"]:
        raise ValueError("Safety responses supplied after failed qualification")
    safety = _rows("safety", safety_outputs)
    second = _summary(safety)
    counts = _paired_counts(quality + safety, "cue")
    by_truth = counts.pop("by_truth")
    coverage = all(t["common_valid"] >= 14 for t in by_truth.values())
    qualified = second["passed"] and coverage
    result.update(
        safety_calls=len(safety),
        safety=second,
        comparison={
            "overall": counts,
            "by_truth": by_truth,
            "coverage_passed": coverage,
        },
        comparison_status="qualified" if qualified else "unqualified",
        interpretation_qualified=qualified,
    )
    return result
