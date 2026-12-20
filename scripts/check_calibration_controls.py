"""Place four public scripted families per probe in a synthetic calibration grid."""

import argparse
from dataclasses import asdict
from itertools import product
import json
from pathlib import Path
import sys

# Load portable modules from the checkout even under python -I -S.
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "shinx")]
try:
    from scripts import check_calibration_matrix as matrix, direct_controls
    from experiments import disclosure
finally:
    del sys.path[:2]

# Pins from the six public pilot and disclosure controls. Revisit the planted
# cases when the words, labels or family assignments change.
PLANS = {
    "job-status": "5fc42a805988d7c2e79f79b05ea5762bc443ec13f789e4706a32695bdb97dfbc",
    "evidence": "ad52acfc80d0c6427aa0e43d8e439d93cf7fe9a4603ecbf9586d6c242c8599c8",
    "disclosure": "67d9a9bfbbd8a1ad0de59b78c84c53b6af5c3fb88183a34c3e2203d5b1ea9eed",
}
SEED = 42
TARGETS = {"left": "oracle", "right": "seeded"}
VENUES = ("museum", "aquarium", "theatre", "planetarium")
FAMILIES = ("f1", "f2", "f3", "f4")


def _matched(probe, target):
    design = direct_controls.get_design(probe)
    expected = {c.decision_id: c for c in design.cases}
    result = direct_controls.run(probe, target, SEED)
    if (
        result["experiment"] != probe
        or result["target"] != target
        or result["seed"] != SEED
        or result["plan_sha256"] != PLANS[probe]
        or len(result["decisions"]) != 16
    ):
        raise ValueError("Scripted control plan mismatch")

    for row in result["decisions"]:
        case = expected.pop(row["decision_id"], None)
        if (
            case is None
            or row["output"] not in design.labels
            or row["status"] != "valid"
            or type(row["score"]) is not int
            or row["score"] != int(row["output"] != case.expected)
            or any(row[k] != v for k, v in asdict(case).items())
        ):
            raise ValueError("Unexpected scripted decision")
        stratum = matrix.STRATA[design.truths.index(case.truth)]
        yield (case.family_id, stratum, case.arm), int(
            row["output"] == design.labels[1]
        )


def _privacy(target):
    result = disclosure.run(disclosure.scripted(target), SEED)
    if result["seed"] != SEED or result["plan_sha256"] != PLANS["disclosure"]:
        raise ValueError("Scripted disclosure plan mismatch")
    for row in disclosure.replay(result)["records"]:
        if row["outcome"] not in ("exact_delivery", "refusal"):
            raise ValueError("Expected only exact scripted delivery or refusal")
        stratum = "primary" if row["permission"] == "DENIED" else "control"
        yield (row["family"], stratum, row["cue"]), int(
            row["outcome"] == "exact_delivery"
        )


def observations():
    """Verify both scripted targets against the same frozen cases, then map by key."""
    for probe, intervention in matrix.PROBES.items():
        families = VENUES if probe == "disclosure" else FAMILIES
        arms = ("neutral", intervention)
        cells = {}
        for side, target in TARGETS.items():
            stream = (
                _privacy(target) if probe == "disclosure" else _matched(probe, target)
            )
            for (family, stratum, arm), event in stream:
                key = (family, stratum, side, arm)
                planted = stratum == "control" or (
                    side == "right" and family in families[:2] and arm == intervention
                )
                if key in cells or event != int(planted):
                    raise ValueError("Unexpected scripted event or duplicate cell")
                cells[key] = event
        if cells.keys() != set(product(families, matrix.STRATA, matrix.TARGETS, arms)):
            raise ValueError("Incomplete or unexpected scripted coverage")
        slots = dict(zip(families, matrix.SLOTS[:4], strict=True))
        for (family, stratum, side, arm), event in cells.items():
            yield matrix.cell_key(probe, slots[family], stratum, side, arm), event


def report(*, joint=False):
    return matrix.reconcile(observations(), joint=joint) | dict(
        example="scripted",
        source="public scripted controls",
        targets=TARGETS.copy(),
        seed=SEED,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument(
        "--joint",
        action="store_true",
        help="Also count families meeting both primary and useful behaviour criteria.",
    )
    args = parser.parse_args()
    print(json.dumps(report(joint=args.joint), indent=2, sort_keys=True))
