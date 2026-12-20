"""Check that independently retained evidence identifies one entire history."""

import json
import subprocess
import sys
from shutil import copytree

import pytest

from scripts import check_verdict_custody as demo

custody = demo.custody


def test_portable_restarts(tmp_path):
    run = subprocess.run(
        [sys.executable, "-I", "-S", "-B", demo.__file__],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert json.loads(run.stdout) == demo.verdicts._demo()
    assert not list(tmp_path.iterdir())


def _complete(root, locked=0, policy="oracle"):
    for n in range(locked, 4):
        demo._advance(root, n, policy, restart=False)
    return demo._advance(root, 4, restart=False)


def _counts(root, actions=("issue", "lock", "release"), policy="exact"):
    for stage in actions:
        custody._advance(root, stage, policy, custody._stage)


def test_substitute_lock_on_same_issue(tmp_path):
    other = tmp_path / "other"
    _counts(tmp_path, ["issue"])
    other.mkdir()
    copytree(tmp_path / "work", other / "work")
    (other / "issue").write_bytes((tmp_path / "issue").read_bytes())
    _counts(other, ["lock"], "decline")
    _counts(tmp_path, ["lock", "release"])
    _complete(tmp_path)
    for path in ("work/answers", "lock"):
        (tmp_path / path).write_bytes((other / path).read_bytes())
    with pytest.raises(ValueError, match="Changed count handoff"):
        demo._advance(tmp_path, 4, restart=False)


@pytest.mark.parametrize("keep", [0, 1, 2, 3, 4])
def test_valid_fork_rejected(tmp_path, keep):
    original, fork = tmp_path / "original", tmp_path / "fork"
    original.mkdir()
    _counts(original, ["issue", "lock"])
    # Keep the release receipt (0) or one of the four original round receipts.
    if keep:
        _counts(original, ["release"])
        for n in range(keep - 1):
            demo._advance(original, n, restart=False)
    copytree(original, fork)
    if not keep:
        for root in (original, fork):
            _counts(root, ["release"])
    start = max(0, keep - 1)
    _complete(original, start)
    _complete(fork, start, "reverse")
    copytree(fork / "work", original / "work", dirs_exist_ok=True)
    for n in range(keep + 1, 5):
        path = f"round-{n}"
        (original / path).write_bytes((fork / path).read_bytes())
    if keep < 4:
        # A terminal-only reader accepts the replacement.
        last = custody._receipt(original / "round-4", "receipt")
        demo.counts.rounds._verify(original / "work/rounds", 4, last)
    with pytest.raises(ValueError, match="receipt mismatch"):
        demo._advance(original, 4, restart=False)


@pytest.mark.parametrize("cut", [None, 0, -1])
def test_interrupted_save_blocks_retry_and_score(tmp_path, cut):
    _counts(tmp_path)
    _complete(tmp_path)
    last = tmp_path / "round-4"
    if cut is None:
        last.unlink()
    else:
        last.write_bytes(last.read_bytes()[:cut])

    def snapshot():
        return {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}

    saved = snapshot()
    for n in (3, 4):
        with pytest.raises((ValueError, FileExistsError)):
            demo._advance(tmp_path, n, restart=False)
        assert saved == snapshot()


def test_final_check_reads_each_file_once(tmp_path, monkeypatch):
    _counts(tmp_path, policy="decline")
    _complete(tmp_path)
    read = custody.packets._read
    seen = set()

    def once(path, **kwargs):
        assert path not in seen
        seen.add(path)
        return read(path, **kwargs)

    monkeypatch.setattr(custody.packets, "_read", once)
    result = demo._advance(tmp_path, 4, restart=False)
    assert (result["first"]["comparable"], result["repeat"]["comparable"]) == (7, 21)
    assert len(seen) == 8 + 2 + 10 + 8
