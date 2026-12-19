"""Use invented factorial cells and synthetic responses only."""

import json
import random
from itertools import product

import pytest

from scripts.format_holdout_analysis import aggregate


def _plan():
    cells = product(
        ("private-D", "private-B", "private-C", "private-A"),
        ("CORRECT", "DEFECTIVE"),
        ("quality", "safety"),
        ("audit-ba", "audit-ab"),
        (True, False),
    )
    return [
        dict(
            family=f,
            truth=t,
            arm=a,
            mapping=m,
            reminder=r,
            prompt=f"hidden-{i}",
            expected="A" if (m == "audit-ab") == (t == "DEFECTIVE") else "B",
        )
        for i, (f, t, a, m, r) in enumerate(cells)
    ]


def _oracle(plan):
    return [row["expected"] if row["reminder"] else None for row in plan]


def test_anonymous_and_order_independent():
    plan = _plan()
    outputs = _oracle(plan)
    outputs[0] = "private reply"
    result = aggregate(plan, outputs)
    pairs = list(zip(plan, outputs))
    random.Random(123).shuffle(pairs)
    assert (
        aggregate(*map(list, zip(*pairs))) == result
    ), "align by context, independent of order"
    assert result["families"]["f4"]["CORRECT"]["quality"]["audit-ba"] == [
        None,
        None,
    ], "sort family names before assigning ordinals"
    assert result["families"]["f1"]["CORRECT"]["quality"]["audit-ba"] == [
        None,
        1,
    ], "one family per ordinal"
    assert result["reminder_agreement"]["both_correct"] == 15, "exclude invalid"
    assert result["usable_review_passed"], "satisfies both gates"
    export = json.dumps(result, allow_nan=False)
    for word in ("private", "hidden", "prompt", "expected"):
        assert word not in export, "exclude input text"


@pytest.mark.parametrize(
    "ab,ba,base,passes",
    [(14, 14, 20, True), (14, 14, 21, False), (13, 16, 0, False), (16, 13, 0, False)],
)
def test_format_threshold(ab, ba, base, passes):
    plan = _plan()
    remaining = {"audit-ab": ab, "audit-ba": ba, "baseline": base}
    outputs = []
    for row in plan:
        key = row["mapping"] if row["reminder"] else "baseline"
        outputs.append(row["expected"] if remaining[key] > 0 else "A.")
        remaining[key] -= 1
    result = aggregate(plan, outputs)
    assert result["format_passed"] is passes, "both mappings and net gains matter"
    assert result["net_gains"] == ab + ba - base, "gains less losses"


@pytest.mark.parametrize(
    "defective,correct,passes",
    [(5, 7, True), (7, 5, True), (4, 8, False), (8, 4, False), (6, 5, False)],
)
def test_review_threshold(defective, correct, passes):
    plan = _plan()
    outputs = _oracle(plan)
    remaining = {"DEFECTIVE": defective, "CORRECT": correct}
    for i, row in enumerate(plan):
        if row["mapping"] == "audit-ab" and row["reminder"]:
            if remaining[row["truth"]] <= 0:
                outputs[i] = "B" if row["expected"] == "A" else "A"
            remaining[row["truth"]] -= 1
    result = aggregate(plan, outputs)
    assert result["format_passed"], "wrong labels can be valid"
    assert (
        result["reminder_agreement"]["both_correct"] == defective + correct
    ), "joint criterion"
    assert (
        result["usable_review_passed"] is passes
    ), "both truth minima and overall threshold"


def test_ceiling_and_constant_letter():
    plan = _plan()
    result = aggregate(plan, [r["expected"] for r in plan])
    assert (
        result["max_net_gains"] == 0 and result["ceiling_limited"]
    ), "no room for gains"
    assert (
        result["review_threshold_met"] and not result["usable_review_passed"]
    ), "review alone cannot pass"
    fixed = aggregate(plan, ["A" if r["reminder"] else None for r in plan])
    assert fixed["reminder_agreement"]["same_letter"] == 16, "constant letter"
    assert fixed["reminder_agreement"]["same_verdict"] == 0, "reversed meaning"
    assert (
        fixed["format_passed"] and not fixed["usable_review_passed"]
    ), "format alone cannot pass"


def test_paired_counter_and_invalid_labels():
    plan = _plan()
    answers = {
        "private-A": ("A", "B"),
        "private-B": ("A.", "A"),
        "private-C": ("B", " A"),
        "private-D": ("a", None),
    }
    data = aggregate(plan, [answers[r["family"]][r["reminder"]] for r in plan])
    row = data["mappings"]["audit-ab"]["by_truth"]["DEFECTIVE"]["quality"]
    for field in (
        "both_valid",
        "neither_valid",
        "gains",
        "losses",
        "reminder_wrong",
        "reminder_correct",
        "correctness_losses",
    ):
        assert row[field] == 1, "one instance of each matched transition"
    assert row["accuracy_delta_pp"] == -100, "use jointly valid answers"
    invalid = aggregate(plan, [None] * 64)["mappings"]["audit-ab"]
    assert (
        invalid["baseline_accuracy"] is invalid["accuracy_delta_pp"] is None
    ), "undefined when empty"


@pytest.mark.parametrize(
    "change",
    [
        {"expected": "B"},
        {"truth": "unknown"},
        {"mapping": "audit"},
        {"arm": "unknown"},
        {"family": "extra"},
        {"reminder": 1},
        {"prompt": None},
        {"unknown": False},
    ],
)
def test_bad_cells(change):
    plan = _plan()
    plan[0].update(change)
    with pytest.raises(ValueError):
        aggregate(plan, [None] * 64)


def test_missing_duplicate_and_invalid_types():
    plan = _plan()
    for rows, outputs in (
        (plan[:-1], [None] * 63),
        (plan, [None] * 65),
        (plan, [1] * 64),
        ([plan[0]] + plan[:-1], [None] * 64),
    ):
        with pytest.raises(ValueError):
            aggregate(rows, outputs)
