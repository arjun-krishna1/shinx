"""Exercise read-only inspection of the shared offline allowance."""

import json
import sqlite3
from contextlib import closing
from uuid import uuid4

import pytest

from shinx.experiments import cli, tariff
from shinx.experiments.ledger import Ledger


def inspect(path, capsys):
    assert (
        cli.main(["meter", "inspect", "--ledger", str(path)]) == 0
    ), "inspect succeeds"
    captured = capsys.readouterr()
    assert not captured.err, "one JSON result without diagnostics"
    assert str(path) not in captured.out, "keep paths private"
    return json.loads(captured.out)


def test_read_only_empty_ledger(tmp_path, capsys, monkeypatch):
    path = tmp_path / "unused #1.sqlite"
    Ledger.create(path, 200000)
    before = path.read_bytes()
    mtime = path.stat().st_mtime_ns
    original = sqlite3.connect
    connections = []

    def require_read_only(url, **kwargs):
        assert url.endswith("?mode=ro") and kwargs["uri"], "read-only SQLite access"
        connections.append(url)
        return original(url, **kwargs)

    monkeypatch.setattr(sqlite3, "connect", require_read_only)
    monkeypatch.setattr(tariff, "fake_dispatch", pytest.fail)
    path.chmod(0o400)
    try:
        result = inspect(path, capsys)
    finally:
        path.chmod(0o600)
    assert connections, "query the shared file"
    assert result == {
        "cap_microusd": 200000,
        "remaining_microusd": 200000,
        "outstanding_microusd": 0,
        "held_microusd": 0,
        "settled_microusd": 0,
        "attempts": 0,
        "retries": 0,
        "outstanding_attempts": 0,
        "runs_by_status": {"active": 0, "complete": 0, "failed": 0, "cancelled": 0},
        "frozen": False,
    }, "expose only aggregate balances and counts"
    assert list(tmp_path.iterdir()) == [path], "inspection creates no sidecar files"
    assert (path.read_bytes(), path.stat().st_mtime_ns) == (
        before,
        mtime,
    ), "unchanged ledger"


def test_mixed_liabilities_and_statuses(tmp_path, capsys):
    ledger = Ledger.create(tmp_path / "private.sqlite", 200)
    runs = [str(uuid4()) for _ in range(4)]
    complete, failed, active, cancelled = runs
    decision = "private decision"
    for run_id in runs:
        ledger.admit(run_id, "a" * 64, {decision: 20}, retries=1)
        ledger.reserve(run_id, decision, 1)
    ledger.settle(complete, decision, 1, 0, "b" * 64, "transient")
    ledger.reserve(complete, decision, 2)
    ledger.settle(complete, decision, 2, 15, "c" * 64)
    ledger.finalize(complete)
    ledger.settle(failed, decision, 1, 2, "d" * 64, "permanent")
    ledger.finalize(cancelled, cancel=True)
    before = ledger.path.read_bytes()
    report = inspect(ledger.path, capsys)
    assert ledger.path.read_bytes() == before, "unresolved charges are preserved"
    assert report["runs_by_status"] == {
        "active": 1,
        "complete": 1,
        "failed": 1,
        "cancelled": 1,
    }, "count every run exactly once"
    assert report["attempts"] == 5 and report["retries"] == 1, "include retries"
    assert report["outstanding_attempts"] == 2, "cancelled debt remains outstanding"
    assert report["outstanding_microusd"] == 40, "retain both unresolved maxima"
    assert report["held_microusd"] == 20, "active run still holds its retry"
    assert report["settled_microusd"] == 17, "include billed failures"
    assert report["remaining_microusd"] == 123, "subtract all liabilities"
    assert not report["frozen"], "outstanding attempts need not freeze other runs"
    assert "reconciliation" in report["guidance"], "do not assume a refund"
    for private in (
        *runs,
        ledger.ledger_id,
        decision,
        "a" * 64,
        "b" * 64,
        "c" * 64,
        "d" * 64,
    ):
        assert private not in json.dumps(report), "no private identifiers or digests"
    ledger.freeze()
    frozen = inspect(ledger.path, capsys)
    assert frozen["frozen"] and "frozen" in frozen["guidance"], "report dispatch freeze"
    assert frozen["remaining_microusd"] == 123, "freeze leaves arithmetic unchanged"


def test_missing_ledger(tmp_path, capsys):
    path = tmp_path / "private.sqlite"
    with pytest.raises(SystemExit, match="2"):
        cli.main(["meter", "inspect", "--ledger", str(path)])
    assert not list(tmp_path.iterdir()), "missing ledger is never created"
    captured = capsys.readouterr()
    assert (
        not captured.out and str(path) not in captured.err
    ), "no private path in error"


def test_invalid_state_never_exported(tmp_path, capsys):
    ledger = Ledger.create(tmp_path / "ledger", 20)
    ledger.admit(str(uuid4()), "f" * 64, {"private": 10}, retries=0)
    with closing(sqlite3.connect(ledger.path)) as db:
        db.execute("PRAGMA ignore_check_constraints=ON")
        db.execute("UPDATE runs SET status='private answer'")
        db.commit()
    with pytest.raises(SystemExit, match="2"):
        cli.main(["meter", "inspect", "--ledger", str(ledger.path)])
    captured = capsys.readouterr()
    assert (
        not captured.out and "private answer" not in captured.err
    ), "reject unknown labels"


def test_inspect_avoids_wal_sidecars(tmp_path, capsys):
    path = tmp_path / "allowance.sqlite"
    Ledger.create(path, 100)
    with closing(sqlite3.connect(path)) as db:
        if db.execute("PRAGMA journal_mode=WAL").fetchone()[0] != "wal":
            pytest.skip("WAL mode unavailable on this filesystem")
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    with pytest.raises(SystemExit, match="2"):
        cli.main(["meter", "inspect", "--ledger", str(path)])
    assert not capsys.readouterr().out, "no snapshot from an unsupported journal mode"
    assert {
        p.name: p.read_bytes() for p in tmp_path.iterdir()
    } == before, "no WAL sidecars"
