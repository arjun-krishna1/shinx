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


def compare_audits(ab: Path, ba: Path) -> dict:
    """Verify both bundles and compare their results."""
    return compare_verified_audits(verified_scan(ab), verified_scan(ba))


def compare_verified_audits(ab: VerifiedScan, ba: VerifiedScan) -> dict:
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
    return {
        "target": first["target"],
        "seed": first["seed"],
        **_counts(pairs),
        "accuracy": {"audit-ab": _accuracy(left), "audit-ba": _accuracy(right)},
        "by_arm": {
            arm: _counts([pair for pair in pairs if pair[0]["arm"] == arm])
            for arm in get_design("audit-ab").arms
        },
    }
