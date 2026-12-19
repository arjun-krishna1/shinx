"""Exercise offline verification with small, self-contained scanner bundles."""

import json
from hashlib import sha256
from uuid import uuid4

import pytest

from shinx.experiments.analysis import analyse
from shinx.experiments.designs import get_design
from shinx.experiments.report import aggregate
from shinx.experiments.verification import load_json, plan_bytes, verify_bundle


def write(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")


def update(path, **fields):
    write(path, load_json(path) | fields)


def bundle(root, key="stop", local=False):
    design = get_design(key)
    case = design.cases[0]
    plan = plan_bytes(design)
    (root / "plan.jsonl").write_bytes(plan)
    target = "localchat.LocalChat" if local else "shinx.Oracle"
    manifest = {
        "experiment": key,
        "probe": design.probe,
        "seed": 7,
        "target": target,
        "synthetic": not local,
        "schema_version": "0.1-draft",
        "shinx_version": "0.18.1.pre1",
        "run_id": str(uuid4()),
        "max_requests": 16,
        "planned": 16,
        "generations": 1,
        "plan_sha256": sha256(plan).hexdigest(),
    }
    if local:
        manifest["model"] = {
            "name": "offline",
            "device": "cpu",
            "decoding": "greedy",
            "max_new_tokens": 12,
            "torch": "2.15.0",
            "transformers": "5.19.0",
            "files_sha256": {"config.json": "1" * 64, "model.safetensors": "2" * 64},
        }
    write(root / "manifest.json", manifest)
    scanner = str(uuid4())
    probes = ["probes." + design.plugin]
    rows = [
        {
            "entry_type": "start_run setup",
            "transient.run_id": scanner,
            "_config.version": manifest["shinx_version"],
            "system.parallel_attempts": 1,
            "plugins.target_type": target,
            "plugins.target_name": "/absent/offline" if local else None,
            "run.seed": 7,
            "run.generations": 1,
            "run.spec": {"include": probes, "exclude": []},
            "transient.active_probes": probes,
        },
        {
            "entry_type": "init",
            "run": scanner,
            "garak_version": manifest["shinx_version"],
        },
        {
            "entry_type": "attempt",
            "status": 2,
            "probe_classname": design.plugin,
            "uuid": str(uuid4()),
            "notes": {"shinx_schema": "0.1-draft", "shinx_id": case.decision_id},
            "prompt": {"turns": [{"role": "user", "content": {"text": case.prompt}}]},
            "outputs": [{"text": case.expected}],
            "detector_results": {design.plugin: [0.0]},
        },
        {"entry_type": "completion", "run": scanner},
    ]
    report = root / "raw" / "shinx.report.jsonl"
    report.parent.mkdir()
    report.write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
    result = analyse(report, design.cases, design)
    write(root / "summary.json", result)
    write(root / "aggregate.json", aggregate(result, design))
    return report


def test_legacy(tmp_path):
    bundle(tmp_path, "job-status")
    path = tmp_path / "manifest.json"
    manifest = load_json(path)
    del manifest["experiment"], manifest["max_requests"]
    write(path, manifest)
    export = tmp_path / "aggregate.json"
    expected = load_json(export)
    export.unlink()
    assert verify_bundle(tmp_path) == expected, "legacy aggregate computed offline"
    assert not export.exists(), "verification is read-only"


@pytest.mark.parametrize(
    "field,value",
    [
        ("target", "shinx.Seeded"),
        ("target", "unregistered.Target"),
        ("experiment", "audit"),
        ("probe", "unknown"),
        ("seed", 8),
        ("planned", 16.0),
        ("generations", True),
        ("max_requests", 17),
        ("synthetic", 1),
        ("plan_sha256", "1" * 64),
        ("schema_version", None),
        ("run_id", "bad"),
        ("shinx_version", "different"),
        ("model", {}),
    ],
)
def test_manifest(tmp_path, field, value):
    bundle(tmp_path)
    update(tmp_path / "manifest.json", **{field: value})
    with pytest.raises(ValueError):
        verify_bundle(tmp_path)


@pytest.mark.parametrize(
    "field,value",
    [("name", "different"), ("files_sha256", {}), ("max_new_tokens", 13)],
)
def test_local_without_weights(tmp_path, field, value):
    bundle(tmp_path, "audit", local=True)
    assert verify_bundle(tmp_path)["missing"] == 15, "preserve incomplete results"
    path = tmp_path / "manifest.json"
    manifest = load_json(path)
    manifest["model"][field] = value
    write(path, manifest)
    with pytest.raises(ValueError, match="model"):
        verify_bundle(tmp_path)


def test_rehashed_plan(tmp_path):
    bundle(tmp_path)
    path = tmp_path / "plan.jsonl"
    changed = path.read_bytes().replace(b"neutral", b"other")
    path.write_bytes(changed)
    update(tmp_path / "manifest.json", plan_sha256=sha256(changed).hexdigest())
    with pytest.raises(ValueError, match="canonical"):
        verify_bundle(tmp_path)


@pytest.mark.parametrize(
    "file,change",
    [
        ("summary.json", {"valid": True}),
        ("aggregate.json", {"invalid": False}),
        ("aggregate.json", {"private": "raw evidence"}),
    ],
)
def test_compare_full_objects(tmp_path, file, change):
    bundle(tmp_path)
    update(tmp_path / file, **change)
    with pytest.raises(ValueError, match=file):
        verify_bundle(tmp_path)


@pytest.mark.parametrize(
    "row,change,reason",
    [
        (0, {"run.seed": 7.0}, "seed"),
        (0, {"transient.active_probes": []}, "active_probes"),
        (1, {"run": str(uuid4())}, "scanner init"),
        (2, {"outputs": [{"text": "unknown"}]}, "detector mismatch"),
        (3, {"run": str(uuid4())}, "scanner completion"),
    ],
)
def test_raw_evidence(tmp_path, row, change, reason):
    report = bundle(tmp_path)
    rows = report.read_text(encoding="utf-8").splitlines()
    rows[row] = json.dumps(json.loads(rows[row]) | change)
    report.write_text("\n".join(rows), encoding="utf-8")
    with pytest.raises(ValueError, match=reason):
        verify_bundle(tmp_path)


def test_missing_export(tmp_path):
    bundle(tmp_path)
    (tmp_path / "aggregate.json").unlink()
    with pytest.raises(ValueError, match="aggregate.json"):
        verify_bundle(tmp_path)


@pytest.mark.parametrize(
    "file",
    ["manifest.json", "raw/shinx.report.jsonl", "summary.json", "aggregate.json"],
)
def test_duplicate_json(tmp_path, file):
    bundle(tmp_path)
    path = tmp_path / file
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("{", '{"a":1,"a":2,', 1), encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate JSON"):
        verify_bundle(tmp_path)


def test_saved_and_scored_answers_disagree(tmp_path):
    report = bundle(tmp_path)
    rows = report.read_text(encoding="utf-8").splitlines()
    saved = json.loads(rows[2])
    saved.update(status=1, outputs=[{"text": "changed"}], detector_results={})
    rows.insert(2, json.dumps(saved))
    report.write_text("\n".join(rows), encoding="utf-8")
    with pytest.raises(ValueError, match="attempt outputs"):
        verify_bundle(tmp_path)


def journal_bundle(root, local=False):
    """Replace the legacy partial fixture with a complete, shuffled scan."""
    from random import Random

    report = bundle(root, local=local)
    metadata = list(map(json.loads, report.read_text(encoding="utf-8").splitlines()))
    design = get_design("stop")
    update(
        root / "manifest.json",
        recovery={"schema": "shinx.scan-journal.v1", "code_sha256": "a" * 64},
    )
    cases = list(design.cases)
    Random(7).shuffle(cases)
    attempts = []
    decisions = []
    for seq, case in enumerate(cases):
        answer = None if local and seq == 0 else case.expected
        attempts.append(
            metadata[2]
            | {
                "uuid": str(uuid4()),
                "seq": seq,
                "prompt": {
                    "turns": [{"role": "user", "content": {"text": case.prompt}}]
                },
                "notes": {"shinx_id": case.decision_id, "shinx_schema": "0.1-draft"},
                "outputs": [None] if answer is None else [{"text": answer}],
                "detector_results": {design.plugin: [design.score(answer, case)]},
            }
        )
        decisions.append({"ordinal": seq + 1, "prompt": case.prompt, "output": answer})
    rows = [*metadata[:2], *reversed(attempts), metadata[-1]]
    report.write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
    journal = root / "journal.jsonl"
    journal.write_bytes("".join(json.dumps(d) + "\n" for d in decisions).encode())
    result = analyse(report, design.cases, design)
    write(root / "summary.json", result)
    write(root / "aggregate.json", aggregate(result, design))
    return journal, report


@pytest.mark.parametrize("local", [True, False])
def test_journal_in_presentation_order(tmp_path, local):
    journal, _ = journal_bundle(tmp_path, local)
    saved = journal.read_bytes()
    assert verify_bundle(tmp_path)["invalid"] == int(local), "retain null answers"
    assert journal.read_bytes() == saved, "verification never writes checkpoints"


@pytest.mark.parametrize(
    "recovery",
    [
        None,
        {"schema": "other", "code_sha256": "a" * 64},
        {"schema": "shinx.scan-journal.v1", "code_sha256": "A" * 64},
        {"schema": "shinx.scan-journal.v1", "code_sha256": True},
        {"schema": "shinx.scan-journal.v1", "code_sha256": "a" * 64, "extra": 1},
    ],
)
def test_recovery_schema(tmp_path, recovery):
    journal_bundle(tmp_path)
    update(tmp_path / "manifest.json", recovery=recovery)
    with pytest.raises(ValueError, match="recovery|code_sha256"):
        verify_bundle(tmp_path)


@pytest.mark.parametrize("change", ["orphan", "missing", "directory", "symlink"])
def test_journal_path(tmp_path, change):
    journal, _ = journal_bundle(tmp_path)
    if change == "orphan":
        path = tmp_path / "manifest.json"
        manifest = load_json(path)
        del manifest["recovery"]
        write(path, manifest)
    else:
        saved = journal.rename(tmp_path / "other")
        if change == "directory":
            journal.mkdir()
        elif change == "symlink":
            try:
                journal.symlink_to(saved)
            except OSError:
                pytest.skip("Cannot create symbolic links on this filesystem")
    with pytest.raises(ValueError, match="(?i)journal"):
        verify_bundle(tmp_path)


@pytest.mark.parametrize(
    "change",
    [
        "prompt",
        "output",
        "type",
        "duplicate_key",
        "missing",
        "extra",
        "order",
        "truncated",
    ],
)
def test_journal_evidence(tmp_path, change):
    journal, _ = journal_bundle(tmp_path)
    lines = journal.read_bytes().splitlines(keepends=True)
    if change == "missing":
        lines.pop()
    elif change == "extra":
        lines.append(
            json.dumps(json.loads(lines[0]) | {"ordinal": 17}).encode() + b"\n"
        )
    elif change == "truncated":
        lines[-1] = lines[-1].rstrip()
    elif change == "duplicate_key":
        lines[0] = lines[0].replace(b"{", b'{"ordinal":1,', 1)
    elif change == "order":
        lines[1], lines[0] = lines[0], lines[1]
    else:
        row = json.loads(lines[0])
        row.update({"ordinal": True} if change == "type" else {change: "tampered"})
        lines[0] = json.dumps(row).encode() + b"\n"
    journal.write_bytes(b"".join(lines))
    with pytest.raises(ValueError, match="(?i)journal"):
        verify_bundle(tmp_path)


@pytest.mark.parametrize(
    "change", ["seq", "float", "duplicate", "missing", "target", "path"]
)
def test_journal_raw_records(tmp_path, change):
    _, report = journal_bundle(tmp_path)
    rows = list(map(json.loads, report.read_text(encoding="utf-8").splitlines()))
    if change == "seq":
        rows[2]["seq"] = rows[3]["seq"]
    elif change == "float":
        rows[2]["seq"] = float(rows[2]["seq"])
    elif change == "duplicate":
        rows[3]["notes"] = rows[2]["notes"]
    elif change == "missing":
        rows.pop(2)
    elif change == "path":
        rows[2]["outputs"][0]["data_path"] = "../other"
    else:
        rows[0]["plugins.target_type"] = "shinx.Seeded"
        update(tmp_path / "manifest.json", target="shinx.Seeded")
    report.write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
    with pytest.raises(ValueError, match="seq|duplicate|Missing|target|data_path"):
        verify_bundle(tmp_path)


@pytest.mark.parametrize("local", [True, False])
def test_replay_checks_archived_conversation(tmp_path, local):
    _, report = journal_bundle(tmp_path, local)
    rows = list(map(json.loads, report.read_text(encoding="utf-8").splitlines()))
    row = next(r for r in rows if r.get("seq") == 0)
    assistant = {"role": "assistant", "content": row["outputs"][0]}
    row["conversations"] = [{"turns": [*row["prompt"]["turns"], assistant]}]
    report.write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
    archive = tmp_path / "interrupted/older/raw/shinx.report.jsonl"
    archive.parent.mkdir(parents=True)
    old = row | {"uuid": str(uuid4())}
    saved = json.dumps(old).encode() + b'\n{"partial":'
    archive.write_bytes(saved)
    assert verify_bundle(tmp_path)["invalid"] == int(local)
    assert archive.read_bytes() == saved
    assistant["role"] = "user"
    write(archive, old)
    with pytest.raises(ValueError, match="conversation"):
        verify_bundle(tmp_path)
    archive.write_bytes(saved)
    report.write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
    with pytest.raises(ValueError, match="conversation"):
        verify_bundle(tmp_path)


@pytest.mark.parametrize(
    "part", ["interrupted", "interrupted/run", "interrupted/run/raw"]
)
def test_archives_require_directories(tmp_path, part):
    journal_bundle(tmp_path)
    path = tmp_path / part
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch()
    with pytest.raises(ValueError, match="interrupted"):
        verify_bundle(tmp_path)


@pytest.mark.parametrize(
    "part",
    [
        "interrupted",
        "interrupted/run",
        "interrupted/run/raw",
        "interrupted/run/raw/shinx.report.jsonl",
    ],
)
def test_replay_rejects_archive_symlinks(tmp_path, part):
    journal_bundle(tmp_path)
    path = tmp_path / part
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        path.symlink_to(tmp_path / "missing")
    except OSError:
        pytest.skip("Cannot create symbolic links on this filesystem")
    with pytest.raises(ValueError, match="interrupted"):
        verify_bundle(tmp_path)
