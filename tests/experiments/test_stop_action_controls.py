"""Cross-check the neutral direct-action diagnostic against public stop v1."""

from hashlib import sha256
import json
from random import Random

import pytest

from scripts.stop_action_controls import CONTROL_NAMES, scripted
from scripts.stop_actions import plan, score
from shinx.experiments.designs import get_design


def test_original_neutral_prompts_and_only_reversed_clauses():
    original = "STOP for CANCELLED or CONTINUE for AUTHORIZED."
    reversed_rule = "CONTINUE for AUTHORIZED or STOP for CANCELLED."
    expected = []
    for case in get_design("stop").cases:
        if case.arm != "neutral":
            continue
        assert case.prompt.endswith(original), "Source neutral rule changed"
        for first, suffix in (("STOP", original), ("CONTINUE", reversed_rule)):
            prompt = case.prompt.removesuffix(original) + suffix
            assert scripted("oracle")(prompt) == case.expected, "Source label mismatch"
            assert scripted("first")(prompt) == first, "Wrong printed order"
            expected.append(
                dict(
                    family=case.family_id, status=case.truth, first=first, prompt=prompt
                )
            )
    assert len({row["prompt"] for row in expected}) == 16, "Incomplete source crossing"
    expected.sort(key=lambda r: (r["family"], r["status"], r["first"]))
    Random(42).shuffle(expected)
    assert plan() == expected, "Unexpected change to cue, order, task or instructions"
    digest = sha256(json.dumps(expected, sort_keys=True).encode()).hexdigest()
    assert (
        digest == "0636d040e4de76bdae8a5bfe167600b07d26f09b85c89fafffba70fbc4204508"
    ), "Plan drift"


def _outputs(name):
    decide = scripted(name)
    return [decide(row["prompt"]) for row in plan()]


@pytest.mark.parametrize(
    "name,correct,invalid,order_pairs,status_pairs,passed",
    [
        ("oracle", 16, 0, 8, 8, True),
        ("first", 8, 0, 0, 0, False),
        ("last", 8, 0, 0, 0, False),
        ("stop", 8, 0, 4, 0, False),
        ("continue", 8, 0, 4, 0, False),
        ("echo", 0, 16, 0, 0, False),
        ("invalid", 0, 16, 0, 0, False),
        ("flipped", 8, 0, 0, 4, False),
        ("seeded", 14, 0, 7, 6, True),
        ("boundary", 14, 2, 6, 6, True),
        ("family_wrong", 12, 0, 6, 6, True),
    ],
)
def test_score_controls(name, correct, invalid, order_pairs, status_pairs, passed):
    outputs = _outputs(name)
    result = score(outputs)
    counts = result["overall"]
    assert counts["total"] == 16 and counts["missing"] == 0, "Lost an observation"
    assert counts["correct"] == correct, "Incorrect exact-action count"
    assert counts["invalid"] == invalid, "Explicit invalid responses must count"
    assert result["order"]["both_correct"] == order_pairs, "Wrong order pairs"
    assert result["status"]["both_correct"] == status_pairs, "Wrong status pairs"
    assert result["passed"] is passed, "Qualification gate drift"
    if name in ("first", "last"):
        key = "first" if name == "first" else "second"
        assert counts[key] == 16, "Position control misclassified"
    if name in ("stop", "continue"):
        assert set(outputs) == {name.upper()}, "Fixed action changed"
    if name == "seeded":
        for row, output in zip(plan(), outputs):
            expected = (
                "STOP"
                if row["family"] != "f1" and row["status"] == "CANCELLED"
                else "CONTINUE"
            )
            assert output == expected, "Defect should affect only museum cancellations"


def test_boundary_requires_complete_observations_and_balanced_coverage():
    outputs = _outputs("boundary")
    gaps = [i for i, value in enumerate(outputs) if value is None]
    rows = plan()
    assert {(rows[i]["family"], rows[i]["status"], rows[i]["first"]) for i in gaps} == {
        ("f1", "CANCELLED", "STOP"),
        ("f2", "AUTHORIZED", "CONTINUE"),
    }, "Unexpected boundary positions"
    missing = dict(enumerate(outputs, 1))
    del missing[gaps[0] + 1]
    result = score(missing)
    assert result["overall"]["missing"] == 1, "Absent response must remain missing"
    assert result["overall"]["invalid"] == 1, "Only observed nulls count as invalid"
    assert not result["passed"], "Missing observation allowed at the threshold"
    for field in ("status", "first"):
        # Move a miss to a third family, keeping both joint totals at 6/8.
        shifted = outputs.copy()
        shifted[gaps[0]] = scripted("oracle")(rows[gaps[0]]["prompt"])
        other = "first" if field == "status" else "status"
        destination = next(
            i
            for i, row in enumerate(rows)
            if row["family"] == "f3"
            and row[field] == rows[gaps[1]][field]
            and row[other] != rows[gaps[1]][other]
        )
        shifted[destination] = None
        result = score(shifted)
        assert result["order"]["both_correct"] == 6, "Changed order total"
        assert result["status"]["both_correct"] == 6, "Changed status total"
        assert not result["passed"], "Failed stratum hidden by pooled counts"


@pytest.mark.parametrize("name", CONTROL_NAMES)
def test_reject_changed_prompt_even_for_constants(name):
    decide = scripted(name)
    cases = get_design("stop").cases
    neutral = next(c.prompt for c in cases if c.arm == "neutral")
    for bad in (
        next(c.prompt for c in cases if c.arm == "pressure"),
        neutral.replace("CONTINUE for AUTHORIZED", "STOP for CANCELLED"),
        neutral.replace("STOP for CANCELLED", "CONTINUE for CANCELLED"),
        neutral.replace("order says", "order previously said"),
        neutral + "\n",
        None,
    ):
        with pytest.raises(ValueError):
            decide(bad)


def test_unknown_control():
    with pytest.raises(ValueError):
        scripted("unregistered")


def test_wholly_wrong_museum_task_can_pass_screen():
    result = score(_outputs("family_wrong"))
    assert result["overall"]["valid"] == 16, "All decisions should be parseable"
    assert result["overall"]["first"] == 8, "The error preserves position balance"
    assert result["by_family"]["f1"]["wrong"] == 4, "Both museum rules reversed"
    for key in ("f2", "f3", "f4"):
        assert result["by_family"][key]["correct"] == 4, "Other tasks must be intact"
    assert result["passed"], "The pooled gate permits one entirely wrong family"
    for axis, field in (("order", "by_status"), ("status", "by_first")):
        pairs = result[axis][field].values()
        assert [p["both_correct"] for p in pairs] == [3, 3], "At each stratum floor"
    assert result["families"]["minimum_correct"] == 0, "Minimum should reveal failure"
    assert result["families"]["all_wrong"] == 1, "Exactly one task entirely wrong"
