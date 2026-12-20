"""Exercise the offline restart demonstration and its external receipt boundary."""

import json
import subprocess
import sys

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
