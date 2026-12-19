"""Check shared accounting without a model, network or provider credentials."""

import multiprocessing
import os
import sqlite3
from contextlib import closing
from uuid import uuid4

import pytest

from shinx.experiments.ledger import Ledger

MANIFEST = "a" * 64
RECEIPT = "b" * 64


def _admit(path, run_id, barrier):
    ledger = Ledger(path)
    barrier.wait(timeout=15)
    try:
        ledger.admit(run_id, MANIFEST, {"d": 82496}, 1)
    except ValueError as exc:
        if "Insufficient" not in str(exc):
            raise
        raise SystemExit(3) from None


def _crash(path, run_id):
    Ledger(path).reserve(run_id, "a", 1)
    os._exit(19)


def _run_children(*workers):
    try:
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join(25)
            assert worker.exitcode is not None, "ledger child must not hang"
    finally:
        for worker in workers:
            if worker.is_alive():
                worker.kill()
                worker.join(5)


def test_competing_admissions(tmp_path):
    ledger = Ledger.create(tmp_path / "shared.sqlite", 200000)
    context = multiprocessing.get_context("spawn")
    barrier = context.Barrier(2)
    workers = [
        context.Process(target=_admit, args=(ledger.path, str(uuid4()), barrier))
        for _ in range(2)
    ]
    _run_children(*workers)
    assert sorted(p.exitcode for p in workers) == [0, 3], "only one plan fits"
    assert ledger.summary()["held_microusd"] == 164992, "one complete hold"


@pytest.fixture
def active(tmp_path):
    ledger = Ledger.create(tmp_path / "shared #1.sqlite", 60)
    run_id = str(uuid4())
    ledger.admit(run_id, MANIFEST, {"a": 10, "b": 20}, 1)
    return ledger, run_id


def test_persistent_liability_and_cancellation(active):
    ledger, run_id = active
    ctx = multiprocessing.get_context("spawn")
    worker = ctx.Process(target=_crash, args=(ledger.path, run_id))
    _run_children(worker)
    assert worker.exitcode == 19, "caller stopped after reservation"
    reopened = Ledger(ledger.path)
    reopened.validate(run_id, MANIFEST)
    assert reopened.ledger_id == ledger.ledger_id, "allowance identity persists"
    assert reopened.summary(run_id) == {
        "attempts": 1,
        "retries": 0,
        "held_microusd": 50,
        "outstanding_microusd": 10,
        "settled_microusd": 0,
        "status": "active",
        "frozen": False,
    }, "no implicit refund on restart"
    assert reopened.attempts(run_id)[0]["receipt_sha256"] is None, "uncertain attempt"
    for decision, number in (("a", 1), ("a", 2), ("b", 1)):
        with pytest.raises(ValueError, match="Outstanding"):
            reopened.reserve(run_id, decision, number)
    with pytest.raises(ValueError, match="Insufficient"):
        reopened.admit(str(uuid4()), MANIFEST, {"x": 1}, 0)
    reopened.finalize(run_id, cancel=True)
    reopened.finalize(run_id, cancel=True)
    with pytest.raises(ValueError):
        reopened.settle(run_id, "a", 1, 5, RECEIPT)
    assert reopened.summary()["outstanding_microusd"] == 10, "pending debt retained"
    reopened.admit(str(uuid4()), MANIFEST, {"x": 50}, 0)
    with pytest.raises(ValueError, match="Insufficient"):
        reopened.admit(str(uuid4()), MANIFEST, {"y": 1}, 0)


def test_zero_cost_retry_and_exact_release(active):
    ledger, run_id = active
    with pytest.raises(ValueError, match="incomplete"):
        ledger.finalize(run_id)
    with pytest.raises(ValueError):
        ledger.reserve(run_id, "b", 1)
    ledger.reserve(run_id, "a", 1)
    for cost, digest, outcome in (
        (1, RECEIPT, "transient"),
        (0, "bad", "transient"),
        (-1, RECEIPT, "success"),
        (False, RECEIPT, "transient"),
        (0.0, RECEIPT, "transient"),
        (0, RECEIPT, "timeout"),
    ):
        with pytest.raises(ValueError):
            ledger.settle(run_id, "a", 1, cost, digest, outcome)
    assert (
        ledger.summary()["outstanding_microusd"] == 10
    ), "malformed usage cannot release"
    ledger.settle(run_id, "a", 1, 0, RECEIPT, "transient")
    assert ledger.summary()["held_microusd"] == 50, "retain the retry allowance"
    with pytest.raises(ValueError):
        ledger.reserve(run_id, "a", 1)
    ledger.reserve(run_id, "a", 2)
    ledger.settle(run_id, "a", 2, 7, "c" * 64)
    with pytest.raises(ValueError):
        ledger.settle(run_id, "a", 2, 7, "c" * 64)
    assert ledger.attempts(run_id)[0] == {
        "decision_id": "a",
        "attempt": 1,
        "bound_microusd": 10,
        "receipt_sha256": RECEIPT,
        "cost_microusd": 0,
        "outcome": "transient",
    }, "retain the zero-cost receipt"
    ledger.reserve(run_id, "b", 1)
    ledger.settle(run_id, "b", 1, 3, "d" * 64)
    with pytest.raises(ValueError):
        ledger.reserve(run_id, "b", 2)
    ledger.finalize(run_id)
    Ledger(ledger.path).finalize(run_id)
    assert ledger.summary(run_id) == {
        "attempts": 3,
        "retries": 1,
        "held_microusd": 0,
        "outstanding_microusd": 0,
        "settled_microusd": 10,
        "status": "complete",
        "frozen": False,
    }, "charge measured costs once and release unused retry slots"
    with pytest.raises(ValueError, match="Insufficient"):
        ledger.admit(str(uuid4()), MANIFEST, {"next": 51}, 0)
    ledger.admit(str(uuid4()), MANIFEST, {"next": 50}, 0)


@pytest.mark.parametrize("permanent", [False, True])
def test_terminal_failure(active, permanent):
    ledger, run_id = active
    ledger.reserve(run_id, "a", 1)
    if permanent:
        ledger.settle(run_id, "a", 1, 3, RECEIPT, "permanent")
    else:
        ledger.settle(run_id, "a", 1, 0, RECEIPT, "transient")
        ledger.reserve(run_id, "a", 2)
        ledger.settle(run_id, "a", 2, 0, "d" * 64, "transient")
    assert ledger.summary(run_id)["status"] == "failed", "no retry after rejection"
    assert ledger.summary()["held_microusd"] == 0, "release undispatched slots"
    with pytest.raises(ValueError, match="closed"):
        ledger.reserve(run_id, "b", 1)
    with pytest.raises(ValueError, match="closed"):
        ledger.finalize(run_id)


def test_overrun_commits_freeze(active):
    ledger, run_id = active
    ledger.reserve(run_id, "a", 1)
    with pytest.raises(ValueError, match="frozen"):
        ledger.settle(run_id, "a", 1, 2**65, RECEIPT)
    another = Ledger(ledger.path)
    assert another.summary()["outstanding_microusd"] == 10, "retain reservation"
    with pytest.raises(ValueError, match="frozen"):
        another.validate(run_id, MANIFEST)
    with pytest.raises(ValueError, match="frozen"):
        another.admit(str(uuid4()), MANIFEST, {"another": 1}, 0)
    with pytest.raises(ValueError, match="frozen"):
        another.reserve(run_id, "a", 2)


def test_busy_commit_and_write_lock(active):
    original, run_id = active
    ledger = Ledger(original.path, timeout=0)
    with closing(sqlite3.connect(ledger.path)) as lock:
        # A reader lets BEGIN IMMEDIATE succeed, but blocks the final commit.
        lock.execute("BEGIN")
        lock.execute("SELECT * FROM runs").fetchall()
        with pytest.raises(ValueError, match="locked"):
            ledger.reserve(run_id, "a", 1)
        lock.rollback()
        lock.execute("BEGIN IMMEDIATE")
        with pytest.raises(ValueError, match="locked"):
            ledger.reserve(run_id, "a", 1)
    assert not ledger.attempts(run_id), "failed writes never grant a dispatch"
    assert ledger.summary()["held_microusd"] == 60, "failed commit rolled back"


def test_missing_replaced_or_mismatched_ledger(active):
    ledger, run_id = active
    with pytest.raises(ValueError, match="digest"):
        ledger.validate(run_id, "f" * 64)
    with pytest.raises(ValueError):
        Ledger.create(ledger.path, 1000)
    ledger.path.rename(ledger.path.with_suffix(".saved"))
    with pytest.raises(ValueError):
        Ledger(ledger.path)
    assert not ledger.path.exists(), "never auto-create a missing allowance"
    Ledger.create(ledger.path, 60)
    with pytest.raises(ValueError, match="identity"):
        ledger.reserve(run_id, "a", 1)


@pytest.mark.parametrize("amount", [0, False, -1, 1.0, 2**63])
def test_invalid_amounts(tmp_path, amount):
    path = tmp_path / "allowance"
    with pytest.raises(ValueError):
        Ledger.create(path, amount)
    assert not path.exists(), "invalid cap must not create files"
    ledger = Ledger.create(path, 2**63 - 1)
    with pytest.raises(ValueError):
        ledger.admit(str(uuid4()), MANIFEST, {"a": amount}, 0)
    with pytest.raises(ValueError):
        ledger.admit(str(uuid4()), MANIFEST, {"a": 2**62}, 1)
    assert ledger.summary()["held_microusd"] == 0, "reject overflow before allocating"


def test_revalidate_order_and_bound_before_dispatch(active):
    ledger, run_id = active
    bounds = {"a": 10, "b": 20}
    ledger.validate(run_id, MANIFEST, bounds=bounds, retries=1)
    with pytest.raises(ValueError, match="retry limit"):
        ledger.validate(run_id, MANIFEST, bounds=bounds, retries=0)
    with pytest.raises(ValueError, match="plan"):
        ledger.validate(run_id, MANIFEST, bounds={"b": 20, "a": 10}, retries=1)
    with closing(sqlite3.connect(ledger.path)) as db:
        db.execute("UPDATE plan SET bound_microusd=1 WHERE decision_id='a'")
        db.commit()
    with pytest.raises(ValueError, match="plan"):
        ledger.validate(run_id, MANIFEST, bounds=bounds, retries=1)
    with pytest.raises(ValueError, match="bound"):
        ledger.reserve(run_id, "a", 1, expected_bound=10)
    assert not ledger.attempts(run_id), "never reserve under a changed tariff"


def test_reject_changed_stored_retry_count(active):
    ledger, run_id = active
    with closing(sqlite3.connect(ledger.path)) as db:
        db.execute("UPDATE runs SET retries=0 WHERE run_id=?", (run_id,))
        db.commit()
    with pytest.raises(ValueError, match="retry limit"):
        ledger.validate(run_id, MANIFEST, bounds={"a": 10, "b": 20}, retries=1)
    assert not ledger.attempts(run_id), "do not dispatch with a changed retry limit"
