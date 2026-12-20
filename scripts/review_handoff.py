"""Rehearse incomplete handoffs between synthetic review rounds, in memory only.

Each envelope covers one numbered reader role in one split. The two roles in
each active split must both finish before any next round is issued. The
identifiers bind slot assignments to earlier closed rounds for deterministic
replay. They do not authenticate submissions or protect against a full rewrite.

Only exercise the empty-slot schedule. A synthetic pass means all eight
scheduled checks on a slot succeeded. This excludes subsequent pair checks,
adjudication, source eligibility and any real decision to advance a study.
"""

import json
import sys
from collections import Counter
from hashlib import sha256
from itertools import product
from pathlib import Path

if __package__:
    from . import review_schedule as schedule
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import review_schedule as schedule

DEMO_SEED = "00" * 32
_ROLES = tuple(product(("public", "private"), (1, 2)))
_SLOTS = {f"public-{n}" for n in range(1, 9)} | {f"private-{n}" for n in range(1, 5)}


def _digest(data):
    return sha256(
        json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _slots(values):
    if values is None:
        return set()
    if type(values) is not list or any(
        type(v) is not str or v not in _SLOTS for v in values
    ):
        raise ValueError("Expected a list of scheduled slot IDs")
    if len(set(values)) != len(values):
        raise ValueError("Duplicate slot")
    return set(values)


def _frames(seed, batch, slots):
    frames = {}
    for split, reader in _ROLES:
        if batch == 1:
            frame = schedule.schedule(seed, split, reader)
        else:
            frame = schedule.replacement_rounds(seed, split, reader, sorted(slots))
        frames[split, reader] = [
            [row for row in rows if row["slot"] in slots] for rows in frame
        ]
    return frames


def _issue(frames, batch, number, previous):
    pending = {}
    for (split, reader), frame in frames.items():
        rows = frame[number - 1]
        if rows:
            header = {"batch": batch, "round": number, "split": split, "reader": reader}
            pending[split, reader] = {
                **header,
                "assignments": [
                    {"slot": r["slot"], "id": _digest([previous, header, i, r])}
                    for i, r in enumerate(rows)
                ],
            }
    return pending


def _accept(event, pending):
    if type(event) is not dict or event.keys() != {
        "batch",
        "round",
        "reader",
        "split",
        "assignments",
    }:
        raise ValueError("Malformed submission")
    if (
        any(type(event[k]) is not int for k in ("reader", "round", "batch"))
        or type(event["split"]) is not str
    ):
        raise ValueError("Invalid reader or round")
    role = event["split"], event["reader"]
    if role not in pending:
        raise ValueError("Duplicate or unexpected reader")
    issued = pending[role]
    if event["batch"] != issued["batch"] or event["round"] != issued["round"]:
        raise ValueError("Out-of-order submission")
    rows = event["assignments"]
    if type(rows) is not list or len(rows) != len(issued["assignments"]):
        raise ValueError("Missing or extra assignments")
    for row, expected in zip(rows, issued["assignments"], strict=True):
        if type(row) is not dict or type(row.get("passed")) is not bool:
            raise ValueError("Expected one boolean per assignment")
        if row != {**expected, "passed": row["passed"]}:
            raise ValueError("Stale, foreign or out-of-order assignment")
    del pending[role]


def _counts(size, withheld=0):
    return {
        "slots": size,
        "withheld": withheld,
        "passed": 0,
        "first": {"planned": 2 * size, "seen": 0, "passed": 0},
        "repeat": {"planned": 6 * size, "seen": 0, "passed": 0},
    }


def _terminal(primary, reserve, withdrawn_batch=None, withdrawn_passed=False):
    covered = primary["passed"] + reserve["passed"] - int(withdrawn_passed)
    status = "complete" if covered == len(_SLOTS) and not withdrawn_batch else "stopped"
    summary = {
        "synthetic": True,
        "status": status,
        "primary": primary,
        "reserve": reserve,
        "covered_slots": covered,
    }
    if withdrawn_batch:
        summary.update(withdrawn=1, withdrawn_batch=withdrawn_batch)
    return {"status": status, "next": [], "summary": summary}


def replay(history: list[dict], withheld=None, seed: str = DEMO_SEED) -> dict:
    """Validate a prefix and issue only outstanding work, withholding grades until done.

    Supply all slots withdrawn before first exposure together. Omitting an
    assigned row is an error. An absent envelope leaves its round pending.
    Append {"withdraw": slot, "batch": number} only while work remains in
    that batch and the slot has at least one recorded flag in it. Keep all
    historical passes but remove the withdrawn slot from current coverage.
    Dispositions after batch closure are outside this exercise.
    """
    if type(seed) is not str:
        raise ValueError("Expected a hexadecimal schedule seed")
    if type(history) is not list:
        raise ValueError("Expected a submission list")
    absent = _slots(withheld)
    primary = _counts(len(_SLOTS), len(absent))
    reserve = _counts(0)
    previous = _digest(["review-handoff-v1", seed, sorted(absent)])
    index = 0
    slots = _SLOTS - absent
    for batch in (1, 2):
        counts = primary if batch == 1 else reserve
        frames = _frames(seed, batch, slots)
        seen = Counter()
        failed = set()
        for number in range(1, 5):
            pending = _issue(frames, batch, number, previous)
            start = index
            while pending:
                if index == len(history):
                    return {
                        "status": "pending",
                        "next": list(pending.values()),
                        "summary": {
                            "synthetic": True,
                            "status": "pending",
                            "received": index,
                            "outstanding": len(pending),
                        },
                    }
                event = history[index]
                if type(event) is dict and "withdraw" in event:
                    slot = event["withdraw"]
                    if (
                        event.keys() != {"withdraw", "batch"}
                        or type(event["batch"]) is not int
                        or event["batch"] != batch
                        or type(slot) is not str
                        or not seen[slot]
                        or index + 1 != len(history)
                    ):
                        raise ValueError(
                            "Expected a final withdrawal of an exposed slot"
                        )
                    passed = {s for s, n in seen.items() if n == 8} - failed
                    counts["passed"] = len(passed)
                    return _terminal(primary, reserve, batch, slot in passed)
                _accept(event, pending)
                index += 1
                stage = counts["first" if number == 1 else "repeat"]
                for row in event["assignments"]:
                    seen[row["slot"]] += 1
                    stage["seen"] += 1
                    stage["passed"] += row["passed"]
                    if not row["passed"]:
                        failed.add(row["slot"])
            # Arrivals in one round commute. Changes to a closed round invalidate
            # every later assignment, including those issued to reserves.
            closed = sorted(
                history[start:index], key=lambda r: (r["split"], r["reader"])
            )
            previous = _digest([previous, closed])
        counts["passed"] = len(slots - failed)
        if batch == 1:
            slots = absent | failed
            if not slots:
                break
            try:
                replacements = schedule.replacement_plan(seed, sorted(slots))
            except ValueError:
                # IDs and seed were already validated. The reserve stop rule applies.
                break
            reserve = _counts(len(replacements))
    if index != len(history):
        raise ValueError("Submissions after terminal state")
    return _terminal(primary, reserve)


def _terminal_receipt(history, withheld, seed):
    result = replay(history, withheld, seed)
    if result["status"] == "pending":
        raise ValueError("Expected terminal evidence")
    evidence = ["terminal-handoff-v1", seed, sorted(_slots(withheld)), history, result]
    return result, _digest(evidence)


def receipt(history, withheld=None, seed=DEMO_SEED) -> str:
    """Retain separately at closure. The digest includes exact arrival order."""
    return _terminal_receipt(history, withheld, seed)[1]


def check(history, receipt, withheld=None, seed=DEMO_SEED) -> dict:
    """Compare with a trusted external record. This does not authenticate anyone."""
    result, actual = _terminal_receipt(history, withheld, seed)
    if type(receipt) is not str or receipt != actual:
        raise ValueError("Terminal receipt mismatch")
    return result


def simulate(
    withheld=None, failed=None, reserve_failed=None, seed: str = DEMO_SEED
) -> list[dict]:
    """Make a synthetic history. Each requested failure misses one first check."""
    absent, initial, reserve = map(_slots, (withheld, failed, reserve_failed))
    if absent & initial or not reserve <= absent | initial:
        raise ValueError("Inconsistent simulated failures")
    history = []
    while True:
        result = replay(history, withheld, seed)
        if result["status"] != "pending":
            if reserve and not result["summary"]["reserve"]["slots"]:
                raise ValueError("No reserve available to fail")
            return history
        for event in result["next"]:
            failures = initial if event["batch"] == 1 else reserve
            for row in event["assignments"]:
                row["passed"] = not (
                    event["round"] == 1
                    and event["reader"] == 1
                    and row["slot"] in failures
                )
            history.append(event)


if __name__ == "__main__":
    missing = ["public-1"]
    events = simulate(withheld=missing, failed=["private-1"])
    print(json.dumps(replay(events, missing)["summary"], sort_keys=True))
