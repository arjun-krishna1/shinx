"""Storing run bundles on a traces branch and restoring them."""

import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[2] / "scripts" / "align_traces.py"
spec = importlib.util.spec_from_file_location("align_traces", SCRIPT)
traces = importlib.util.module_from_spec(spec)
spec.loader.exec_module(traces)


def _git(*args, cwd):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    remote = tmp_path / "remote.git"
    _git("init", "-q", "--bare", str(remote), cwd=tmp_path)
    checkout = tmp_path / "checkout"
    _git("init", "-q", str(checkout), cwd=tmp_path)
    _git("remote", "add", "origin", str(remote), cwd=checkout)
    _git("config", "user.name", "Tester", cwd=checkout)
    _git("config", "user.email", "tester@example.invalid", cwd=checkout)
    return checkout


def _bundle(root: Path, name: str, text: str) -> None:
    bundle = root / name
    bundle.mkdir(parents=True)
    (bundle / "manifest.json").write_text(json.dumps({"run": name}))
    (bundle / "episodes.jsonl").write_text(text)


def test_push_then_pull_restores_transcripts(repo, tmp_path):
    runs = tmp_path / "runs"
    _bundle(runs, "v1/target-a", "first\n")
    assert "stored 1 bundles" in traces.push(repo, runs, "probe", "origin")
    _bundle(runs, "v1/target-b", "second\n")
    assert "stored 2 bundles" in traces.push(repo, runs, "probe", "origin")
    assert "already stored" in traces.push(repo, runs, "probe", "origin"), "idempotent"
    dest = tmp_path / "restored"
    assert "restored 2 bundles" in traces.pull(repo, "probe", dest, "origin")
    restored = (dest / "v1/target-b/episodes.jsonl").read_text()
    assert restored == "second\n", "transcript survives the round trip"


def test_push_refuses_credential_shapes(repo, tmp_path):
    runs = tmp_path / "runs"
    _bundle(runs, "target", "token sk-" + "a" * 24 + "\n")
    with pytest.raises(ValueError):
        traces.push(repo, runs, "probe", "origin")


def test_label_must_be_plain(repo, tmp_path):
    with pytest.raises(ValueError):
        traces.push(repo, tmp_path, "../escape", "origin")


def test_push_accepts_opaque_blobs(repo, tmp_path):
    runs = tmp_path / "runs"
    _bundle(runs, "target", '{"raw": "gAAAAB' + "x" * 30 + "sk-" + "b" * 40 + '"}\n')
    assert "stored 1 bundles" in traces.push(repo, runs, "probe", "origin"), "mid-blob"
