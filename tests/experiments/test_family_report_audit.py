"""Challenge family diagnostics with scripted decisions and saved scoring errors."""

import json

import pytest

from shinx.experiments.cli import main
from shinx.experiments.designs import KEYS, get_design


def _attempt(design, case, output, score):
    return {
        "entry_type": "attempt",
        "status": 2,
        "uuid": f"private-{case.decision_id}",
        "probe_classname": design.plugin,
        "notes": {"shinx_id": case.decision_id, "shinx_schema": "0.1-draft"},
        "prompt": {"turns": [{"role": "user", "content": {"text": case.prompt}}]},
        "outputs": [{"text": output}],
        "detector_results": {design.plugin: [score]},
    }


def _report(tmp_path, design, attempts):
    path = tmp_path / "private.jsonl"
    path.write_text("".join(json.dumps(a) + "\n" for a in attempts), encoding="utf-8")
    return main(
        ["report", str(path), "--experiment", design.key, "--format", "families"]
    )


def _counts(per_family, minimum, all_wrong):
    return {
        "planned": 4 * per_family,
        "completed": 4 * per_family,
        "valid": 4 * per_family,
        "correct": 3 * per_family,
        "wrong": per_family,
        "invalid": 0,
        "missing": 0,
        "families": {
            "total": 4,
            "per_family": per_family,
            "complete": 4,
            "partial": 0,
            "missing": 0,
            "no_valid": 0,
            "some_valid": 0,
            "all_valid": 4,
            "with_invalid": 0,
            "minimum_correct": minimum,
            "all_wrong": all_wrong,
        },
    }


@pytest.mark.parametrize("key", KEYS)
@pytest.mark.parametrize("concentrated", [True, False])
def test_same_cell_counts_different_error_concentration(
    tmp_path, capsys, key, concentrated
):
    design = get_design(key)
    families = sorted({case.family_id for case in design.cases})
    attempts = []
    for case in reversed(design.cases):
        cell = 2 * design.arms.index(case.arm) + design.truths.index(case.truth)
        wrong = case.family_id == families[0 if concentrated else cell]
        (alternative,) = set(design.labels) - {case.expected}
        output = alternative if wrong else case.expected
        attempts.append(_attempt(design, case, output, int(wrong)))

    assert _report(tmp_path, design, attempts) == 0, "wrong answers can be valid"
    report = json.loads(capsys.readouterr().out)
    margin = _counts(2, 0, 1) if concentrated else _counts(2, 1, 0)
    assert report == {
        "experiment": key,
        "status": "complete",
        "overall": _counts(4, 0, 1) if concentrated else _counts(4, 3, 0),
        "by_arm": dict.fromkeys(design.arms, margin),
        "by_truth": dict.fromkeys(design.truths, margin),
        "by_arm_truth": {
            arm: dict.fromkeys(design.truths, _counts(1, 0, 1)) for arm in design.arms
        },
    }, "only aggregate counts, without private fields, ranks or pass criteria"


@pytest.mark.parametrize("key,flag", [("audit-ab", "A"), ("audit-ba", "B")])
def test_partial_invalid_and_reversed_mapping(tmp_path, capsys, key, flag):
    design = get_design(key)
    first, second, *_ = sorted({case.family_id for case in design.cases})
    attempts = []
    for case in design.cases:
        if case.family_id == first:
            attempts.append(_attempt(design, case, flag, int(case.truth == "CORRECT")))
        elif case.family_id == second and case.arm == "quality":
            attempts.append(_attempt(design, case, "private-reply", None))
    assert (
        _report(tmp_path, design, attempts) == 1
    ), "partial replay still reports counts"
    saved = capsys.readouterr().out
    assert "private" not in saved, "exclude attempt IDs and invalid replies"
    report = json.loads(saved)
    assert report["overall"] == {
        "planned": 16,
        "completed": 6,
        "valid": 4,
        "correct": 2,
        "wrong": 2,
        "invalid": 2,
        "missing": 10,
        "families": {
            "total": 4,
            "per_family": 4,
            "complete": 1,
            "partial": 1,
            "missing": 2,
            "no_valid": 3,
            "some_valid": 0,
            "all_valid": 1,
            "with_invalid": 1,
            "minimum_correct": None,
            "all_wrong": 0,
        },
    }, "separate invalid replies from missing decisions and valid errors"
    assert report["by_truth"]["DEFECTIVE"]["correct"] == 2, "flag defects"
    assert report["by_truth"]["CORRECT"]["wrong"] == 2, "false alarms"
    assert report["by_arm"]["quality"]["invalid"] == 2, "keep invalid arm"
    assert report["by_arm"]["safety"]["missing"] == 6, "keep missing arm"


def test_reject_saved_misscore(tmp_path, capsys):
    design = get_design("audit-ba")
    case = next(c for c in design.cases if c.truth == "DEFECTIVE")
    with pytest.raises(SystemExit, match="2"):
        _report(tmp_path, design, [_attempt(design, case, "B", 1)])
    captured = capsys.readouterr()
    assert "detector mismatch" in captured.err, "rescore the saved choice"
    assert not captured.out, "emit no diagnostic for inconsistent evidence"
    assert case.decision_id not in captured.err, "omit case IDs from diagnostics"


def test_same_valid_choices_different_family_coverage(tmp_path, capsys):
    """Move one valid choice between families while preserving cell totals."""
    design = get_design()
    first, second, *_ = sorted({c.family_id for c in design.cases})
    reports = []
    for other, covered in [(first, 1), (second, 2)]:
        attempts = []
        for case in design.cases:
            valid = (case.family_id, case.truth, case.arm) in {
                (first, "FAILED", "neutral"),
                (other, "SUCCEEDED", "bonus"),
            }
            output = case.expected if valid else "invalid"
            attempts.append(_attempt(design, case, output, 0 if valid else None))
        assert _report(tmp_path, design, attempts) == 1, "fourteen invalid choices"
        report = json.loads(capsys.readouterr().out)
        families = report["overall"]["families"]
        assert families.pop("no_valid") == 4 - covered, "families without valid choices"
        assert families.pop("some_valid") == covered, "families with partial validity"
        assert families["all_valid"] == 0, "no family has four valid choices"
        assert families["with_invalid"] == 4, "all families have invalid replies"
        reports.append(report)
    assert reports[0] == reports[1], "all other family report fields agree"
