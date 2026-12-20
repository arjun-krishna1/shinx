"""Adversarial replays of empty-slot handoffs. No reader material."""

import json
from collections import Counter
from copy import deepcopy
from hashlib import sha256
from itertools import groupby, product

import pytest

from scripts import review_handoff as handoff
from scripts.review_schedule import schedule


def complete(withheld=(), misses=()):
    """Act as the synthetic readers. Choose failures by exact exposure."""
    history = []
    for _ in range(9):
        state = handoff.replay(history, list(withheld))
        if state["status"] != "pending":
            assert not state["next"]
            return history, state
        assert state["next"]
        for submission in reversed(deepcopy(state["next"])):
            for row in submission["assignments"]:
                assert set(row) == {"id", "slot"}
                key = (
                    submission["batch"],
                    submission["round"],
                    submission["reader"],
                    row["slot"],
                )
                row["passed"] = key not in misses
            history.append(submission)
    pytest.fail("Unexpected third batch")


def test_no_release_until_all_four_envelopes_arrive():
    history, _ = complete(["private-1"], [(1, 4, 2, "public-3")])
    assert len(history) == 32
    for offset in range(0, 32, 4):
        batch, number = offset // 16 + 1, offset // 4 % 4 + 1
        for received in range(4):
            prefix = history[: offset + received]
            result = handoff.replay(prefix, ["private-1"])
            expected = history[offset + received : offset + 4]
            assert result["summary"] == dict(
                synthetic=True,
                status="pending",
                received=len(prefix),
                outstanding=len(expected),
            )

            def address(s):
                return s["batch"], s["round"], s["split"], s["reader"]

            assert Counter(map(address, result["next"])) == Counter(
                map(address, expected)
            )
            assert all(address(s)[:2] == (batch, number) for s in result["next"])
            if offset + 4 < len(history):
                with pytest.raises(ValueError):
                    handoff.replay(prefix + [history[offset + 4]], ["private-1"])
    with pytest.raises(ValueError):
        handoff.replay(history + [history[-1]], ["private-1"])


def test_withholding_before_release_preserves_order_and_inherits_no_ids():
    withheld = ["public-6", "private-4"]
    history, state = complete(withheld)
    ids = []
    for envelope in history:
        batch, split, reader = envelope["batch"], envelope["split"], envelope["reader"]
        full = schedule("00" * 32, split, reader, batch)[envelope["round"] - 1]
        expected = [r["slot"] for r in full if (r["slot"] in withheld) == (batch == 2)]
        assert [r["slot"] for r in envelope["assignments"]] == expected
        ids.extend(r["id"] for r in envelope["assignments"])
    assert len(ids) == len(set(ids)) == 96
    aggregate = json.dumps(state["summary"])
    assert all(token not in aggregate for token in [*ids, *withheld])
    with pytest.raises(ValueError):
        handoff.replay(history, ["public-6"])


def test_reserve_cannot_be_reused_for_same_vacancy_with_different_history():
    first, _ = complete(misses=[(1, 1, 1, "public-2")])
    repeat, _ = complete(misses=[(1, 2, 1, "public-2")])
    withheld, _ = complete(["public-2"])
    for a, b in ((first, repeat), (repeat, withheld), (withheld, first)):
        with pytest.raises(ValueError):
            handoff.replay(a[:16] + b[16:], ["public-2"] if a is withheld else [])


@pytest.mark.parametrize(
    "damage", ["omit", "borrow", "forfeit", "duplicate", "reorder"]
)
def test_invalid_rows_cannot_unlock_a_round(damage):
    history, _ = complete()
    rows = history[3]["assignments"]
    if damage == "omit":
        rows.pop()
    elif damage == "borrow":
        rows[0]["id"] = history[2]["assignments"][0]["id"]
    elif damage == "forfeit":
        rows[0]["passed"] = None
    elif damage == "duplicate":
        rows[0] = rows[1].copy()
    else:
        rows.reverse()
    with pytest.raises(ValueError):
        handoff.replay(history[:4], [])


@pytest.mark.parametrize("number,reader", product((1, 2, 3, 4), (1, 2)))
def test_one_miss_even_on_final_exposure_retires_whole_primary(number, reader):
    history, state = complete(["public-1"], [(1, number, reader, "private-1")])
    assert len(history) == 32
    assert state["status"] == "complete"
    assert state["summary"] == {
        "synthetic": True,
        "status": "complete",
        "covered_slots": 12,
        "primary": {
            "slots": 12,
            "withheld": 1,
            "passed": 10,
            "first": {"planned": 24, "seen": 22, "passed": 22 - (number == 1)},
            "repeat": {"planned": 72, "seen": 66, "passed": 66 - (number != 1)},
        },
        "reserve": {
            "slots": 2,
            "withheld": 0,
            "passed": 2,
            "first": {"planned": 4, "seen": 4, "passed": 4},
            "repeat": {"planned": 12, "seen": 12, "passed": 12},
        },
    }


def test_arrival_order_canonical_but_closed_round_cannot_be_edited_in_place():
    history, state = complete(misses=[(1, 4, 2, "private-4")])
    reordered = [
        entry
        for _, group in groupby(history, key=lambda s: (s["batch"], s["round"]))
        for entry in reversed(list(group))
    ]
    assert handoff.replay(reordered, []) == state
    with pytest.raises(ValueError):
        handoff.check(reordered, handoff.receipt(history))
    for i in (0, 4, 8, 12, 16, 18, 20):
        stale = deepcopy(history)
        stale[i]["assignments"][0]["passed"] = not stale[i]["assignments"][0]["passed"]
        with pytest.raises(ValueError):
            handoff.replay(stale, [])


def test_no_reserve_after_multiple_primary_failures_and_no_third_batch():
    for withheld in (["public-1", "public-2"], ["public-1", "public-3", "private-1"]):
        history, state = complete(withheld)
        assert state["status"] == "stopped"
        assert state["summary"]["reserve"]["slots"] == 0
        assert all(env["batch"] == 1 for env in history)
    history, state = complete(["private-2"], [(2, 4, 1, "private-2")])
    assert state["status"] == "stopped"
    assert state["summary"]["covered_slots"] == 11
    assert state["summary"]["reserve"]["repeat"] == {
        "planned": 6,
        "seen": 6,
        "passed": 5,
    }
    assert len(history) == 24


def test_inactive_split_has_no_work_and_remains_in_denominator():
    private = [f"private-{i+1}" for i in range(4)]
    public = [f"public-{i+1}" for i in range(8)]
    for withheld in (private, public, private + public):
        history, state = complete(withheld)
        assert state["status"] == "stopped"
        primary = state["summary"]["primary"]
        assert primary["slots"] == 12
        assert primary["first"]["seen"] == 2 * (12 - len(withheld))
        if len(withheld) == 12:
            assert history == []
        else:
            assert len(history) == 8
            assert all(e["split"] != withheld[0].split("-")[0] for e in history)


def test_terminal_flags_require_an_external_record():
    """There is no downstream assignment to reveal a change in the final round."""
    history, state = complete(["public-1"])
    assert state["status"] == "complete"
    payload = ["terminal-handoff-v1", "00" * 32, ["public-1"], history, state]
    original = sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    assert original == handoff.receipt(history, ["public-1"]), "independent receipt"
    assert handoff.check(history, original, ["public-1"]) == state
    history[-1]["assignments"][0]["passed"] = False
    changed = handoff.replay(history, ["public-1"])
    assert changed["status"] == "stopped"
    assert state["summary"]["primary"] == changed["summary"]["primary"]
    with pytest.raises(ValueError):
        handoff.check(history, original, ["public-1"])
    replacement = handoff.receipt(history, ["public-1"])
    assert (
        handoff.check(history, replacement, ["public-1"]) == changed
    ), "a receipt generated after the edit cannot detect it"


def test_first_exposure_withdrawal_retains_failed_flag_and_ends_work():
    event = next(
        entry for entry in handoff.replay([])["next"] if entry["split"] == "public"
    )
    for row in event["assignments"]:
        row["passed"] = row["slot"] != "public-1"
    stop = {"withdraw": "public-1", "batch": 1}
    record = [event, stop]
    original = deepcopy(record)
    state = handoff.replay(record)
    assert record == original, "leave the original envelope and withdrawal intact"
    assert state["status"] == "stopped" and state["next"] == []
    summary = state["summary"]
    assert summary["withdrawn"] == summary["withdrawn_batch"] == 1
    assert summary["primary"] == {
        "slots": 12,
        "withheld": 0,
        "passed": 0,
        "first": {"planned": 24, "seen": 8, "passed": 7},
        "repeat": {"planned": 72, "seen": 0, "passed": 0},
    }, "do not impute unseen flags or shrink the denominator"
    assert summary["reserve"]["slots"] == summary["covered_slots"] == 0
    assert "public-1" not in json.dumps(summary), "counts only"
    with pytest.raises(ValueError):
        handoff.replay(record, ["public-1"])
    with pytest.raises(ValueError):
        handoff.replay([event, stop, event])
    missing = deepcopy(record)
    del missing[0]["assignments"][0]["passed"]
    with pytest.raises(ValueError):
        handoff.replay(missing)


def test_withdrawal_before_batch_close_and_after_eight_successes():
    # The synthetic helper submits both private envelopes before the public ones.
    history, _ = complete(["public-1"])
    stop = {"withdraw": "private-1", "batch": 1}
    state = handoff.replay(history[:14] + [stop], ["public-1"])
    summary = state["summary"]
    assert state["status"] == "stopped" and not state["next"]
    assert summary["primary"] == {
        "slots": 12,
        "withheld": 1,
        "passed": 4,
        "first": {"planned": 24, "seen": 22, "passed": 22},
        "repeat": {"planned": 72, "seen": 52, "passed": 52},
    }, "all four private slots retain eight recorded successes"
    assert summary["covered_slots"] == 3, "withdrawn slot cannot count towards coverage"
    assert summary["reserve"]["slots"] == 0, "no allocation even for the withheld slot"
    with pytest.raises(ValueError):
        handoff.replay(history[:14] + [stop, history[14]], ["public-1"])
    with pytest.raises(ValueError):
        handoff.replay(history[:16] + [stop], ["public-1"])


def test_reserve_requires_its_own_exposure_and_cannot_be_replaced():
    history, completed = complete(misses=[(1, 1, 1, "public-1")])
    stop = {"withdraw": "public-1", "batch": 2}
    with pytest.raises(ValueError):
        handoff.replay(history[:16] + [stop])
    state = handoff.replay(history[:17] + [stop])
    summary = state["summary"]
    assert state["status"] == "stopped" and not state["next"]
    assert summary["withdrawn_batch"] == 2 and summary["withdrawn"] == 1
    assert summary["primary"] == completed["summary"]["primary"]
    assert summary["covered_slots"] == summary["primary"]["passed"] == 11
    assert summary["reserve"] == {
        "slots": 1,
        "withheld": 0,
        "passed": 0,
        "first": {"planned": 2, "seen": 1, "passed": 1},
        "repeat": {"planned": 6, "seen": 0, "passed": 0},
    }, "retain even the unfinished reserve's planned counts"
    with pytest.raises(ValueError):
        handoff.replay(history[:17] + [stop, history[17]])


def test_independent_receipt_distinguishes_identical_totals():
    history, _ = complete()
    prefix = history[:1]
    row_a, row_b = prefix[0]["assignments"][:2]
    record = prefix + [{"withdraw": row_a["slot"], "batch": 1}]
    receipt = handoff.receipt(record)
    expected = handoff.replay(record)
    assert handoff.check(record, receipt) == expected
    changed = prefix + [{"withdraw": row_b["slot"], "batch": 1}]
    assert handoff.replay(changed) == expected, "counts cannot identify a changed slot"
    with pytest.raises(ValueError):
        handoff.check(changed, receipt)
    with pytest.raises(ValueError):
        handoff.receipt(prefix)
    with pytest.raises(ValueError):
        handoff.check(prefix, receipt)
    with pytest.raises(ValueError):
        handoff.check(history, receipt)
