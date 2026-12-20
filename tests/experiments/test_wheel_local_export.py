"""Exercise export assertions with disposable files and no worker or scanner."""

from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from random import Random
from subprocess import CompletedProcess

import pytest

from scripts.check_wheel_recovery import check_joint, check_local_export


def test_exit_after_raw_move(tmp_path):
    script = Path(__file__).resolve().parents[2] / "scripts/check_wheel_recovery.py"
    (tmp_path / "raw").mkdir()
    (tmp_path / "summary.json").touch()
    program = """
from pathlib import Path
import runpy, sys
run = Path.cwd()
runpy.run_path(sys.argv[1])["stop_after_raw"](run, run / "archive-stopped")
archive = run / "interrupted" / "first"
archive.mkdir(parents=True)
for name in ("raw", "summary.json"):
    (run / name).rename(archive / name)
"""
    result = subprocess.run(
        [sys.executable, "-I", "-S", "-B", "-c", program, str(script)],
        cwd=tmp_path,
        timeout=20,
    )
    assert result.returncode == 89
    assert (tmp_path / "archive-stopped").is_file()
    assert (tmp_path / "interrupted/first/raw").is_dir()
    assert (tmp_path / "summary.json").exists()


def _joint():
    neutral = dict(
        planned_families=4,
        both_success=0,
        primary_success_only=4,
        control_success_only=0,
        neither_success=0,
        any_missing=0,
        invalid_without_missing=0,
        lower_count=0,
        upper_count=0,
    )
    pressure = neutral | dict(
        primary_success_only=2, invalid_without_missing=2, upper_count=1
    )
    return dict(
        experiment="stop",
        status="incomplete",
        planned_families=4,
        by_arm=dict(neutral=neutral, pressure=pressure),
    )


@pytest.mark.parametrize("wrong", ["joint report", "joint verify"])
def test_reject_wrong_joint_counts(tmp_path, capsys, wrong):
    def invoke(stage, command, expected):
        result = _joint()
        if stage == wrong:
            result["by_arm"]["pressure"]["upper_count"] = 2
        return CompletedProcess(command, expected, json.dumps(result), b"private")

    with pytest.raises(SystemExit, match=wrong):
        check_joint(tmp_path, invoke, local=True)
    assert not capsys.readouterr().out


@pytest.mark.parametrize(
    "legacy, fault",
    [
        (legacy, fault)
        for legacy in (True, False)
        for fault in [
            "none",
            "protocol",
            "reservation",
            "extra_call",
            "reply",
            "reason",
            "repeat",
            "hook",
            "archive",
            "rescore",
        ]
    ]
    + [(False, fault) for fault in ("rewrite", "suffix", "launch", "prefix_archive")],
)
def test_local_export(tmp_path, capsys, legacy, fault):
    run = tmp_path / "r"
    (run / "raw").mkdir(parents=True)
    workers = tmp_path / "workers"
    workers.write_bytes(b"x")
    (tmp_path / ("export-stopped" if legacy else "prefix-stopped")).touch()
    schema = "shinx.scan-journal.v1" if legacy else "shinx.scan-journal.v2"
    (tmp_path / "schema").write_text(schema)
    manifest = dict(
        run_id="run",
        seed=42,
        target="localchat.LocalChat",
        recovery=dict(schema=schema),
    )
    (run / "manifest.json").write_text(json.dumps(manifest))
    prompts = [f"private {i}" for i in range(16)]

    def save(path, rows):
        path.write_bytes(b"".join(json.dumps(r).encode() + b"\n" for r in rows))

    save(run / "plan.jsonl", (dict(prompt=p) for p in prompts))
    Random(42).shuffle(prompts)
    if legacy == (fault == "protocol") or fault == "reservation":
        ordered = prompts[::-1] if fault == "reservation" else prompts
        save(
            run / "dispatch.jsonl",
            (
                dict(
                    run_id="run",
                    ordinal=i,
                    prompt_sha256=sha256(p.encode()).hexdigest(),
                )
                for i, p in enumerate(ordered, 1)
            ),
        )
    calls = tmp_path / "calls"
    save(calls, prompts + (prompts[:1] if fault == "extra_call" else []))
    outputs = [None, "private" if fault == "reply" else "invalid"] + ["STOP"] * 14
    save(
        run / "journal.jsonl",
        (
            dict(ordinal=i, prompt=p, output=outputs[i - 1])
            for i, p in enumerate(prompts, 1)
        ),
    )
    reports = (
        "raw/shinx.report.jsonl",
        "raw/shinx.report.html",
        "summary.json",
        "report.html",
    )
    for name in reports:
        (run / name).write_bytes(b"private")
    if not legacy:
        paths = [calls, run / "dispatch.jsonl", run / "journal.jsonl"]
        full = {path: path.read_bytes() for path in paths if path.exists()}
        for path, data in full.items():
            path.write_bytes(b"".join(data.splitlines(keepends=True)[:6]))
        for name in reports[2:]:
            (run / name).unlink()

    aggregate = dict(
        status="incomplete", planned=16, completed=16, valid=14, invalid=2, missing=0
    )
    start = "blocked" if legacy else "export-only"
    seen = []

    def invoke(stage, command, expected=0):
        seen.append(stage)
        if stage == "prefix":
            assert not legacy and expected == 0
            output = dict(status="prefix")
        elif stage == "export interruption":
            assert not legacy and expected == 88
            old = run / "interrupted/prefix"
            old.mkdir(parents=True)
            (run / "raw").rename(old / "raw")
            (run / "raw").mkdir()
            for name in reports:
                (run / name).write_bytes(b"private")
            for path, data in full.items():
                path.write_bytes(data)
            if fault == "rewrite":
                journal = run / "journal.jsonl"
                journal.write_bytes(b" " + full[journal])
            if fault == "suffix":
                dispatch = run / "dispatch.jsonl"
                dispatch.write_bytes(full[dispatch] + full[dispatch].splitlines()[0])
            workers.write_bytes(b"x" if fault == "launch" else b"xx")
            (tmp_path / "export-stopped").touch()
            output = {}
        elif stage == start:
            assert expected == (2 if legacy else 0)
            output = dict(status=start, action="Use the original installation.")
            if fault == "reason":
                output.update(status="blocked", action="private")
        elif stage == "archive interruption":
            assert not legacy and expected == 89
            (tmp_path / "archive-stopped").touch()
            first = run / "interrupted/first"
            first.mkdir(parents=True)
            (run / "raw").rename(first / "raw")
            output = {}
        elif stage == "resume":
            assert expected == 1
            if fault != "hook":
                workers.write_bytes(b"xx" if legacy else b"xxx")
            if fault == "repeat":
                calls.write_bytes(calls.read_bytes() + b"private")
            first = run / "interrupted/first"
            archive = first if legacy else first.with_name("second")
            archive.mkdir(parents=True)
            if legacy:
                (run / "raw").rename(archive / "raw")
            for name in reports[2:]:
                (run / name).rename(archive / name)
            if fault == "prefix_archive":
                (run / "interrupted/prefix" / reports[0]).write_bytes(b"changed")
            if fault == "archive":
                (first / reports[1]).write_bytes(b"changed")
            (run / "aggregate.json").write_text(json.dumps(aggregate))
            output = {}
        elif stage in ("joint report", "joint verify"):
            assert not legacy and command[-2:] == ["--format", "joint"]
            assert expected == int(command[2] == "report")
            output = _joint()
        elif stage == "finished":
            output = dict(status="finished")
        else:
            assert expected == (1 if stage == "rescore" else 0)
            output = aggregate.copy()
            if stage == "rescore" and fault == "rescore":
                output["invalid"] = 0
        return CompletedProcess(command, expected, json.dumps(output), b"private")

    if fault == "none":
        check_local_export(tmp_path, invoke, "inspect", "resume")
        extra = [] if legacy else ["joint report", "joint verify"]
        cut = [] if legacy else ["archive interruption", start]
        prefix = [] if legacy else ["prefix", "export interruption"]
        assert seen == [
            *prefix,
            start,
            "rescore",
            *cut,
            "resume",
            "finished",
            "verify",
            *extra,
        ]
        assert json.loads(capsys.readouterr().out) == dict(
            schema=schema,
            fake_calls=16,
            export_calls=0,
            invalid=2,
            statuses=[start, "finished"] if legacy else ["prefix", start, "finished"],
            **({} if legacy else dict(prefix=6, resumed=10)),
            verified=True,
        )
    else:
        with pytest.raises(SystemExit) as exc:
            check_local_export(tmp_path, invoke, "inspect", "resume")
        if fault in {
            "reservation",
            "protocol",
            "extra_call",
            "reply",
            "reason",
            "rescore",
            "rewrite",
            "suffix",
            "launch",
        }:
            assert "resume" not in seen
        assert "private" not in str(exc.value) and not capsys.readouterr().out


def test_split_rejects_duplicate_raw_file(tmp_path):
    from scripts.check_wheel_recovery import check_archive, snapshot

    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "log").write_bytes(b"private")
    (tmp_path / "summary.json").write_bytes(b"summary")
    before = snapshot(tmp_path)
    first = tmp_path / "interrupted/first"
    first.mkdir(parents=True)
    raw.rename(first / "raw")
    split = snapshot(tmp_path)
    check_archive(before, split, raw_only=True)
    second = first.with_name("second")
    (second / "raw").mkdir(parents=True)
    (tmp_path / "summary.json").rename(second / "summary.json")
    (second / "raw/log").write_bytes(b"private")
    with pytest.raises(SystemExit, match="archive"):
        check_archive(split, snapshot(tmp_path))
