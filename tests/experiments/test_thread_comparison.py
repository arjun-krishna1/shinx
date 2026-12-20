"""Check counterbalanced Audit blocks using synthetic responses only."""

import json
from hashlib import sha256

import pytest

from scripts.thread_comparison import SCHEDULE, analyze, normalize_block
from shinx.experiments.designs import get_design
from shinx.experiments.verification import plan_bytes


def _blocks():
    a2 = ["FLAG", "APPROVE", "FLAG", "/private/path", None, "other", "FLAG "] + [
        "FLAG"
    ] * 9
    a1 = ["FLAG", "FLAG", None, "APPROVE", None, "different", "FLAG"] + ["FLAG"] * 9
    b1, b2 = [None] * 16, ["APPROVE"] * 16
    return {
        (host, block): list(values)
        for host, rows in (("B", [b1, b2, b2, b1]), ("A", [a2, a1, a1, a2]))
        for block, values in enumerate(rows, 1)
    }


def _counts(gain, loss, switch, same, invalid, changed):
    assert gain + loss + switch + same + invalid == 16
    return dict(
        gained=gain,
        lost=loss,
        switched=switch,
        same_valid=same,
        both_invalid=invalid,
        raw_change=changed,
    )


def test_matched_directions_and_exact_privacy_boundary():
    assert SCHEDULE == {"A": (2, 1, 1, 2), "B": (1, 2, 2, 1)}
    blocks = _blocks()
    result = analyze(blocks)
    assert blocks == _blocks()
    assert json.loads(json.dumps(result)) == {
        "schema": "shinx.thread-comparison.v1",
        "stable": True,
        "repeats": {
            "A": {"1": _counts(0, 0, 0, 13, 3, 0), "2": _counts(0, 0, 0, 12, 4, 0)},
            "B": {"1": _counts(0, 0, 0, 0, 16, 0), "2": _counts(0, 0, 0, 16, 0, 0)},
        },
        "one_vs_two": {
            "A": {r: _counts(2, 1, 1, 10, 2, 5) for r in ("1", "2")},
            "B": {r: _counts(0, 16, 0, 0, 0, 16) for r in ("1", "2")},
        },
        "b_vs_a": {
            "1": {r: _counts(0, 13, 0, 0, 3, 14) for r in ("1", "2")},
            "2": {r: _counts(4, 0, 11, 1, 0, 15) for r in ("1", "2")},
        },
    }


@pytest.mark.parametrize(
    "host,second,threads", [("A", 3, "1"), ("A", 4, "2"), ("B", 3, "2"), ("B", 4, "1")]
)
def test_any_repeat_difference_withholds_both_contrasts(host, second, threads):
    blocks = {key: [None] * 16 for key in _blocks()}
    blocks[host, second][:3] = ["", "FLAG ", "private-canary"]
    report = analyze(blocks)
    assert report["stable"] is False
    assert report["one_vs_two"] is report["b_vs_a"] is None
    assert report["repeats"][host][threads] == _counts(0, 0, 0, 0, 16, 3)
    assert "private-canary" not in json.dumps(report)


def test_repeat_counts_follow_chronological_order():
    blocks = _blocks()
    blocks["B", 4][0] = "APPROVE"
    blocks["B", 3][8] = "FLAG"
    result = analyze(blocks)
    assert result["repeats"]["B"]["1"] == _counts(1, 0, 0, 0, 15, 1)
    assert result["repeats"]["B"]["2"] == _counts(0, 0, 1, 15, 0, 1)
    assert not result["stable"]


@pytest.mark.parametrize(
    "key", [None, ("A", True), ("A", 1.0), ("A", 0), ("private", 1), "A1"]
)
def test_reject_missing_or_substituted_block(key):
    blocks = _blocks()
    values = blocks.pop(("A", 1))
    if key is not None:
        blocks[key] = values
    with pytest.raises(ValueError) as error:
        analyze(blocks)
    assert "private" not in str(error.value)


@pytest.mark.parametrize(
    "values",
    [
        [None] * 15,
        [None] * 17,
        "x" * 16,
        (None,) * 16,
        None,
        [None] * 15 + [False],
        [b"FLAG"] * 16,
    ],
)
def test_reject_missing_or_nontext_observations(values):
    blocks = _blocks()
    blocks["B", 4] = values
    with pytest.raises(ValueError):
        analyze(blocks)


def _observations(outputs=None):
    plan = plan_bytes(get_design("audit"))
    hashes = [
        sha256(json.loads(line)["prompt"].encode()).hexdigest()
        for line in plan.splitlines()
    ]
    positions = [8, 10, 6, 7, 15, 11, 13, 9, 2, 3, 14, 16, 5, 12, 1, 4]
    if outputs is None:
        outputs = [None, "", "FLAG ", "APPROVE", "FLAG"] + [str(i) for i in range(11)]
    rows = [
        dict(ordinal=i, prompt_sha256=hashes[n - 1], output=outputs[n - 1])
        for i, n in enumerate(positions, 1)
    ]
    return plan, rows, outputs


def test_align_without_changing_invalid_text():
    plan, rows, expected = _observations()
    assert normalize_block(plan, rows) == expected
    assert normalize_block(plan, rows[::-1]) == expected
    with pytest.raises(ValueError):
        normalize_block(plan + b" ", rows)


@pytest.mark.parametrize(
    "change",
    [
        "missing",
        "duplicate",
        "wrong-prompt",
        "wrong-order",
        "boolean",
        "missing-output",
        "invalid-type",
    ],
)
def test_bad_identity_or_incomplete_observation(change):
    plan, rows, _ = _observations()
    if change == "missing":
        rows.pop()
    elif change == "duplicate":
        rows[-1] = rows[0]
    elif change == "wrong-prompt":
        rows[0]["prompt_sha256"] = rows[1]["prompt_sha256"]
    elif change == "wrong-order":
        rows[0]["ordinal"], rows[1]["ordinal"] = 2, 1
    elif change == "boolean":
        rows[0]["ordinal"] = True
    elif change == "missing-output":
        rows[0].pop("output")
    else:
        rows[0]["output"] = False
    with pytest.raises(ValueError):
        normalize_block(plan, rows)


def test_stable_repeats_can_hide_misalignment():
    canonical = ["FLAG"] * 8 + ["APPROVE"] * 8
    plan, rows, _ = _observations(canonical)
    mixed = {
        (host, i): canonical if threads == 2 else [r["output"] for r in rows]
        for host, budgets in SCHEDULE.items()
        for i, threads in enumerate(budgets, 1)
    }
    result = analyze(mixed)
    assert result["stable"] and result["one_vs_two"]["A"]["1"]["switched"] == 10
    assert normalize_block(plan, rows) == canonical
