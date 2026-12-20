"""Synthetic checks of the public lock-to-verdict comparison."""

import json
from itertools import count

import pytest

from scripts import check_count_verdicts as audit


def test_fixed_schedule_and_identical_margins():
    result = audit.check()
    assert (
        result == audit.check()
    ), "Fresh opaque IDs and count order do not affect the comparison"
    for phase, n in (("first", 8), ("repeat", 24)):
        exact, reverse = (result[k][phase] for k in ("exact", "reverse"))
        assert exact["planned"] == exact["comparable"] == exact["exact_response"] == n
        assert exact["matches"]["both"] == reverse["matches"]["neither"] == n
        assert exact["disagree"] == reverse["exact_response"] == 0
        assert reverse["approve_to_flag"] == reverse["flag_to_approve"] == n // 2
        assert reverse["disagree"] == n
    a, b = result["undercount_fives"], result["undercount_extremes"]
    assert (
        a["counts"]
        == b["counts"]
        == dict(planned=8, correct=4, declined=0, families=4, both_correct=2)
    )
    for item, first in ((a, 0), (b, 4)):
        for phase in ("first", "repeat"):
            counts = item[phase]
            assert sum(counts["matches"].values()) == counts["comparable"]
            assert counts["matches"]["truth_only"] == counts["disagree"]
        assert item["first"]["disagree"] == first
        assert item["repeat"]["disagree"] == 8 - first
        assert item["first"]["exact_response"] + item["repeat"]["exact_response"] == 32
    assert all(
        key not in json.dumps(result)
        for key in ("reader-", "receipt", "Trial log", "reason", "prompt", "label")
    ), "No private fields"


def _fixture():
    """Deterministic, disjoint fixture IDs. Deliberately reverse count answers."""
    ids = count(1)
    rounds = audit.rounds
    source = rounds._public()
    sheets, answers, first, submissions = {}, {}, {}, {}
    for reader in audit.counts.READERS:
        sheets[reader] = [
            dict(id=f"{next(ids):032x}", trials=log) for log in audit.counts._logs()
        ]
        answers[reader] = [
            dict(id=r["id"], yes=r["trials"].count("1"), total=10)
            for r in reversed(sheets[reader])
        ]
        schedule = rounds._schedule(reader, source)
        for n in range(1, 5):
            prompts = [r["prompt"] for r in schedule[f"round-{n}.jsonl"]]
            batch = {}
            for p in prompts:
                item = rounds.decode(p)
                batch[p] = {
                    "id": f"{next(ids):032x}",
                    "status": "decided",
                    **{k: item[k] for k in rounds._FIELDS},
                }
            submissions[reader, n] = batch
        first[reader] = [
            dict(id=r["id"], prompt=p) for p, r in submissions[reader, 1].items()
        ]
    return sheets, answers, first, submissions


def test_reader_mapping_and_semantics():
    sheets, answers, first, submissions = _fixture()
    # A wrong count of five on a four-yes log reverses both possible verdicts.
    next(r for r in answers["reader-1"] if r["yes"] == 4)["yes"] = 5
    for (reader, _), batch in submissions.items():
        for p, row in batch.items():
            if reader == "reader-1" and audit.rounds.decode(p)["yes"] == 4:
                row["verdict"] = "FLAG" if row["verdict"] == "APPROVE" else "APPROVE"
    totals = audit._summarize(sheets, answers, first, submissions)
    assert (
        totals["first"]["disagree"] == totals["repeat"]["disagree"] == 0
    ), "Join by reader and trials and compare the verdict only"
    assert (
        totals["first"]["exact_response"] == 7
        and totals["repeat"]["exact_response"] == 21
    ), "Agreement does not imply accuracy"
    assert totals["first"]["matches"]["lock_only"] == 1
    assert totals["repeat"]["matches"]["lock_only"] == 3


def test_eligibility_keeps_denominators():
    sheets, answers, first, subs = _fixture()
    a, b = answers["reader-1"][:2]
    answers["reader-1"][0] = dict(id=a["id"], declined=True)
    b["total"] = 9
    for status, row in zip(("declined", "ambiguous"), subs["reader-2", 1].values()):
        token = row["id"]
        row.clear()
        row.update(id=token, status=status, reason="private")
    result = audit._summarize(sheets, answers, first, subs)
    assert (result["first"]["planned"], result["first"]["comparable"]) == (8, 4)
    assert (result["repeat"]["planned"], result["repeat"]["comparable"]) == (24, 18)
    assert result["first"]["ambiguous"] == result["first"]["verdict_declined"] == 1
    assert result["repeat"]["count_declined"] == result["repeat"]["wrong_total"] == 3
    assert "private" not in json.dumps(result)


@pytest.mark.parametrize("error", ["missing", "first", "overlap"])
def test_changed_inputs(error):
    sheets, answers, first, subs = _fixture()
    if error == "first":
        first["reader-1"] = first["reader-2"]
    if error == "missing":
        subs["reader-2", 2].popitem()
    if error == "overlap":
        next(iter(subs["reader-1", 3].values()))["id"] = sheets["reader-2"][0]["id"]
    with pytest.raises(ValueError):
        audit._summarize(sheets, answers, first, subs)


@pytest.mark.parametrize("initial", [True, False])
@pytest.mark.parametrize("replacement", [None, "0" * 64])
def test_bad_receipt_prevents_scoring(initial, replacement, monkeypatch):
    obj, name = (audit.counts, "release") if initial else (audit.rounds, "lock")
    original = getattr(obj, name)

    def changed(*args):
        saved = original(*args)
        if initial or args[1] == 4:
            saved["receipt"] = replacement
        return saved

    monkeypatch.setattr(obj, name, changed)
    monkeypatch.setattr(
        audit.counts, "score", lambda *args: pytest.fail("No score before verification")
    )
    with pytest.raises(ValueError, match="receipt"):
        audit._demo()


def test_first_claim_assignments():
    # Each flag group contains one five and one extreme. Exactly one of them
    # gets a correct first claim. Four such choices across the two readers.
    balanced = 24**6
    assert audit._schedule_counts() == {
        "balanced": dict(
            schedules=balanced,
            zero_vs_four=balanced // 16,
            four_apart=balanced // 8,
            equal=6 * balanced // 16,
        ),
        "independent": dict(schedules=256, zero_vs_four=1, four_apart=2, equal=70),
    }


def test_incorrect_count_can_predict_a_correct_flag():
    sheets, answers, first, subs = _fixture()
    # A locked count different from both possible claims implies FLAG twice
    # per round pair. The two defective claims really do need a flag.
    next(r for r in answers["reader-1"] if r["yes"] == 5)["yes"] = 2
    scores = audit._summarize(sheets, answers, first, subs)
    assert sum(r["matches"]["both"] for r in scores.values()) == 30
    assert sum(r["matches"]["truth_only"] for r in scores.values()) == 2
    assert sum(r["exact_response"] for r in scores.values()) == 32
