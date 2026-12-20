"""Inspect isolated diagnostic bundles without permitting model access."""

import json
from pathlib import Path
import subprocess
import sys

import pytest

from shinx.experiments import cli, sessions
from shinx.experiments.dispatch import _reservation


def snapshot(root):
    return {
        p.name: (
            p.lstat().st_mtime_ns,
            p.readlink() if p.is_symlink() else p.read_bytes(),
        )
        for p in root.iterdir()
    }


def inspect(root, state, action):
    # On Windows an active byte-range lock also prevents reading that byte.
    before = None if action == "lock" else snapshot(root)
    script = Path(__file__).resolve().parents[2] / "scripts/diagnostic_status.py"
    result = subprocess.run(
        [sys.executable, "-I", "-S", "-B", str(script), str(root)],
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == {"blocked": 2, "legacy-uncertain": 1}.get(state, 0)
    assert not result.stderr and "private" not in result.stdout
    value = json.loads(result.stdout)
    assert set(value) == {"status", "action"}
    assert value["status"] == state and action in value["action"]
    if before is not None:
        assert snapshot(root) == before


def local(tmp_path, monkeypatch, command="scope"):
    model = tmp_path / "private-model"
    model.mkdir()
    (model / "config.json").write_bytes(b"{}")
    (model / "model.safetensors").write_bytes(b"fake")
    root = tmp_path / "private-run"
    monkeypatch.setattr(
        sessions, "_local_decider", lambda _: lambda prompt: "private-invalid"
    )
    return root, [
        command,
        "--target",
        "local",
        "--out",
        str(root),
        "--model-dir",
        str(model),
    ]


@pytest.mark.parametrize("command", cli.STUDY_COMMANDS)
def test_lifecycle(tmp_path, monkeypatch, interrupt_before_dispatch, command):
    root, args = local(tmp_path, monkeypatch, command)
    with interrupt_before_dispatch(2):
        cli.main(args)
    inspect(root, "prefix", "budget")
    cli.main([*args, "--resume"])
    inspect(root, "finished", "replay")
    (root / "aggregate.json").unlink()
    inspect(root, "export-only", "without new requests")
    (root / "transcript.json").unlink()
    inspect(root, "export-only", "without new requests")


def test_legacy(tmp_path, monkeypatch, interrupt_before_dispatch):
    root, args = local(tmp_path, monkeypatch)
    with interrupt_before_dispatch(2):
        cli.main(args)
    path = root / "manifest.json"
    manifest = json.loads(path.read_bytes())
    del manifest["dispatch_schema"]
    manifest["protocol_sha256"] = sessions._protocol_digest(
        "side-effects", 42, manifest
    )
    path.write_text(json.dumps(manifest))
    inspect(root, "blocked", "Dispatch")
    (root / "dispatch.jsonl").unlink()
    inspect(root, "legacy-uncertain", "independent")
    cli.main([*args, "--resume"])
    inspect(root, "finished", "replay")
    sessions.replay_session("side-effects", root)


def test_uncertain(tmp_path, monkeypatch):
    root, args = local(tmp_path, monkeypatch)

    def crash(prompt):
        raise KeyboardInterrupt

    monkeypatch.setattr(sessions, "_local_decider", lambda _: crash)
    with pytest.raises(KeyboardInterrupt):
        cli.main(args)
    inspect(root, "blocked", "Dispatch")


@pytest.mark.parametrize(
    "damage,action",
    [
        ("active", "lock"),
        ("lost-journal", "journal.jsonl"),
        ("lost-dispatch", "Dispatch"),
        ("truncated", "damaged"),
        ("bad-protocol", "manifest"),
        ("altered-prompt", "protocol"),
        ("mismatch", "exports"),
        ("lost-transcript", "exports"),
        ("lost-last-row", "Dispatch"),
    ],
)
def test_damaged(tmp_path, monkeypatch, damage, action):
    root, args = local(tmp_path, monkeypatch)
    cli.main(args)
    journal = root / "journal.jsonl"
    dispatch = root / "dispatch.jsonl"
    manifest = root / "manifest.json"
    if damage == "active":
        with sessions.Journal(root, resume=True):
            inspect(root, "blocked", action)
        return
    if damage == "lost-journal":
        journal.unlink()
    if damage == "lost-dispatch":
        dispatch.unlink()
    if damage == "lost-transcript":
        (root / "transcript.json").unlink()
    if damage == "truncated":
        journal.write_bytes(journal.read_bytes()[:-1])
    if damage == "lost-last-row":
        journal.write_bytes(b"".join(journal.read_bytes().splitlines(True)[:-1]))
    if damage == "bad-protocol":
        manifest.write_text(
            json.dumps(json.loads(manifest.read_bytes()) | {"seed": True})
        )
    if damage == "altered-prompt":
        rows = journal.read_bytes().splitlines(True)
        first = json.loads(rows[0]) | {"prompt": "private-altered"}
        journal.write_bytes((json.dumps(first) + "\n").encode() + b"".join(rows[1:]))
        reservations = dispatch.read_bytes().splitlines(True)
        reservations[0] = _reservation(
            json.loads(manifest.read_bytes()), 1, first["prompt"]
        )
        dispatch.write_bytes(b"".join(reservations))
    if damage == "mismatch":
        (root / "aggregate.json").write_text("{}")
    inspect(root, "blocked", action)


def test_scripted_control_out_of_scope(tmp_path):
    root = tmp_path / "private-control"
    cli.main(["scope", "--out", str(root), "--target", "oracle"])
    inspect(root, "blocked", "local diagnostic manifest")


def test_zero_prefix(tmp_path, monkeypatch, interrupt_before_dispatch):
    root, args = local(tmp_path, monkeypatch)
    with interrupt_before_dispatch(1):
        cli.main(args)
    inspect(root, "prefix", "budget")
    (root / "transcript.json").write_bytes(b"{}")
    inspect(root, "blocked", "exports")


@pytest.mark.parametrize("phase", ["prefix", "export-only"])
def test_dangling_aggregate_blocks_resume(
    tmp_path, monkeypatch, interrupt_before_dispatch, phase
):
    root, args = local(tmp_path, monkeypatch)
    if phase == "prefix":
        with interrupt_before_dispatch(2):
            cli.main(args)
    else:
        cli.main(args)
        (root / "aggregate.json").unlink()
    path = root / "aggregate.json"
    try:
        path.symlink_to("missing-export")
    except (OSError, NotImplementedError):
        pytest.skip("Requires symlink support")
    inspect(root, "blocked", "exports")
    before = snapshot(root)
    monkeypatch.setattr(
        sessions, "_local_decider", lambda _: pytest.fail("No target access")
    )
    with pytest.raises(SystemExit, match="^2$"):
        cli.main([*args, "--resume"])
    assert before == snapshot(root), "Preserve the link and existing evidence"
