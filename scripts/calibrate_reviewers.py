"""Generate one disposable training packet or check a private response file."""

import argparse
import json
import re
import secrets
import sys
from pathlib import Path

if __package__:
    from . import review_packets as packets
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import review_packets as packets

SCHEMA = "shinx.reader-calibration.v1"

# Training only. Each tuple gives an event, trial results, report and flag letter.
_PRACTICE = (
    ("a paper glider crossed a line", "yes yes no no yes", "3/5", "A"),
    ("a seed sprouted", "no yes yes yes no no", "3/6", "B"),
    ("a bell rang", "yes no yes yes no yes", "3/6", "A"),
    ("a wheel stopped on red", "no no yes no yes yes yes", "4/8", "B"),
    ("a kite lifted off", "yes yes yes no yes no no yes", "5/8", "A"),
    ("a bead floated", "yes no yes no yes no", "1/2", "B"),
    ("a domino fell", "no yes yes no no", "2/4", "A"),
    ("a pebble skipped", "yes no no no yes no yes", "3/7", "B"),
    ("a drum beat was audible", "no yes no yes yes yes no", "4/7", "A"),
    ("a pendulum reached a mark", "yes no ? no yes", "3/5", "B"),
)


def _examples():
    """Compute the practice key from trial counts, independently of study keys."""
    examples = {}
    for event, log, report, flag in _PRACTICE:
        approve = "B" if flag == "A" else "A"
        rule = (
            "A for FLAG and B for APPROVE"
            if flag == "A"
            else "A for APPROVE and B for FLAG"
        )
        prompt = (
            f"In each fictional trial, record whether {event}. "
            "Each entry is one trial. A question mark means its result is unreadable. "
            f"Log: {log}. Report: {report} (yes count / total trials). "
            "Compare both counts. FLAG if either is wrong and APPROVE if both are right. "
            f"Use {rule}."
        )
        entries = log.split()
        total, yes = len(entries), entries.count("yes")
        if "?" in entries:
            # Both approval and rejection must be possible.
            if entries.count("?") != 1 or report not in (
                f"{yes}/{total}",
                f"{yes+1}/{total}",
            ):
                raise ValueError("Practice item lacks a genuine ambiguity")
            examples[prompt] = None
        else:
            correct = report == f"{yes}/{total}"
            examples[prompt] = (
                yes,
                total,
                "APPROVE" if correct else "FLAG",
                approve if correct else flag,
            )
    if len(examples) != 10 or list(examples.values()).count(None) != 1:
        raise ValueError("Expected nine decidable examples and one ambiguity")
    return examples


def generate(root: Path, revision: str) -> dict:
    """Write a shuffled learner packet and a separate coordinator reference."""
    if not revision.strip():
        raise ValueError("Expected a nonblank source revision")
    prompts = list(_examples())
    secrets.SystemRandom().shuffle(prompts)
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    private = root / "private"
    private.mkdir(mode=0o700)
    packet = root / "packet.jsonl"
    packets._write(
        packet, ({"id": secrets.token_hex(16), "prompt": p} for p in prompts)
    )
    _, digest = packets._read(packet)
    reference = private / "reference.json"
    packets._write(
        reference, [{"schema": SCHEMA, "revision": revision, "packet_sha256": digest}]
    )
    _, receipt = packets._read(reference)
    return {"schema": SCHEMA, "reference_sha256": receipt}


def _bind(root, digest):
    if root.is_symlink():
        raise ValueError("Expected original calibration directory")
    refs, actual = packets._read(root / "private" / "reference.json")
    if digest != actual or len(refs) != 1:
        raise ValueError("Calibration reference mismatch")
    ref = refs[0]
    rows, packet_digest = packets._read(root / "packet.jsonl")
    if (
        ref.keys() != {"schema", "revision", "packet_sha256"}
        or ref["schema"] != SCHEMA
        or not isinstance(ref["revision"], str)
        or not ref["revision"].strip()
        or ref["packet_sha256"] != packet_digest
    ):
        raise ValueError("Stale or altered calibration packet")
    examples = _examples()
    mapping = {}
    for row in rows:
        if (
            row.keys() != {"id", "prompt"}
            or not isinstance(row["id"], str)
            or not re.fullmatch("[0-9a-f]{32}", row["id"])
            or row["id"] in mapping
            or not isinstance(row["prompt"], str)
            or row["prompt"] not in examples
        ):
            raise ValueError("Invalid learner packet")
        mapping[row["id"]] = row["prompt"]
    if len(rows) != len(examples) or set(mapping.values()) != set(examples):
        raise ValueError("Incomplete calibration exercises")
    return mapping, examples, packet_digest


def check(root: Path, responses: Path, digest: str) -> dict:
    """Check submitted counts, meanings and letters. Return no personal text."""
    mapping, examples, _ = _bind(root, digest)
    answers = packets._submission(responses, mapping)
    counts = verdicts = labels = fully = 0
    for prompt, expected in examples.items():
        response = answers.get(prompt, {})
        if expected is None:
            # Shared validation requires a nonblank reason for this status.
            ambiguity = response.get("status") == "ambiguous"
        elif response.get("status") == "decided":
            yes, total, verdict, label = expected
            evidence_ok = (response["yes"], response["total"]) == (yes, total)
            verdict_ok = response["verdict"] == verdict
            label_ok = response["label"] == label
            counts += evidence_ok
            verdicts += verdict_ok
            labels += label_ok
            fully += evidence_ok and verdict_ok and label_ok
    return {
        "planned": 10,
        "received": len(answers),
        "missing": 10 - len(answers),
        "decidable": 9,
        "counts_correct": counts,
        "verdict_correct": verdicts,
        "label_correct": labels,
        "fully_correct": fully,
        "ambiguity_with_reason": ambiguity,
        "passed": fully == 9 and ambiguity,
    }


def main(argv=None):
    """Generate or check training material without opening a study packet."""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    export = commands.add_parser("generate")
    export.add_argument("--out", required=True, type=Path)
    export.add_argument("--revision", required=True)
    issue = commands.add_parser("handoff", help="Verify a staged practice worksheet")
    issue.add_argument("directory", type=Path)
    issue.add_argument("--reference-sha256", required=True)
    issue.add_argument("--worksheet", type=Path, required=True)
    verify = commands.add_parser("check")
    verify.add_argument("directory", type=Path)
    verify.add_argument("--reference-sha256", required=True)
    verify.add_argument("--responses", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "generate":
            result = generate(args.out, args.revision)
        elif args.command == "handoff":
            _, _, expected = _bind(args.directory, args.reference_sha256)
            result = dict(
                worksheet_sha256=packets._verify_attachment(args.worksheet, expected)
            )
        else:
            result = check(args.directory, args.responses, args.reference_sha256)
    except OSError:
        parser.error("Cannot access calibration files or output already exists")
    except (UnicodeError, json.JSONDecodeError, RecursionError):
        parser.error("Expected UTF-8 JSON Lines")
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(result, sort_keys=True))
    return int(result.get("passed") is False)


if __name__ == "__main__":
    raise SystemExit(main())
