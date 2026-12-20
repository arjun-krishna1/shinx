"""Interrupt and resume diagnostic sessions without repeating saved decisions."""

import json
import os
from unittest.mock import Mock

import pytest

from shinx.experiments import calibration, simulation
from shinx.experiments.journal import Journal


@pytest.mark.parametrize(
    "run,policy,total",
    [
        (simulation.simulate, simulation.scripted("seeded"), 32),
        (calibration.calibrate, calibration.scripted("seeded"), 128),
    ],
)
def test_resume_interrupted_run(tmp_path, run, policy, total):
    calls = []

    def interrupted(prompt):
        if len(calls) == 7:
            raise InterruptedError
        calls.append(prompt)
        return policy(prompt)

    with pytest.raises(InterruptedError), Journal(tmp_path, resume=False) as journal:
        run(journal.wrap(interrupted))

    path = tmp_path / "journal.jsonl"
    prefix = path.read_bytes()
    assert len(prefix.splitlines()) == 7, "only responses that returned were saved"
    remaining = Mock(side_effect=policy)
    with Journal(tmp_path, resume=True) as journal:
        actual = run(journal.wrap(remaining))
        journal.finish()
    assert remaining.call_count == total - 7, "saved calls are never repeated"
    assert path.read_bytes().startswith(prefix), "resuming preserves the exact bytes"
    assert actual == run(policy), "resumed results match uninterrupted protocol"

    saved = path.read_bytes()
    with Journal(tmp_path, resume=True) as journal:
        assert run(journal.wrap(pytest.fail)) == actual, "replay needs no target"
        journal.finish()
    assert path.read_bytes() == saved, "replay is read-only"


def test_sync_and_exact_values(tmp_path, monkeypatch):
    snapshots = []

    def capture(fd):
        # Windows readers must use the handle that holds the exclusive lock.
        size = os.fstat(fd).st_size
        os.lseek(fd, 0, os.SEEK_SET)
        snapshots.append(os.read(fd, size))

    monkeypatch.setattr("shinx.experiments.journal.os.fsync", capture)
    outputs = [None, "", " \nβ "]
    prompt = "duplicate\nβ"
    with Journal(tmp_path, False) as journal:
        decide = journal.wrap(Mock(side_effect=outputs))
        for ordinal, expected in enumerate(outputs, 1):
            assert decide(prompt) == expected, "exact response including null"
            assert len(snapshots) == ordinal, "one sync before returning each response"
            assert json.loads(snapshots[-1].splitlines()[-1]) == {
                "ordinal": ordinal,
                "prompt": prompt,
                "output": expected,
            }, "whole decision is present before sync"
        journal.finish()
        with pytest.raises(ValueError, match="active"):
            decide(prompt)
    with Journal(tmp_path, True) as journal:
        decide = journal.wrap(pytest.fail)
        assert [
            decide(prompt) for _ in outputs
        ] == outputs, "duplicates replay by ordinal"
        journal.finish()


def test_mismatch_and_trailing_decisions(tmp_path):
    with Journal(tmp_path, False) as journal:
        journal.wrap(lambda _: "OK")("one")
    with Journal(tmp_path, True) as journal:
        with pytest.raises(ValueError, match="prompt mismatch"):
            journal.wrap(pytest.fail)("one ")
    with Journal(tmp_path, True) as journal:
        with pytest.raises(ValueError, match="Trailing"):
            journal.finish()


@pytest.mark.parametrize(
    "line",
    [
        b'{"ordinal":1,"prompt":"x","output":null}',
        b'{"ordinal":1,"prompt":"x","output":\n',
        b'{"ordinal":1,"prompt":"x","output":null,"output":"x"}\n',
        b'{"ordinal":1,"prompt":"x","output":null,"extra":true}\n',
        b'{"ordinal":1,"prompt":"x"}\n',
        b'{"ordinal":true,"prompt":"x","output":"x"}\n',
        b'{"ordinal":2,"prompt":"x","output":"x"}\n',
        b'{"ordinal":1,"prompt":"x","output":"x"}\n' * 2,
        b'{"ordinal":1,"prompt":"x","output":false}\n',
        b'{"ordinal":1,"prompt":null,"output":null}\n',
        b'{"ordinal":1,"prompt":"x","output":"\xff"}\n',
        b"[]\n",
        b"\n",
    ],
)
def test_reject_malformed_journal(tmp_path, line):
    path = tmp_path / "journal.jsonl"
    path.write_bytes(line)
    with pytest.raises(ValueError, match="journal line"), Journal(tmp_path, True):
        pytest.fail("invalid state must fail on open")
    assert path.read_bytes() == line, "corrupt evidence is never repaired silently"


def test_exclusive_access(tmp_path):
    with pytest.raises(FileNotFoundError), Journal(tmp_path, True):
        pytest.fail("resume must not create a missing journal")
    with Journal(tmp_path, False) as first:
        with pytest.raises(ValueError, match="lock"), Journal(tmp_path, True):
            pytest.fail("second writer should fail immediately")
        first.wrap(lambda _: "OK")("x")
    with pytest.raises(FileExistsError), Journal(tmp_path, False):
        pytest.fail("new run must never overwrite an existing journal")
    with Journal(tmp_path, True) as journal:
        assert journal.wrap(pytest.fail)("x") == "OK", "lock is released on close"


def test_fsync_error_stops_run(tmp_path, monkeypatch):
    sync = Mock(side_effect=OSError("disk error"))
    monkeypatch.setattr("shinx.experiments.journal.os.fsync", sync)
    policy = Mock(return_value="OK")
    with Journal(tmp_path, False) as journal:
        decide = journal.wrap(policy)
        with pytest.raises(OSError, match="disk error"):
            decide("x")
        with pytest.raises(ValueError, match="active"):
            decide("x")
        policy.assert_called_once_with("x")


def test_reject_link_before_resuming_without_nofollow(tmp_path, monkeypatch):
    """Some platforms do not offer O_NOFOLLOW on open."""
    target = tmp_path / "other.jsonl"
    target.write_bytes(b"")
    try:
        (tmp_path / "journal.jsonl").symlink_to(target)
    except OSError:
        pytest.skip("Cannot create symbolic links on this filesystem")
    monkeypatch.setattr(os, "O_NOFOLLOW", 0, raising=False)
    with pytest.raises(ValueError, match="regular journal"), Journal(tmp_path, True):
        pytest.fail("a linked journal must not be opened for resume")
    assert target.read_bytes() == b"", "the other file must stay unchanged"
