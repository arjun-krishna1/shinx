"""Compare acceptance changes on shared public Evidence cases without inference."""

import argparse
from hashlib import sha256
import os
import json
from pathlib import Path
import sys

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import evidence_pairs, evidence_score, ordered_screen
from scripts import run_evidence as runner


class ReceiptUnavailable(ValueError):
    """The requested private receipt is absent or not a regular file."""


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


def _receipt(protocol, replies):
    """Bind both checked sequences to their model identities and frozen prompt order."""
    payload = json.dumps(
        dict(protocol=protocol, replies=replies),
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("ascii")
    return dict(schema="shinx.evidence-receipt.v1", sha256=sha256(payload).hexdigest())


def _private_file(path, flags):
    return os.open(path, flags, 0o600)


def replay(root, *, save_receipt=None, check_receipt=None):
    if save_receipt is not None and check_receipt is not None:
        raise ValueError("Choose one receipt operation")
    protocol = runner.freeze()
    frozen = runner.study.load_json(runner.ROOT / "docs/evidence-freeze.json")
    runner.study._match(frozen, protocol, "Evidence freeze")
    runner.replication.check_preflights(root, protocol)
    rows = runner.plan()
    left, right = runner.KEYS
    replies = {
        key: _checked_replies(root, key, protocol, rows) for key in (left, right)
    }
    result = dict(
        source="replay",
        left=left,
        right=right,
        **evidence_pairs.compare(rows, replies[left], replies[right]),
    )
    path = check_receipt if check_receipt is not None else save_receipt
    if path is not None:
        if path.is_symlink() or path.resolve().is_relative_to(root.resolve()):
            raise ValueError("Keep the receipt separate from the run")
        expected = _receipt(protocol, replies)
        if check_receipt is not None:
            if not path.is_file():
                raise ReceiptUnavailable("Expected a private receipt file")
            runner.study._match(
                runner.study.load_json(path), expected, "Evidence receipt"
            )
        else:
            with open(path, "x", encoding="ascii", opener=_private_file) as stream:
                json.dump(expected, stream, sort_keys=True)
                stream.write("\n")
    return result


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
    receipt = parser.add_mutually_exclusive_group()
    receipt.add_argument(
        "--save-receipt",
        type=Path,
        help="write a new private receipt outside the run directory",
    )
    receipt.add_argument(
        "--check-receipt",
        type=Path,
        help="require the same replies as a separately retained receipt",
    )
    args = parser.parse_args(argv)
    if args.example and (args.save_receipt or args.check_receipt):
        parser.error("Receipt options require --runs")
    try:
        result = (
            example()
            if args.example
            else replay(
                args.runs,
                save_receipt=args.save_receipt,
                check_receipt=args.check_receipt,
            )
        )
    except ReceiptUnavailable:
        parser.exit(2, "Private receipt unavailable. Locate the original file.\n")
    except FileExistsError:
        parser.exit(2, "Receipt already exists. Preserve the original file.\n")
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, OverflowError):
        parser.exit(
            2,
            "Cannot verify the complete Evidence comparison. Check the frozen checkout, preflights, both journals and any private receipt.\n",
        )
    print(json.dumps(result, sort_keys=True, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
