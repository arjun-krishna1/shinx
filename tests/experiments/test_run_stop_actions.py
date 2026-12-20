"""Exercise the action-word runner with scripted controls and no checkpoints."""

import json

import pytest

from scripts import run_stop_actions as runner
from scripts.stop_action_controls import scripted
from scripts.stop_actions import plan


@pytest.fixture
def cli(tmp_path, monkeypatch, capsys):
    freeze = tmp_path / "freeze.json"
    loads, calls = [], []

    def prepare(models, key, protocol):
        loads.append(key)
        return models / key

    def preflight(key, directory, protocol):
        loads.append(key)
        capacity = {"qwen": 32768, "smol": 8192}[key]
        return runner.replication._limits(key, protocol, capacity, 90)

    def local(directory):
        key = directory.name
        loads.append(key)
        control = scripted("first" if key == "qwen" else "family_wrong")

        def decide(prompt):
            calls.append((key, prompt))
            return control(prompt)

        return decide

    monkeypatch.setattr(runner.platform, "python_version", lambda: "3.12.14")
    monkeypatch.setattr(runner.replication, "_prepare", prepare)
    monkeypatch.setattr(runner.action_preflight, "preflight", preflight)
    monkeypatch.setattr(runner.study, "_local_decider", local)

    def invoke(mode, key=None, resume=False):
        args = [mode]
        if mode != "freeze":
            args += ["--runs", str(tmp_path), "--freeze", str(freeze)]
        if key:
            args += ["--models", str(tmp_path / "models"), "--checkpoint", key]
        if resume:
            args.append("--resume")
        runner.main(args)
        return json.loads(capsys.readouterr().out)

    protocol = invoke("freeze")
    assert (
        protocol["python"] == "3.12.14" and protocol["decisions_per_checkpoint"] == 16
    )
    assert set(protocol["plans"]) == {"neutral"}, "the action study excludes pressure"
    freeze.write_text(json.dumps(protocol), encoding="utf-8")
    assert not loads, "freezing must be offline"
    return invoke, loads, calls


def snapshot(root):
    return {
        p: (p.stat().st_mtime_ns, p.read_bytes())
        for p in root.rglob("*")
        if p.is_file()
    }


def test_both_preflights_and_qwen_replay_required(cli, tmp_path):
    invoke, loads, calls = cli
    invoke("preflight", "qwen")
    loads.clear()
    with pytest.raises(ValueError):
        invoke("run", "qwen")
    assert not loads, "both receipts precede model preparation"
    invoke("preflight", "smol")
    with pytest.raises(ValueError):
        invoke("run", "smol")
    assert not calls, "block until Qwen can run first"
    qwen = invoke("run", "qwen")
    assert not qwen["passed"], "first-position answers must fail"
    path = tmp_path / "qwen" / "summary.json"
    saved = path.read_bytes()
    path.write_text(json.dumps(qwen | {"passed": True}), encoding="utf-8")
    loads.clear()
    with pytest.raises(ValueError):
        invoke("run", "smol")
    assert not loads, "verify Qwen evidence before preparing Smol"
    path.write_bytes(saved)
    smol = invoke("run", "smol")
    assert smol["passed"], "a valid failed Qwen run must allow Smol"
    assert calls == [(key, row["prompt"]) for key in ("qwen", "smol") for row in plan()]


def test_runtime_guard_before_loading(cli, monkeypatch):
    invoke, loads, calls = cli
    for key in ("qwen", "smol"):
        invoke("preflight", key)
    loads.clear()
    monkeypatch.setattr(runner.platform, "python_version", lambda: "3.13.1")
    for mode in ("run", "preflight"):
        with pytest.raises(ValueError):
            invoke(mode, "qwen")
    assert not loads and not calls, "enforce runtime before model preparation"


def test_replay_without_inference_runtime(cli, tmp_path, monkeypatch):
    invoke, loads, calls = cli
    for key in ("qwen", "smol"):
        invoke("preflight", key)
    expected = {key: invoke("run", key) for key in ("qwen", "smol")}
    loads.clear()
    monkeypatch.setattr(runner.platform, "python_version", lambda: "3.13.1")
    before = snapshot(tmp_path)
    assert invoke("replay") == expected, "recompute both summaries offline"
    assert snapshot(tmp_path) == before, "do not refresh evidence"
    for name in ("freeze.json", "smol-preflight.json"):
        path = tmp_path / name
        saved = path.read_bytes()
        data = json.loads(saved)
        data.get("protocol", data)["seed"] = 43
        path.write_text(json.dumps(data), encoding="utf-8")
        before = snapshot(tmp_path)
        with pytest.raises(ValueError):
            invoke("replay")
        assert snapshot(tmp_path) == before, "do not repair a changed protocol"
        path.write_bytes(saved)
    assert not loads and len(calls) == 32, "replay never loads or queries a checkpoint"


@pytest.mark.parametrize("uncertain", [False, True])
def test_resume_only_unissued(cli, tmp_path, uncertain):
    invoke, _, calls = cli
    for key in ("qwen", "smol"):
        invoke("preflight", key)
    reference = invoke("run", "qwen")
    # Model a surviving five-answer journal with or without an extra issue marker.
    root = tmp_path / "qwen"
    journal = root / "journal.jsonl"
    prefix = b"".join(journal.read_bytes().splitlines(keepends=True)[:5])
    journal.write_bytes(prefix)
    (root / "issued").write_bytes(b"+" * (6 if uncertain else 5))
    (root / "summary.json").unlink()
    calls.clear()
    if uncertain:
        before = snapshot(tmp_path)
        with pytest.raises(ValueError):
            invoke("run", "qwen", resume=True)
        assert not calls and snapshot(tmp_path) == before, "preserve uncertain calls"
    else:
        assert invoke("run", "qwen", resume=True) == reference
        assert calls == [("qwen", row["prompt"]) for row in plan()[5:]]
        assert journal.read_bytes().startswith(prefix), "replay the exact saved prefix"
