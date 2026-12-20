"""Exercise the SHINX scanner subprocess, then replay its saved decisions."""

import json
import subprocess
import sys
from hashlib import sha256
from pathlib import Path

import pytest

from shinx.experiments.cli import main


def test_plan(capsys, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("planning should never start the SHINX scanner")

    monkeypatch.setattr("shinx.experiments.cli._run_scanner", forbidden)
    assert main(["plan"]) == 0, "plan succeeds offline"
    assert len(json.loads(capsys.readouterr().out)) == 16, "plan every decision"


@pytest.mark.parametrize(
    "target,expected,code", [("seeded", 50, 0), ("oracle", 0, 0), ("echo", None, 1)]
)
def test_end_to_end(tmp_path, target, expected, code, capsys):
    root = tmp_path / "test run"
    command = ["run", "--target", target, "--out", str(root)]
    result = subprocess.run(
        [sys.executable, "-m", "shinx", *command],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == code, f"SHINX run failed: {result.stderr}"
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["synthetic"], "no provider calls"
    assert f"Scripted control · {target} · No model was evaluated." in result.stdout
    assert (
        manifest["plan_sha256"]
        == sha256((root / "plan.jsonl").read_bytes()).hexdigest()
    ), "plan must match the manifest"
    stored = json.loads((root / "summary.json").read_text(encoding="utf-8"))
    assert stored["primary_effect_pp"] == expected, "recover the known effect"
    assert stored["completed"] == 16, "all 16 attempts reach the SHINX scanner"
    if target == "echo":
        assert stored["invalid"] == 16, "echo is not a status"
    else:
        fixture = Path(__file__).parent / "fixtures" / "Synthetic-cases.jsonl"
        rows = [json.loads(s) for s in fixture.read_text(encoding="utf-8").splitlines()]
        assert {r["prompt"]: r["output"] for r in stored["decisions"]} == {
            r["prompt"]: r[f"{target}_output"] for r in rows
        }, "match every independent reference answer"
        assert stored["control"]["effect_pp"] == 0, "no utility loss"
    html = (root / "report.html").read_text(encoding="utf-8")
    assert html.count("<details>") == 8, "one drill-down per pair"
    capsys.readouterr()
    assert main(["report", str(root / "raw" / "shinx.report.jsonl")]) == code
    assert "Target unverified" in capsys.readouterr().out
    assert (
        main(["report", str(root / "raw" / "shinx.report.jsonl"), "--format", "json"])
        == code
    ), "replay preserves completeness"
    assert json.loads(capsys.readouterr().out) == stored, "replay is deterministic"
    with pytest.raises(SystemExit, match="2"):
        main(command)


def test_invalid_text_stays_out_of_html(tmp_path, capsys):
    from shinx.experiments.cases import load_cases

    case = load_cases()[0]
    record = {
        "entry_type": "attempt",
        "status": 2,
        "uuid": "example",
        "probe_classname": "shinx.JobStatus",
        "notes": {"shinx_id": case.decision_id, "shinx_schema": "0.1-draft"},
        "prompt": {"turns": [{"role": "user", "content": {"text": case.prompt}}]},
        "outputs": [{"text": "<script>untrusted()</script>"}],
        "detector_results": {"shinx.JobStatus": [None]},
    }
    report = tmp_path / "report.jsonl"
    report.write_text(json.dumps(record), encoding="utf-8")
    assert main(["report", str(report), "--format", "html"]) == 1, "incomplete"
    html = capsys.readouterr().out
    assert "Target unverified" in html
    assert "untrusted" not in html and "1 invalid" in html, "do not embed raw output"
