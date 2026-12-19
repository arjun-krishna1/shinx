"""Exercise control parity on synthetic scanner evidence and independent mutations."""

import json
import subprocess
import sys
from random import Random

import pytest
from test_mapping import _bundle

from scripts import compare_controls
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
