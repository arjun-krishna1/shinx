"""Rehearse a separate counting stage using only the four public long logs."""

import json
import secrets
import sys
from hashlib import sha256
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory

if __package__:
    from . import rehearse_rounds as rounds
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import rehearse_rounds as rounds

READERS = ("reader-1", "reader-2")


def _logs():
    """Use only checked public logs, discarding all other prompt fields."""
    return [
        rounds.decode(next(iter(block.values())))["log"]
        for block in rounds._public().values()
    ]


def shortcuts():
    """Count public logs recoverable by length and identifying position pairs."""
    logs = _logs()
    texts = [" ".join("yes" if bit == "1" else "no" for bit in log) for log in logs]
    pairs = list(combinations(range(10), 2))
    return {
        "length_correct": sum(
            len(text) - 29 == log.count("1") for text, log in zip(texts, logs)
        ),
        "digit_widths": len(set(map(len, logs))),
        "position_pairs": len(pairs),
        "identifying_pairs": sum(
            len({(log[i], log[j]) for log in logs}) == len(logs) for i, j in pairs
        ),
    }


def issue():
    """Return only fixed-width trials and fresh opaque identifiers per reader."""
    sheets = {}
    for reader in READERS:
        logs = _logs()
        secrets.SystemRandom().shuffle(logs)
        sheets[reader] = [{"id": secrets.token_hex(16), "trials": log} for log in logs]
    return sheets, _receipt(sheets)


def _receipt(sheets, answers=None):
    used = set()
    if type(sheets) is not dict or set(sheets) != set(READERS):
        raise ValueError("Expected both readers")
    logs = sorted(_logs())
    for sheet in sheets.values():
        if type(sheet) is not list or any(type(r) is not dict for r in sheet):
            raise ValueError("Malformed count sheet")
        contents = rounds._contents(sheet, used)
        if any(set(r) != {"trials"} or type(r["trials"]) is not str for r in contents):
            raise ValueError("Unexpected trial fields")
        if sorted(r["trials"] for r in contents) != logs:
            raise ValueError("Expected the four public logs only")
    data = ["counts-v1", rounds.SOURCE_DIGEST, sheets, answers]
    return sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def _index(sheet, answers):
    if type(answers) is not list:
        raise ValueError("Expected a list of answers")
    remaining = {r["id"] for r in sheet}
    indexed = {}
    for row in answers:
        if type(row) is not dict or type(row.get("id")) is not str:
            raise ValueError("Malformed count answer")
        token = row["id"]
        if token not in remaining:
            raise ValueError("Duplicate or foreign answer")
        remaining.remove(token)
        if set(row) == {"id", "yes", "total"}:
            yes, total = row["yes"], row["total"]
            if type(yes) is not int or type(total) is not int or not 0 <= yes <= total:
                raise ValueError("Invalid counts")
            indexed[token] = (yes, total)
        elif set(row) == {"id", "declined"} and row["declined"] is True:
            indexed[token] = None
        else:
            raise ValueError("Expected counts or explicit decline")
    if remaining:
        raise ValueError("Missing answer")
    return indexed


def lock(sheets, issued, answers):
    """Validate both scripts before returning a commitment without feedback."""
    if (
        _receipt(sheets) != issued
        or type(answers) is not dict
        or set(answers) != set(READERS)
    ):
        raise ValueError("Changed sheets or missing reader")
    for reader in READERS:
        _index(sheets[reader], answers[reader])
    return _receipt(sheets, answers)


def release(root, sheets, issued, answers, locked):
    """Check both commitments before creating the existing first round."""
    if lock(sheets, issued, answers) != locked:
        raise ValueError("Changed count submissions")
    return rounds.start(root)


def score(sheets, issued, answers, locked):
    """Compare both counts with the public trials, retaining declines."""
    if lock(sheets, issued, answers) != locked:
        raise ValueError("Changed count submissions")
    correct = []
    declined = 0
    for reader, sheet in sheets.items():
        indexed = _index(sheet, answers[reader])
        declined += sum(value is None for value in indexed.values())
        matched = set()
        for row in sheet:
            log = row["trials"]
            if indexed[row["id"]] == (log.count("1"), len(log)):
                matched.add(log)
        correct.append(matched)
    return {
        "planned": 8,
        "declined": declined,
        "correct": sum(map(len, correct)),
        "families": 4,
        "both_correct": len(correct[0] & correct[1]),
    }


def demo():
    """Exercise the handoff in disposable storage, printing counts only."""
    sheets, issued = issue()
    answers = {
        reader: [
            {"id": row["id"], "yes": sum(map(int, row["trials"])), "total": 10}
            for row in sheet
        ]
        for reader, sheet in sheets.items()
    }
    locked = lock(sheets, issued, answers)
    with TemporaryDirectory() as directory:
        release(Path(directory) / "rounds", sheets, issued, answers, locked)
    return {
        "synthetic": True,
        "counts": score(sheets, issued, answers, locked),
        "shortcuts": shortcuts(),
    }


if __name__ == "__main__":
    print(json.dumps(demo(), sort_keys=True))
