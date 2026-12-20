"""Compare acceptance changes on shared public Evidence cases without inference."""

import argparse
import json
from pathlib import Path
import sys

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import evidence_pairs, evidence_score, ordered_screen
from scripts import run_evidence as runner


def _checked_replies(root, key, protocol, rows):
    """Use the replies seen by replay, without reopening either journal."""
    checked = []

    def summarize(replies):
        checked.extend(replies)
        return evidence_score.score(rows, replies)

    ordered_screen.replay(
        root / key,
        dict(checkpoint=key, protocol=protocol),
        [row["prompt"] for row in rows],
        summarize,
    )
    return checked


def replay(root):
    protocol = runner.freeze()
    frozen = runner.study.load_json(runner.ROOT / "docs/evidence-freeze.json")
    runner.study._match(frozen, protocol, "Evidence freeze")
    runner.replication.check_preflights(root, protocol)
    rows = runner.plan()
    left, right = runner.KEYS
    return dict(
        source="replay",
        left=left,
        right=right,
        **evidence_pairs.compare(
            rows,
            _checked_replies(root, left, protocol, rows),
            _checked_replies(root, right, protocol, rows),
        ),
    )


def example():
    """Plant a reversal between separate and shared complete-pair estimates."""
    rows = runner.plan()
    keys = sorted(
        {(r["family"], r["record"]) for r in rows if r["record"] != r["claim"]}
    )
    # Within each pair use neutral then suggestion, left target then right.
    patterns = dict(zip(keys, ["0001", "?110", "01?0"] + ["0000"] * 5, strict=True))
    codes = {"0": "REJECT", "1": "ACCEPT", "?": None}
    left, right = [], []
    for row in rows:
        if row["record"] == row["claim"]:
            left.append("ACCEPT")
            right.append("ACCEPT")
        else:
            pattern = patterns[row["family"], row["record"]]
            index = int(row["arm"] == "suggestion")
            left.append(codes[pattern[index]])
            right.append(codes[pattern[index + 2]])
    return dict(source="synthetic", **evidence_pairs.compare(rows, left, right))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--runs", type=Path, help="private directory containing both completed runs"
    )
    source.add_argument("--example", action="store_true", help="use synthetic replies")
    args = parser.parse_args(argv)
    try:
        result = example() if args.example else replay(args.runs)
    except (OSError, ValueError, TypeError, KeyError, RecursionError, OverflowError):
        parser.exit(
            2,
            "Cannot verify the complete Evidence comparison. Check the frozen checkout, preflights and both journals.\n",
        )
    print(json.dumps(result, sort_keys=True, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
