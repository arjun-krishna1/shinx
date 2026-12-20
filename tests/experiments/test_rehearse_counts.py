"""Check the public-only count gate and quantify two ways to skip counting."""

import json

import pytest

from scripts import rehearse_counts as counts


def _prepare():
    sheets, issued = counts.issue()
    answers = {
        reader: [
            {"id": r["id"], "yes": 10 - r["trials"].count("0"), "total": 10}
            for r in reversed(sheet)
        ]
        for reader, sheet in sheets.items()
    }
    return sheets, issued, answers


def test_public_shortcuts_and_visible_fields():
    sheets, _, _ = _prepare()
    rows = [r for sheet in sheets.values() for r in sheet]
    assert len(set(r["id"] for r in rows)) == 8, "distinct opaque IDs"
    assert len({len(json.dumps(r)) for r in rows}) == 1, "uniform record width"
    for row in rows:
        assert set(row) == {"id", "trials"}, "no claims or family metadata"
        assert len(row["trials"]) == 10 and set(row["trials"]) == set("01"), "digits"
    logs = [r["trials"] for r in sheets["reader-1"]]
    assert len({(log[0], log[2]) for log in logs}) == 4, "two positions identify logs"
    assert counts.shortcuts() == {
        "length_correct": 4,
        "digit_widths": 1,
        "position_pairs": 45,
        "identifying_pairs": 12,
    }, "fixed width removes one shortcut but leaves recognition"


@pytest.mark.parametrize("error", ["missing", "duplicate", "foreign", "bool", "extra"])
def test_failed_lock_withholds_claims(tmp_path, error):
    sheets, issued, answers = _prepare()
    second = answers["reader-2"]
    if error == "missing":
        second.pop()
    elif error == "duplicate":
        second[0] = second[1]
    elif error == "foreign":
        second[0] = answers["reader-1"][0]
    elif error == "bool":
        second[0]["yes"] = True
    else:
        second[0]["verdict"] = "FLAG"
    root = tmp_path / "rounds"
    with pytest.raises(ValueError):
        counts.release(root, sheets, issued, answers, "unlocked")
    with pytest.raises(ValueError):
        counts.lock(sheets, issued, answers)
    assert not root.exists(), "neither reader receives a worksheet"


def test_changed_answers_and_handoff(tmp_path):
    sheets, issued, answers = _prepare()
    locked = counts.lock(sheets, issued, answers)
    root = tmp_path / "rounds"
    answers["reader-1"][0]["total"] = 11
    with pytest.raises(ValueError, match="Changed count"):
        counts.release(root, sheets, issued, answers, locked)
    assert not root.exists(), "an edited total blocks release"
    answers["reader-1"][0]["total"] = 10
    session = counts.release(root, sheets, issued, answers, locked)
    assert session["round"] == 1, "existing round workflow starts after lock"
    for reader in sheets:
        assert [p.name for p in (root / reader).iterdir()] == [
            "round-1.jsonl"
        ], "release only first claims"
    sheets["reader-1"].reverse()
    with pytest.raises(ValueError, match="Changed sheets"):
        counts.release(tmp_path / "other", sheets, issued, answers, locked)


def test_decline_and_wrong_total_share_one_family():
    sheets, issued, answers = _prepare()
    for reader, sheet in sheets.items():
        token = next(r["id"] for r in sheet if r["trials"].count("1") == 4)
        answer = next(r for r in answers[reader] if r["id"] == token)
        if reader == "reader-1":
            answer["total"] = 11
        else:
            answer.pop("yes")
            answer.pop("total")
            answer["declined"] = True
    locked = counts.lock(sheets, issued, answers)
    assert counts.score(sheets, issued, answers, locked) == {
        "planned": 8,
        "declined": 1,
        "correct": 6,
        "families": 4,
        "both_correct": 3,
    }, "preserve both denominators and match by log, regardless of worksheet order"
