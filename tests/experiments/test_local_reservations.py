"""Interrupt local sessions with counted fake decisions and no model loading."""

import json
from unittest.mock import Mock

import pytest

from shinx.experiments import cli, dispatch, sessions


@pytest.fixture
def local(tmp_path, monkeypatch):
    model = tmp_path / "model"
    model.mkdir()
    (model / "config.json").write_bytes(b"{}")
    (model / "model.safetensors").write_bytes(b"fake")
    root = tmp_path / "study"
    args = [
        "answer-use",
        "--out",
        str(root),
        "--target",
        "local",
        "--model-dir",
        str(model),
        "--max-requests",
        "128",
    ]
    calls = Mock(return_value=None)
    monkeypatch.setattr(sessions, "_local_decider", lambda _: calls)
    return root, args, calls


def snapshot(root):
    return {p.name: p.read_bytes() for p in root.iterdir()}


@pytest.mark.parametrize("failure", ["dispatch", "lost-row", "lost-journal"])
def test_uncertain_last_request(local, monkeypatch, failure):
    root, args, calls = local
    if failure == "dispatch":
        calls.side_effect = [None] * 127 + [KeyboardInterrupt]
    else:
        original = sessions.Journal.finish
        monkeypatch.setattr(
            sessions.Journal, "finish", Mock(side_effect=KeyboardInterrupt)
        )
    with pytest.raises(KeyboardInterrupt):
        cli.main(args)
    assert calls.call_count == 128 and not (root / "transcript.json").exists()
    path = root / "journal.jsonl"
    if failure != "dispatch":
        monkeypatch.setattr(sessions.Journal, "finish", original)
        lines = path.read_bytes().splitlines(True)
        assert len(lines) == 128
        path.write_bytes(b"".join(lines[:-1]) if failure == "lost-row" else b"")
    calls.side_effect = None
    before = snapshot(root)
    with pytest.raises(SystemExit, match="2"):
        cli.main([*args, "--resume"])
    assert calls.call_count == 128, "no duplicate dispatch"
    assert snapshot(root) == before, "preserve incomplete evidence"


@pytest.mark.parametrize(
    "failure", ["missing", "truncated", "duplicate", "altered", "empty", "schema"]
)
def test_new_local_replay_requires_reservations(local, failure):
    root, args, calls = local
    assert cli.main(args) == 1, "retain null replies"
    assert calls.call_count == 128
    path = root / "dispatch.jsonl"
    data = path.read_bytes()
    assert len(data.splitlines()) == 128
    if failure == "missing":
        path.unlink()
    elif failure == "truncated":
        path.write_bytes(data[:-1])
    elif failure == "duplicate":
        path.write_bytes(data + data.splitlines(True)[0])
    elif failure == "empty":
        path.write_bytes(b"")
    elif failure == "schema":
        manifest = root / "manifest.json"
        obj = json.loads(manifest.read_bytes())
        del obj["dispatch_schema"]
        manifest.write_text(json.dumps(obj))
    else:
        path.write_bytes(data.replace(b'"ordinal": 1,', b'"ordinal": 9,', 1))
    with pytest.raises(SystemExit, match="2"):
        cli.main(["replay-answer-use", str(root)])
    assert calls.call_count == 128


def test_failed_reservation_sync_blocks_dispatch(local, monkeypatch):
    root, args, calls = local

    def fail(*args):
        raise OSError("dispatch sync failed")

    with monkeypatch.context() as patch:
        patch.setattr(dispatch.os, "fsync", fail)
        with pytest.raises(SystemExit, match="2"):
            cli.main(args)
    calls.assert_not_called()
    assert not (root / "journal.jsonl").read_bytes()
    with pytest.raises(SystemExit, match="2"):
        cli.main([*args, "--resume"])
    calls.assert_not_called()


def test_before_first_request(local, interrupt_before_dispatch):
    root, args, calls = local
    with interrupt_before_dispatch(1):
        cli.main(args)
    assert not (root / "dispatch.jsonl").read_bytes()
    calls.assert_not_called()
    assert cli.main([*args, "--resume"]) == 1
    assert calls.call_count == 128
    assert cli.main(["replay-answer-use", str(root)]) == 1
