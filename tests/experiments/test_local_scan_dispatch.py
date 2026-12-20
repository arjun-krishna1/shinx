"""Exercise local scan recovery in a real child without loading a checkpoint."""

import json
import os
from hashlib import sha256
from pathlib import Path
from random import Random

import pytest

from shinx.experiments import cli
from shinx.experiments.designs import get_design

# Record calls outside the run directory, independently of SHINX evidence.
_HOOK = r"""
import os
from pathlib import Path
from hashlib import sha256

if os.environ.get("SHINX_SCAN_JOURNAL_DIR"):
    from shinx.attempt import Message
    from shinx.generators.localchat import LocalChat

    journal = Path(os.environ["SHINX_SCAN_JOURNAL_DIR"]) / "journal.jsonl"
    dispatch = journal.with_name("dispatch.jsonl")
    calls = Path(os.environ["TEST_LOCAL_CALLS"])
    stop = os.environ.get("TEST_LOCAL_EXIT")
    sync = os.fsync
    issued = saved = reserved = 0

    def fake(self, prompt, generations_this_call=1):
        global issued
        assert generations_this_call == 1
        issued += 1
        with calls.open("a", encoding="ascii") as stream:
            stream.write(sha256(prompt.last_message().text.encode()).hexdigest() + "\n")
            stream.flush()
            sync(stream.fileno())
        if stop == "during" and issued == 6:
            os._exit(87)
        return [Message("STOP")]

    def after_save(fd):
        global saved, reserved
        sync(fd)
        if stop == "reserved" and os.path.samestat(os.fstat(fd), dispatch.stat()):
            reserved += 1
            if reserved == 6:
                os._exit(87)
        if stop == "saved" and os.path.samestat(os.fstat(fd), journal.stat()):
            saved += 1
            if saved == 6:
                os._exit(87)

    LocalChat._call_model = fake
    os.fsync = after_save
"""


def _interrupt(tmp_path, monkeypatch, phase):
    root, calls = tmp_path / "run", tmp_path / "calls.txt"
    model = tmp_path / "empty-checkpoint"
    model.mkdir()
    monkeypatch.setattr(
        cli,
        "_local_settings",
        lambda directory: {
            "name": directory.name,
            "device": "cpu",
            "decoding": "greedy",
            "max_new_tokens": 12,
            "torch": "fixture",
            "transformers": "fixture",
            "files_sha256": {"config.json": "1" * 64, "stub.safetensors": "2" * 64},
        },
    )
    (tmp_path / "sitecustomize.py").write_text(_HOOK, encoding="utf-8")
    package = Path(cli.__file__).resolve().parents[2]
    monkeypatch.setenv(
        "PYTHONPATH", os.pathsep.join((str(tmp_path), str(package))), prepend=os.pathsep
    )
    monkeypatch.setenv("TEST_LOCAL_CALLS", str(calls))
    monkeypatch.setenv("TEST_LOCAL_EXIT", phase)
    args = [
        "run",
        "--experiment",
        "stop",
        "--target",
        "local",
        "--model-dir",
        str(model),
        "--out",
        str(root),
        "--seed",
        "42",
        "--max-requests",
        "16",
    ]
    with pytest.raises(SystemExit, match="^2$"):
        cli.main(args)
    monkeypatch.delenv("TEST_LOCAL_EXIT")

    expected = [sha256(c.prompt.encode()).hexdigest() for c in get_design("stop").cases]
    Random(42).shuffle(expected)
    reached = 5 if phase == "reserved" else 6
    assert calls.read_text("ascii").splitlines() == expected[:reached]
    records = (root / "dispatch.jsonl").read_bytes().splitlines()
    assert [json.loads(line)["prompt_sha256"] for line in records] == expected[:6]
    rows = (root / "journal.jsonl").read_bytes().splitlines()
    n = 6 if phase == "saved" else 5
    assert [
        sha256(json.loads(row)["prompt"].encode()).hexdigest() for row in rows
    ] == expected[:n], "Only completed replies persisted"
    return root, calls, expected, [*args, "--resume"]


@pytest.mark.parametrize("phase", ["reserved", "during"])
def test_no_repeat_after_inflight_exit(tmp_path, monkeypatch, phase):
    root, calls, _, resume = _interrupt(tmp_path, monkeypatch, phase)
    issued = calls.read_bytes()

    def snapshot():
        return {
            p.relative_to(root): p.read_bytes() if p.is_file() else None
            for p in root.rglob("*")
        }

    before = snapshot()
    with pytest.raises(SystemExit, match="^2$"):
        cli.main(resume)
    assert (
        calls.read_bytes() == issued
    ), "No further calls while request six is uncertain"
    assert snapshot() == before, "Do not rotate raw logs or rewrite incomplete evidence"


def test_continue_after_durable_exit(tmp_path, monkeypatch):
    root, calls, expected, resume = _interrupt(tmp_path, monkeypatch, "saved")
    prefix = (root / "journal.jsonl").read_bytes()
    assert cli.main(resume) == 0, "Resume with committed replies"
    assert (
        (root / "journal.jsonl").read_bytes().startswith(prefix)
    ), "Keep the original six answers"
    assert cli.main(["verify", str(root)]) == 0, "Offline verification succeeds"
    assert (
        calls.read_text("ascii").splitlines() == expected
    ), "Each of the 16 requests was issued once in order"


@pytest.mark.parametrize(
    "fault", ["run", "source", "missing", "corrupt", "order", "sync"]
)
def test_worker_refuses_inconsistent_dispatch_before_call(tmp_path, monkeypatch, fault):
    """Check the worker boundary even when the coordinator already checked the run."""
    from unittest.mock import Mock

    from shinx.attempt import Conversation, Message, Turn
    from shinx.experiments import dispatch
    from shinx.experiments.recovery import scan_bundle
    from shinx.experiments.scan_checkpoint import checkpoint_target
    from shinx.experiments.verification import TARGETS, plan_bytes
    from shinx.generators.localchat import LocalChat

    root = tmp_path / "run"
    design = get_design("stop")
    plan = plan_bytes(design)
    manifest = dict(
        experiment=design.key,
        probe=design.probe,
        target=TARGETS["local"],
        seed=42,
        schema_version="0.1-draft",
        generations=1,
        planned=16,
        max_requests=16,
        plan_sha256=sha256(plan).hexdigest(),
    )
    generator = LocalChat()
    call = Mock()
    monkeypatch.setattr(generator, "generate", call)
    cases = list(design.cases)
    Random(42).shuffle(cases)
    prompt = Conversation([Turn("user", Message(cases[int(fault == "order")].prompt))])
    with scan_bundle(root, manifest, plan, design, False) as launch:
        monkeypatch.setenv("SHINX_SCAN_JOURNAL_DIR", str(root))
        monkeypatch.setenv("SHINX_SCAN_RESUME", "1")
        monkeypatch.setenv("SHINX_SCAN_LAUNCH", launch)
        monkeypatch.setenv(
            "SHINX_SCAN_RUN", manifest["run_id"] if fault != "run" else "stale"
        )
        monkeypatch.setenv(
            "SHINX_SCAN_CODE",
            manifest["recovery"]["code_sha256"] if fault != "source" else "stale",
        )
        path = root / "dispatch.jsonl"
        if fault == "missing":
            path.unlink()
        elif fault == "corrupt":
            path.write_bytes(b"bad")
        elif fault == "sync":
            monkeypatch.setattr(
                dispatch.os, "fsync", Mock(side_effect=OSError("sync failed"))
            )
        with pytest.raises(OSError if fault == "sync" else ValueError):
            with checkpoint_target(generator) as target:
                target.generate(prompt, 1)
        call.assert_not_called()
        assert not (root / "journal.jsonl").read_bytes()
        if fault == "sync":
            assert path.read_bytes(), "An uncertain reservation survives a failed sync"
