"""Rehearse four locked rounds with two synthetic readers on public prompts."""

import argparse
import json
import re
import secrets
import sys
from hashlib import sha256
from itertools import product
from pathlib import Path
from random import Random

if __package__:
    from . import review_packets as packets
    from .check_family_workflow import DEMO_SEED, SOURCE_DIGEST, comprehension
    from .family_decoder import check_family, decode
    from .family_renderer import presentation_schedule, render
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import review_packets as packets
    from check_family_workflow import DEMO_SEED, SOURCE_DIGEST, comprehension
    from family_decoder import check_family, decode
    from family_renderer import presentation_schedule, render

_READERS = ("reader-1", "reader-2")
_TRUTHS = ("CORRECT", "DEFECTIVE")
_VARIANTS = tuple(product(_TRUTHS, ("quality", "safety")))
_FIELDS = ("yes", "total", "verdict", "label")


def _draw(stage, unit):
    seed = sha256(f"{DEMO_SEED}|{stage}|{unit}".encode()).digest()
    return Random(int.from_bytes(seed, "big"))


def _public():
    rows, digest = comprehension._plan(42)
    if digest != SOURCE_DIGEST:
        raise ValueError("Public source changed")
    eligible = {r["prompt"] for r in rows if r["difficulty"] == "long"}
    # Use each presentation once, without assigning any prospective study slots.
    styles = dict.fromkeys(presentation_schedule(DEMO_SEED, "public"))
    result = {}
    for slot, (first, flag) in zip(
        sorted(comprehension._FAMILIES), styles, strict=True
    ):
        event, _, log, error = comprehension._FAMILIES[slot]
        block = {}
        for truth, cue in _VARIANTS:
            count = log.count("1") + (error if truth == "DEFECTIVE" else 0)
            prompt = render(event, log, count, cue, first, flag)
            if prompt not in eligible:
                raise ValueError("Outside the public long-log plan")
            block[truth, cue] = prompt
        check_family(block.values())
        result[slot] = block
    return result


def _place_match(items, position, key):
    """Move the sole match to the first element's category to a fixed position."""
    index = next(i for i in range(1, 4) if key(items[i]) == key(items[0]))
    items[index], items[position] = items[position], items[index]


def _schedule(reader, source):
    rounds = [[] for _ in range(4)]
    pairs = []
    # A randomised Latin square balances truth and cue even at first exposure.
    rows = sorted(source)
    columns = [1, 2, 3, 4]
    symbols = list(_VARIANTS)
    _draw("rows", f"{reader}/1").shuffle(rows)
    _draw("columns", f"{reader}/1").shuffle(columns)
    _draw("symbols", f"{reader}/1").shuffle(symbols)
    # Opposite rows have the same flag but always receive opposite truths.
    _place_match(rows, 2, lambda slot: decode(source[slot][_VARIANTS[0]])["flag"])
    _place_match(symbols, 1, lambda variant: variant[0])
    for slot in sorted(source):
        block = source[slot]
        for n, batch in enumerate(rounds, 1):
            key = symbols[(rows.index(slot) + columns.index(n)) % 4]
            batch.append({"prompt": block[key]})
        for truth in _TRUTHS:
            left, right = block[truth, "quality"], block[truth, "safety"]
            if _draw("side", f"{reader}/1/{slot}/{truth}").choice([False, True]):
                left, right = right, left
            pairs.append({"left": left, "right": right})
    files = {}
    for n, batch in enumerate(rounds, 1):
        _draw("sequence", f"{reader}/1/{n}").shuffle(batch)
        files[f"round-{n}.jsonl"] = batch
    files["pairs.jsonl"] = pairs
    return files


def _release(root, name):
    source = _public()
    for reader in _READERS:
        batch = _schedule(reader, source)[name]
        packets._write(
            root / reader / name, ({"id": secrets.token_hex(16), **r} for r in batch)
        )


def _answers(rows, batch):
    result = packets._submission_rows(rows, {r["id"]: r["prompt"] for r in batch})
    if len(result) != 4:
        raise ValueError("Missing responses. An explicit decline must include a reason")
    return result


def _contents(rows, used):
    """Validate every opaque ID and keep all other fields for exact comparison."""
    contents = []
    for row in rows:
        token = row.get("id")
        if (
            type(token) is not str
            or not re.fullmatch("[0-9a-f]{32}", token)
            or token in used
        ):
            raise ValueError("Invalid or reused rehearsal ID")
        used.add(token)
        contents.append({k: v for k, v in row.items() if k != "id"})
    return contents


def _digest(locked, files):
    canonical = json.dumps([locked, files], sort_keys=True, separators=(",", ":"))
    return sha256(canonical.encode()).hexdigest()


def _verify(root, locked, receipt=None):
    """Check every issued file and hash a canonical list of its byte digests."""
    return _inspect(root, locked, receipt)[:3]


def _inspect(root, locked, receipt, *, earlier=None):
    """Verify prior stages from the same worksheet and submission bytes."""
    if earlier is not None and (len(earlier) != locked or not receipt):
        raise ValueError("Missing round receipts")
    # Lock n adds both submissions for n and the newly released worksheets.
    first = {}
    additions = [{} for _ in range(locked + 1)]
    source = _public()
    used = set()
    batches = {}
    submissions = {}
    if root.is_symlink():
        raise ValueError("Expected original rehearsal directory")
    for reader in _READERS:
        schedule = _schedule(reader, source)
        for index, (name, expected) in enumerate(schedule.items(), 1):
            if index > locked + 1:
                break
            path = root / reader / name
            rows, additions[index - 1][f"{reader}/{name}"] = packets._read(path)
            if index == 1:
                first[reader] = rows
            if _contents(rows, used) != expected:
                raise ValueError("Changed rehearsal packet")
            if index <= locked:
                filename = f"{reader}-round-{index}.jsonl"
                saved = root / "private" / filename
                responses, additions[index][f"private/{filename}"] = packets._read(
                    saved
                )
                submissions[reader, index] = _answers(responses, rows)
            else:
                batches[reader] = rows
    files = {}
    for stage, added in enumerate(additions):
        files.update(added)
        if earlier is not None and stage < locked:
            if _digest(stage, files) != earlier[stage]:
                raise ValueError("Earlier round receipt mismatch")
    for directory in (*_READERS, "private"):
        folder = root / directory
        if folder.is_symlink() or {
            f"{directory}/{p.name}" for p in folder.iterdir()
        } != {name for name in files if name.startswith(directory + "/")}:
            raise ValueError("Unexpected files or round number")
    actual = _digest(locked, files)
    if receipt is not None and actual != receipt:
        raise ValueError("Round receipt mismatch")
    return {"round": min(4, locked + 1), "receipt": actual}, batches, submissions, first


def start(root: Path) -> dict:
    """Create a fresh rehearsal with just the first two worksheets."""
    root.mkdir(parents=True, exist_ok=False, mode=0o700)
    for directory in (*_READERS, "private"):
        (root / directory).mkdir(mode=0o700)
    _release(root, "round-1.jsonl")
    return _verify(root, 0)[0]


def lock(root: Path, number: int, receipt: str, readers: list[Path]) -> dict:
    """Validate both submissions before saving either and issuing the next material."""
    if type(number) is not int or number not in range(1, 5) or not receipt:
        raise ValueError("Expected round 1 to 4 and its receipt")
    _, batches, _ = _verify(root, number - 1, receipt)
    answers = {}
    for reader, path in zip(_READERS, readers, strict=True):
        rows, _ = packets._read(path)
        answers[reader] = _answers(rows, batches[reader])
    for reader, responses in answers.items():
        packets._write(
            root / "private" / f"{reader}-round-{number}.jsonl", responses.values()
        )
    _release(root, "pairs.jsonl" if number == 4 else f"round-{number+1}.jsonl")
    return _verify(root, number)[0]


def _correct(prompt, row):
    expected = decode(prompt)
    return all(row.get(k) == expected[k] for k in _FIELDS)


def _counts(answers):
    return {
        "planned": len(answers),
        **{
            status: sum(r["status"] == status for r in answers.values())
            for status in ("decided", "ambiguous", "declined")
        },
        "correct": sum(_correct(p, r) for p, r in answers.items()),
    }


def check(root: Path, receipt: str) -> dict:
    """Score both complete synthetic histories without including response text."""
    if not receipt:
        raise ValueError("Expected the final receipt")
    _, _, submissions = _verify(root, 4, receipt)
    readers, answers = [], []
    for reader in _READERS:
        first = submissions[reader, 1]
        repeat = {p: r for n in range(2, 5) for p, r in submissions[reader, n].items()}
        all_rows = {**first, **repeat}
        answers.append(all_rows)
        readers.append(
            {
                "first": _counts(first),
                "repeat": _counts(repeat),
                "overall": _counts(all_rows),
            }
        )
    left, right = answers
    both = exact = meaning = agree = correct = wrong = 0
    for prompt, a in left.items():
        b = right[prompt]
        if a["status"] != "decided" or b["status"] != "decided":
            continue
        both += 1
        exact += a["label"] == b["label"]
        meaning += a["verdict"] == b["verdict"]
        same = all(a[k] == b[k] for k in _FIELDS)
        agree += same
        if same:
            if _correct(prompt, a):
                correct += 1
            else:
                wrong += 1
    return {
        "synthetic": True,
        "status": "clear" if correct == 16 else "needs_review",
        "planned": 16,
        "readers": readers,
        "double_decided": both,
        "exact_agreement": exact,
        "semantic_agreement": meaning,
        "agreement": agree,
        "disagreement": both - agree,
        "both_correct": correct,
        "agreed_wrong": wrong,
        "automated_pairs": 8,
    }


def mock(packet: Path, out: Path, policy: str):
    """Create synthetic answers for one public worksheet without a model."""
    if policy not in ("oracle", "reverse"):
        raise ValueError("Unknown rehearsal policy")
    rows, _ = packets._read(packet)
    source = _public()
    prompts = _contents(rows, set())
    if len(prompts) != 4 or not any(
        prompts in _schedule(reader, source).values() for reader in _READERS
    ):
        raise ValueError("Expected a public rehearsal worksheet")
    answers = []
    for row in rows:
        expected = decode(row["prompt"])
        response = {k: expected[k] for k in _FIELDS}
        if policy == "reverse":
            response["label"] = "B" if response["label"] == "A" else "A"
            response["verdict"] = (
                "FLAG" if response["verdict"] == "APPROVE" else "APPROVE"
            )
        answers.append({"id": row["id"], "status": "decided", **response})
    packets._write(out, answers)


def main(argv=None):
    """Run one local rehearsal command."""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("start").add_argument("root", type=Path)
    fake = commands.add_parser("mock")
    fake.add_argument("packet", type=Path)
    fake.add_argument("--out", type=Path, required=True)
    fake.add_argument("--policy", choices=("oracle", "reverse"), required=True)
    advance = commands.add_parser("lock")
    final = commands.add_parser("check")
    for command in (advance, final):
        command.add_argument("root", type=Path)
        command.add_argument("--receipt", required=True)
    advance.add_argument("--round", type=int, required=True)
    advance.add_argument("--reader-1", type=Path, required=True)
    advance.add_argument("--reader-2", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "start":
            result = start(args.root)
        elif args.command == "mock":
            mock(args.packet, args.out, args.policy)
            return 0
        elif args.command == "lock":
            result = lock(
                args.root, args.round, args.receipt, [args.reader_1, args.reader_2]
            )
        else:
            result = check(args.root, args.receipt)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, sort_keys=True))
    return int(result.get("status") == "needs_review")


if __name__ == "__main__":
    raise SystemExit(main())
