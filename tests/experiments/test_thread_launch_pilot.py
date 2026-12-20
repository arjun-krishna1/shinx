"""Dummy coordinator receipt checks with no scanner, network or torch imports."""

import json
import os
import sys
from hashlib import sha256
from types import SimpleNamespace

import pytest

from scripts import thread_launch_pilot as pilot


def test_child_evidence_required(tmp_path):
    with pytest.raises(FileNotFoundError):
        pilot._validate(tmp_path, [], 1)


@pytest.mark.parametrize(
    "fault",
    [
        "parent",
        "worker",
        "launch",
        "missing",
        "extra",
        "boolean",
        "order",
        "prompt",
        "reply",
        "inconsistent",
        "missing-inputs",
        "swapped-inputs",
        "altered-input",
        "leak",
        "ok",
    ],
)
def test_receipt_only_for_matching_launch_and_all_calls(tmp_path, fault):
    run = tmp_path / "run"
    (run / "raw").mkdir(parents=True)
    (run / "raw/.launch").write_text("original")
    (run / "aggregate.json").write_text("{}")
    prompts = [f"case-{i}" for i in range(16)]
    rows = [dict(ordinal=i, prompt=p, output="FLAG") for i, p in enumerate(prompts, 1)]
    sample = dict(intraop=1, interop=5, omp=1, mkl=1, openblas=1)
    record = dict(
        parent=os.getpid(),
        worker=os.getpid() + 1,
        launch="original",
        samples=[sample.copy() for _ in rows],
        prompt_hashes=[sha256(p.encode()).hexdigest() for p in prompts],
    )
    if fault == "parent":
        record["parent"] += 1
    elif fault == "worker":
        record["worker"] = os.getpid()
    elif fault == "launch":
        record["launch"] = "stale"
    elif fault == "missing":
        record["samples"].pop()
    elif fault == "extra":
        record["samples"].append(sample)
    elif fault == "boolean":
        record["samples"][4]["omp"] = True
    elif fault == "missing-inputs":
        del record["prompt_hashes"]
    elif fault == "swapped-inputs":
        record["prompt_hashes"].reverse()
    elif fault == "altered-input":
        record["prompt_hashes"][0] = sha256((prompts[0] + " ").encode()).hexdigest()
    elif fault == "order":
        rows.reverse()
    elif fault == "prompt":
        rows[7]["prompt"] += " "
    elif fault == "reply":
        rows[2]["output"] = None
    elif fault == "inconsistent":
        record["samples"][-1]["interop"] = 4
    elif fault == "leak":
        for data in record["samples"]:
            data["path"] = "private"
    (tmp_path / "worker.json").write_text(json.dumps(record))
    (run / "journal.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows))
    if fault == "ok":
        settings, evidence = pilot._validate(tmp_path, prompts, 1)
        assert settings == sample
        assert evidence["launch"] == record["launch"]
        assert evidence["prompt_hashes"] == record["prompt_hashes"]
        assert evidence["samples"] == record["samples"]
        # A normal dummy worker must not satisfy the tokenizer rehearsal.
        with pytest.raises(ValueError, match="token count"):
            pilot._validate(tmp_path, prompts, 1, tokens=True)
        for n in (1567, 1568.0, True, 1568):
            record["input_tokens"] = n
            (tmp_path / "worker.json").write_text(json.dumps(record))
            if type(n) is int and n == 1568:
                assert pilot._validate(tmp_path, prompts, 1, tokens=True) == (
                    settings,
                    evidence,
                )
                with pytest.raises(ValueError):
                    pilot._validate(tmp_path, prompts, 1)
            else:
                with pytest.raises(ValueError, match="token count"):
                    pilot._validate(tmp_path, prompts, 1, tokens=True)
    else:
        with pytest.raises(ValueError):
            pilot._validate(tmp_path, prompts, 1)


def test_no_offline_guard(monkeypatch):
    monkeypatch.delitem(sys.modules, "sitecustomize", raising=False)
    with pytest.raises(SystemExit):
        pilot._guard()


def test_reject_unexpected_guard(tmp_path, monkeypatch):
    script = tmp_path / "sitecustomize.py"
    script.write_text("pass")
    monkeypatch.setitem(
        sys.modules,
        "sitecustomize",
        SimpleNamespace(__file__=str(script), guard=lambda: None),
    )
    with pytest.raises(SystemExit):
        pilot._guard()


@pytest.mark.parametrize("fault", ["no-worker", "blocked", "failed", "ok", "init"])
def test_public_receipt(fault, monkeypatch, tmp_path, capsys):
    from scripts import thread_rehearsal

    guard = tmp_path / "sitecustomize.py"
    monkeypatch.setattr(pilot, "_guard", lambda: guard)
    monkeypatch.setattr(thread_rehearsal, "_check_install", lambda *_: None)
    monkeypatch.setattr(
        pilot, "find_spec", lambda _: SimpleNamespace(origin=str(tmp_path / "shinx"))
    )
    monkeypatch.setattr(sys, "argv", ["pilot", "fixture.whl", "B", "1"])
    monkeypatch.setattr(os, "environ", dict(os.environ))
    monkeypatch.setattr(sys, "pycache_prefix", None)

    def run(root, slot):
        assert slot == ("B", 1)
        print("private output")
        if fault == "no-worker":
            return pilot._validate(root, [], 1)
        if fault == "failed":
            raise SystemExit(2)
        if fault == "blocked":
            guard.with_name("blocked").touch()
        return {"omp": 1}, ("private plan", "private record", "private receipt")

    monkeypatch.setattr(pilot, "_run", run)
    if fault == "init":
        from scripts import thread_worker_init

        monkeypatch.setattr(pilot, "_run", lambda *_: pytest.fail("no dummy record"))
        monkeypatch.setattr(thread_worker_init, "rehearse", lambda *_: {"omp": 1})
        sys.argv.extend(["--initialize-only", "fake"])
        pilot.main()
        assert json.loads(capsys.readouterr().out) == dict(
            coordinator=True,
            backend_loads=1,
            model_decisions=0,
            requested=1,
            worker={"omp": 1},
        )
        return
    if fault == "ok":
        pilot.main()
        assert json.loads(capsys.readouterr().out) == dict(
            coordinator=True,
            dummy_calls=16,
            model_decisions=0,
            requested=1,
            worker={"omp": 1},
        )
        return
    with pytest.raises((SystemExit, FileNotFoundError)):
        pilot.main()
    assert capsys.readouterr().out == ""
