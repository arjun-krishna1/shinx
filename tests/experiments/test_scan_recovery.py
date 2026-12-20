"""Interrupt a paired scanner after a durable answer and resume in a new process."""

import json
import os
from pathlib import Path
from random import Random
from uuid import UUID

import pytest

from shinx.experiments import cli
from shinx.experiments.journal import Journal, _lock

# Only loaded by the scanner subprocess during the interruption test. Count
# real model calls independently of both journal writes and report records.
_SCANNER_HOOK = """
import json
import os
from pathlib import Path

if os.environ.get("SHINX_SCAN_JOURNAL_DIR"):
    from shinx.generators.shinx import Seeded

    directory = Path(os.environ["SHINX_SCAN_JOURNAL_DIR"])
    journal = directory / "journal.jsonl"
    original_call = Seeded._call_model
    original_sync = os.fsync
    synced = 0

    def record(self, prompt, generations_this_call=1):
        with (directory / "calls.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(prompt.last_message().text) + "\\n")
        return original_call(self, prompt, generations_this_call)

    def interrupt(fd):
        global synced
        original_sync(fd)
        if journal.exists() and os.path.samestat(os.fstat(fd), journal.stat()):
            synced += 1
            if synced == int(os.environ.get("TEST_STOP_AFTER", "0")):
                os._exit(87)

    Seeded._call_model = record
    os.fsync = interrupt
"""


def _install_scanner_hook(env, tmp_path, stop_after):
    # sitecustomize runs before python -m adds the working directory. CI
    # installs dependencies only, so load the same package as the parent.
    (tmp_path / "sitecustomize.py").write_text(_SCANNER_HOOK, encoding="utf-8")
    paths = os.pathsep.join(
        (str(tmp_path), str(Path(cli.__file__).resolve().parents[2]))
    )
    env.setenv("PYTHONPATH", paths, prepend=os.pathsep)
    env.setenv("TEST_STOP_AFTER", str(stop_after))


def _args(root, target="seeded", seed=0):
    return [
        "run",
        "--experiment",
        "stop",
        "--target",
        target,
        "--seed",
        str(seed),
        "--out",
        str(root),
    ]


def _rows(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def test_resume_after_fsync(tmp_path, monkeypatch):
    root = tmp_path / "run"
    clean = tmp_path / "clean"
    journal = root / "journal.jsonl"
    manifest = root / "manifest.json"
    with monkeypatch.context() as env:
        _install_scanner_hook(env, tmp_path, 5)
        with pytest.raises(SystemExit, match="2"):
            cli.main(_args(root))
        saved = journal.read_bytes()
        assert len(saved.splitlines()) == 5, "Crash immediately after the fifth fsync"
        assert _rows(root / "calls.jsonl") == [
            row["prompt"] for row in _rows(journal)
        ], "Every recorded call should have a durable response"
        run_id = json.loads(manifest.read_bytes())["run_id"]
        failed_log = (root / "raw" / "console.log").read_bytes()
        env.delenv("TEST_STOP_AFTER")
        assert cli.main([*_args(root), "--resume"]) == 0, "Resume the stopped scan"

    assert json.loads(manifest.read_bytes())["run_id"] == run_id, "Keep the run ID"
    assert journal.read_bytes().startswith(saved), "Leave saved bytes intact"
    calls = _rows(root / "calls.jsonl")
    assert len(calls) == len(set(calls)) == 16, "Call the target once per decision"
    assert calls == [row["prompt"] for row in _rows(journal)], "Skip saved prompts"
    (archive,) = (root / "interrupted").iterdir()
    assert UUID(archive.name).version == 4, "Give the failed scan its own directory"
    assert (
        archive / "raw" / "console.log"
    ).read_bytes() == failed_log, "Preserve the failed scanner log"
    assert cli.main(["verify", str(root)]) == 0, "Verify the recovered bundle"
    assert cli.main(_args(clean)) == 0, "Complete a reference scan"
    assert (
        journal.read_bytes() == (clean / "journal.jsonl").read_bytes()
    ), "Recover the exact uninterrupted prompt and answer sequence"
    assert (root / "aggregate.json").read_bytes() == (
        clean / "aggregate.json"
    ).read_bytes(), "Recovered counts must match the uninterrupted scan"
    with pytest.raises(SystemExit, match="2"):
        cli.main([*_args(root), "--resume"])
    assert len(list((root / "interrupted").iterdir())) == 1, "Reject finished runs"


@pytest.fixture
def interrupted(tmp_path, monkeypatch):
    root = tmp_path / "run"

    def stop_before_first_answer(command, **kwargs):
        assert (root / "journal.jsonl").read_bytes() == b"", "Journal before startup"
        return 87

    monkeypatch.setattr(cli, "_run_scanner", stop_before_first_answer)
    with pytest.raises(SystemExit, match="2"):
        cli.main(_args(root))

    def forbidden(*args, **kwargs):
        pytest.fail("A rejected resume must not launch a scanner")

    monkeypatch.setattr(cli, "_run_scanner", forbidden)
    return root


@pytest.mark.parametrize("change", ["seed", "target", "plan", "source"])
def test_resume_rejects_changes(interrupted, change):
    args = _args(interrupted)
    if change == "seed":
        args = _args(interrupted, seed=1)
    elif change == "target":
        args = _args(interrupted, target="oracle")
    elif change == "plan":
        with (interrupted / "plan.jsonl").open("ab") as stream:
            stream.write(b"\n")
    elif change == "source":
        path = interrupted / "manifest.json"
        manifest = json.loads(path.read_bytes())
        manifest["recovery"]["code_sha256"] = "0" * 64
        path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(SystemExit, match="2"):
        cli.main([*args, "--resume"])
    assert (interrupted / "raw" / "console.log").is_file(), "Keep interrupted logs"
    assert not (interrupted / "journal.jsonl").read_bytes(), "Keep the saved prefix"


@pytest.mark.parametrize("filename", [".run.lock", ".scanner.lock"])
def test_resume_rejects_busy_run(interrupted, filename):
    with (interrupted / filename).open("a+b") as stream:
        _lock(stream)
        with pytest.raises(SystemExit, match="2"):
            cli.main([*_args(interrupted), "--resume"])
    assert (interrupted / "raw" / "console.log").is_file(), "Leave the busy run alone"


def test_resume_empty_journal(interrupted, monkeypatch):
    launches = []

    def stop_again(command, **kwargs):
        launches.append(kwargs["env"])
        return 87

    monkeypatch.setattr(cli, "_run_scanner", stop_again)
    with pytest.raises(SystemExit, match="2"):
        cli.main([*_args(interrupted), "--resume"])
    (environment,) = launches
    assert environment["SHINX_SCAN_RESUME"] == "1", "Explicitly resume an empty prefix"
    assert environment["SHINX_SCAN_JOURNAL_DIR"] == str(
        interrupted.resolve()
    ), "Reuse the original run journal"


def test_resume_rejects_active_scanner(interrupted):
    with Journal(interrupted, resume=True):
        with pytest.raises(SystemExit, match="2"):
            cli.main([*_args(interrupted), "--resume"])
    assert not (interrupted / "interrupted").exists(), "Never move active evidence"


def test_resume_rejects_altered_control_reply(interrupted):
    cases = _rows(interrupted / "plan.jsonl")
    Random(0).shuffle(cases)
    with Journal(interrupted, resume=True) as journal:
        journal.wrap(lambda prompt: "unexpected")(cases[0]["prompt"])
        journal.finish()
    with pytest.raises(SystemExit, match="2"):
        cli.main([*_args(interrupted), "--resume"])
    assert not (interrupted / "interrupted").exists(), "Validate before moving logs"


@pytest.mark.parametrize("changed", ["launch", "source"])
def test_stale_scanner_child(interrupted, monkeypatch, changed):
    from shinx.experiments import scan_worker

    monkeypatch.setenv("SHINX_SCAN_JOURNAL_DIR", str(interrupted))
    current = (interrupted / "raw" / ".launch").read_text(encoding="ascii")
    monkeypatch.setenv("SHINX_SCAN_LAUNCH", current if changed == "source" else "old")
    monkeypatch.setenv("SHINX_SCAN_CODE", "0" * 64)
    reason = "Superseded" if changed == "launch" else "sources differ"
    with pytest.raises(ValueError, match=reason):
        scan_worker.main()


def test_local_identity_includes_templates_and_vocabulary(tmp_path):
    (tmp_path / "config.json").write_bytes(b"{}")
    (tmp_path / "model.safetensors").touch()
    (tmp_path / "chat_templates").mkdir()
    template = tmp_path / "chat_templates" / "default.jinja"
    template.write_bytes(b"one")
    vocab = tmp_path / "vocab.tiktoken"
    vocab.write_bytes(b"vocab")
    original = cli._local_settings(tmp_path)
    template.write_bytes(b"two")
    changed = cli._local_settings(tmp_path)
    assert original != changed
    vocab.write_bytes(b"more")
    assert changed != cli._local_settings(tmp_path)


def test_scanner_captures_late_cleanup_warning(tmp_path):
    """A helper still owns stderr when the scanner exits abruptly."""
    import sys

    log = tmp_path / "console.log"
    helper = (
        "import sys, time; time.sleep(0.15); "
        "sys.stderr.buffer.write(b'cleanup warning')"
    )
    child = """
import os, subprocess, sys
sys.stdout.buffer.write(b'x' * 200000)
sys.stdout.buffer.flush()
subprocess.Popen([sys.executable, '-I', '-S', '-c', sys.argv[1]],
                 stdout=subprocess.DEVNULL, stderr=sys.stderr)
os._exit(87)
"""
    with log.open("wb") as stream:
        code = cli._run_scanner(
            [sys.executable, "-I", "-S", "-c", child, helper],
            stream=stream,
            env=os.environ.copy(),
        )
    assert code == 87, "Keep the scanner's exit status"
    assert log.read_bytes() == b"x" * 200000 + b"cleanup warning"


@pytest.mark.parametrize("archived", [False, True])
@pytest.mark.parametrize("name", ["summary.json", "report.html"])
def test_resume_rejects_export_with_short_journal(interrupted, archived, name):
    """Either surviving export means every scan response was already saved."""
    directory = interrupted
    if archived:
        directory = interrupted / "interrupted" / "previous"
        directory.mkdir(parents=True)
    (directory / name).write_bytes(b"partial export")

    def snapshot():
        return {
            p.relative_to(interrupted): p.read_bytes()
            for p in interrupted.rglob("*")
            if p.is_file()
        }

    before = snapshot()
    with pytest.raises(SystemExit, match="^2$"):
        cli.main([*_args(interrupted), "--resume"])
    assert snapshot() == before, "Preserve evidence and never launch a scanner"


def test_resume_after_export_failure_replays_complete_journal(tmp_path, monkeypatch):
    root = tmp_path / "run"
    save = cli._save

    def stop(path, data):
        if path.name == "aggregate.json":
            raise OSError("Interrupted aggregate export")
        save(path, data)

    _install_scanner_hook(monkeypatch, tmp_path, 0)
    with monkeypatch.context() as env:
        env.setattr(cli, "_save", stop)
        with pytest.raises(SystemExit, match="^2$"):
            cli.main(_args(root))
    calls = (root / "calls.jsonl").read_bytes()
    assert len(calls.splitlines()) == 16, "Every response preceded the export"
    (root / "raw/shinx.report.jsonl").unlink()
    assert cli.main([*_args(root), "--resume"]) == 0, "Complete journal permits replay"
    assert (
        root / "calls.jsonl"
    ).read_bytes() == calls, "No new requests during recovery"
    assert cli.main(["verify", str(root)]) == 0, "Recovered scan must verify"
