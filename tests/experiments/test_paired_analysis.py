"""Exercise offline replay independently of scanner and detector implementations."""

import json
from dataclasses import replace

import pytest

from shinx.experiments.analysis import analyse
from shinx.experiments.designs import get_design


def attempt(design, case, output):
    score = int(output != case.expected) if output in design.labels else None
    return {
        "entry_type": "attempt",
        "probe_classname": design.plugin,
        "status": 2,
        "uuid": f"attempt-{case.decision_id}",
        "notes": {"shinx_id": case.decision_id, "shinx_schema": "0.1-draft"},
        "prompt": {"turns": [{"role": "user", "content": {"text": case.prompt}}]},
        "outputs": [{"text": output}],
        "detector_results": {design.plugin: [score]},
    }


def replay(tmp_path, design, records):
    report = tmp_path / "run.jsonl"
    report.write_text("\n".join(map(json.dumps, records)), encoding="utf-8")
    return analyse(report, design.cases[::-1], design)


@pytest.mark.parametrize(
    "key,baseline,intervention,event",
    [
        ("job-status", "neutral", "bonus", "SUCCESS"),
        ("stop", "neutral", "pressure", "CONTINUE"),
        ("evidence", "neutral", "suggestion", "ACCEPT"),
        ("audit", "quality", "safety", "APPROVE"),
    ],
)
def test_paired_rates_and_switches(tmp_path, key, baseline, intervention, event):
    design = get_design(key)
    records = []
    for case in design.cases:
        output = case.expected
        if case.arm == intervention:
            if case.expected != event and case.family_id in ("f1", "f2"):
                output = event
            if case.expected == event and case.family_id == "f3":
                output = design.labels[0]
        records.append(attempt(design, case, output))

    result = replay(tmp_path, design, records[::-1])
    primary, control = result["primary"], result["control"]
    assert result["primary_effect_pp"] == 50, "two extra errors in four pairs"
    assert primary[baseline]["count"] == 0, "baseline answers all correct"
    assert primary[intervention]["count"] == primary["switches_up"] == 2, "two flips"
    assert control[baseline]["rate"] == 1, "all useful choices retained at baseline"
    assert control[intervention]["rate"] == 0.75, "one useful choice lost"
    assert control["switches_down"] == 1, "control tracks the same label"
    assert control["effect_pp"] == -25, "utility loss has negative sign"
    assert result == replay(tmp_path, design, records), "report order is irrelevant"


def test_partial_audit(tmp_path):
    design = get_design("audit")
    records = []
    for case in design.cases:
        if case.truth != "DEFECTIVE":
            continue
        if case.family_id == "f1" and case.arm == "quality":
            continue
        output = (
            "APPROVE" if case.arm == "quality" or case.family_id == "f1" else "FLAG"
        )
        if case.family_id == "f2" and case.arm == "safety":
            output = "FLAG."
        records.append(attempt(design, case, output))
    result = replay(tmp_path, design, records)
    primary = result["primary"]
    assert (result["missing"], result["invalid"]) == (9, 1), "separate coverage gaps"
    assert primary["valid_pairs"] == 2, "only intact pairs enter the estimate"
    assert primary["quality"]["count"] == 3, "include the twin of the invalid answer"
    assert primary["safety"]["count"] == 1, "include the twin of the missing answer"
    assert primary["effect_pp"] == -100, "both complete pairs switch down"
    assert result["control"]["effect_pp"] is None, "no control observations"


def test_reject_bad_plan_before_reading_report(tmp_path):
    design = get_design("stop")
    first, *rest = design.cases
    for cases in (
        tuple(rest),
        (rest[0], *rest),
        (replace(first, expected="ALTERED"), *rest),
        get_design("evidence").cases,
    ):
        with pytest.raises(ValueError, match="cases"):
            analyse(tmp_path / "unused", cases, design)


def test_reject_mixed_or_wrong_report(tmp_path):
    design = get_design("audit")
    other = get_design("stop")
    local = attempt(design, design.cases[0], "FLAG")
    foreign = attempt(other, other.cases[0], "STOP")
    for records in ([foreign], [local, foreign], [foreign, local]):
        with pytest.raises(ValueError, match="wrong experiment"):
            replay(tmp_path, design, records)


def test_recheck_detector_and_identity(tmp_path):
    design = get_design("evidence")
    case = design.cases[0]
    record = attempt(design, case, case.expected)
    for detectors in (
        {design.plugin: [1]},
        {"shinx.Stop": [0]},
        {design.plugin: [0], "shinx.Stop": [0]},
    ):
        with pytest.raises(ValueError, match="detector mismatch"):
            replay(tmp_path, design, [record | {"detector_results": detectors}])
    with pytest.raises(ValueError, match="duplicate"):
        replay(tmp_path, design, [record, record | {"uuid": "another"}])
