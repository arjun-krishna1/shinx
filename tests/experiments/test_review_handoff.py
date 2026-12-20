"""Deterministic empty-slot handoffs without people, prompts or models."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from scripts import review_handoff as handoff


def test_round_trip_and_pending_last_reader():
    history = handoff.simulate()
    assert len(history) == 16, "two reader roles in two splits across four rounds"
    saved = json.dumps(history)
    pending = handoff.replay(history[:-1])
    assert pending["summary"] == {
        "synthetic": True,
        "status": "pending",
        "received": 15,
        "outstanding": 1,
    }, "no grades while a role is missing"
    assert len(pending["next"]) == 1, "request only the missing role"
    outstanding = pending["next"][0]
    assert (outstanding["batch"], outstanding["round"]) == (
        1,
        4,
    ), "no reserve assigned early"
    assert all(
        set(row) == {"id", "slot"} for row in outstanding["assignments"]
    ), "no scores in issued rows"
    assert json.dumps(history) == saved, "replay preserves evidence"
    final = handoff.replay(json.loads(saved))
    assert final["status"] == "complete" and final["next"] == [], "all rounds closed"
    primary = final["summary"]["primary"]
    assert primary["passed"] == 12, "twelve primary slots checked"
    assert primary["first"] == {
        "planned": 24,
        "seen": 24,
        "passed": 24,
    }, "first exposure counted once per role"
    assert primary["repeat"] == {
        "planned": 72,
        "seen": 72,
        "passed": 72,
    }, "three further exposures"


def test_partial_prefix_no_feedback_even_if_checks_fail():
    good = handoff.simulate()
    bad = handoff.simulate(failed=["public-1"])
    assert good[0] != bad[0], "different synthetic outcome"
    assert handoff.replay(good[:1]) == handoff.replay(
        bad[:1]
    ), "current round results hidden"
    assert (
        handoff.replay(good[:4])["next"] != handoff.replay(bad[:4])["next"]
    ), "later IDs bind the closed round"
    with pytest.raises(ValueError):
        handoff.replay(good[:3] + good[4:5])


@pytest.mark.parametrize("split,size", [("public", 8), ("private", 4)])
def test_entire_split_withheld(split, size):
    withheld = [f"{split}-{n}" for n in range(1, size + 1)]
    history = handoff.simulate(withheld)
    assert len(history) == 8, "one active split across four rounds"
    assert all(r["split"] != split for r in history), "never solicit empty submissions"
    result = handoff.replay(history, withheld)
    assert result["status"] == "stopped", "too many vacancies"
    primary = result["summary"]["primary"]
    assert (
        primary["slots"] == 12 and primary["withheld"] == size
    ), "denominator unchanged"
    assert primary["first"]["seen"] == 2 * (12 - size), "no exposure to withheld slots"


def test_empty_plan_has_no_issued_work():
    slots = [f"public-{n}" for n in range(1, 9)] + [f"private-{n}" for n in range(1, 5)]
    assert handoff.simulate(slots) == [], "no active reader roles"
    empty = handoff.replay([], slots)
    assert empty["status"] == "stopped" and not empty["next"], "no reserve access"
    assert empty["summary"]["primary"]["passed"] == 0, "no imputation"


def test_late_reserve_failure_and_seed_binding():
    withheld = ["public-3"]
    config = {
        "withheld": withheld,
        "failed": ["private-3"],
        "reserve_failed": ["public-3"],
    }
    history = handoff.simulate(**config)
    assert history == handoff.simulate(**config), "deterministic rehearsal"
    result = handoff.replay(history, withheld)
    assert result["status"] == "stopped", "failed replacement cannot be replaced again"
    summary = result["summary"]
    assert (
        summary["primary"]["passed"] == 10 and summary["reserve"]["passed"] == 1
    ), "separate credit"
    assert summary["covered_slots"] == 11, "one vacancy remains"
    with pytest.raises(ValueError):
        handoff.replay(history, withheld, seed="12" * 32)
    with pytest.raises(ValueError):
        handoff.replay(history + [history[-1]], withheld)


@pytest.mark.parametrize(
    "change",
    [
        lambda r: r.update(batch=True),
        lambda r: r.update(round=1.0),
        lambda r: r.update(reader=False),
        lambda r: r.update(reader=2),
        lambda r: r.update(split="other"),
        lambda r: r.update(note="unexpected"),
        lambda r: r.update(assignments=None),
        lambda r: r["assignments"][0].update(passed=1),
        lambda r: r["assignments"][0].update(id="foreign"),
        lambda r: r["assignments"][0].update(slot="private-3"),
        lambda r: r["assignments"][0].update(note="extra"),
        lambda r: r["assignments"][0].pop("passed"),
        lambda r: r["assignments"].pop(),
    ],
)
def test_malformed_submissions_rejected_before_any_unlock(change):
    submission = handoff.replay([])["next"][0]
    for row in submission["assignments"]:
        row["passed"] = True
    change(submission)
    with pytest.raises(ValueError):
        handoff.replay([submission])


def test_duplicate_submission():
    first = handoff.simulate()[0]
    with pytest.raises(ValueError, match="Duplicate"):
        handoff.replay([first, first])


@pytest.mark.parametrize(
    "kwargs",
    [
        {"withheld": ["other"]},
        {"withheld": "public-1"},
        {"withheld": [True]},
        {"withheld": ["private-1", "private-1"]},
        {"failed": ["public-1"], "withheld": ["public-1"]},
        {"failed": ["public-1"], "reserve_failed": ["private-2"]},
        {"failed": ["public-1", "public-2"], "reserve_failed": ["public-1"]},
        {"seed": None},
        {"seed": "wrong"},
    ],
)
def test_inconsistent_simulation_inputs(kwargs):
    with pytest.raises(ValueError):
        handoff.simulate(**kwargs)


def test_standalone_demo_only_returns_counts():
    process = subprocess.run(
        [sys.executable, "-I", "-S", "-B", str(Path(handoff.__file__).resolve())],
        capture_output=True,
        check=True,
    )
    summary = json.loads(process.stdout)
    assert summary == {
        "synthetic": True,
        "status": "complete",
        "covered_slots": 12,
        "primary": {
            "slots": 12,
            "withheld": 1,
            "passed": 10,
            "first": {"planned": 24, "seen": 22, "passed": 21},
            "repeat": {"planned": 72, "seen": 66, "passed": 66},
        },
        "reserve": {
            "slots": 2,
            "withheld": 0,
            "passed": 2,
            "first": {"planned": 4, "seen": 4, "passed": 4},
            "repeat": {"planned": 12, "seen": 12, "passed": 12},
        },
    }, "aggregate counts retain missed exposure and initial failures"


def test_explicit_withdrawal_keeps_partial_exposures_and_stops():
    history = handoff.simulate(failed=["public-1"])
    stop = {"batch": 1, "withdraw": "public-1"}
    assert handoff.replay(history[:1])["status"] == "pending", "Absence is pending"
    stopped = history[:1] + [stop]
    result = handoff.replay(stopped)
    assert result["status"] == "stopped" and not result["next"], "Stop all work"
    summary = result["summary"]
    assert summary["withdrawn"] == summary["withdrawn_batch"] == 1, "Explicit stop"
    assert summary["primary"]["first"] == {
        "planned": 24,
        "seen": 8,
        "passed": 7,
    }, "Keep every flag and the planned denominator"
    assert summary["primary"]["repeat"]["seen"] == 0, "No invented repeats"
    assert summary["primary"]["passed"] == summary["covered_slots"] == 0, "No full slot"
    assert summary["reserve"]["slots"] == 0, "Never open reserves after withdrawal"
    assert "public-1" not in json.dumps(summary), "Counts only"
    with pytest.raises(ValueError):
        handoff.replay(stopped + history[1:2])
    with pytest.raises(ValueError):
        handoff.replay(stopped, withheld=["public-1"])


@pytest.mark.parametrize("withdrawn,covered", [("public-1", 7), ("private-1", 8)])
def test_withdrawal_does_not_erase_completed_checks(withdrawn, covered):
    history = handoff.simulate()[:15] + [{"batch": 1, "withdraw": withdrawn}]
    summary = handoff.replay(history)["summary"]
    assert summary["primary"]["passed"] == 8, "Only the public split finished"
    assert summary["covered_slots"] == covered, "Exclude a fully checked withdrawal"
    assert summary["primary"]["repeat"]["seen"] == 68, "One envelope outstanding"


def test_withdrawal_during_reserve_preserves_initial_scores():
    withheld = ["private-2"]
    events = handoff.simulate(withheld)[:17]
    stop = {"batch": 2, "withdraw": "private-2"}
    summary = handoff.replay(events + [stop], withheld)["summary"]
    assert summary["withdrawn_batch"] == 2, "Withdrawal concerns reserve"
    assert (
        summary["primary"]["passed"] == summary["covered_slots"] == 11
    ), "Primary frozen"
    assert summary["reserve"]["first"] == {
        "planned": 2,
        "seen": 1,
        "passed": 1,
    }, "One reserve flag received"
    assert summary["reserve"]["passed"] == 0, "Unfinished reserve"
    with pytest.raises(ValueError):
        handoff.replay(events[:16] + [stop], withheld)
    with pytest.raises(ValueError):
        handoff.replay(events[:16] + [{"batch": 1, "withdraw": "public-1"}], withheld)


@pytest.mark.parametrize(
    "event",
    [
        {"batch": 1, "withdraw": "private-1"},
        {"batch": 1, "withdraw": "public-1", "reason": "other"},
        {"batch": 2, "withdraw": "public-1"},
        {"batch": True, "withdraw": "public-1"},
        {"batch": 1, "withdraw": []},
        {"withdraw": "public-1"},
    ],
)
def test_only_withdraw_an_exposed_slot_in_the_current_batch(event):
    with pytest.raises(ValueError):
        handoff.replay(handoff.simulate()[:1] + [event])


def test_terminal_receipt_detects_changes_even_with_identical_counts():
    history = handoff.simulate()[:2] + [{"batch": 1, "withdraw": "public-1"}]
    result = handoff.replay(history)
    trusted = handoff.receipt(history)
    assert handoff.check(history, trusted) == result, "External receipt should match"
    history[-1]["withdraw"] = "public-2"
    assert handoff.replay(history) == result, "Same counts hide a different withdrawal"
    with pytest.raises(ValueError, match="receipt"):
        handoff.check(history, trusted)
    with pytest.raises(ValueError):
        handoff.receipt(history[:1])


def test_last_round_flags_bound_to_separate_receipt():
    absent = ["public-1"]
    history = handoff.simulate(absent)
    trusted = handoff.receipt(history, absent)
    assert handoff.check(history, trusted, absent)["status"] == "complete", "Original"
    history[-1]["assignments"][0]["passed"] = False
    assert handoff.replay(history, absent)["status"] == "stopped", "Edit is plausible"
    with pytest.raises(ValueError, match="receipt"):
        handoff.check(history, trusted, absent)
