"""Artificial clocks and disposable public pair reviews only."""

import json

import pytest

from scripts import family_closure as pilot

end = pilot.DEADLINE


def _history():
    answers = pilot.demo._answers()
    rounds, retained = [], [pilot.issue()]
    for n in range(1, 5):
        rows = {r: answers[r, str(n)] for r in pilot.READERS}
        rounds.append((n * 60, rows))
        retained.append(pilot.lock(retained[-1], n, n * 60, rows))
    pairs = {r: [[end - 1, row] for row in answers[r, "pairs"]] for r in pilot.READERS}
    return rounds, retained, pairs, end + 1


@pytest.mark.parametrize("delay", [-1, 0, 1])
def test_late_return(delay):
    history = _history()
    history[2]["reader-1"][-1][0] = end + delay
    receipts = pilot.close(*history)
    result = pilot.replay(*history, receipts)
    late = int(delay >= 0)
    assert result["late_pairs"] == late
    pairs = result["initial"]["pairs"]
    assert pairs["submitted"] == pairs["clear"] == 16 - late
    assert pairs["planned"] == 16 and pairs["missing"] == late
    assert result["initial"]["families"]["eight_exact_and_four_clear"] == 4 - late


def test_recorded_empty_return_vs_missing_record():
    h = _history()
    h[2]["reader-1"] = []
    receipts = pilot.close(*h)
    assert pilot.replay(*h, receipts)["initial"]["pairs"]["missing"] == 8
    del h[2]["reader-1"]
    with pytest.raises(ValueError):
        pilot.replay(*h, receipts)


@pytest.mark.parametrize(
    "cut",
    [
        "issue",
        "round",
        "pair",
        "closure",
        "reorder",
        "append",
        "reason",
        "retime",
        "round_row",
        "substitute",
    ],
)
def test_no_score_without_matching_evidence(cut, monkeypatch):
    h = _history()
    rows = h[2]["reader-1"]
    rows[0][1].update(status="issue", reason="private")
    missing = rows.pop()
    receipts = pilot.close(*h)
    assert "private" not in json.dumps(pilot.replay(*h, receipts))
    if cut == "issue":
        h[1].pop(0)
    if cut == "round":
        h[1].pop(2)
    if cut == "pair":
        del receipts["reader-1"]
    if cut == "closure":
        del receipts["closure"]
    if cut == "reorder":
        rows.reverse()
    if cut == "append":
        rows.append(missing)
    if cut == "reason":
        rows[0][1]["reason"] = "different"
    if cut == "retime":
        rows[-1][0] = end
    if cut == "round_row":
        h[0][0][1]["reader-1"][0]["total"] = 11
    if cut == "substitute":
        rows.append(missing)
        receipts["reader-1"] = pilot.close(*h)["reader-1"]
    monkeypatch.setattr(pilot.demo, "score", lambda *_: pytest.fail("Never score"))
    with pytest.raises(ValueError):
        pilot.replay(*h, receipts)


def test_pending_or_malformed():
    rounds, retained, pairs, observed = _history()
    with pytest.raises(ValueError, match="pending"):
        pilot.close(rounds, retained, pairs, end - 1)
    for time in (True, 239, end + 2):
        pairs["reader-1"][0][0] = time
        with pytest.raises(ValueError):
            pilot.close(rounds, retained, pairs, observed)
    pairs["reader-1"][0][0] = end
    with pytest.raises(ValueError, match="Invalid pair"):
        pilot.close(rounds, retained, pairs, observed)
    pairs["reader-1"][0][0] = end - 1
    pairs["reader-1"].append(pairs["reader-1"][0])
    with pytest.raises(ValueError, match="duplicate"):
        pilot.close(rounds, retained, pairs, observed)
