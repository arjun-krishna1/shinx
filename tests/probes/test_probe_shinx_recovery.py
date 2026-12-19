"""Exercise recovery through the normal paired probe and scanner report path."""

import json
import os
from io import StringIO
from random import Random

import pytest

from shinx import _config
from shinx.attempt import Message
from shinx.detectors.shinx import Stop as StopDetector
from shinx.experiments.designs import get_design
from shinx.generators.localchat import LocalChat
from shinx.generators.shinx import Oracle, Seeded
from shinx.generators.test import Blank, Repeat
from shinx.probes.shinx import Stop


@pytest.fixture
def journal(monkeypatch, tmp_path):
    monkeypatch.setattr(_config.run, "seed", 0)
    monkeypatch.setattr(_config.system, "parallel_attempts", 1, raising=False)
    monkeypatch.setattr(_config.transient, "reportfile", StringIO())
    monkeypatch.setenv("SHINX_SCAN_JOURNAL_DIR", str(tmp_path))
    monkeypatch.setenv("SHINX_SCAN_RESUME", "0")
    return tmp_path / "journal.jsonl"


def test_resume_interruption(journal, monkeypatch):
    cases = list(get_design("stop").cases)
    Random(0).shuffle(cases)
    saved = [None, "STOP ", "", cases[3].expected]

    # Windows enforces the journal byte lock on a second file handle.
    # Observe completed syncs through the writer, then read after it closes.
    sync = os.fsync
    synced_sizes = []

    def record_sync(fd):
        sync(fd)
        stat = os.fstat(fd)
        if journal.exists() and os.path.samestat(stat, journal.stat()):
            synced_sizes.append(stat.st_size)

    def interrupted(prompt, generations_this_call):
        i = len(synced_sizes)
        assert generations_this_call == 1, "Only one reply per decision"
        assert prompt.last_message().text == cases[i].prompt, "Seed zero fixes order"
        assert not prompt.notes and not prompt.last_message().notes, "Keep IDs local"
        if i == len(saved):
            raise RuntimeError("interrupted")
        return [None if saved[i] is None else Message(saved[i])]

    first = LocalChat()
    monkeypatch.setattr(first, "generate", interrupted)
    probe = Stop()
    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", record_sync)
        with pytest.raises(RuntimeError, match="interrupted"):
            probe.probe(first)
    assert probe.generator is first, "Restore the real generator after failure"
    prefix = journal.read_bytes()
    assert synced_sizes == [
        i + 1 for i, byte in enumerate(prefix) if byte == 10
    ], "Each completed sync covers exactly one more journal line"
    assert [
        json.loads(line)["output"] for line in prefix.splitlines()
    ] == saved, "Persist every returned answer before the next request"

    calls = []

    def remaining(prompt, generations_this_call):
        calls.append(prompt.last_message().text)
        return [Message(cases[len(saved) + len(calls) - 1].expected)]

    second = LocalChat()
    monkeypatch.setattr(second, "generate", remaining)
    monkeypatch.setenv("SHINX_SCAN_RESUME", "1")
    report = StringIO()
    monkeypatch.setattr(_config.transient, "reportfile", report)
    results = Stop().probe(second)
    assert calls == [
        case.prompt for case in cases[len(saved) :]
    ], "Skip the saved prefix"
    assert journal.read_bytes().startswith(prefix), "Append without rewriting"
    assert len(journal.read_bytes().splitlines()) == len(cases), "Record each case once"
    assert len(results) == len(cases), "Rebuild all attempts"
    rows = [json.loads(line) for line in report.getvalue().splitlines()]
    assert [row["notes"]["shinx_id"] for row in rows] == [
        case.decision_id for case in cases
    ], "Preserve opaque IDs and order"
    assert rows[0]["outputs"] == [None], "Preserve the missing response"
    assert rows[1]["outputs"][0]["text"] == "STOP ", "Preserve whitespace"
    assert rows[2]["outputs"][0]["text"] == "", "Preserve empty text"
    detector = StopDetector()
    assert [detector.detect(a) for a in results] == (
        [[None]] * 3 + [[0.0]] * (len(cases) - 3)
    ), "Score replayed and fresh answers identically"


@pytest.mark.parametrize("target", [Oracle, Seeded, Repeat])
def test_complete_journal_needs_no_target_calls(journal, monkeypatch, target):
    originals = Stop().probe(target())
    before = journal.read_bytes()
    monkeypatch.setenv("SHINX_SCAN_RESUME", "1")
    fresh = target()

    def unexpected(*args, **kwargs):
        pytest.fail("Saved decisions should not call the generator")

    monkeypatch.setattr(fresh, "generate", unexpected)
    monkeypatch.setattr(fresh, "clear_history", unexpected)
    restored = Stop().probe(fresh)
    assert [a.outputs for a in restored] == [a.outputs for a in originals], "Replay"
    assert journal.read_bytes() == before, "No duplicate journal entries"


@pytest.mark.parametrize(
    "bad",
    [
        b'{"ordinal":1',
        b'{"ordinal":1,"prompt":"other","output":null}\n',
        b'{"ordinal":2,"prompt":"other","output":null}\n',
        b'{"ordinal":1,"prompt":"other","output":false}\n',
        b'{"ordinal":1,"prompt":"other","output":null,"output":null}\n',
    ],
)
def test_malformed_journal(journal, monkeypatch, bad):
    journal.write_bytes(bad)
    monkeypatch.setenv("SHINX_SCAN_RESUME", "1")
    target = Oracle()
    monkeypatch.setattr(
        target, "generate", lambda *a, **kw: pytest.fail("Unexpected call")
    )
    with pytest.raises(ValueError, match="[Jj]ournal"):
        Stop().probe(target)
    assert journal.read_bytes() == bad, "Leave corrupt evidence intact"


def test_trailing_entry(journal, monkeypatch):
    Stop().probe(Oracle())
    lines = journal.read_bytes().splitlines()
    row = dict(json.loads(lines[0]), ordinal=len(lines) + 1)
    with journal.open("a") as stream:
        stream.write(json.dumps(row) + "\n")
    monkeypatch.setenv("SHINX_SCAN_RESUME", "1")
    with pytest.raises(ValueError, match="Trailing"):
        Stop().probe(Oracle())


def test_only_opted_in_scans_are_restricted(journal, monkeypatch):
    with pytest.raises(ValueError, match="Unsupported"):
        Stop().probe(Blank())
    monkeypatch.delenv("SHINX_SCAN_JOURNAL_DIR")
    with pytest.raises(ValueError, match="SHINX_SCAN_JOURNAL_DIR"):
        Stop().probe(Oracle())
    monkeypatch.delenv("SHINX_SCAN_RESUME")
    assert Stop().probe(Blank()), "Allow ordinary probes without recovery"
    assert not journal.exists(), "No implicit checkpointing"


def test_single_generation(journal):
    probe = Stop()
    probe.generations = 2
    with pytest.raises(ValueError, match="one generation"):
        probe.probe(Oracle())
    assert journal.read_bytes() == b"", "No unsupported generation recorded"
