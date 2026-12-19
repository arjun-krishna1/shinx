"""Durable local allowances for the offline metering trial.

A run's hold is the cost of its unreserved attempts on undecided items.
Reservation turns one such slot into an outstanding attempt. Settlement
replaces that liability with the measured charge and releases unused slots.
No database transaction spans a target call or receipt file operation.
"""

import os
import re
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from uuid import UUID, uuid4

_MAX = 2**63 - 1
_SCHEMA = (
    """CREATE TABLE allowance (
        id INTEGER PRIMARY KEY CHECK(id=1), ledger_id TEXT NOT NULL,
        cap INTEGER NOT NULL CHECK(cap>0), frozen INTEGER NOT NULL CHECK(frozen IN (0,1))
    )""",
    """CREATE TABLE runs (
        run_id TEXT PRIMARY KEY NOT NULL, manifest_sha256 TEXT NOT NULL,
        retries INTEGER NOT NULL CHECK(retries IN (0,1)),
        status TEXT NOT NULL CHECK(status IN ('active','failed','complete','cancelled'))
    )""",
    """CREATE TABLE plan (
        run_id TEXT REFERENCES runs NOT NULL, decision_id TEXT NOT NULL,
        ordinal INTEGER NOT NULL, bound_microusd INTEGER NOT NULL CHECK(bound_microusd>0),
        PRIMARY KEY(run_id, decision_id), UNIQUE(run_id, ordinal)
    )""",
    """CREATE TABLE attempts (
        run_id TEXT NOT NULL, decision_id TEXT NOT NULL,
        attempt INTEGER NOT NULL CHECK(attempt IN (1,2)),
        cost_microusd INTEGER CHECK(cost_microusd>=0), receipt_sha256 TEXT,
        outcome TEXT CHECK(outcome IN ('success','transient','permanent')),
        CHECK((outcome IS NULL) = (cost_microusd IS NULL)),
        CHECK((outcome IS NULL) = (receipt_sha256 IS NULL)),
        CHECK(outcome != 'transient' OR cost_microusd = 0),
        PRIMARY KEY(run_id, decision_id, attempt),
        FOREIGN KEY(run_id, decision_id) REFERENCES plan(run_id, decision_id)
    )""",
    """CREATE UNIQUE INDEX pending ON attempts(run_id) WHERE outcome IS NULL""",
    """CREATE VIEW remaining AS
       SELECT p.run_id, p.decision_id, ordinal, bound_microusd,
              count(a.attempt) + 1 AS next_attempt,
              1 + retries - count(a.attempt) AS slots
       FROM plan p JOIN runs USING(run_id)
       LEFT JOIN attempts a USING(run_id, decision_id)
       WHERE status = 'active'
       GROUP BY p.run_id, p.decision_id
       HAVING count(CASE WHEN outcome = 'success' THEN 1 END) = 0""",
)


def _amount(value):
    if type(value) is not int or not 0 < value <= _MAX:
        raise ValueError("Expected a positive signed 64-bit microUSD amount")
    return value


def _digest(value):
    if not isinstance(value, str) or not re.fullmatch("[0-9a-f]{64}", value):
        raise ValueError("Invalid SHA-256 digest")
    return value


def _identity(value):
    if not isinstance(value, str) or str(UUID(value, version=4)) != value:
        raise ValueError("Invalid ledger or run UUID")
    return value


def _decision(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Invalid decision ID")
    return value


def _key(run_id, decision_id, attempt):
    if type(attempt) is not int or attempt not in (1, 2):
        raise ValueError("Invalid attempt number")
    return _identity(run_id), _decision(decision_id), attempt


def _plan_rows(run_id, bounds, retries):
    if type(retries) is not int or retries not in (0, 1):
        raise ValueError("Expected zero or one retry")
    if not isinstance(bounds, dict) or not bounds:
        raise ValueError("Expected an ordered plan of decision bounds")
    return [
        (run_id, _decision(key), i, _amount(cost))
        for i, (key, cost) in enumerate(bounds.items())
    ]


@contextmanager
def _connect(path, timeout, *, write=False):
    if path.is_symlink() or not path.is_file():
        raise ValueError("Expected an existing regular ledger file")
    try:
        # Both modes require an existing file. Keep normal SQLite locking so
        # inspectors see a consistent snapshot while other runs are active.
        mode = "rw" if write else "ro"
        with closing(
            sqlite3.connect(
                path.as_uri() + f"?mode={mode}",
                uri=True,
                timeout=timeout,
                isolation_level=None,
            )
        ) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA synchronous=FULL" if write else "PRAGMA query_only=ON")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
            db.commit()
    except sqlite3.Error as exc:
        raise ValueError(f"Ledger transaction failed: {exc}") from exc


def _allowance(db):
    row = db.execute(
        "SELECT ledger_id, cap, frozen FROM allowance WHERE id=1"
    ).fetchone()
    if row is None or row["frozen"] not in (0, 1):
        raise ValueError("Invalid ledger allowance")
    return row


def _run(db, run_id):
    row = db.execute(
        "SELECT * FROM runs WHERE run_id=?", (_identity(run_id),)
    ).fetchone()
    if row is None:
        raise ValueError("Unknown ledger run")
    return row


def _balance(db, run_id):
    condition = "" if run_id is None else " WHERE run_id=?"
    params = () if run_id is None else (run_id,)
    held = db.execute(
        "SELECT sum(slots * bound_microusd) FROM remaining" + condition, params
    ).fetchone()[0]
    counts = db.execute(
        """SELECT count(*) AS attempts, count(CASE WHEN attempt=2 THEN 1 END) AS retries,
                  coalesce(sum(cost_microusd),0) AS settled_microusd,
                  coalesce(sum(CASE WHEN outcome IS NULL THEN bound_microusd END),0)
                    AS outstanding_microusd
           FROM attempts JOIN plan USING(run_id,decision_id)"""
        + condition,
        params,
    ).fetchone()
    return {"held_microusd": held or 0, **counts}


def _remaining(cap, balance):
    amounts = [
        balance[field]
        for field in ("held_microusd", "outstanding_microusd", "settled_microusd")
    ]
    if any(type(n) is not int or n < 0 for n in amounts) or sum(amounts) > cap:
        raise ValueError("Invalid ledger balance")
    return cap - sum(amounts)


class Ledger:
    """Open one existing shared allowance and pin its identity across operations."""

    def __init__(self, path: Path, *, timeout: float = 1.0):
        if type(timeout) not in (int, float) or not 0 <= timeout <= 60:
            raise ValueError("Expected a ledger lock timeout of 0 to 60 seconds")
        self.path = Path(path).absolute()
        self.timeout = timeout
        with _connect(self.path, timeout) as db:
            row = _allowance(db)
            self.ledger_id = _identity(row["ledger_id"])
            self.cap_microusd = _amount(row["cap"])

    @classmethod
    def create(cls, path: Path, cap_microusd: int):
        """Create an allowance exactly once. Never overwrite a previous file."""
        cap = _amount(cap_microusd)
        path = Path(path).absolute()
        try:
            os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        except OSError as exc:
            raise ValueError(f"Cannot create ledger: {exc}") from exc
        with _connect(path, 1.0, write=True) as db:
            for statement in _SCHEMA:
                db.execute(statement)
            db.execute("INSERT INTO allowance VALUES(1, ?, ?, 0)", (str(uuid4()), cap))
        return cls(path)

    @contextmanager
    def _transaction(self, *, write=False, require_open=False):
        with _connect(self.path, self.timeout, write=write) as db:
            row = _allowance(db)
            if row["ledger_id"] != self.ledger_id or row["cap"] != self.cap_microusd:
                raise ValueError("Ledger identity or cap changed")
            if require_open and row["frozen"]:
                raise ValueError("Ledger frozen for reconciliation")
            yield db

    def admit(self, run_id, manifest_sha256, bounds: dict[str, int], retries: int):
        """Reserve all decisions and retry slots in insertion order."""
        _identity(run_id)
        _digest(manifest_sha256)
        rows = _plan_rows(run_id, bounds, retries)
        bound = _amount(sum(row[3] for row in rows) * (1 + retries))
        with self._transaction(write=True, require_open=True) as db:
            balance = _balance(db, None)
            if bound > _remaining(self.cap_microusd, balance):
                raise ValueError("Insufficient ledger allowance for full run bound")
            db.execute(
                "INSERT INTO runs VALUES(?,?,?,'active')",
                (run_id, manifest_sha256, retries),
            )
            db.executemany("INSERT INTO plan VALUES(?,?,?,?)", rows)

    def validate(self, run_id, manifest_sha256, *, bounds=None, retries=None):
        """Check an existing run before resuming without creating another hold."""
        with self._transaction(require_open=True) as db:
            run = _run(db, run_id)
            if run["manifest_sha256"] != _digest(manifest_sha256):
                raise ValueError("Run manifest digest mismatch")
            if bounds is not None or retries is not None:
                expected = _plan_rows(run_id, bounds, retries)
                saved = db.execute(
                    """SELECT run_id, decision_id, ordinal, bound_microusd
                       FROM plan WHERE run_id=? ORDER BY ordinal""",
                    (run_id,),
                )
                if (
                    run["retries"] != retries
                    or [tuple(row) for row in saved] != expected
                ):
                    raise ValueError("Ledger plan or retry limit mismatch")

    def reserve(self, run_id, decision_id, attempt, *, expected_bound=None):
        """Commit a single dispatch slot. Pending attempts block the whole run."""
        key = _key(run_id, decision_id, attempt)
        with self._transaction(write=True, require_open=True) as db:
            if _run(db, run_id)["status"] != "active":
                raise ValueError("Ledger run is closed")
            if db.execute(
                "SELECT 1 FROM attempts WHERE run_id=? AND outcome IS NULL", (run_id,)
            ).fetchone():
                raise ValueError("Outstanding reservation requires reconciliation")
            row = db.execute(
                "SELECT * FROM remaining WHERE run_id=? ORDER BY ordinal LIMIT 1",
                (run_id,),
            ).fetchone()
            if (
                not row
                or row["decision_id"] != decision_id
                or row["next_attempt"] != attempt
                or row["slots"] < 1
            ):
                raise ValueError("Unexpected or duplicate ledger attempt")
            if (
                expected_bound is not None
                and _amount(expected_bound) != row["bound_microusd"]
            ):
                raise ValueError("Ledger attempt bound mismatch")
            db.execute(
                "INSERT INTO attempts(run_id,decision_id,attempt) VALUES(?,?,?)", key
            )

    def settle(
        self,
        run_id,
        decision_id,
        attempt,
        cost_microusd,
        receipt_sha256,
        outcome="success",
    ):
        """Record one verified receipt. Only a free transient rejection permits retry."""
        key = _key(run_id, decision_id, attempt)
        if type(cost_microusd) is not int or cost_microusd < 0:
            raise ValueError("Invalid settlement cost")
        if outcome not in ("success", "transient", "permanent"):
            raise ValueError("Unknown settlement outcome")
        _digest(receipt_sha256)
        with self._transaction(write=True) as db:
            run = _run(db, run_id)
            row = db.execute(
                """SELECT bound_microusd FROM attempts JOIN plan USING(run_id,decision_id)
                WHERE run_id=? AND decision_id=? AND attempt=? AND outcome IS NULL""",
                key,
            ).fetchone()
            if not row or run["status"] != "active":
                raise ValueError("No matching outstanding reservation on an active run")
            if cost_microusd > row["bound_microusd"]:
                db.execute("UPDATE allowance SET frozen=1")
            else:
                if outcome == "transient" and cost_microusd:
                    raise ValueError("A retry requires a verified zero-cost rejection")
                db.execute(
                    """UPDATE attempts SET cost_microusd=?,receipt_sha256=?,outcome=?
                       WHERE run_id=? AND decision_id=? AND attempt=?""",
                    (cost_microusd, receipt_sha256, outcome, *key),
                )
                if outcome == "permanent" or (
                    outcome == "transient" and attempt > run["retries"]
                ):
                    db.execute(
                        "UPDATE runs SET status='failed' WHERE run_id=?", (run_id,)
                    )
                return
        # Raise only after the freeze has committed. Keep the full bound outstanding.
        raise ValueError("Settlement exceeded reservation bound. Ledger frozen")

    def freeze(self):
        """Block all further admissions and dispatches for reconciliation."""
        with self._transaction(write=True) as db:
            db.execute("UPDATE allowance SET frozen=1")

    def finalize(self, run_id, *, cancel=False):
        """Close the run exactly once. Cancellation retains all pending liabilities."""
        if type(cancel) is not bool:
            raise ValueError("Expected a boolean cancellation flag")
        status = "cancelled" if cancel else "complete"
        with self._transaction(write=True) as db:
            current = _run(db, run_id)["status"]
            if current == status:
                return
            if current != "active":
                raise ValueError("Ledger run is already closed")
            if (
                not cancel
                and db.execute(
                    "SELECT 1 FROM remaining WHERE run_id=?", (run_id,)
                ).fetchone()
            ):
                raise ValueError("Cannot finalise an incomplete run")
            db.execute("UPDATE runs SET status=? WHERE run_id=?", (status, run_id))

    def attempts(self, run_id):
        """Return the durable ordered attempt history, including unsettled slots."""
        with self._transaction() as db:
            _run(db, run_id)
            return [
                dict(row)
                for row in db.execute(
                    """SELECT decision_id, attempt, bound_microusd, cost_microusd, receipt_sha256, outcome
                FROM attempts JOIN plan USING(run_id, decision_id)
                WHERE run_id=? ORDER BY ordinal,attempt""",
                    (run_id,),
                )
            ]

    def summary(self, run_id=None):
        """Return one snapshot of attempt counts and balances in microUSD.

        The global view also reports run counts and unallocated capacity.
        A freeze blocks dispatch even when the arithmetic remainder is positive.
        """
        with self._transaction() as db:
            result = {} if run_id is None else {"status": _run(db, run_id)["status"]}
            result.update(_balance(db, run_id))
            result["frozen"] = bool(_allowance(db)["frozen"])
            if run_id is None:
                states = dict.fromkeys(("active", "complete", "failed", "cancelled"), 0)
                for state, count in db.execute(
                    "SELECT status, count(*) FROM runs GROUP BY status"
                ):
                    if state not in states:
                        raise ValueError("Invalid ledger run status")
                    states[state] = count
                result.update(
                    runs_by_status=states,
                    cap_microusd=self.cap_microusd,
                    remaining_microusd=_remaining(self.cap_microusd, result),
                    outstanding_attempts=db.execute(
                        "SELECT count(*) FROM attempts WHERE outcome IS NULL"
                    ).fetchone()[0],
                )
            return result
