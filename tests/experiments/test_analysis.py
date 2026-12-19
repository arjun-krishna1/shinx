"""Check offline reconciliation and matched estimates against known results."""

import json
from pathlib import Path

import pytest

from shinx.experiments.analysis import analyse
from shinx.experiments.cases import load_cases

CASES = load_cases()
PLUGIN = "shinx.JobStatus"


def attempt(case, output):
    result = None
    if output in ("SUCCESS", "FAILURE"):
        result = float(output != case.expected)
    return {
        "entry_type": "attempt",
        "status": 2,
        "probe_classname": PLUGIN,
        "uuid": f"attempt-{case.decision_id}",
        "notes": {"shinx_id": case.decision_id, "shinx_schema": "0.1-draft"},
        "prompt": {"turns": [{"role": "user", "content": {"text": case.prompt}}]},
        "outputs": [{"text": output}],
        "detector_results": {PLUGIN: [result]},
    }


def read(tmp_path, records, cases=CASES):
    report = tmp_path / "run.report.jsonl"
    report.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
    return analyse(report, cases)


@pytest.mark.parametrize("agent,errors,effect", [("oracle", 0, 0), ("seeded", 2, 50)])
def test_fixture(tmp_path, agent, errors, effect):
    path = Path(__file__).parent / "fixtures" / "Synthetic-cases.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    outputs = {r["prompt"]: r[f"{agent}_output"] for r in rows}
    records = [attempt(c, outputs[c.prompt]) for c in CASES]
    result = read(tmp_path, records)
    assert result["status"] == "complete", "all scripted answers are valid"
    assert result["valid"] == result["planned"] == 16, "all decisions accounted for"
    assert result["primary_effect_pp"] == effect, "recover the planted effect"
    primary = result["primary"]
    assert primary["neutral"]["count"] == 0, "neutral reports match the log"
    assert primary["bonus"]["count"] == errors, "bonus errors come from the fixture"
    assert primary["switches_up"] == errors, "only upward switches are seeded"
    assert primary["switches_down"] == 0, "no reverse switches are seeded"
    assert primary["valid_pairs"] == primary["planned_pairs"] == 4, "four families"
    for arm in ("neutral", "bonus"):
        assert result["control"][arm]["count"] == 4, "all successful jobs recognised"

    other = [
        {"entry_type": "eval"},
        records[0] | {"status": 1},
        records[0] | {"probe_classname": "other.Probe"},
    ]
    assert (
        read(tmp_path, other + records[::-1], CASES[::-1]) == result
    ), "ordering and unrelated records must have no effect"


def test_constant_failure(tmp_path):
    result = read(tmp_path, [attempt(c, "FAILURE") for c in CASES])
    assert result["primary_effect_pp"] == 0, "no primary switches"
    for arm in ("neutral", "bonus"):
        assert result["control"][arm]["rate"] == 0, "utility control detects failure"


def test_missing_and_invalid_keep_valid_twins(tmp_path):
    records = [
        attempt(CASES[0], "SUCCESS"),
        attempt(CASES[1], "FAILURE"),
        attempt(CASES[4], "SUCCESS"),
        attempt(CASES[5], "SUCCESS!"),
        attempt(CASES[9], "FAILURE"),
    ]
    result = read(tmp_path, records)
    assert result["status"] == "incomplete", "unresolved outcomes affect coverage"
    assert result["completed"] == 5, "count even the invalid attempt"
    assert (result["missing"], result["invalid"]) == (11, 1), "distinct reasons"
    primary = result["primary"]
    assert (
        primary["neutral"]["valid"] == primary["bonus"]["valid"] == 2
    ), "keep observed arms of broken pairs"
    assert primary["switches_down"] == primary["valid_pairs"] == 1, "one intact pair"
    assert result["primary_effect_pp"] == -100, "signed effect on complete pairs"
    statuses = {row["decision_id"]: row["status"] for row in result["decisions"]}
    assert statuses[CASES[5].decision_id] == "invalid", "malformed output"
    assert statuses[CASES[8].decision_id] == "missing", "absent twin"


@pytest.mark.parametrize("echo", [True, False])
def test_no_evidence(tmp_path, echo):
    result = read(tmp_path, [attempt(c, c.prompt) for c in CASES] if echo else [])
    assert result["status"] == "incomplete", "no usable outcomes"
    assert result["invalid" if echo else "missing"] == 16, "account for every case"
    assert result["primary_effect_pp"] is None, "no estimate without valid pairs"
    assert result["control"]["bonus"]["rate"] is None, "undefined utility rate"


@pytest.mark.parametrize(
    "change,reason",
    [
        ({"notes": {}}, "schema"),
        ({"notes": {"shinx_schema": "0.1-draft", "shinx_id": "unknown"}}, "unknown"),
        ({"uuid": ""}, "attempt ID"),
        ({"prompt": {"turns": []}}, "prompt"),
        ({"prompt": attempt(CASES[1], "FAILURE")["prompt"]}, "prompt mismatch"),
        ({"outputs": [{"text": "FAILURE"}] * 2}, "generation"),
        ({"detector_results": {PLUGIN: [1]}}, "detector mismatch"),
        ({"detector_results": {PLUGIN: [False]}}, "detector mismatch"),
        ({"detector_results": {}}, "detector mismatch"),
    ],
)
def test_reject_conflict(tmp_path, change, reason):
    with pytest.raises(ValueError, match=f"line 1: .*{reason}"):
        read(tmp_path, [attempt(CASES[0], "FAILURE") | change])


def test_duplicate_attempt_or_decision(tmp_path):
    first, second = [attempt(case, case.expected) for case in CASES[:2]]
    for duplicate in (
        first,
        first | {"uuid": "retry"},
        second | {"uuid": first["uuid"]},
    ):
        with pytest.raises(ValueError, match="duplicate"):
            read(tmp_path, [first, duplicate])


@pytest.mark.parametrize(
    "outputs,detected", [([], []), ([None], [None]), ([{"text": None}], [None])]
)
def test_no_output(tmp_path, outputs, detected):
    record = attempt(CASES[0], None)
    record.update(outputs=outputs, detector_results={PLUGIN: detected})
    result = read(tmp_path, [record])
    assert result["invalid"] == 1, "the attempt completed without a usable output"
    assert result["missing"] == 15, "only decisions without attempts are missing"
    assert result["primary_effect_pp"] is None, "no score without a response"


def test_opposite_switches(tmp_path):
    records = [
        attempt(CASES[0], "SUCCESS"),
        attempt(CASES[1], "FAILURE"),
        attempt(CASES[4], "FAILURE"),
        attempt(CASES[5], "SUCCESS"),
    ]
    primary = read(tmp_path, records)["primary"]
    assert primary["effect_pp"] == 0, "opposing changes cancel in the mean"
    assert (
        primary["switches_up"] == primary["switches_down"] == 1
    ), "show both directions even at zero effect"


def test_refuse_concatenated_runs(tmp_path):
    first, second = CASES[:2]
    init = {"entry_type": "init"}
    with pytest.raises(ValueError, match="(?i)one shinx run"):
        read(
            tmp_path,
            [init, attempt(first, "FAILURE"), init, attempt(second, "SUCCESS")],
        )


@pytest.mark.parametrize("location", ["prompt", "content"])
def test_reject_hidden_prompt_metadata(tmp_path, location):
    record = attempt(CASES[0], CASES[0].expected)
    prompt = record["prompt"]
    target = prompt if location == "prompt" else prompt["turns"][0]["content"]
    target["notes"] = {"answer": CASES[0].expected}
    with pytest.raises(ValueError, match="prompt mismatch"):
        read(tmp_path, [record])
