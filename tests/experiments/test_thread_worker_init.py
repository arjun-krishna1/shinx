"""No model or scanner needed for early-exit evidence tests."""

import json
import os

import pytest

from scripts import thread_worker_init as demo


@pytest.mark.parametrize(
    "fault",
    [
        "parent",
        "pid",
        "status",
        "duplicate",
        "launch",
        "unexpected",
        "settings",
        "blank",
        "ok",
    ],
)
def test_launch_binding(tmp_path, fault):
    run = tmp_path / "run"
    (run / "raw").mkdir(parents=True)
    (run / "raw/.launch").write_text("launch")
    (run / "journal.jsonl").write_bytes(b"")
    worker = os.getpid() + 1
    record = dict(
        parent=os.getpid(),
        worker=worker,
        launch="launch",
        observed=dict(intraop=1, interop=5, omp=1, mkl=1, openblas=1),
    )
    exits = [(worker, demo.STOP)]
    if fault == "parent":
        record["parent"] += 1
    elif fault == "pid":
        record["worker"] += 1
    elif fault == "status":
        exits = [(worker, 0)]
    elif fault == "duplicate":
        exits *= 2
    elif fault == "launch":
        record["launch"] = "stale"
    elif fault == "unexpected":
        record["observed"]["private"] = 1
    elif fault == "settings":
        record["observed"]["omp"] = True
    elif fault == "blank":
        (run / "journal.jsonl").write_bytes(b"\n")
    (tmp_path / "init.json").write_text(json.dumps(record))
    if fault == "ok":
        assert demo.validate(tmp_path, 1, exits) == record["observed"]
    else:
        with pytest.raises(ValueError):
            demo.validate(tmp_path, 1, exits)


@pytest.mark.parametrize(
    "name",
    [
        "dispatch.jsonl",
        "raw/shinx.report.jsonl",
        "summary.json",
        "aggregate.json",
        "report.html",
    ],
)
def test_reject_any_scan_activity(tmp_path, name):
    run = tmp_path / "run"
    (run / "raw").mkdir(parents=True)
    (run / "raw/.launch").write_text("launch")
    (run / "journal.jsonl").touch()
    (run / name).touch()
    worker = os.getpid() + 1
    record = dict(parent=os.getpid(), worker=worker, launch="launch")
    (tmp_path / "init.json").write_text(json.dumps(record))
    with pytest.raises(ValueError, match="activity"):
        demo.validate(tmp_path, 1, [(worker, demo.STOP)])


def test_no_unverified_child_guard(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from scripts import thread_launch_pilot as pilot

    monkeypatch.setattr(pilot.sys, "flags", SimpleNamespace(safe_path=True))
    path = tmp_path / "sitecustomize.py"
    path.write_text("unexpected")
    guard = SimpleNamespace(__file__=str(path), guard=lambda: None)
    with pytest.raises(SystemExit, match="Unexpected offline guard"):
        pilot._guard(guard)
    monkeypatch.setattr(pilot, "_GUARD", pilot.sha256(path.read_bytes()).hexdigest())
    (tmp_path / "blocked").touch()
    with pytest.raises(SystemExit, match="Blocked"):
        pilot._guard(guard)
