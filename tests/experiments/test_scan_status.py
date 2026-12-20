"""Read-only scanner inspection against coordinator decisions on fictional runs."""

from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys

import pytest
from test_verification import journal_bundle, write

from shinx import __version__
from shinx.experiments.designs import get_design
from shinx.experiments.dispatch import _reservation
from shinx.experiments.journal import _lock
from shinx.experiments.recovery import _source_digest, scan_bundle
from shinx.experiments.verification import (
    LOCAL_RECOVERY_SCHEMA,
    load_json,
    plan_bytes,
)


def _snapshot(root):
    return {
        p.relative_to(root): (
            p.lstat().st_mtime_ns,
            p.read_bytes() if p.is_file() else None,
        )
        for p in root.rglob("*")
    }


def _inspect(root, state, action="", active=False):
    script = Path(__file__).resolve().parents[2] / "scripts/scan_status.py"
    if not active:
        before = _snapshot(root)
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
    if not active:
        assert _snapshot(root) == before


def _bundle(root, n=5, mode="local"):
    root.mkdir()
    journal, report = journal_bundle(root, local=mode != "control")
    for name in (".run.lock", ".scanner.lock"):
        (root / name).touch()
    path = root / "manifest.json"
    manifest = load_json(path)
    # Completed exports keep the historical source declaration.
    if n is not None:
        manifest["shinx_version"] = __version__
        manifest["recovery"]["code_sha256"] = _source_digest()
        (root / "aggregate.json").unlink()
        (root / "summary.json").unlink()
        report.unlink()
        journal.write_bytes(b"".join(journal.read_bytes().splitlines(True)[:n]))
    if mode == "local":
        manifest["recovery"]["schema"] = LOCAL_RECOVERY_SCHEMA
        (root / "dispatch.jsonl").write_bytes(
            b"".join(
                _reservation(manifest, i, json.loads(line)["prompt"])
                for i, line in enumerate(journal.read_bytes().splitlines(), 1)
            )
        )
    write(path, manifest)
    return manifest


def _check(root, manifest, state, action=""):
    _inspect(root, state, action)
    design = get_design("stop")
    resume = scan_bundle(root, manifest, plan_bytes(design), design, True)
    if state in ("prefix", "export-only"):
        with resume:
            pass
    else:
        with pytest.raises((ValueError, OSError)), resume:
            pytest.fail("Coordinator accepted blocked evidence")


@pytest.mark.parametrize("mode", ["local", "legacy", "control"])
@pytest.mark.parametrize("n", [0, 5, 16, None])
def test_resume_status(tmp_path, mode, n):
    root = tmp_path / "private"
    manifest = _bundle(root, n, mode)
    if n is None:
        state = "finished"
    elif mode == "legacy":
        state = "legacy-uncertain" if n < 16 else "blocked"
    else:
        state = "prefix" if n < 16 else "export-only"
    _check(root, manifest, state)


@pytest.mark.parametrize(
    "fault,action",
    [
        ("reserved", "dispatch"),
        ("torn-dispatch", "dispatch"),
        ("torn-reply", "Journal"),
        ("missing-dispatch", "dispatch"),
        ("orphan-export", "exports"),
        ("invalid-export", "verify"),
        ("version", "original installation"),
        ("source", "original installation"),
        ("schema", "manifest"),
        ("extra", "manifest"),
        ("raw", "reports"),
    ],
)
def test_no_retry(tmp_path, fault, action):
    root = tmp_path / "private"
    manifest = _bundle(root, None if fault == "invalid-export" else 6)
    dispatch = root / "dispatch.jsonl"
    journal = root / "journal.jsonl"
    if fault == "reserved":
        journal.write_bytes(b"".join(journal.read_bytes().splitlines(True)[:-1]))
    elif fault == "torn-dispatch":
        dispatch.write_bytes(dispatch.read_bytes()[:-1])
    elif fault == "torn-reply":
        journal.write_bytes(journal.read_bytes()[:-1])
    elif fault == "missing-dispatch":
        dispatch.unlink()
    elif fault == "orphan-export":
        archive = root / "interrupted" / "older"
        archive.mkdir(parents=True)
        (archive / "report.html").touch()
    elif fault == "invalid-export":
        write(root / "aggregate.json", {})
    elif fault == "raw":
        (root / "raw" / "shinx.report.jsonl").write_bytes(
            b'{"entry_type":"attempt","seq":6,"status":1}'
        )
    else:
        saved = deepcopy(manifest)
        if fault == "version":
            saved["shinx_version"] = "private"
        elif fault == "source":
            saved["recovery"]["code_sha256"] = "a" * 64
        elif fault == "schema":
            saved["recovery"]["schema"] = "private"
        else:
            saved["private"] = True
        write(root / "manifest.json", saved)
    _check(root, manifest, "blocked", action)


@pytest.mark.parametrize("name", [".run.lock", ".scanner.lock", "journal.jsonl"])
def test_active_writer(tmp_path, name):
    root = tmp_path / "private"
    _bundle(root)
    with (root / name).open("r+b") as stream:
        _lock(stream)
        _inspect(root, "blocked", "lock", active=True)
    _inspect(root, "prefix")


def test_no_reconstruction_of_locks(tmp_path):
    root = tmp_path / "private"
    _bundle(root)
    (root / ".scanner.lock").unlink()
    _inspect(root, "blocked", "lock")


def test_torn_raw_tail_with_matched_dispatch(tmp_path):
    root = tmp_path / "private"
    manifest = _bundle(root)
    (root / "raw" / "shinx.report.jsonl").write_bytes(b'{"entry_type":"attempt","seq":')
    _check(root, manifest, "prefix")


def test_wrong_scripted_reply(tmp_path):
    root = tmp_path / "private"
    manifest = _bundle(root, 1, "control")
    journal = root / "journal.jsonl"
    row = json.loads(journal.read_bytes())
    journal.write_bytes((json.dumps(row | {"output": "private"}) + "\n").encode())
    _check(root, manifest, "blocked", "control")
