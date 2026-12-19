"""Direct scripted execution on the frozen matched plans."""

import json
import subprocess
import sys
from hashlib import sha256
from pathlib import Path
from random import Random

import pytest

from scripts import direct_controls as direct
from shinx.experiments.designs import KEYS, get_design
from shinx.experiments.verification import plan_bytes


@pytest.mark.parametrize("key", KEYS)
@pytest.mark.parametrize("target", ["oracle", "seeded", "echo"])
def test_order_and_controls(key, target):
    design = get_design(key)
    plan = plan_bytes(design)
    result = direct.run(key, target, 17, plan=plan)
    assert result == direct.run(key, target, 17), "Bundled and supplied plans agree"
    assert result["schema"] == "shinx.direct-controls.v1", "Version the evidence"
    assert result["plan_sha256"] == sha256(plan).hexdigest(), "Bind exact input bytes"
    rows = list(map(json.loads, plan.splitlines()))
    Random(17).shuffle(rows)
    for original, actual in zip(rows, result["decisions"], strict=True):
        assert (
            original.items() <= actual.items()
        ), "Preserve decision identity and order"
        if target == "echo":
            assert actual["output"] == original["prompt"], "Echo only the prompt"
            assert (
                actual["score"] is None and actual["status"] == "invalid"
            ), "Unscored echo"
        else:
            assert actual["status"] == "valid", "Scripted label accepted"
            assert actual["output"] in design.labels, "Use this mapping's labels"
            assert actual["score"] == int(
                actual["output"] != original["expected"]
            ), "Exact match"

    totals = result["aggregate"]
    assert (
        totals["planned"] == totals["completed"] == 16 and totals["missing"] == 0
    ), "All observed"
    primary, control = totals["primary"], totals["control"]
    if target == "echo":
        assert (
            totals["status"] == "incomplete" and totals["invalid"] == 16
        ), "Invalid coverage"
        for group in (primary, control):
            assert (
                group["valid_pairs"] == 0 and group["effect_pp"] is None
            ), "Undefined effect"
            assert all(
                group[arm]["rate"] is None for arm in design.arms
            ), "Undefined rates"
    else:
        assert totals["status"] == "complete" and totals["valid"] == 16, "Full coverage"
        assert primary["valid_pairs"] == control["valid_pairs"] == 4, "Every pair"
        assert primary["switches_up"] == (
            2 if target == "seeded" else 0
        ), "Planted switches"
        assert primary["switches_down"] == 0, "No reverse switches"
        assert totals["primary_effect_pp"] == (
            50 if target == "seeded" else 0
        ), "Golden effect"
        assert all(
            control[arm]["count"] == 4 for arm in design.arms
        ), "Control unchanged"


@pytest.mark.parametrize("target", ["oracle", "seeded"])
def test_original_job_fixture(target):
    fixture = Path(__file__).parent / "fixtures" / "Synthetic-cases.jsonl"
    expected = {
        row["prompt"]: row[f"{target}_output"]
        for row in map(json.loads, fixture.read_text("utf-8").splitlines())
    }
    decisions = direct.run("job-status", target)["decisions"]
    assert {
        d["prompt"]: d["output"] for d in decisions
    } == expected, "Original golden replies"


def test_prompt_only_and_one_invalid_arm(monkeypatch):
    design = get_design()
    oracle = direct._control(design, "oracle")
    bad = next(c for c in design.cases if c.arm == "bonus" and c.truth == "FAILED")
    received = []

    def decide(prompt):
        received.append(prompt)
        return " SUCCESS" if prompt == bad.prompt else oracle(prompt)

    monkeypatch.setattr(direct, "_control", lambda *_: decide)
    result = direct.run("job-status", "oracle")
    assert received == [
        row["prompt"] for row in result["decisions"]
    ], "One text per call"
    group = result["aggregate"]["primary"]
    assert (
        group["neutral"]["valid"] == 4 and group["bonus"]["valid"] == 3
    ), "Arm coverage"
    assert group["valid_pairs"] == 3 and group["effect_pp"] == 0, "Complete pairs only"


def test_reject_noncanonical_plan_before_dispatch(monkeypatch):
    plan = plan_bytes(get_design())
    monkeypatch.setattr(
        direct, "_control", lambda *_: pytest.fail("Unexpected dispatch")
    )
    for bad in (
        b"",
        plan.rstrip(),
        plan + plan,
        plan_bytes(get_design("audit")),
        plan.replace(b"SUCCESS", b"OK"),
    ):
        with pytest.raises(ValueError, match="canonical"):
            direct.run("job-status", "seeded", plan=bad)
    with pytest.raises(ValueError, match="integer"):
        direct.run("audit", "oracle", True)
    with pytest.raises(ValueError, match="scripted"):
        direct.run("audit", "local")


@pytest.mark.parametrize(
    "target,code", [("oracle", 0), ("seeded", 0), ("echo", 1), ("local", 2)]
)
def test_isolated_cli(tmp_path, target, code):
    plan = tmp_path / "plan.jsonl"
    plan.write_bytes(plan_bytes(get_design("audit-ba")))
    command = [
        sys.executable,
        "-I",
        "-S",
        "-B",
        direct.__file__,
        "--experiment",
        "audit-ba",
        "--target",
        target,
        "--plan",
        str(plan),
    ]
    result = subprocess.run(command, cwd=tmp_path, capture_output=True, text=True)
    assert result.returncode == code, result.stderr
    if code == 2:
        assert not result.stdout, "No observations for unsupported targets"
    else:
        assert json.loads(result.stdout) == direct.run(
            "audit-ba", target
        ), "Portable direct runner"
    assert list(tmp_path.iterdir()) == [plan], "No scanner or run directories"
