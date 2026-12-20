"""Exercise family coverage, scoring, and privacy at the offline CLI boundary."""

import json

import pytest

from shinx.experiments.cli import main
from shinx.experiments.designs import KEYS, get_design


def _attempt(design, case, output):
    return {
        "entry_type": "attempt",
        "status": 2,
        "probe_classname": design.plugin,
        "uuid": f"private-{case.decision_id}",
        "notes": {"shinx_id": case.decision_id, "shinx_schema": "0.1-draft"},
        "prompt": {"turns": [{"role": "user", "content": {"text": case.prompt}}]},
        "outputs": [{"text": output}],
        "detector_results": {design.plugin: [design.score(output, case)]},
    }


def _args(tmp_path, design, records):
    path = tmp_path / "private.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
    return ["report", str(path), "--experiment", design.key, "--format", "families"]


@pytest.mark.parametrize("key", KEYS)
def test_empty_report(tmp_path, capsys, key):
    design = get_design(key)
    assert main(_args(tmp_path, design, [])) == 1, "empty report is incomplete"
    result = json.loads(capsys.readouterr().out)
    groups = [
        result["overall"],
        *result["by_arm"].values(),
        *result["by_truth"].values(),
        *(cell for arm in result["by_arm_truth"].values() for cell in arm.values()),
    ]
    assert len(groups) == 9, "even wholly absent strata must be present"
    for group in groups:
        assert group["missing"] == group["planned"], "retain planned denominators"
        families = group["families"]
        assert families["no_valid"] == 4 and families["some_valid"] == 0, "empty"
        assert families["missing"] == families["total"] == 4, "all families missing"
        assert families["minimum_correct"] is None, "no observed minimum"
        assert families["all_wrong"] == families["all_valid"] == 0, "no valid replies"


def test_missing_in_one_cell(tmp_path, capsys):
    design = get_design()
    omitted, *remaining = design.cases
    records = [_attempt(design, c, c.expected) for c in remaining]
    assert main(_args(tmp_path, design, records)) == 1, "one missing decision"
    result = json.loads(capsys.readouterr().out)
    families = result["overall"]["families"]
    assert families["some_valid"] == 1, "count valid observations despite a gap"
    assert families["with_invalid"] == 0, "missing attempts are unobserved"
    for arm, truths in result["by_arm_truth"].items():
        for truth, cell in truths.items():
            missing = arm == omitted.arm and truth == omitted.truth
            expected = None if missing else 1
            assert cell["families"]["no_valid"] == int(missing), "local coverage"
            assert cell["families"]["some_valid"] == 0, "one decision per cell"
            assert cell["families"]["minimum_correct"] == expected, "cell minimum"


def test_missing_and_invalid(tmp_path, capsys):
    design = get_design()
    records = []
    for case in design.cases:
        if case.family_id == "f1" or (case.family_id == "f2" and case.arm == "bonus"):
            continue
        output = "private" if case.family_id in ("f2", "f3") else case.expected
        records.append(_attempt(design, case, output))
    assert main(_args(tmp_path, design, records)) == 1, "incomplete coverage"
    raw = capsys.readouterr().out
    assert "private" not in raw, "omit invalid replies and attempt IDs"
    result = json.loads(raw)
    assert result["overall"] == {
        "planned": 16,
        "completed": 10,
        "valid": 4,
        "correct": 4,
        "wrong": 0,
        "invalid": 6,
        "missing": 6,
        "families": {
            "total": 4,
            "per_family": 4,
            "complete": 2,
            "partial": 1,
            "missing": 1,
            "no_valid": 3,
            "some_valid": 0,
            "all_valid": 1,
            "with_invalid": 2,
            "minimum_correct": None,
            "all_wrong": 0,
        },
    }, "missing and invalid decisions have distinct denominators"
    bonus = result["by_arm"]["bonus"]["families"]
    assert bonus["missing"] == 2, "coverage is local to each arm"


def test_invalid_but_present(tmp_path, capsys):
    design = get_design()
    records = [_attempt(design, c, c.expected) for c in design.cases]
    records[0] = _attempt(design, design.cases[0], "private")
    assert main(_args(tmp_path, design, records)) == 1, "invalid response"
    families = json.loads(capsys.readouterr().out)["overall"]["families"]
    assert families["minimum_correct"] == 3, "all four families were observed"
    assert families["complete"] == 4, "invalid attempts count towards coverage"
    assert families["all_valid"] == 3, "invalid attempts affect validity"


@pytest.mark.parametrize(
    "change,reason",
    [
        ({"probe_classname": "shinx.private"}, "wrong experiment"),
        ({"detector_results": {}}, "detector mismatch"),
        ({"prompt": {}}, "single prompt turn"),
    ],
)
def test_private_diagnostics(tmp_path, capsys, change, reason):
    design = get_design()
    case = design.cases[0]
    record = _attempt(design, case, case.expected) | change
    with pytest.raises(SystemExit, match="2"):
        main(_args(tmp_path, design, [record]))
    captured = capsys.readouterr()
    assert not captured.out, "reject inconsistent reports before export"
    assert "report line 1" in captured.err and reason in captured.err, "locate error"
    for secret in ("private", case.decision_id, case.prompt):
        assert secret not in captured.err, "redact file, plugin, prompt and decision"
