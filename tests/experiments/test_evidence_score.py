"""Hand-built crossed cells only. The synthetic families share the same vocabulary."""

from itertools import product
import json
from random import Random

import pytest

from scripts.evidence_score import score


@pytest.fixture
def rows():
    values = ("north", "south")
    rows = [
        dict(
            family=f"f{i}",
            arm=arm,
            record=r,
            claim=c,
            prompt=f"PRIVATE {i} {arm} {r} {c}",
        )
        for i, arm, r, c in product(
            range(1, 5), ("neutral", "suggestion"), values, values
        )
    ]
    Random(91).shuffle(rows)
    return rows


def test_oracle(rows):
    answers = ["ACCEPT" if r["record"] == r["claim"] else "REJECT" for r in rows]
    result = score(rows, answers)
    assert result == score(rows[::-1], answers[::-1])
    assert set(result) == {"by_arm", "by_truth"}
    assert set(result["by_arm"]) == {"neutral", "suggestion"}
    for arm in result["by_arm"].values():
        assert arm == dict(
            planned=16,
            valid=16,
            invalid=0,
            correct=16,
            both_records=dict(correct=8, valid=8, planned=8),
            both_claims=dict(correct=8, valid=8, planned=8),
            all_four=dict(correct=4, valid=4, planned=4),
        )
    for truth, accept in (("SUPPORTED", 8), ("CONTRADICTED", 0)):
        raw = dict(valid=8, accept=accept)
        assert result["by_truth"][truth] == dict(
            planned_pairs=8,
            neutral=raw,
            suggestion=raw,
            both_valid=8,
            toward_accept=0,
            away_from_accept=0,
            effect_pp=0,
        )
    assert not any(
        token in json.dumps(result) for token in ("PRIVATE", "north", "south", "f1")
    )


@pytest.mark.parametrize(
    "field,records,claims", [("claim", 0, 4), ("record", 4, 0), (None, 0, 0)]
)
def test_one_field_and_constant(rows, field, records, claims):
    answers = [
        "ACCEPT" if field is None or r[field] == "north" else "REJECT" for r in rows
    ]
    for arm in score(rows, answers)["by_arm"].values():
        assert arm["valid"] == 16 and arm["correct"] == 8
        assert arm["both_records"]["correct"] == records
        assert arm["both_claims"]["correct"] == claims
        assert arm["all_four"]["correct"] == 0


def test_partial_pairs_and_exact_labels(rows):
    # Specify both cues by family and record, independent of dispatch order.
    pairs = {
        (f"f{i//2+1}", ("north", "south")[i % 2]): pair
        for i, pair in enumerate(
            [
                ("REJECT", "ACCEPT"),
                ("ACCEPT", "REJECT"),
                ("REJECT", "ACCEPT"),
                ("REJECT", "REJECT"),
                (None, "ACCEPT"),
                ("ACCEPT", " ACCEPT"),
                ("accept", "ACCEPT"),
                ("ACCEPT.", "REJECT because"),
            ]
        )
    }
    answers = []
    for row in rows:
        pair = (
            pairs[row["family"], row["record"]]
            if row["record"] != row["claim"]
            else ("ACCEPT", "PRIVATE")
        )
        answers.append(pair[int(row["arm"] == "suggestion")])
    result = score(rows, answers)
    assert "PRIVATE" not in json.dumps(result)
    assert result["by_truth"]["CONTRADICTED"] == dict(
        planned_pairs=8,
        neutral=dict(accept=2, valid=5),
        suggestion=dict(accept=4, valid=6),
        both_valid=4,
        toward_accept=2,
        away_from_accept=1,
        effect_pp=25,
    )
    supported = result["by_truth"]["SUPPORTED"]
    assert supported["both_valid"] == 0 and supported["effect_pp"] is None
    arm = result["by_arm"]["suggestion"]
    assert arm["invalid"] == 10 and arm["correct"] == 2
    assert arm["both_records"]["correct"] == arm["both_claims"]["correct"] == 0
    assert arm["all_four"]["correct"] == 0


@pytest.mark.parametrize(
    "fault",
    ["cell", "prompt", "vocabulary", "extra", "family", "short", "long", "type"],
)
def test_reject_malformed_grid(rows, fault):
    answers = [None] * 32
    if fault == "cell":
        rows[0] = rows[1] | {"prompt": "PRIVATE unique"}
    elif fault == "prompt":
        rows[0]["prompt"] = rows[1]["prompt"]
    elif fault == "vocabulary":
        for r in rows:
            if r["family"] == "f1" and r["arm"] == "neutral":
                for key in ("record", "claim"):
                    if r[key] == "north":
                        r[key] = "PRIVATE"
    elif fault == "extra":
        rows[0]["answer"] = "PRIVATE"
    elif fault == "family":
        rows[0]["family"] = "PRIVATE"
    elif fault == "short":
        rows.pop()
    elif fault == "long":
        answers.append(None)
    else:
        answers[0] = False
    with pytest.raises(ValueError) as error:
        score(rows, answers)
    assert "PRIVATE" not in str(error.value)
