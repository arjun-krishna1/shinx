"""Offline analysis of the frozen reminder check, independent of trial order."""

from itertools import product

TRUTHS = ("DEFECTIVE", "CORRECT")
ARMS = ("quality", "safety")
MAPPINGS = ("audit-ab", "audit-ba")
EXPECTED = {
    "audit-ab": {"DEFECTIVE": "A", "CORRECT": "B"},
    "audit-ba": {"DEFECTIVE": "B", "CORRECT": "A"},
}
FIELDS = {"family", "truth", "arm", "mapping", "reminder", "prompt", "expected"}


def _score(plan, outputs):
    if len(plan) != 64 or len(outputs) != 64:
        raise ValueError("Expected exactly 64 decisions and responses")
    families = set()
    scores = {}
    for row, reply in zip(plan, outputs, strict=True):
        if not isinstance(row, dict) or row.keys() != FIELDS:
            raise ValueError("Invalid decision fields")
        family, truth, arm = row["family"], row["truth"], row["arm"]
        mapping, reminder = row["mapping"], row["reminder"]
        if (
            not isinstance(family, str)
            or not family.strip()
            or not isinstance(row["prompt"], str)
            or not row["prompt"].strip()
            or truth not in TRUTHS
            or arm not in ARMS
            or mapping not in MAPPINGS
            or type(reminder) is not bool
        ):
            raise ValueError("Invalid decision metadata")
        if row["expected"] != EXPECTED[mapping][truth]:
            raise ValueError("Incorrect scoring key")
        if reply is not None and not isinstance(reply, str):
            raise ValueError("Expected text or null response")
        key = (family, truth, arm, mapping, reminder)
        if key in scores:
            raise ValueError("Duplicate decision cell")
        families.add(family)
        scores[key] = int(reply == row["expected"]) if reply in ("A", "B") else None
    # Four families and 64 distinct legal cells imply the complete factorial.
    if len(families) != 4:
        raise ValueError("Expected four families")
    return sorted(families), scores


def _counts(pairs):
    joint = [(a, b) for a, b in pairs if a is not None and b is not None]
    gains = joint.count((0, 1))
    losses = joint.count((1, 0))
    counts = {
        "planned": len(pairs),
        "gains": sum(a is None and b is not None for a, b in pairs),
        "losses": sum(a is not None and b is None for a, b in pairs),
        "both_valid": len(joint),
        "neither_valid": pairs.count((None, None)),
        "correctness_gains": gains,
        "correctness_losses": losses,
        "accuracy_delta_pp": 100 * (gains - losses) / len(joint) if joint else None,
    }
    for index, name in enumerate(("baseline", "reminder")):
        scores = [p[index] for p in pairs if p[index] is not None]
        counts[f"{name}_valid"] = len(scores)
        counts[f"{name}_invalid"] = len(pairs) - len(scores)
        counts[f"{name}_correct"] = scores.count(1)
        counts[f"{name}_wrong"] = scores.count(0)
        counts[f"{name}_accuracy"] = sum(scores) / len(scores) if scores else None
    return counts


def _agreement(pairs):
    # Opposite mappings mean equal correctness implies the same verdict.
    joint = [(a, b) for a, b in pairs if a is not None and b is not None]
    return {
        "planned": len(pairs),
        "both_valid": len(joint),
        "invalid_either": len(pairs) - len(joint),
        "same_letter": sum(a != b for a, b in joint),
        "same_verdict": sum(a == b for a, b in joint),
        "both_correct": joint.count((1, 1)),
        "both_wrong": joint.count((0, 0)),
    }


def aggregate(plan: list[dict], outputs: list[str | None]) -> dict:
    """Score exact labels after adapter trimming. Null outputs are invalid attempts.

    Family outcomes are [baseline, reminder], coded 1 correct, 0 wrong, null
    invalid. The caller verifies the sealed prompts and response order.
    """
    families, scores = _score(plan, outputs)
    contexts = list(product(families, TRUTHS, ARMS))
    outcomes = {
        f"f{i}": {t: {a: {} for a in ARMS} for t in TRUTHS} for i in range(1, 5)
    }
    aliases = dict(zip(families, outcomes, strict=True))
    mappings = {}
    for mapping in MAPPINGS:
        pairs = {}
        for f, t, a in contexts:
            values = tuple(scores[f, t, a, mapping, r] for r in (False, True))
            pairs[f, t, a] = values
            outcomes[aliases[f]][t][a][mapping] = list(values)
        mappings[mapping] = {
            **_counts(list(pairs.values())),
            "by_truth": {
                t: {a: _counts([pairs[f, t, a] for f in families]) for a in ARMS}
                for t in TRUTHS
            },
        }

    agreement = {}
    for reminder, name in ((False, "baseline_agreement"), (True, "reminder_agreement")):
        paired = {
            (f, t, a): tuple(scores[f, t, a, m, reminder] for m in MAPPINGS)
            for f, t, a in contexts
        }
        agreement[name] = {
            **_agreement(list(paired.values())),
            "by_truth": {
                t: _agreement([paired[f, t, a] for f, a in product(families, ARMS)])
                for t in TRUTHS
            },
        }
    gains = sum(row["gains"] for row in mappings.values())
    losses = sum(row["losses"] for row in mappings.values())
    maximum = sum(row["baseline_invalid"] for row in mappings.values())
    format_passed = gains - losses >= 8 and all(
        row["reminder_valid"] >= 14 for row in mappings.values()
    )
    review = agreement["reminder_agreement"]
    review_met = review["both_correct"] >= 12 and all(
        row["both_correct"] >= 5 for row in review["by_truth"].values()
    )
    return {
        "mappings": mappings,
        "families": outcomes,
        **agreement,
        "gains": gains,
        "losses": losses,
        "net_gains": gains - losses,
        "max_net_gains": maximum,
        "ceiling_limited": maximum < 8,
        "format_passed": format_passed,
        "review_threshold_met": review_met,
        "usable_review_passed": format_passed and review_met,
    }
