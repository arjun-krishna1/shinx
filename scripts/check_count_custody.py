"""Check public count receipts across clean process restarts in temporary storage."""

import json
import re
import sys
from multiprocessing import get_context
from pathlib import Path
from tempfile import TemporaryDirectory

if __package__:
    from . import rehearse_counts as counts
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import rehearse_counts as counts

packets = counts.rounds.packets


def _read(path, *, receipt=False):
    rows, _ = packets._read(path, require_newline=receipt)
    if len(rows) != 1:
        raise ValueError("Expected one saved record")
    return rows[0]


def _handoff(retained, receipt):
    """Associate round one with the two receipts checked at release."""
    return {
        "schema": "shinx.count-handoff.v1",
        "issued": retained["issued"],
        "locked": retained["locked"],
        "receipt": receipt,
    }


def _stage(root, action, retained, policy):
    if action == "issue":
        sheets, issued = counts.issue()
        root.mkdir(mode=0o700)
        packets._write(root / "sheets", [sheets])
        return {"issued": issued}

    sheets = _read(root / "sheets")
    if action == "lock":
        if counts._receipt(sheets) != retained["issued"]:
            raise ValueError("Changed issue")
        answers = {
            reader: [
                {"id": r["id"], "yes": sum(map(int, r["trials"])), "total": 10}
                for r in rows
            ]
            for reader, rows in sheets.items()
        }
        if policy == "omit":
            answers["reader-2"].pop()
        elif policy == "decline":
            row = answers["reader-2"][0]
            answers["reader-2"][0] = {"id": row["id"], "declined": True}
        packets._write(root / "answers", [answers])
        return {"locked": counts.lock(sheets, retained["issued"], answers)}

    answers = _read(root / "answers")
    args = sheets, retained["issued"], answers, retained["locked"]
    if action == "release":
        return {"receipt": counts.release(root / "rounds", *args)["receipt"]}
    if action == "check":
        if retained.get("handoff") != _handoff(retained, retained["receipt"]):
            raise ValueError("Changed count handoff")
        counts.rounds._verify(root / "rounds", 0, retained["receipt"])
        return counts.score(*args)
    raise ValueError("Unknown stage")


def _worker(channel, stage, *args):
    try:
        channel.send(stage(*args))
    except (ValueError, OSError) as exc:
        channel.send(exc)
    finally:
        channel.close()


def _restart(*args, stage=_stage):
    """Start with a fresh interpreter even on platforms supporting fork."""
    context = get_context("spawn")
    receive, send = context.Pipe(duplex=False)
    child = context.Process(target=_worker, args=(send, stage, *args))
    child.start()
    send.close()
    with receive:
        child.join(20)
        if child.is_alive():
            child.kill()
            child.join()
            raise TimeoutError("Count rehearsal timed out")
        if child.exitcode:
            raise RuntimeError("Count rehearsal worker failed")
        result = receive.recv()
    if isinstance(result, Exception):
        raise result
    return result


def _receipt(path, key):
    record = _read(path, receipt=True)
    if (
        set(record) != {key}
        or not isinstance(record[key], str)
        or not re.fullmatch("[0-9a-f]{64}", record[key])
    ):
        raise ValueError("Invalid retained receipt")
    return record[key]


def _retained(directory, action):
    """Only the coordinator retains receipts. Workers get prior values as inputs."""
    retained = {}
    for previous, key in (
        ("issue", "issued"),
        ("lock", "locked"),
        ("release", "receipt"),
    ):
        if previous == action:
            break
        retained[key] = _receipt(directory / previous, key)
    handoff = directory / "handoff"
    release = directory / "release"
    if action == "release" and any(
        path.exists() or path.is_symlink() for path in (handoff, release)
    ):
        # Do not issue fresh worksheets even if the earlier round was moved.
        raise FileExistsError("Preserve the existing release evidence")
    if action == "check":
        retained["handoff"] = _read(handoff, receipt=True)
    return retained


def _advance(directory, action, policy="exact", run=_restart):
    retained = _retained(directory, action)
    result = run(directory / "work", action, retained, policy)
    if action == "release":
        packets._write(directory / "handoff", [_handoff(retained, result["receipt"])])
    if action != "check":
        packets._write(directory / action, [result])
    return result


def _exercise(directory, policy, run=_restart):
    directory.mkdir()
    _advance(directory, "issue", policy, run)
    _advance(directory, "lock", policy, run)
    _advance(directory, "release", policy, run)
    return _advance(directory, "check", policy, run)


def check():
    """Compare clean restarts with the ordinary script and challenge both gates."""
    with TemporaryDirectory() as tmp:
        base = Path(tmp)
        normal = _exercise(base / "normal", "exact", _stage)
        restarted = _exercise(base / "restarted", "exact")
        replay = _advance(base / "restarted", "check", run=_stage)
        if normal != restarted or restarted != replay or restarted["correct"] != 8:
            raise AssertionError("Changed count results after restart")
        declined = _exercise(base / "decline", "decline")
        if (declined["correct"], declined["declined"], declined["both_correct"]) != (
            7,
            1,
            3,
        ):
            raise AssertionError("Incorrect decline accounting")
        omitted = base / "omission"
        try:
            _exercise(omitted, "omit")
        except ValueError as exc:
            if str(exc) != "Missing answer":
                raise
        else:
            raise AssertionError("Accepted omission")
        if (omitted / "lock").exists() or (omitted / "work/rounds").exists():
            raise AssertionError("Released incomplete work")

        # Preserve every ID and answer and change only their order.
        path = base / "restarted/work/answers"
        answers = _read(path)
        answers["reader-1"].reverse()
        path.write_text(json.dumps(answers) + "\n", encoding="utf-8")
        try:
            _advance(base / "restarted", "check")
        except ValueError as exc:
            if str(exc) != "Changed count submissions":
                raise
        else:
            raise AssertionError("Accepted reordered answers")
    return {
        "synthetic": True,
        "normal": normal,
        "restarted": restarted,
        "one_decline": declined,
        "omission_blocked": True,
        "reordering_detected": True,
    }


if __name__ == "__main__":
    print(json.dumps(check(), sort_keys=True))
