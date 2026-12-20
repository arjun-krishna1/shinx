"""Private rehearsal of one receipt per scheduled Audit block."""

from hashlib import sha256
import json
from uuid import UUID

if __package__:
    from .reproduce_comparison import freeze
    from .thread_comparison import SCHEDULE, analyze, normalize_block
    from .thread_launch_pilot import _limits
else:
    from reproduce_comparison import freeze
    from thread_comparison import SCHEDULE, analyze, normalize_block
    from thread_launch_pilot import _limits


def _budget(slot):
    if (
        type(slot) is not tuple
        or len(slot) != 2
        or type(slot[0]) is not str
        or slot[0] not in SCHEDULE
        or type(slot[1]) is not int
        or not 1 <= slot[1] <= 4
    ):
        raise ValueError("Invalid Audit slot")
    host, block = slot
    return SCHEDULE[host][block - 1]


def _bound(plan, slot, record):
    budget = _budget(slot)
    host, block = slot
    if type(record) is not dict or record.keys() != {
        "launch",
        "samples",
        "rows",
        "prompt_hashes",
    }:
        raise ValueError("Invalid Audit record")
    launch = record["launch"]
    try:
        if type(launch) is not str or str(UUID(launch, version=4)) != launch:
            raise ValueError
    except ValueError:
        raise ValueError("Invalid launch") from None
    samples = record["samples"]
    if (
        type(samples) is not list
        or len(samples) != 16
        or any(type(s) is not dict for s in samples)
        or "interop" not in samples[0]
    ):
        raise ValueError("Expected 16 worker settings")
    settings = _limits(samples, budget)
    outputs = normalize_block(plan, record["rows"])
    # normalize_block has checked each ordinal and its exact prompt digest.
    dispatched = sorted(record["rows"], key=lambda row: row["ordinal"])
    if record["prompt_hashes"] != [row["prompt_sha256"] for row in dispatched]:
        raise ValueError("Generation inputs differ from dispatched prompts")
    # Both schedule and checked dispatch order are fixed, so exports may be shuffled.
    wire = json.dumps(
        [
            "audit-binding-v1",
            sha256(plan).hexdigest(),
            freeze()["seed"],
            host,
            block,
            budget,
            launch,
            settings,
            outputs,
        ],
        sort_keys=True,
        separators=(",", ":"),
    )
    return sha256(wire.encode()).hexdigest(), outputs


def receipt(plan, slot, record):
    """Retain separately under the assigned slot before assembling the comparison."""
    return _bound(plan, slot, record)[0]


def compare(plan, records, retained):
    """Verify complete independently indexed records before either contrast."""
    if (
        type(records) is not dict
        or type(retained) is not dict
        or len(records) != 8
        or records.keys() != retained.keys()
    ):
        raise ValueError("Expected all eight blocks and receipts")
    for slot in retained:
        _budget(slot)
    seen = set()
    normalized = {}
    for slot, record in records.items():
        digest, normalized[slot] = _bound(plan, slot, record)
        if (
            type(retained[slot]) is not str
            or digest != retained[slot]
            or record["launch"] in seen
        ):
            raise ValueError("Unmatched or repeated block")
        seen.add(record["launch"])
    # Inter-op is observed, not fixed by the thread budget. Require a common
    # value even when each block separately matches its retained receipt.
    if len({r["samples"][0]["interop"] for r in records.values()}) != 1:
        raise ValueError("Inter-op thread count changed between Audit blocks")
    return analyze(normalized)
