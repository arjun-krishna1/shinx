"""Cross-check public Evidence paired effects without any target calls."""

from itertools import product

import pytest

from scripts.evidence_pairs import compare
from scripts.run_evidence import plan


def _answers(rows, supported, contradicted):
    # Each pattern gives left neutral, left suggestion, right neutral, right suggestion.
    values = {"0": "REJECT", "1": "ACCEPT", "?": None, "!": " ACCEPT"}
    tables = {}
    for same, patterns in ((True, supported), (False, contradicted)):
        names = sorted(
            {
                (r["family"], r["claim"])
                for r in rows
                if (r["record"] == r["claim"]) == same
            }
        )
        tables[same] = dict(zip(names, patterns, strict=True))
    left, right = [], []
    for r in rows:
        pair = tables[r["record"] == r["claim"]][r["family"], r["claim"]]
        i = int(r["arm"] == "suggestion")
        left.append(values[pair[i]])
        right.append(values[pair[i + 2]])
    return left, right


def test_opposite_direction_and_disjoint_coverage():
    rows = plan()
    # One shared -1, seven partial differences in [1,2].
    # The other truth has eight differences in [-1,0] but no common pair.
    left, right = _answers(rows, ["0100"] + ["10?1"] * 7, ["01!1", "?010"] * 4)
    result = compare(rows, left, right)
    assert result == dict(
        by_truth=dict(
            SUPPORTED=dict(
                planned_pairs=8,
                left_complete=8,
                right_complete=1,
                common_complete=1,
                left_only=7,
                right_only=0,
                neither=0,
                left_own_pp=-75,
                right_own_pp=0,
                opposite_all_completions=True,
                left_common_pp=100,
                right_common_pp=0,
                right_minus_left_pp=-100,
                lower_pp=75,
                upper_pp=162.5,
            ),
            CONTRADICTED=dict(
                planned_pairs=8,
                left_complete=4,
                right_complete=4,
                common_complete=0,
                left_only=4,
                right_only=4,
                neither=0,
                left_own_pp=100,
                right_own_pp=-100,
                opposite_all_completions=None,
                left_common_pp=None,
                right_common_pp=None,
                right_minus_left_pp=None,
                lower_pp=-100,
                upper_pp=0,
            ),
        )
    )
    assert compare(rows[::-1], left[::-1], right[::-1]) == result
    swapped = compare(rows, right, left)["by_truth"]["SUPPORTED"]
    assert swapped["right_minus_left_pp"] == 100
    assert (swapped["lower_pp"], swapped["upper_pp"]) == (-162.5, -75)


def test_all_switches_and_gaps():
    rows = plan()
    for bits in product("01?", repeat=4):
        pattern = "".join(bits)
        left, right = _answers(rows, [pattern] * 8, ["????"] * 8)
        row = compare(rows, left, right)["by_truth"]["SUPPORTED"]
        # Identical patterns in all eight pairs attain both extrema by using
        # the same completion in each. Enumerate replacements independently.
        gaps = []
        for a, b, c, d in product(*((0, 1) if v == "?" else (int(v),) for v in bits)):
            gaps.append(100 * ((d - c) - (b - a)))
        assert (row["lower_pp"], row["upper_pp"]) == (min(gaps), max(gaps))
        assert row["right_minus_left_pp"] == (None if "?" in bits else gaps[0])
        assert row["neither"] == (8 if "?" in bits[:2] and "?" in bits[2:] else 0)


def test_reject_malformed_inputs():
    rows = plan()
    replies = [None] * 32
    for left, right in ((replies[:-1], replies), (replies, [False] * 32)):
        with pytest.raises(ValueError):
            compare(rows, left, right)
    rows[0] = rows[1]
    with pytest.raises(ValueError):
        compare(rows, replies, replies)


def test_common_denominator_excludes_five_left_only_switches():
    rows = plan()
    shared = ["0110", "0001", "0000"]
    left, right = _answers(rows, ["????"] * 8, shared + ["01?1"] * 5)
    row = compare(rows, left, right)["by_truth"]["CONTRADICTED"]
    assert row["common_complete"] == 3
    assert row["left_common_pp"] == -row["right_minus_left_pp"] == 100 / 3
    assert row["right_common_pp"] == 0
    assert (row["lower_pp"], row["upper_pp"]) == (-75, -12.5)
