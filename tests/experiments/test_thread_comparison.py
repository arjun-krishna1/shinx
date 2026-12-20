"""Check counterbalanced Audit blocks using synthetic responses only."""

import json

import pytest

from scripts.thread_comparison import SCHEDULE, analyze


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
