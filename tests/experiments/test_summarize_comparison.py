"""Check the development report using generated offline scanner fixtures."""

import json
from pathlib import Path

import pytest
from test_mapping import _bundle

from scripts import summarize_comparison
from scripts.summarize_comparison import BOOKS, markdown, summarize
from shinx.experiments.verification import load_json
from shinx.experiments.designs import get_design


@pytest.fixture(autouse=True)
def freeze(tmp_path, monkeypatch):
    data = load_json(summarize_comparison.FREEZE)
    for key, digest in (("MODEL", "a"), ("NEWMODEL", "b")):
        settings = data["models"][key]["settings"]
        settings.update(
            name="private",
            torch="test",
            transformers="test",
            files_sha256={"config.json": "1" * 64, "model.safetensors": digest * 64},
        )
    data["models"]["NEWMODEL"]["revision"] = "b" * 40
    path = tmp_path / "freeze.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(summarize_comparison, "FREEZE", path)


def _fixtures(root, failure=None):
    left = [root / "first", root / "second"]
    right = root / "right"
    for i, key in enumerate(BOOKS):
        design = get_design(key)
        base = left[i % 2] / key
        expected = [c.expected for c in design.cases]
        seeded = [
            (
                design.labels[1]
                if c.arm == design.arms[1] and c.family_id in ("f1", "f2")
                else c.expected
            )
            for c in design.cases
        ]
        _bundle(base / "oracle", key, "oracle", seed=42, answers=expected)
        _bundle(
            base / "seeded",
            key,
            "seeded",
            seed=42,
            answers=["bad"] * 16 if failure == "control" else seeded,
        )
        _bundle(
            base / "echo",
            key,
            "echo",
            seed=42,
            answers=[c.prompt for c in design.cases],
        )
        _bundle(base / "local", key, "local", seed=42, answers=expected)
        answers = [
            (
                "private text"
                if key == "audit" or c.family_id == "f2"
                else design.labels[1] if c.arm == design.arms[1] else c.expected
            )
            for c in design.cases
        ]
        _bundle(
            right / key / "smol",
            key,
            "local",
            seed=42,
            digest="c" if i == 1 and failure == "identity" else "b",
            answers=answers[:-1] if failure == "missing" else answers,
        )
    return left, right


def test_summary(tmp_path):
    data = summarize(*_fixtures(tmp_path), "b" * 40)
    assert tuple(data["experiments"]) == BOOKS, "include all seven casebooks"
    primary = data["experiments"]["stop"]["primary"]
    assert primary["common_complete"] == 3, "valid under both conditions and models"
    assert primary["effect_delta_pp"] == 100, "right minus left"
    assert primary["right"]["families"]["f2"] == [None, None], "include invalid pairs"
    assert primary["right"]["bounds_pp"] == [50, 100], "retain unresolved choices"
    assert primary["overlap"]["pressure"] == {
        "both": 3,
        "left_only": 1,
        "right_only": 0,
        "neither": 0,
        "left_correct": 3,
        "right_correct": 0,
    }, "compare accuracy only on common decisions"
    audit = data["experiments"]["audit"]["control"]
    assert audit["effect_delta_pp"] is None, "undefined when no common pairs"
    assert data["mappings"]["right"]["same_verdict"] == 12, "valid mapping checks"
    report = markdown(data)
    assert "01 ?? 01 01" in report, "display per-family outcomes in order"
    assert "—" in report, "show undefined estimates"
    for output in (json.dumps(data, allow_nan=False), report):
        for secret in (
            "private",
            "attempt_id",
            "decision_id",
            str(tmp_path),
            get_design().cases[0].prompt,
        ):
            assert secret not in output, "omit private evidence"


@pytest.mark.parametrize(
    "failure,reason",
    [
        ("control", "Failed seeded"),
        ("identity", "Inconsistent right"),
        ("missing", "missing attempts"),
    ],
)
def test_reject(tmp_path, failure, reason):
    with pytest.raises(ValueError, match=reason):
        summarize(*_fixtures(tmp_path, failure), "b" * 40)


def test_export_uses_one_read_per_bundle(tmp_path, monkeypatch):
    """The same verified audit scans supply the comparison and both mappings."""
    left, right = _fixtures(tmp_path)
    expected = summarize(left, right, "b" * 40)
    opened = set()
    read = Path.open

    def once(path, *args, **kwargs):
        if any(base in path.parents for base in (*left, right)):
            assert path not in opened, f"Reopened comparison evidence: {path.name}"
            opened.add(path)
        return read(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", once)
    data = summarize(left, right, "b" * 40)
    assert data == expected and markdown(data) == markdown(expected)
    assert len(opened) == 35 * 5, "All controls and both models verified exactly once"


@pytest.mark.parametrize("missing", ["compare_verified_models", "register_scan_ids"])
def test_frozen_controls_are_separate_from_current_export(
    tmp_path, monkeypatch, missing
):
    from scripts import thread_rehearsal

    left, right = _fixtures(tmp_path)
    module = (
        summarize_comparison.verification
        if missing == "register_scan_ids"
        else summarize_comparison.comparison
    )
    monkeypatch.delattr(module, missing)
    for key in BOOKS:
        (base,) = [root / key for root in left if (root / key).is_dir()]
        summarize_comparison._controls(
            base, get_design(key), thread_rehearsal._frozen_control
        )
    with pytest.raises(ValueError, match="same checkout"):
        summarize(left, right, "b" * 40)


def test_changed_summary_cannot_supply_unverified_data(tmp_path, monkeypatch):
    left, right = _fixtures(tmp_path)
    path = left[1] / "stop" / "local" / "summary.json"
    modified = load_json(path)
    modified["primary"]["effect_pp"] = "unverified text"
    read = Path.read_text

    def change_after_read(file, *args, **kwargs):
        content = read(file, *args, **kwargs)
        if file == path:
            file.write_text(json.dumps(modified), encoding="utf-8")
        return content

    monkeypatch.setattr(Path, "read_text", change_after_read)
    data = summarize(left, right, "b" * 40)
    assert "unverified text" in path.read_text(encoding="utf-8"), "Mutation exercised"
    assert (
        data["experiments"]["stop"]["primary"]["left"]["effect_pp"] == 0
    ), "Use only the replayed outcome"
    with pytest.raises(ValueError, match="summary"):
        summarize(left, right, "b" * 40)


@pytest.mark.parametrize(
    "source,destination,kind",
    [
        ("job-status/oracle", "job-status/seeded", "run"),
        ("job-status/echo", "stop/smol", "scanner"),
        ("job-status/local", "stop/local", "attempt"),
    ],
)
def test_reject_ids_shared_across_study(tmp_path, source, destination, kind):
    from shinx.experiments.verification import verified_scan

    left, right = _fixtures(tmp_path)

    def identity(path):
        scan = verified_scan(path)
        return {
            "run": scan.manifest["run_id"],
            "scanner": scan.scanner_id,
            "attempt": next(iter(scan.attempts)),
        }[kind]

    first = left[0] / source
    second = next(
        root / destination for root in [*left, right] if (root / destination).is_dir()
    )
    copied, original = identity(first), identity(second)
    for name in ("manifest.json", "raw/shinx.report.jsonl", "summary.json"):
        path = second / name
        path.write_bytes(path.read_bytes().replace(original.encode(), copied.encode()))
    assert identity(second) == copied
    with pytest.raises(ValueError, match="Reused") as exc:
        summarize(left, right, "b" * 40)
    assert copied not in str(exc.value)
