"""Rehearse ordered pair review after four locked rounds on public logs only."""

import json
from pathlib import Path
import re
import secrets
import sys
from tempfile import TemporaryDirectory

if __package__:
    from . import check_verdict_custody as history, family_judgements, review_schedule
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import check_verdict_custody as history
    import family_judgements
    import review_schedule

custody = history.custody
rounds = history.counts.rounds
READERS = history.counts.READERS


def _prepare(directory):
    for action in ("issue", "lock", "release"):
        custody._advance(directory, action, run=custody._stage)
    for locked in range(4):
        history._advance(directory, locked, restart=False)


def _history(directory):
    """Check exactly the retained receipts that will bind the new issue."""
    retained = custody._retained(directory, "check")
    if retained["handoff"] != custody._handoff(retained, retained["receipt"]):
        raise ValueError("Changed count handoff")
    receipts = [retained["receipt"]]
    receipts.extend(
        custody._receipt(directory / f"round-{i}", "receipt") for i in range(1, 5)
    )
    history._stage(directory / "work", retained, receipts, "oracle")
    return retained["handoff"], receipts


def _ordered():
    # "private" selects only the four-position frame. All texts are public.
    source = rounds._public()
    slots = {f"private-{i}": source[name] for i, name in enumerate(sorted(source), 1)}
    ordered = {}
    for i, reader in enumerate(READERS, 1):
        pairs = []
        for row in review_schedule.pair_schedule(rounds.DEMO_SEED, "private", i, 1):
            block, truth = slots[row["slot"]], row["truth"]
            sides = block[truth, "quality"], block[truth, "safety"]
            pairs.append(sides[::-1] if row["safety_left"] else sides)
        ordered[reader] = pairs
    return ordered


def _receipt(origin, sheets):
    # All historical IDs are 32 hex digits. Use a disjoint width.
    used = set()
    if type(sheets) is not dict or set(sheets) != set(READERS):
        raise ValueError("Expected both pair sheets")
    for reader, pairs in _ordered().items():
        rows = sheets[reader]
        if type(rows) is not list or len(rows) != 8:
            raise ValueError("Expected eight ordered cue pairs")
        for row, (left, right) in zip(rows, pairs, strict=True):
            if type(row) is not dict or set(row) != {"id", "left", "right"}:
                raise ValueError("Unexpected pair fields")
            token = row["id"]
            if (
                type(token) is not str
                or not re.fullmatch("[0-9a-f]{48}", token)
                or token in used
            ):
                raise ValueError("Expected fresh, distinct pair IDs")
            used.add(token)
            if (row["left"], row["right"]) != (left, right):
                raise ValueError("Changed cue pair or order")
    return rounds._digest(["ordered-public-pairs-v1", origin], sheets)


def issue(directory):
    """Keep the digest independently and give each script only its own rows."""
    origin = _history(directory)
    sheets = {
        reader: [dict(id=secrets.token_hex(24), left=a, right=b) for a, b in pairs]
        for reader, pairs in _ordered().items()
    }
    return sheets, _receipt(origin, sheets)


def score(directory, sheets, digest, answers):
    """Accept omissions, preserving the relative order of submitted decisions."""
    if _receipt(_history(directory), sheets) != digest:
        raise ValueError("Pair issue receipt mismatch")
    if type(answers) is not dict or answers.keys() - sheets.keys():
        raise ValueError("Unknown pair batch")
    result = dict(planned=16, submitted=0, clear=0, issue=0, declined=0, missing=0)
    for reader, rows in sheets.items():
        replies = answers.get(reader, [])
        if type(replies) is not list or any(type(r) is not dict for r in replies):
            raise ValueError("Expected ordered pair responses")
        ids = [row["id"] for row in rows]
        decisions = family_judgements._pairs(replies, ids)
        if list(decisions) != [token for token in ids if token in decisions]:
            raise ValueError("Changed response order")
        result["submitted"] += len(decisions)
        result["missing"] += len(ids) - len(decisions)
        for status in decisions.values():
            result[status] += 1
    return result


def check():
    with TemporaryDirectory() as temp:
        directory = Path(temp)
        _prepare(directory)
        sheets, digest = issue(directory)
        answers = {
            reader: [dict(id=row["id"], status="clear") for row in rows]
            for reader, rows in sheets.items()
        }
        clear = score(directory, sheets, digest, answers)
        missing = score(directory, sheets, digest, {})
        answers[READERS[0]][0].update(status="issue", reason="Synthetic objection")
        return dict(
            synthetic=True,
            scripted_clear=clear,
            no_pairs=missing,
            scripted_issue=score(directory, sheets, digest, answers),
        )


if __name__ == "__main__":
    if len(sys.argv) != 1:
        sys.exit("This public demonstration accepts no inputs.")
    print(json.dumps(check(), sort_keys=True))
