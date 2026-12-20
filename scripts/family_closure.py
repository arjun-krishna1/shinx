"""Synthetic deadline exercise for the disposable single-claim family fixtures."""

import json
from hashlib import sha256

from . import family_judgements as demo

DEADLINE = 14 * 86400
READERS = demo.rounds._READERS


def _digest(*values):
    wire = json.dumps(values, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(wire.encode()).hexdigest()


def issue():
    """Retain this synthetic issue record before any round."""
    plan = [(key, list(batch.items())) for key, batch in demo._fixture().items()]
    return _digest("public-family-closure-v1", DEADLINE, plan)


def lock(previous, n, elapsed, rows):
    """One complete scripted round. Elapsed seconds start at batch release."""
    if (
        type(n) is not int
        or n not in range(1, 5)
        or type(rows) is not dict
        or set(rows) != set(READERS)
    ):
        raise ValueError("Expected one round for both scripts")
    if type(elapsed) is not int or not 0 <= elapsed < DEADLINE:
        raise ValueError("Expected timely round lock")
    plan = demo._fixture()
    for reader, batch in rows.items():
        if type(batch) is not list or any(type(r) is not dict for r in batch):
            raise ValueError("Expected individual responses")
        demo.rounds._answers(
            batch,
            [
                {"id": token, "prompt": item[1]}
                for token, item in plan[reader, str(n)].items()
            ],
        )
    return _digest(previous, n, elapsed, rows)


def _snapshot(rounds, retained, pairs, observed):
    if type(observed) is not int or observed < DEADLINE:
        raise ValueError("Still pending")
    if len(rounds) != 4 or type(pairs) is not dict or set(pairs) != set(READERS):
        raise ValueError("Missing round or pair record")
    expected = [issue()]
    answers = {}
    last = 0
    for n, (elapsed, rows) in enumerate(rounds, 1):
        expected.append(lock(expected[-1], n, elapsed, rows))
        if elapsed < last:
            raise ValueError("Round order")
        last = elapsed
        for reader in READERS:
            answers[reader, str(n)] = rows[reader]
    if retained != expected:
        raise ValueError("Missing or changed issue or round receipt")
    receipts = {}
    plan = demo._fixture()
    late = 0
    for reader, entries in pairs.items():
        if type(entries) is not list:
            raise ValueError("Expected an explicit pair record")
        key = reader, "pairs"
        timely = answers[key] = []
        rows = []
        previous = last
        for elapsed, row in entries:
            if (
                type(elapsed) is not int
                or not previous <= elapsed <= observed
                or type(row) is not dict
            ):
                raise ValueError("Invalid pair return")
            previous = elapsed
            rows.append(row)
            if elapsed < DEADLINE:
                timely.append(row)
            else:
                late += 1
        demo._pairs(rows, plan[key])
        receipts[reader] = _digest(expected[-1], observed, reader, entries)
    receipts["closure"] = _digest("paired-closure", receipts)
    return receipts, answers, late


def close(rounds, retained, pairs, observed):
    """Retain the closure and both reader receipts even for empty returns."""
    return _snapshot(rounds, retained, pairs, observed)[0]


def replay(rounds, retained, pairs, observed, receipts):
    """Only on-time rows contribute to the original numerical gates."""
    expected, answers, late = _snapshot(rounds, retained, pairs, observed)
    if receipts != expected:
        raise ValueError("Missing or changed pair receipt")
    return {"late_pairs": late, "initial": demo.score(answers)}
