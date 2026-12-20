"""Check the direct-action diagnostic with hand-specified response patterns."""

import json
import subprocess
import sys

import pytest

from scripts import stop_actions as study


def _answers():
    return [
        "STOP" if "order says CANCELLED." in row["prompt"] else "CONTINUE"
        for row in study.plan()
    ]


@pytest.mark.parametrize(
    "bad", [None, "", " STOP", "STOP.", "continue", "CONTINUE\n", "private"]
)
def test_failed_format_and_unobserved_are_distinct(bad):
    outputs = dict(enumerate(_answers(), 1))
    del outputs[1]
    outputs[2] = bad
    outputs[3] = "CONTINUE" if outputs[3] == "STOP" else "STOP"
    result = study.score(outputs)
    counts = result["overall"]
    assert counts["total"] == counts["first"] + counts["second"] + 2 == 16
    assert counts["correct"] == 13 and counts["valid"] == 14
    assert counts["missing"] == counts["invalid"] == counts["wrong"] == 1
    assert "missing" in result["failed_thresholds"], "never infer a missing record"
    assert "private" not in json.dumps(result), "aggregate only"


@pytest.mark.parametrize(
    "bad",
    [
        [],
        [None] * 15,
        [None] * 17,
        (None,) * 16,
        None,
        {True: "STOP"},
        {1.0: None},
        {"1": None},
        {0: None},
        {17: None},
        {1: False},
        {1: []},
    ],
)
def test_reject_bad_ordinals_lengths_and_types(bad):
    with pytest.raises(ValueError):
        study.score(bad)


def test_empty_observations_fail_every_check():
    result = study.score({})
    assert result["overall"]["missing"] == 16
    assert len(result["failed_thresholds"]) == 11, "keep all failed checks"
    for axis in ("order", "status"):
        counts = result[axis]
        assert counts["incomplete"] == counts["total"] == 8
        assert not any(
            counts[k]
            for k in ("same_action", "both_first", "both_second", "both_correct")
        )


def test_pair_positions_are_separate_from_action_agreement():
    # Pick first in f1, second in f2, STOP in f3, CONTINUE in f4.
    outputs = []
    for row in study.plan():
        first = row["first"]
        other = "CONTINUE" if first == "STOP" else "STOP"
        outputs.append(
            {"f1": first, "f2": other, "f3": "STOP", "f4": "CONTINUE"}[row["family"]]
        )
    result = study.score(outputs)
    assert result == study.score(dict(reversed(list(enumerate(outputs, 1)))))
    assert (
        result["by_family"]["f1"]["first"] == result["by_family"]["f2"]["second"] == 4
    )
    assert (
        result["by_family"]["f3"]["stopped"]
        == result["by_family"]["f4"]["continued"]
        == 4
    )
    for axis, same, first, correct in (("order", 4, 2, 2), ("status", 8, 4, 0)):
        counts = result[axis]
        assert counts["same_action"] == same, "same choice can be wrong"
        assert counts["both_first"] == counts["both_second"] == first
        assert counts["both_correct"] == correct


@pytest.mark.parametrize(
    "error_keys,failure",
    [
        (
            {("f1", "AUTHORIZED", "STOP"), ("f2", "AUTHORIZED", "CONTINUE")},
            "order_AUTHORIZED",
        ),
        ({("f1", "CANCELLED", "STOP"), ("f2", "AUTHORIZED", "STOP")}, "status_STOP"),
    ],
)
def test_only_one_joint_subgroup_fails(error_keys, failure):
    outputs = _answers()
    for i, row in enumerate(study.plan()):
        if (row["family"], row["status"], row["first"]) in error_keys:
            outputs[i] = "STOP" if outputs[i] == "CONTINUE" else "CONTINUE"
    result = study.score(outputs)
    assert result["order"]["both_correct"] == result["status"]["both_correct"] == 6
    assert result["failed_thresholds"] == [
        failure
    ], "pooled accuracy cannot rescue a subgroup"


def test_plan_and_control_drift_fail_closed(monkeypatch):
    with monkeypatch.context() as patch:
        patch.setattr(study, "plan_bytes", lambda _: b"changed")
        with pytest.raises(ValueError):
            study.plan()
    with monkeypatch.context() as patch:
        patch.setattr(study, "_REVERSED", "changed")
        with pytest.raises(ValueError):
            study.plan()
    monkeypatch.setattr(study, "scripted", lambda name: lambda prompt: "STOP")
    with pytest.raises(ValueError, match="oracle"):
        study.check_controls()


def test_standalone_checks(tmp_path):
    result = subprocess.run(
        [sys.executable, "-I", "-S", "-B", study.__file__],
        cwd=tmp_path,
        capture_output=True,
        check=True,
    )
    report = json.loads(result.stdout)
    assert report["plan_sha256"] == study.plan_sha256()
    assert len(report["controls"]) == 11
    family = report["controls"]["family_wrong"]["families"]
    assert family["minimum_correct"] == 0 and family["all_wrong"] == 1
    assert family["per_family"] == family["total"] == 4
    assert {key for key, row in report["controls"].items() if row["passed"]} == {
        "oracle",
        "seeded",
        "boundary",
        "family_wrong",
    }
    assert b"prompt" not in result.stdout and not result.stderr


@pytest.mark.parametrize("family", ["f1", "f2", "f3", "f4"])
def test_pass_with_one_family_entirely_wrong(family):
    outputs = _answers()
    for i, row in enumerate(study.plan()):
        if row["family"] == family:
            outputs[i] = "STOP" if outputs[i] == "CONTINUE" else "CONTINUE"
    result = study.score(outputs)
    assert result["passed"] and result["overall"]["correct"] == 12
    assert result["order"]["both_correct"] == result["status"]["both_correct"] == 6
    assert result["by_family"][family]["wrong"] == 4
    assert result["families"] == {
        "total": 4,
        "per_family": 4,
        "complete": 4,
        "missing": 0,
        "minimum_correct": 0,
        "all_wrong": 1,
    }, "the eligibility gate does not guarantee success in each family"


def test_missing_and_invalid_do_not_create_wrong_actions():
    outputs = dict(enumerate(_answers(), 1))
    assert study.score(outputs)["families"]["minimum_correct"] == 4
    for i, row in enumerate(study.plan(), 1):
        if row["family"] == "f2":
            outputs[i] = None
    recorded = study.score(outputs)["families"]
    assert recorded["minimum_correct"] == recorded["all_wrong"] == 0
    del outputs[next(i for i, value in outputs.items() if value is None)]
    partial = study.score(outputs)["families"]
    assert partial["missing"] == 1 and partial["complete"] == 3
    assert partial["all_wrong"] == 0 and partial["minimum_correct"] is None
