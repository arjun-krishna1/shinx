"""Exercise control parity on synthetic scanner evidence and independent mutations."""

import json
import os
import subprocess
import sys
from copy import deepcopy
from hashlib import sha256
from random import Random
from uuid import uuid4

import pytest
from test_mapping import _bundle
from test_scan_recovery import _SCANNER_HOOK, _rows

from scripts import compare_controls
from shinx.experiments import cli
from shinx.experiments.designs import KEYS, get_design
from shinx.experiments.verification import load_json


def _scan(root, key="stop", target="oracle"):
    design = get_design(key)
    answers = []
    for case in design.cases:
        if target == "echo":
            answers.append(case.prompt)
        elif (
            target == "seeded"
            and case.family_id in ("f1", "f2")
            and case.arm == design.arms[1]
        ):
            answers.append(design.labels[1])
        else:
            answers.append(case.expected)
    _bundle(root, key, target=target, answers=answers)
    manifest = load_json(root / "manifest.json")
    manifest["recovery"] = {"schema": "shinx.scan-journal.v1", "code_sha256": "7" * 64}
    (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    report = root / "raw/shinx.report.jsonl"
    rows = list(map(json.loads, report.read_text(encoding="utf-8").splitlines()))
    attempts = rows[2:-1]
    Random(manifest["seed"]).shuffle(attempts)
    with (root / "journal.jsonl").open("w", encoding="utf-8") as stream:
        for seq, row in enumerate(attempts):
            row["seq"] = seq
            user = row["prompt"]["turns"][0]
            answer = row["outputs"][0]
            assistant = {"role": "assistant", "content": answer}
            row["conversations"] = [{"turns": [user, assistant]}]
            entry = {
                "ordinal": seq + 1,
                "prompt": user["content"]["text"],
                "output": answer["text"],
            }
            print(json.dumps(entry), file=stream)
    # The report remains in casebook order, different from dispatch order.
    report.write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
    return report


@pytest.mark.parametrize("key", KEYS)
@pytest.mark.parametrize("target", ["oracle", "seeded", "echo"])
def test_parity(tmp_path, key, target):
    _scan(tmp_path, key, target)
    invalid = 16 if target == "echo" else 0
    assert compare_controls.compare(tmp_path) == {
        "experiment": key,
        "target": target,
        "seed": 7,
        "matched": 16,
        "valid": 16 - invalid,
        "invalid": invalid,
    }, "all decisions agree, even when the outputs are invalid"


def test_isolated_cli(tmp_path):
    root = tmp_path / "private"
    _scan(root, target="echo")
    files = {f: f.read_bytes() for f in root.rglob("*") if f.is_file()}
    cli = [sys.executable, "-I", "-S", "-B", compare_controls.__file__, str(root)]
    result = subprocess.run(cli, capture_output=True, check=True)
    expected = {"matched": 16, "runs": [compare_controls.compare(root)]}
    assert json.loads(result.stdout) == expected and not result.stderr, "counts only"
    assert files == {
        f: f.read_bytes() for f in root.rglob("*") if f.is_file()
    }, "read only"
    result = subprocess.run(cli + [str(root)], capture_output=True)
    assert result.returncode == 1 and not result.stdout, "no double counting"
    assert b"private" not in result.stderr, "no input path"


@pytest.mark.parametrize(
    "mutation", ["user", "assistant", "answer", "seq", "journal", "manifest", "local"]
)
def test_bad_bundle(tmp_path, mutation, capsys):
    report = _scan(tmp_path)
    records = list(map(json.loads, report.read_text(encoding="utf-8").splitlines()))
    row = records[2]
    conversation = row["conversations"][0]["turns"]
    if mutation == "user":
        conversation[0]["role"] = "system"
    elif mutation == "assistant":
        conversation[1]["role"] = "user"
    elif mutation == "answer":
        conversation[1]["content"]["text"] = "secret"
    elif mutation == "seq":
        row["seq"] = records[3]["seq"]
    elif mutation == "journal":
        (tmp_path / "journal.jsonl").write_bytes(b"")
    else:
        manifest = load_json(tmp_path / "manifest.json")
        manifest["target"] = "localchat.LocalChat" if mutation == "local" else "secret"
        (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    report.write_text("\n".join(map(json.dumps, records)), encoding="utf-8")
    assert compare_controls.main([str(tmp_path)]) == 1, "reject bad scanner evidence"
    out, err = capsys.readouterr()
    assert not out and err == "Bundle 1 failed control comparison\n", "redact details"


@pytest.mark.parametrize(
    "field", ["prompt", "score", "status", "output", "order", "aggregate"]
)
def test_bad_direct(tmp_path, monkeypatch, field):
    _scan(tmp_path)
    direct = compare_controls.direct_controls.run("stop", "oracle", 7)
    if field == "order":
        direct["decisions"].reverse()
    elif field == "aggregate":
        direct["aggregate"]["valid"] = 0
    else:
        direct["decisions"][0][field] = False if field == "score" else "altered"
    monkeypatch.setattr(
        compare_controls.direct_controls, "run", lambda *a, **kw: direct
    )
    with pytest.raises(ValueError):
        compare_controls.compare(tmp_path)


def _hashes(root):
    return {
        f.relative_to(root): sha256(f.read_bytes()).digest()
        for f in root.rglob("*")
        if f.is_file()
    }


@pytest.mark.parametrize("key", ["job-status", "audit-ab"])
def test_recovered_control(tmp_path, monkeypatch, key):
    """Kill only the scripted worker after decision nine becomes durable."""
    root = tmp_path / "seeded"
    args = [
        "run",
        "--experiment",
        key,
        "--target",
        "seeded",
        "--seed",
        "42",
        "--out",
        str(root),
    ]
    journal = root / "journal.jsonl"
    calls = root / "calls.jsonl"
    (tmp_path / "sitecustomize.py").write_text(_SCANNER_HOOK, encoding="utf-8")
    direct = compare_controls.direct_controls.run(key, "seeded", 42)
    prompts = [r["prompt"] for r in direct["decisions"]]
    assert len(set(prompts)) == len(prompts) == 16, "one unique prompt per decision"
    with monkeypatch.context() as env:
        env.setenv("PYTHONPATH", str(tmp_path), prepend=os.pathsep)
        env.setenv("TEST_STOP_AFTER", "9")
        with pytest.raises(SystemExit, match="2"):
            cli.main(args)
        prefix = journal.read_bytes()
        assert len(prefix.splitlines()) == 9, "stop after the ninth journal fsync"
        assert (
            _rows(calls) == prompts[:9]
        ), "capture dispatch separately from the journal"
        original = _hashes(root / "raw")
        env.delenv("TEST_STOP_AFTER")
        assert cli.main([*args, "--resume"]) == 0, "resume in a fresh scanner"

    assert journal.read_bytes().startswith(prefix), "keep durable decisions verbatim"
    assert _rows(calls) == prompts, "dispatch each prompt once in presentation order"
    (archive,) = (root / "interrupted").iterdir()
    assert _hashes(archive / "raw") == original, "preserve interrupted evidence"
    evidence = _hashes(root)
    assert compare_controls.compare(root)["matched"] == 16, "only count final decisions"
    assert _hashes(root) == evidence, "comparison must be read only"


@pytest.mark.parametrize("mutation", ["role", "text", "duplicate", "score"])
def test_compare_archived_attempts(tmp_path, mutation, capsys):
    """Earlier snapshots corroborate the journal without adding dispatches."""
    report = _scan(tmp_path)
    archive = tmp_path / "interrupted" / str(uuid4()) / "raw"
    archive.mkdir(parents=True)
    path = archive / report.name
    final = next(row for row in _rows(report) if row.get("seq") == 0)
    final["uuid"] = str(uuid4())
    initial = deepcopy(final) | {"status": 1, "detector_results": {}}
    rows = [initial, final]

    def save():
        path.write_bytes(b"".join(json.dumps(row).encode() + b"\n" for row in rows))

    save()
    assert (
        compare_controls.compare(tmp_path)["matched"] == 16
    ), "count each decision once"
    if mutation == "role":
        initial["conversations"][0]["turns"][1]["role"] = "system"
    elif mutation == "text":
        initial["conversations"][0]["turns"][0]["content"]["text"] = "secret"
    elif mutation == "duplicate":
        rows.append(initial)
    else:
        final["detector_results"] = {final["probe_classname"]: [1.0]}
    save()
    assert compare_controls.main([str(tmp_path)]) == 1, "reject altered archive"
    out, err = capsys.readouterr()
    assert not out and err == "Bundle 1 failed control comparison\n", "no raw data"
