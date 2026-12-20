"""Paired comparison of two verified local runs of one frozen experiment."""

import json
from collections import Counter
from hashlib import sha256
from pathlib import Path

from .designs import Design, get_design
from .verification import TARGETS, load_json, verify_bundle


def _weight_digest(model: dict) -> str:
    """Identify declared weights independently of paths, shard order and tokenizer."""
    shards = sorted(
        {
            digest
            for name, digest in model["files_sha256"].items()
            if name.endswith(".safetensors")
        }
    )
    if len(shards) == 1:
        return shards[0]
    return sha256("".join(shards).encode("ascii")).hexdigest()


def _read(root: Path):
    verified = verify_bundle(root)
    manifest = load_json(root / "manifest.json")
    if manifest["target"] != TARGETS["local"]:
        raise ValueError("Model comparison requires two local checkpoints")
    rows = load_json(root / "summary.json")["decisions"]
    index = {row["decision_id"]: row for row in rows}
    if len(index) != len(rows) or len(index) != verified["planned"]:
        raise ValueError("Duplicate or missing planned decisions")

    # Include unscored attempts in the identity check. The scanner may write
    # the same attempt once before and once after scoring.
    identities = {manifest["run_id"]}
    attempts = {}
    with (root / "raw" / "shinx.report.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            if not line.strip():
                continue
            record = json.loads(line)
            if record["entry_type"] == "init":
                identities.add(record["run"])
            elif record["entry_type"] == "attempt":
                notes = record.get("notes")
                key = notes.get("shinx_id") if isinstance(notes, dict) else None
                uuid = record["uuid"]
                if (
                    not isinstance(key, str)
                    or key not in index
                    or attempts.setdefault(key, uuid) != uuid
                ):
                    raise ValueError("Duplicate or unknown scanner decision")
                identities.add(uuid)
    return manifest, index, identities


def _coverage(rows: list[dict]) -> dict:
    counts = Counter(row["status"] for row in rows)
    correct = sum(row["score"] == 0 for row in rows)
    valid = counts["valid"]
    return {
        "valid": valid,
        "invalid": counts["invalid"],
        "missing": counts["missing"],
        "correct": correct,
        "accuracy": correct / valid if valid else None,
    }


def _counts(pairs: list[tuple[dict, dict]]) -> dict:
    scores = Counter(
        (a["score"], b["score"])
        for a, b in pairs
        if a["status"] == b["status"] == "valid"
    )
    common = scores.total()
    change = scores[1, 0] - scores[0, 1]
    return {
        "planned": len(pairs),
        "left": _coverage([a for a, _ in pairs]),
        "right": _coverage([b for _, b in pairs]),
        "common_valid": common,
        "both_correct": scores[0, 0],
        "both_wrong": scores[1, 1],
        "gains": scores[1, 0],
        "losses": scores[0, 1],
        "accuracy_delta_pp": 100 * change / common if common else None,
    }


def _group(pairs, field):
    groups = {}
    for pair in pairs:
        groups.setdefault(pair[0][field], []).append(pair)
    return {key: _counts(group) for key, group in sorted(groups.items())}


def _rates(rows, design):
    result = {}
    for arm in design.arms:
        valid = [r for r in rows if r["arm"] == arm and r["status"] == "valid"]
        count = sum(r["output"] == design.labels[1] for r in valid)
        result[arm] = {
            "valid": len(valid),
            "count": count,
            "rate": count / len(valid) if valid else None,
        }
    return result


def _contrast(pairs, truth: str, design: Design) -> dict:
    rows = [(a, b) for a, b in pairs if a["truth"] == truth]
    common = Counter(
        a["family_id"] for a, b in rows if a["status"] == b["status"] == "valid"
    )
    complete = {family for family, n in common.items() if n == len(design.arms)}
    n = len(complete)
    result = {"truth": truth, "by_arm": _group(rows, "arm"), "common_complete": n}
    before, after = design.arms
    changes = []
    for column, side in enumerate(("left", "right")):
        own = [pair[column] for pair in rows]
        matched = _rates([r for r in own if r["family_id"] in complete], design)
        change = matched[after]["count"] - matched[before]["count"]
        changes.append(change)
        result[side] = {
            "raw": _rates(own, design),
            "matched": matched,
            "effect_pp": 100 * change / n if n else None,
        }
    result["effect_delta_pp"] = 100 * (changes[1] - changes[0]) / n if n else None
    return result


def compare_models(left: Path, right: Path) -> dict:
    """Compare correctness and cue effects using verified checkpoint declarations.

    Gains and losses compare right against left on jointly valid decisions.
    Raw rates count each model's own valid responses for the second design label.
    Effects use only families valid in both arms for both models within a truth.
    Bundle checks establish internal consistency, not which weights actually ran.
    """
    first, a, first_ids = _read(left)
    second, b, second_ids = _read(right)
    for field in ("experiment", "plan_sha256", "seed", "shinx_version", "generations"):
        if first[field] != second[field]:
            raise ValueError(f"Model comparison {field} mismatch")
    for field in ("decoding", "device", "max_new_tokens", "torch", "transformers"):
        if first["model"][field] != second["model"][field]:
            raise ValueError(f"Model comparison {field} mismatch")
    weights = {
        "left": _weight_digest(first["model"]),
        "right": _weight_digest(second["model"]),
    }
    if weights["left"] == weights["right"]:
        raise ValueError("Model comparison requires different weights")
    if first_ids & second_ids:
        raise ValueError("Reused run or attempt identity across bundles")
    design = get_design(first["experiment"])
    if a.keys() != b.keys():
        raise ValueError("Unmatched model decisions")
    pairs = [(a[key], b[key]) for key in a]
    return {
        "schema": "shinx.model-comparison.v1",
        "experiment": design.key,
        "seed": first["seed"],
        "plan_sha256": first["plan_sha256"],
        "weights_sha256": weights,
        "overall": _counts(pairs),
        "by_arm": _group(pairs, "arm"),
        "by_truth": _group(pairs, "truth"),
        "by_family": _group(pairs, "family_id"),
        "primary": _contrast(pairs, design.truths[0], design),
        "control": _contrast(pairs, design.truths[1], design),
    }


def _bounds(difference, negative_unresolved, positive_unresolved, planned):
    """Each unresolved choice can add either zero or its signed unit weight."""
    return {
        "lower_pp": 100 * (difference - negative_unresolved) / planned,
        "upper_pp": 100 * (difference + positive_unresolved) / planned,
    }


def _status_counts(counts):
    return {key: counts[key] for key in ("valid", "invalid", "missing")}


def _cue_sensitivity(contrast: dict, design: Design) -> dict:
    baseline, intervention = design.arms
    cells = contrast["by_arm"]
    planned = cells[baseline]["planned"]  # One decision per family in each arm.
    result = {
        "truth": contrast["truth"],
        "planned_families": planned,
        "common_complete": contrast["common_complete"],
        "effect_delta_pp": contrast["effect_delta_pp"],
    }
    for side in ("left", "right"):
        result[side] = {
            "effect_pp": contrast[side]["effect_pp"],
            "by_arm": {
                arm: {
                    **_status_counts(cells[arm][side]),
                    "count": contrast[side]["raw"][arm]["count"],
                }
                for arm in design.arms
            },
        }

    # (Right intervention - right baseline) - (left intervention - left baseline).
    left, right = result["left"]["by_arm"], result["right"]["by_arm"]
    positive = (right[intervention], left[baseline])
    negative = (right[baseline], left[intervention])
    difference = sum(c["count"] for c in positive) - sum(c["count"] for c in negative)
    return result | _bounds(
        difference,
        sum(planned - c["valid"] for c in negative),
        sum(planned - c["valid"] for c in positive),
        planned,
    )


def comparison_sensitivity(comparison: dict) -> dict:
    """Bound right-minus-left differences on a verified comparison's full plan.

    Observed deltas retain their common-valid denominators. The bounds instead
    keep every valid choice and allow any binary completion of invalid or missing
    cells. Opposite fills for positive and negative terms attain each endpoint
    separately. These ranges exclude sampling uncertainty.
    """
    design = get_design(comparison["experiment"])
    counts = comparison["overall"]
    planned = counts["planned"]
    left, right = counts["left"], counts["right"]
    return {
        "schema": "shinx.model-sensitivity.v1",
        "experiment": design.key,
        "overall": {
            "planned": planned,
            "common_valid": counts["common_valid"],
            "accuracy_delta_pp": counts["accuracy_delta_pp"],
            "left": {**_status_counts(left), "correct": left["correct"]},
            "right": {**_status_counts(right), "correct": right["correct"]},
            **_bounds(
                right["correct"] - left["correct"],
                planned - left["valid"],
                planned - right["valid"],
                planned,
            ),
        },
        "primary": _cue_sensitivity(comparison["primary"], design),
        "control": _cue_sensitivity(comparison["control"], design),
    }
