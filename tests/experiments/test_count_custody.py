"""Exercise the offline restart demonstration and its external receipt boundary."""

import json
import subprocess
import sys
from shutil import copytree

import pytest

from scripts import check_count_custody as custody


def test_portable_restarts(tmp_path):
    result = subprocess.run(
        [sys.executable, "-I", "-S", "-B", custody.__file__],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
        timeout=60,
    )
    exact = {
        "planned": 8,
        "correct": 8,
        "declined": 0,
        "families": 4,
        "both_correct": 4,
    }
    assert json.loads(result.stdout) == {
        "synthetic": True,
        "normal": exact,
        "restarted": exact,
        "one_decline": dict(exact, declined=1, correct=7, both_correct=3),
        "omission_blocked": True,
        "reordering_detected": True,
    }, "only synthetic counts and gate outcomes"
    assert not list(tmp_path.iterdir()), "leave no worksheets or receipts"


def test_changed_sheet_before_lock(tmp_path):
    custody._advance(tmp_path, "issue")
    path = tmp_path / "work/sheets"
    sheets = custody._read(path)
    sheets["reader-2"].reverse()
    path.write_text(json.dumps(sheets), encoding="utf-8")
    with pytest.raises(ValueError, match="Changed issue"):
        custody._advance(tmp_path, "lock")
    assert not (tmp_path / "work/answers").exists(), "verify before answering"
    assert not (tmp_path / "lock").exists(), "no lock for altered sheets"


def test_edited_answers_before_release(tmp_path):
    custody._advance(tmp_path, "issue")
    custody._advance(tmp_path, "lock")
    path = tmp_path / "work/answers"
    answers = custody._read(path)
    answers["reader-1"][0]["yes"] += 1
    path.write_text(json.dumps(answers), encoding="utf-8")
    with pytest.raises(ValueError, match="Changed count submissions"):
        custody._advance(tmp_path, "release")
    assert not (tmp_path / "work/rounds").exists(), "neither reader sees claims"


@pytest.mark.parametrize("stage", ["issue", "lock", "release"])
def test_foreign_receipt(tmp_path, stage):
    first, other = tmp_path / "first", tmp_path / "other"
    for directory in (first, other):
        custody._exercise(directory, "exact", custody._stage)
    (first / stage).write_bytes((other / stage).read_bytes())
    with pytest.raises(ValueError, match="Changed|receipt mismatch"):
        custody._advance(first, "check")


def test_round_receipt_checks_bytes(tmp_path):
    directory = tmp_path / "sample"
    custody._exercise(directory, "exact", custody._stage)
    worksheet = directory / "work/rounds/reader-1/round-1.jsonl"
    worksheet.write_bytes(worksheet.read_bytes().replace(b"{", b"{ ", 1))
    with pytest.raises(ValueError, match="Round receipt mismatch"):
        custody._advance(directory, "check")


@pytest.mark.parametrize("shared", ["none", "issue", "lock"])
def test_substitute_intact_round_with_own_receipt(tmp_path, shared):
    first, other = tmp_path / "first", tmp_path / "other"
    first.mkdir()
    custody._advance(first, "issue", run=custody._stage)
    if shared == "issue":
        copytree(first, other)
        custody._advance(other, "lock", "decline", custody._stage)
    custody._advance(first, "lock", run=custody._stage)
    if shared == "lock":
        copytree(first, other)
    if shared == "none":
        custody._exercise(other, "exact", custody._stage)
    else:
        custody._advance(other, "release", run=custody._stage)
    custody._advance(first, "release", run=custody._stage)
    for directory, expected in ((first, 8), (other, 7 if shared == "issue" else 8)):
        score = custody._advance(directory, "check", run=custody._stage)
        assert score["correct"] == expected, "each original handoff checks out"

    copytree(other / "work/rounds", first / "work/rounds", dirs_exist_ok=True)
    receipt = (other / "release").read_bytes()
    (first / "release").write_bytes(receipt)
    # The donor's original receipt still matches the transplanted worksheets.
    custody.counts.rounds._verify(
        first / "work/rounds", 0, json.loads(receipt)["receipt"]
    )
    with pytest.raises(ValueError, match="Changed count handoff"):
        custody._advance(first, "check")
    if shared != "lock":
        # Even a donor handoff fails when an earlier receipt differs.
        (first / "handoff").write_bytes((other / "handoff").read_bytes())
        with pytest.raises(ValueError, match="Changed count handoff"):
            custody._advance(first, "check", run=custody._stage)


@pytest.mark.parametrize("change", ["missing", "extra", "duplicate", "version"])
def test_require_original_handoff_before_scoring(tmp_path, monkeypatch, change):
    root = tmp_path / "run"
    custody._exercise(root, "exact", custody._stage)
    path = root / "handoff"
    saved = path.read_bytes()
    record = json.loads(saved)
    assert record == {
        "schema": "shinx.count-handoff.v1",
        **custody._read(root / "issue"),
        **custody._read(root / "lock"),
        **custody._read(root / "release"),
    }, "coordinator binds the original three receipts only"
    if change == "missing":
        path.unlink()
    elif change == "duplicate":
        path.write_bytes(saved + saved)
    elif change == "extra":
        path.write_text(json.dumps(record | {"extra": True}), encoding="utf-8")
    else:
        path.write_text(json.dumps(record | {"schema": "other"}), encoding="utf-8")

    def forbidden(*args):
        pytest.fail("Never score without an intact handoff")

    monkeypatch.setattr(custody.counts, "score", forbidden)
    with pytest.raises(ValueError):
        custody._advance(root, "check", run=custody._stage)
    if change == "missing":
        assert not path.exists(), "never reconstruct a missing handoff during replay"
