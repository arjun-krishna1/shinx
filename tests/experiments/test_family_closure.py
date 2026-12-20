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
        retained.append(pilot.lock(n, rounds, retained))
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


# Disposable files on one account. No claim of independent custody.
packets = pilot.demo.rounds.packets


def _save(directory, history):
    directory.mkdir()
    rounds, retained, pairs, observed = history
    receipts = pilot.close(*history)
    packets._write(
        directory / "records", [dict(rounds=rounds, pairs=pairs, observed=observed)]
    )
    packets._write(directory / "prior", [dict(retained=retained)])
    for name, value in receipts.items():
        packets._write(directory / name, [dict(receipt=value)])


def _load(directory):
    def one(name, keys):
        rows, _ = packets._read(directory / name, require_newline=True)
        if len(rows) != 1 or rows[0].keys() != keys:
            raise ValueError("Invalid saved record")
        return rows[0]

    data = one("records", {"rounds", "pairs", "observed"})
    retained = one("prior", {"retained"})["retained"]
    receipts = {
        key: one(key, {"receipt"})["receipt"] for key in (*pilot.READERS, "closure")
    }
    return data["rounds"], retained, data["pairs"], data["observed"], receipts


def _reconcile(first, second):
    a, b = _load(first), _load(second)
    if (a[1], a[4]) != (b[1], b[4]):
        raise ValueError("Conflicting receipts")
    if pilot.close(*b[:4]) != b[4]:
        raise ValueError("Changed second copy")
    return pilot.replay(*a)


def test_equal_counts_can_retire_different_families(tmp_path, monkeypatch):
    a, b = tmp_path / "a", tmp_path / "b"
    for directory, delayed in zip((a, b), pilot.READERS):
        h = _history()
        # Both copies have identical response IDs and order. The last pair
        # for each reader belongs to a different family.
        h[2]["reader-2"].reverse()
        h[2][delayed][-1][0] = end
        _save(directory, h)
    x, y = _load(a), _load(b)
    assert x[1] == y[1]
    plan = pilot.demo._fixture()
    late = {
        plan[r, "pairs"][row["id"]][0]
        for h in (x, y)
        for r, entries in h[2].items()
        for t, row in entries
        if t >= end
    }
    assert len(late) == 2
    result = pilot.replay(*x)
    assert result == pilot.replay(*y)
    assert result["initial"]["pairs"]["clear"] == 15
    assert result["initial"]["families"]["eight_exact_and_four_clear"] == 3
    monkeypatch.setattr(pilot.demo, "score", lambda *_: pytest.fail("Do not merge"))
    with pytest.raises(ValueError, match="Conflicting receipts"):
        _reconcile(a, b)


@pytest.mark.parametrize("elapsed, clear", [(end - 1, 16), (end, 15)])
def test_delayed_receipt_is_not_a_late_decision(tmp_path, elapsed, clear):
    a, b = tmp_path / "a", tmp_path / "b"
    h = _history()
    h[2]["reader-1"][-1][0] = elapsed
    _save(a, h)
    _save(b, h)
    receipt = b / "reader-1"
    held = receipt.rename(tmp_path / "held")
    with pytest.raises(ValueError):
        _reconcile(a, b)
    assert not receipt.exists()
    held.rename(receipt)
    assert _reconcile(a, b)["initial"]["pairs"]["clear"] == clear
    receipt.write_bytes(receipt.read_bytes()[:-1])
    with pytest.raises(ValueError, match="Incomplete receipt"):
        _reconcile(a, b)


def test_matching_receipts_still_require_both_records(tmp_path, monkeypatch):
    a, b = tmp_path / "a", tmp_path / "b"
    for directory in (a, b):
        _save(directory, _history())
    path = b / "records"
    record = json.loads(path.read_bytes())
    record["pairs"]["reader-2"][-1][0] = end
    path.write_text(json.dumps(record) + "\n", encoding="utf-8")
    monkeypatch.setattr(pilot.demo, "score", lambda *_: pytest.fail("No score"))
    with pytest.raises(ValueError, match="Changed second copy"):
        _reconcile(a, b)


def test_verify_before_releasing_pairs():
    rounds, retained, _, _ = _history()
    assert pilot.lock(4, rounds, retained[:-1]) == retained[-1]
    for prior in (None, [], retained[1:-1], retained[:-2], [*retained[:3], "0" * 64]):
        with pytest.raises(ValueError):
            pilot.lock(4, rounds, prior)
    with pytest.raises(ValueError):
        pilot.lock(4, rounds[:-1], retained[:3])
    with pytest.raises(ValueError):
        pilot.lock(4, [*rounds[:3], (1, rounds[-1][1])], retained[:-1])
    rounds[0][1]["reader-1"][0]["total"] += 1
    with pytest.raises(ValueError):
        pilot.lock(4, rounds, retained[:-1])


def test_complete_declines_can_lock_without_exact_credit():
    rounds, retained, pairs, observed = _history()
    for _, batch in rounds:
        for reader, rows in batch.items():
            batch[reader] = [
                dict(id=r["id"], status="declined", reason="demo") for r in rows
            ]
    retained = retained[:1]
    for n in range(1, 5):
        retained.append(pilot.lock(n, rounds[:n], retained))
    args = rounds, retained, pairs, observed
    result = pilot.replay(*args, pilot.close(*args))["initial"]
    assert result["agreement"] == dict(planned=16, eligible=0, agreed=None)
    assert result["families"]["eight_exact_and_four_clear"] == 0
    assert result["first"]["declined"] == 8 and result["repeat"]["declined"] == 24
    rounds[-1][1]["reader-2"].pop()
    with pytest.raises(ValueError, match="Missing responses"):
        pilot.lock(4, rounds, retained[:-1])


def test_format_only_reasons_cannot_lock_or_close():
    rounds, retained, pairs, observed = _history()
    reader = pilot.READERS[0]
    item = rounds[0][1][reader][0]
    original = item.copy()
    item.clear()
    item.update(id=original["id"], status="declined", reason="\u200b")
    with pytest.raises(ValueError, match="reason"):
        pilot.lock(1, rounds[:1], retained[:1])
    item.clear()
    item.update(original)
    pair = pairs[reader][0][1]
    pair.update(status="issue", reason="\ufeff\u200d")
    with pytest.raises(ValueError, match="reason"):
        pilot.close(rounds, retained, pairs, observed)
    pair.update(reason="لا يمكن التحقق")
    args = rounds, retained, pairs, observed
    receipts = pilot.close(*args)
    assert pilot.replay(*args, receipts)["initial"]["pairs"]["issue"] == 1
