"""Replay public count and verdict receipts across clean process restarts."""

import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

if __package__:
    from . import check_count_custody as custody
    from . import check_count_verdicts as verdicts
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import check_count_custody as custody
    import check_count_verdicts as verdicts

counts = custody.counts


def _stage(work, retained, receipts, policy):
    sheets, answers = custody._read(work / "sheets"), custody._read(work / "answers")
    args = sheets, retained["issued"], answers
    if counts.lock(*args) != retained["locked"]:
        raise ValueError("Changed count submissions")
    root = work / "rounds"
    locked = len(receipts) - 1
    _, _, submissions, first = counts.rounds._inspect(
        root, locked, receipts[-1], earlier=receipts[:-1]
    )
    if locked < 4:
        return {"receipt": verdicts._mock_lock(root, locked + 1, receipts[-1], policy)}
    score = counts.score(*args, retained["locked"])
    return {"counts": score, **verdicts._summarize(sheets, answers, first, submissions)}


def _advance(directory, locked, policy="oracle", *, restart=True):
    """Keep the handoff and all receipts outside the worker's records."""
    if type(locked) is not int or locked not in range(5):
        raise ValueError("Expected zero to four locked rounds")
    retained = custody._retained(directory, "check")
    if retained["handoff"] != custody._handoff(retained, retained["receipt"]):
        raise ValueError("Changed count handoff")
    paths = [directory / f"round-{n}" for n in range(1, 5)]
    if any(p.exists() or p.is_symlink() for p in paths[locked:]):
        raise FileExistsError("Preserve the existing round evidence")
    receipts = [retained["receipt"]]
    receipts.extend(custody._receipt(p, "receipt") for p in paths[:locked])
    args = directory / "work", retained, receipts, policy
    result = custody._restart(*args, stage=_stage) if restart else _stage(*args)
    if locked < 4:
        custody.packets._write(paths[locked], [result])
    return result


def check():
    with TemporaryDirectory() as temp:
        directory = Path(temp)
        for action in ("issue", "lock", "release"):
            custody._advance(directory, action)
        for locked in range(4):
            _advance(directory, locked)
        result = _advance(directory, 4)
        if result != verdicts._demo():
            raise AssertionError("Changed aggregate after restart")
        return result


if __name__ == "__main__":
    if len(sys.argv) != 1:
        sys.exit("This public demonstration accepts no inputs.")
    print(json.dumps(check(), sort_keys=True))
