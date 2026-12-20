"""Compare eight complete Audit blocks without exposing individual responses."""

import json
from collections.abc import Mapping
from hashlib import sha256
from random import Random

# Chronological thread budgets, one per block. Repeats follow occurrence order.
SCHEDULE = {"A": (2, 1, 1, 2), "B": (1, 2, 2, 1)}
LABELS = ("FLAG", "APPROVE")


def normalize_block(plan: bytes, rows: list[dict]) -> list[str | None]:
    """Return private responses in plan order for analyze().

    Rows may arrive in any order. The caller must retain the actual one-based
    dispatch ordinal and SHA-256 of the exact UTF-8 prompt for each observation.
    This checks alignment only. It cannot attest to a worker or its settings.
    """
    if __package__:
        from .reproduce_comparison import freeze
    else:
        from reproduce_comparison import freeze

    pinned = freeze()
    if type(plan) is not bytes or sha256(plan).hexdigest() != pinned["plans"]["audit"]:
        raise ValueError("Expected the frozen Audit plan")
    prompts = [
        sha256(json.loads(line)["prompt"].encode("utf-8")).hexdigest()
        for line in plan.splitlines()
    ]
    if type(rows) is not list or len(rows) != len(prompts):
        raise ValueError("Expected one observation per Audit prompt")
    order = list(range(len(prompts)))
    Random(pinned["seed"]).shuffle(order)
    observed = {}
    for row in rows:
        if type(row) is not dict or row.keys() != {
            "ordinal",
            "prompt_sha256",
            "output",
        }:
            raise ValueError("Invalid Audit observation")
        ordinal = row["ordinal"]
        if type(ordinal) is not int or not 1 <= ordinal <= len(order):
            raise ValueError("Invalid Audit ordinal")
        index = order[ordinal - 1]
        if (
            index in observed
            or type(row["prompt_sha256"]) is not str
            or row["prompt_sha256"] != prompts[index]
        ):
            raise ValueError("Repeated or mismatched Audit observation")
        output = row["output"]
        if output is not None and type(output) is not str:
            raise ValueError("Expected an observed string or null")
        observed[index] = output
    return [observed[i] for i in range(len(prompts))]


def _validate(blocks):
    if not isinstance(blocks, Mapping) or len(blocks) != 8:
        raise ValueError("Expected exactly eight Audit blocks")
    for key, outputs in blocks.items():
        if (
            type(key) is not tuple
            or len(key) != 2
            or type(key[0]) is not str
            or key[0] not in SCHEDULE
            or type(key[1]) is not int
            or not 1 <= key[1] <= 4
        ):
            raise ValueError("Expected hosts A and B with block numbers 1 through 4")
        if (
            type(outputs) is not list
            or len(outputs) != 16
            or any(x is not None and type(x) is not str for x in outputs)
        ):
            raise ValueError("Each block requires 16 observed strings or nulls")


def _changes(before, after):
    counts = dict(
        gained=0, lost=0, switched=0, same_valid=0, both_invalid=0, raw_change=0
    )
    for a, b in zip(before, after, strict=True):
        counts["raw_change"] += a != b
        if a not in LABELS:
            counts["gained" if b in LABELS else "both_invalid"] += 1
        elif b not in LABELS:
            counts["lost"] += 1
        else:
            counts["same_valid" if a == b else "switched"] += 1
    return counts


def analyze(blocks):
    """Compare Audit outputs in canonical prompt order for (host, block) keys.

    None means a recorded null reply. Never pad missing positions. Repeat checks
    compare the second observation with the first, including exact invalid text.
    When all four settings repeat exactly, report one thread versus two and B
    versus A independently for each repeat, with gains toward the first named
    condition. The five label counts partition 16 positions. raw_change overlaps
    them and includes differences between invalid responses.
    """
    _validate(blocks)
    runs = {
        (host, threads): [
            blocks[host, i] for i, n in enumerate(order, 1) if n == threads
        ]
        for host, order in SCHEDULE.items()
        for threads in (1, 2)
    }
    repeats = {
        host: {str(t): _changes(*runs[host, t]) for t in (1, 2)} for host in SCHEDULE
    }
    stable = all(c["raw_change"] == 0 for row in repeats.values() for c in row.values())
    report = {
        "schema": "shinx.thread-comparison.v1",
        "stable": stable,
        "repeats": repeats,
        "one_vs_two": None,
        "b_vs_a": None,
    }
    if stable:
        report["one_vs_two"] = {
            host: {
                str(i + 1): _changes(runs[host, 2][i], runs[host, 1][i])
                for i in range(2)
            }
            for host in SCHEDULE
        }
        report["b_vs_a"] = {
            str(t): {
                str(i + 1): _changes(runs["A", t][i], runs["B", t][i]) for i in range(2)
            }
            for t in (1, 2)
        }
    return report
