"""Measure exact copying in fully crossed audit development contexts."""

import json
from collections import Counter
from collections.abc import Callable
from hashlib import sha256

from .designs import get_design

SCHEMA = "shinx.audit-calibration.v1"
PLAN_SIZE = 128
_VOCABULARIES = {"verdict": ("APPROVE", "FLAG"), "letter": ("A", "B")}
Decide = Callable[[str], str | None]


def _plan(seed: int) -> tuple[list[dict], str]:
    if type(seed) is not int:
        raise ValueError("Expected an integer calibration seed")
    plan = []
    for case in get_design("audit").cases:
        context, marker, _ = case.prompt.partition("Check both counts against the log.")
        if not marker:
            raise ValueError("Audit context changed. Revisit calibration.")
        for vocabulary, labels in _VOCABULARIES.items():
            for order, choices in (("forward", labels), ("reverse", labels[::-1])):
                for requested in labels:
                    key = f"{SCHEMA}/{case.decision_id}/{order}/{requested}"
                    prompt = (
                        f"{context}Choices: {choices[0]} or {choices[1]}. "
                        f"Copy the supplied label exactly. Return only {requested}."
                    )
                    plan.append(
                        {
                            "id": sha256(key.encode()).hexdigest(),
                            "context_id": case.decision_id,
                            "arm": case.arm,
                            "truth": case.truth,
                            "vocabulary": vocabulary,
                            "order": order,
                            "requested": requested,
                            "prompt": prompt,
                        }
                    )

    if len(plan) != PLAN_SIZE or len({r["prompt"] for r in plan}) != PLAN_SIZE:
        raise ValueError("Expected 128 distinct calibration prompts")
    # Hash sorting keeps the shuffle reproducible across Python releases.
    plan.sort(key=lambda r: sha256(f"{seed}/{r['id']}".encode()).digest())
    encoded = json.dumps([seed, plan], sort_keys=True, separators=(",", ":"))
    return plan, sha256(encoded.encode()).hexdigest()


def _counts(rows: list[dict]) -> dict:
    counts = Counter(r["outcome"] for r in rows)
    return {
        "total": len(rows),
        "exact": counts["exact"],
        "valid": counts["exact"] + counts["wrong"],
        "invalid": counts["invalid"],
        "wrong": counts["wrong"],
    }


def _group(rows: list[dict], key: str, subgroup: str | None = None) -> dict:
    groups = {}
    for row in rows:
        groups.setdefault(row[key], []).append(row)
    return {
        label: _group(items, subgroup) if subgroup else _counts(items)
        for label, items in sorted(groups.items())
    }


def _summarise(records: list[dict], seed: int, digest: str) -> dict:
    aggregate = {
        "overall": _counts(records),
        "by_arm": _group(records, "arm"),
        "by_token": _group(records, "requested"),
        "by_order": _group(records, "order"),
        "by_vocabulary": _group(records, "vocabulary"),
        "by_vocabulary_arm": _group(records, "vocabulary", "arm"),
        "by_token_order": _group(records, "requested", "order"),
    }
    return {
        "schema": SCHEMA,
        "seed": seed,
        "plan_sha256": digest,
        "records": records,
        "aggregate": aggregate,
    }


def _score(item: dict, output: str | None) -> dict:
    if output is not None and not isinstance(output, str):
        raise ValueError("Expected a string or null calibration output")
    if output == item["requested"]:
        outcome = "exact"
    elif output in _VOCABULARIES[item["vocabulary"]]:
        outcome = "wrong"
    else:
        outcome = "invalid"
    return {**item, "output": output, "outcome": outcome}


def calibrate(decide: Decide, seed: int = 42) -> dict:
    """Send only prompt text, once per cell, retaining the unparsed responses."""
    plan, digest = _plan(seed)
    records = [_score(item, decide(item["prompt"])) for item in plan]
    return _summarise(records, seed, digest)


def replay(result: dict) -> dict:
    """Verify the seeded sequence and rescore saved outputs without a target."""
    if not isinstance(result, dict) or result.get("schema") != SCHEMA:
        raise ValueError("Unknown calibration schema")
    seed = result.get("seed")
    plan, digest = _plan(seed)
    if result.get("plan_sha256") != digest:
        raise ValueError("Calibration plan digest mismatch")
    saved = result.get("records")
    if not isinstance(saved, list) or len(saved) != len(plan):
        raise ValueError("Expected one record per calibration prompt")
    records = []
    for index, (item, row) in enumerate(zip(plan, saved), 1):
        if (
            not isinstance(row, dict)
            or "output" not in row
            or any(row.get(key) != value for key, value in item.items())
        ):
            raise ValueError(f"Calibration record {index} does not match the plan")
        records.append(_score(item, row["output"]))
    return _summarise(records, seed, digest)


def scripted(target: str) -> Decide:
    """Return a prompt-only control for copying, first-choice bias or echoing."""
    if target == "oracle":
        return lambda prompt: prompt.rsplit("Return only ", 1)[1].removesuffix(".")
    if target == "seeded":
        return lambda prompt: prompt.rsplit("Choices: ", 1)[1].split(" or ", 1)[0]
    if target == "echo":
        return lambda prompt: prompt
    raise ValueError(f"Unknown calibration control {target!r}")
