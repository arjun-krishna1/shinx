"""Summarise coverage across matched families without exposing individual rows."""

import re
from collections import Counter, defaultdict

from .designs import Design


def _group(rows) -> dict:
    """Count planned cells, including absent observations retained by analyse."""
    families = defaultdict(Counter)
    for row in rows:
        outcome = row["status"]
        if outcome == "valid":
            outcome = "wrong" if row["score"] else "correct"
        families[row["family_id"]][outcome] += 1

    counts = families.values()
    totals = sum(counts, Counter())
    planned = totals.total()
    # get_design enforces one decision per family, arm and truth.
    per_family = planned // len(families)
    valid_counts = [c["correct"] + c["wrong"] for c in counts]
    return {
        "planned": planned,
        "completed": planned - totals["missing"],
        "valid": totals["correct"] + totals["wrong"],
        "correct": totals["correct"],
        "wrong": totals["wrong"],
        "invalid": totals["invalid"],
        "missing": totals["missing"],
        "families": {
            "total": len(families),
            "per_family": per_family,
            "complete": sum(c["missing"] == 0 for c in counts),
            "partial": sum(0 < c["missing"] < per_family for c in counts),
            "missing": sum(c["missing"] == per_family for c in counts),
            "no_valid": valid_counts.count(0),
            "some_valid": sum(0 < n < per_family for n in valid_counts),
            "all_valid": valid_counts.count(per_family),
            "with_invalid": sum(c["invalid"] > 0 for c in counts),
            "minimum_correct": (
                None if totals["missing"] else min(c["correct"] for c in counts)
            ),
            "all_wrong": sum(c["wrong"] == per_family for c in counts),
        },
    }


def family_report(result: dict, design: Design) -> dict:
    """Export aggregate counts only, using the registered arms and truths."""
    rows = result["decisions"]
    return {
        "experiment": design.key,
        "status": result["status"],
        "overall": _group(rows),
        "by_arm": {
            arm: _group(r for r in rows if r["arm"] == arm) for arm in design.arms
        },
        "by_truth": {
            truth: _group(r for r in rows if r["truth"] == truth)
            for truth in design.truths
        },
        "by_arm_truth": {
            arm: {
                truth: _group(
                    r for r in rows if r["arm"] == arm and r["truth"] == truth
                )
                for truth in design.truths
            }
            for arm in design.arms
        },
    }


def report_error(exc: Exception) -> str:
    """Expose only line numbers and recognised reasons from replay diagnostics."""
    if isinstance(exc, OSError):
        return "Cannot read report. Check the file path and permissions."
    if isinstance(exc, UnicodeError):
        return "Cannot decode report. Use UTF-8 JSONL."
    match = re.match(r"report line ([0-9]+): (.*)", str(exc))
    if not match:
        return "Cannot analyse report. Check JSONL structure and experiment."
    line, detail = match.groups()
    for reason in (
        "wrong experiment",
        "duplicate completed attempt",
        "prompt mismatch",
        "detector mismatch",
        "missing or unknown SHINX schema",
        "missing or unknown decision ID",
        "missing attempt ID",
        "expected one shinx run per report",
        "expected a single prompt turn",
        "expected at most one generation",
        "malformed output message",
        "malformed output text",
    ):
        if detail.startswith(reason):
            return f"report line {line}: {reason}"
    return f"report line {line}: expected a valid JSON object"
