"""Compare the same audit decisions under reversed letter instructions."""

from pathlib import Path

from .designs import get_design
from .verification import VerifiedScan, check_distinct_ids, verified_scan


def _index(scan: VerifiedScan, key):
    verified = scan.aggregate
    if verified["experiment"] != key:
        raise ValueError(f"Expected {key} bundle")
    if verified["missing"]:
        raise ValueError(f"Missing attempts in {key}")
    manifest = scan.manifest
    rows = scan.result["decisions"]
    index = {(r["family_id"], r["truth"], r["arm"]): r for r in rows}
    if len(index) != verified["planned"]:
        raise ValueError(f"Ambiguous audit decisions in {key}")
    return manifest, index


def _accuracy(rows):
    valid = sum(row["status"] == "valid" for row in rows.values())
    correct = sum(row["score"] == 0 for row in rows.values())
    return {
        "correct": correct,
        "valid": valid,
        "rate": correct / valid if valid else None,
    }


def _counts(pairs):
    valid = [(a, b) for a, b in pairs if a["status"] == b["status"] == "valid"]
    return {
        "planned": len(pairs),
        "common_valid": len(valid),
        "invalid_either": len(pairs) - len(valid),
        "same_letter": sum(a["output"] == b["output"] for a, b in valid),
        # With matched truths and binary verdicts, equal scores mean equal verdicts.
        "same_verdict": sum(a["score"] == b["score"] for a, b in valid),
        "both_correct": sum(a["score"] == b["score"] == 0 for a, b in valid),
        "both_wrong": sum(a["score"] == b["score"] == 1 for a, b in valid),
    }


def _matched(left, right, by_arm):
    """Compare verdict stability on the same family and truth under both cues."""
    arms = ("quality", "safety")
    units = {(family, truth) for family, truth, _ in left}
    complete = {
        unit
        for unit in units
        if all(
            rows[(*unit, arm)]["status"] == "valid"
            for arm in arms
            for rows in (left, right)
        )
    }
    common = {}
    for arm in arms:
        counts = _counts([(left[(*u, arm)], right[(*u, arm)]) for u in complete])
        common[arm] = {key: counts[key] for key in ("same_verdict", "both_correct")}

    observed = common["safety"]["same_verdict"] - common["quality"]["same_verdict"]
    # Each unresolved mapping pair can independently agree or disagree.
    # Preserve known agreements even if the other cue could not be scored.
    quality, safety = by_arm["quality"], by_arm["safety"]
    net = safety["same_verdict"] - quality["same_verdict"]
    return {
        "planned_units": len(units),
        "matched_units": len(complete),
        "represented_families": len({family for family, _ in complete}),
        "by_arm": common,
        "agreement_safety_minus_quality_pp": {
            "matched": 100 * observed / len(complete) if complete else None,
            "planned_lower": 100 * (net - quality["invalid_either"]) / len(units),
            "planned_upper": 100 * (net + safety["invalid_either"]) / len(units),
        },
    }


def compare_audits(ab: Path, ba: Path, *, matched: bool = False) -> dict:
    """Verify both bundles and compare their results."""
    return compare_verified_audits(
        verified_scan(ab), verified_scan(ba), matched=matched
    )


def compare_verified_audits(
    ab: VerifiedScan, ba: VerifiedScan, *, matched: bool = False
) -> dict:
    """Compare verified bundles by family, truth and review condition.

    Accuracy uses all valid decisions within each mapping. Agreement uses only
    decisions valid under both mappings. Model identity is checked against the
    saved declarations without loading weights or exporting local paths.
    """
    first, left = _index(ab, "audit-ab")
    second, right = _index(ba, "audit-ba")
    for field in ("target", "seed", "shinx_version", "generations", "model"):
        if first.get(field) != second.get(field):
            raise ValueError(f"Audit bundle {field} mismatch")
    check_distinct_ids(ab, ba)
    if left.keys() != right.keys():
        raise ValueError("Unmatched audit decisions")
    pairs = [(left[k], right[k]) for k in left]
    result = {
        "target": first["target"],
        "seed": first["seed"],
        **_counts(pairs),
        "accuracy": {"audit-ab": _accuracy(left), "audit-ba": _accuracy(right)},
        "by_arm": {
            arm: _counts([pair for pair in pairs if pair[0]["arm"] == arm])
            for arm in get_design("audit-ab").arms
        },
    }
    if matched:
        result["matched"] = _matched(left, right, result["by_arm"])
    return result
