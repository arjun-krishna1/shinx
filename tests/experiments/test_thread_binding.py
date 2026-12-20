"""Test private slot receipts using a synthetic host difference and no thread effect."""

from hashlib import sha256
from itertools import permutations, product
import json
from random import Random
from uuid import UUID

import pytest

from scripts.thread_binding import compare, receipt
from scripts.thread_comparison import SCHEDULE, analyze, normalize_block
from shinx.experiments.designs import get_design
from shinx.experiments.verification import plan_bytes


@pytest.fixture
def audit():
    plan = plan_bytes(get_design("audit"))
    prompts = [
        sha256(json.loads(line)["prompt"].encode()).hexdigest()
        for line in plan.splitlines()
    ]
    Random(42).shuffle(prompts)
    blocks = {}
    for host, order in SCHEDULE.items():
        for block, n in enumerate(order, 1):
            blocks[host, block] = dict(
                launch=str(UUID(int=len(blocks), version=4)),
                prompt_hashes=prompts.copy(),
                samples=[
                    dict(intraop=n, interop=5, omp=n, mkl=n, openblas=1)
                    for _ in prompts
                ],
                rows=[
                    dict(
                        ordinal=i,
                        prompt_sha256=p,
                        output="FLAG" if host == "A" else "APPROVE",
                    )
                    for i, p in enumerate(prompts, 1)
                ],
            )
    retained = {slot: receipt(plan, slot, r) for slot, r in blocks.items()}
    return plan, blocks, retained


def test_same_budget_swaps_can_look_stable(audit):
    plan, blocks, retained = audit
    slots = [tuple(k for k in blocks if SCHEDULE[k[0]][k[1] - 1] == n) for n in (1, 2)]
    ordered = {k: normalize_block(plan, r["rows"]) for k, r in blocks.items()}
    stable = false = accepted = 0
    for first, second in product(*map(permutations, slots)):
        mapping = dict(zip(slots[0] + slots[1], first + second, strict=True))
        result = analyze({k: ordered[v] for k, v in mapping.items()})
        if result["stable"]:
            stable += 1
            switches = {
                r["switched"] for h in result["one_vs_two"].values() for r in h.values()
            }
            assert len(switches) == 1
            false += switches == {16}
        try:
            checked = compare(
                plan, {k: blocks[v] for k, v in mapping.items()}, retained
            )
        except ValueError:
            continue
        assert all(k == v for k, v in mapping.items())
        assert checked == result
        accepted += 1
    assert (stable, false, accepted) == (64, 32, 1)


@pytest.mark.parametrize(
    "fault",
    [
        "both_moved",
        "reused_launch",
        "missing",
        "bool_slot",
        "omp",
        "interop",
        "missing_sample",
        "input",
        "prompt",
        "reply",
    ],
)
def test_reject_before_comparison(audit, fault):
    plan, blocks, retained = audit
    key = ("A", 1)
    repeat = ("A", 4)
    r = blocks[key]
    if fault == "both_moved":
        for table in (blocks, retained):
            table[key], table[repeat] = table[repeat], table[key]
    elif fault == "reused_launch":
        r["launch"] = blocks[repeat]["launch"]
        retained[key] = receipt(plan, key, r)
    elif fault == "missing":
        del retained[key]
    elif fault == "bool_slot":
        retained["A", True] = retained.pop(key)
    elif fault == "omp":
        r["samples"][1]["omp"] = 1
    elif fault == "interop":
        for sample in r["samples"]:
            sample["interop"] = 4
    elif fault == "missing_sample":
        r["samples"].pop()
    elif fault == "input":
        r["prompt_hashes"].reverse()
    elif fault == "prompt":
        r["rows"][0]["prompt_sha256"] = "0" * 64
    elif fault == "reply":
        r["rows"][0]["output"] = None
    with pytest.raises(ValueError):
        compare(plan, blocks, retained)


def test_reordering_exports_preserves_original_invalid_answers(audit):
    plan, blocks, retained = audit
    for slot, r in blocks.items():
        r["rows"][0]["output"] = "private invalid reply"
        r["rows"][1]["output"] = None
        retained[slot] = receipt(plan, slot, r)
        r["rows"].reverse()
    result = compare(plan, blocks, retained)
    assert result["stable"] and "private" not in json.dumps(result)
    r = blocks["A", 1]
    r["rows"][-1]["output"] = None
    with pytest.raises(ValueError):
        compare(plan, blocks, retained)
    retained["A", 1] = receipt(plan, ("A", 1), r)
    result = compare(plan, blocks, retained)
    assert not result["stable"]
    assert result["one_vs_two"] is result["b_vs_a"] is None


@pytest.mark.parametrize("vary_by", ["none", "budget", "host", "repeat"])
def test_check_interop_across_individually_valid_blocks(audit, vary_by):
    plan, blocks, retained = audit
    for (host, block), record in blocks.items():
        varied = {
            "none": False,
            "budget": SCHEDULE[host][block - 1] == 2,
            "host": host == "B",
            "repeat": block > 2,
        }[vary_by]
        for sample in record["samples"]:
            sample["interop"] = 3 if varied else 4
        retained[host, block] = receipt(plan, (host, block), record)
    if vary_by == "none":
        assert compare(plan, blocks, retained)["stable"]
    else:
        with pytest.raises(ValueError, match="Inter-op"):
            compare(plan, blocks, retained)
