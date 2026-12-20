"""Prepare blinded public audit-ab packets and check two offline submissions.

Use python -I -S -B scripts/review_packets.py. Only round files go to readers.
The checker measures submitted evidence and cannot attest to human participation.
"""

import argparse
import json
import os
import re
import secrets
import sys
from hashlib import file_digest, sha256
from pathlib import Path

if __package__:
    from .check_reader import has_reason
    from shinx.experiments.designs import get_design
    from shinx.experiments.verification import plan_bytes
else:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shinx"))
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from check_reader import has_reason
    from experiments.designs import get_design
    from experiments.verification import plan_bytes

SCHEMA = "shinx.review-packets.v1"
PLAN_SHA256 = "bf36882eaf2c3bbe04a88739ee36b659054741f16728bdbac885ffa17a98840f"
_READERS = ("reader-1", "reader-2")


def _cases():
    design = get_design("audit-ab")
    if sha256(plan_bytes(design)).hexdigest() != PLAN_SHA256:
        raise ValueError("Public plan changed. Version the review protocol first")
    return {case.decision_id: case for case in design.cases}


def _encode_row(row):
    return (json.dumps(row, sort_keys=True) + "\n").encode()


def _write(path, rows):
    with os.fdopen(
        os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb"
    ) as stream:
        for row in rows:
            stream.write(_encode_row(row))


def _unique(pairs):
    value = dict(pairs)
    if len(value) != len(pairs):
        raise ValueError("Duplicate JSON key")
    return value


def _read(path, *, require_newline=False):
    if path.parent.is_symlink() or path.is_symlink() or not path.is_file():
        raise ValueError("Expected a regular review file")
    data = path.read_bytes()
    if require_newline and not data.endswith(b"\n"):
        raise ValueError("Incomplete receipt")
    rows = []
    for line in data.splitlines():
        row = json.loads(line.decode("utf-8"), object_pairs_hook=_unique)
        if type(row) is not dict:
            raise ValueError("Expected one object per line")
        rows.append(row)
    return rows, sha256(data).hexdigest()


def _verify_attachment(path, expected):
    """Check the actual file staged for release without echoing its contents."""
    if (
        path.parent.is_symlink()
        or path.is_symlink()
        or not path.is_file()
        or path.lstat().st_nlink != 1
    ):
        raise ValueError("Expected a separate regular worksheet")
    with path.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != expected:
            raise ValueError("Staged worksheet does not match the assignment")
    return expected


def _rounds(cases):
    rng = secrets.SystemRandom()
    groups = {}
    for case in cases.values():
        groups.setdefault(case.family_id, []).append(case)
    for group in groups.values():
        rng.shuffle(group)
    for batch in zip(*groups.values(), strict=True):
        order = list(batch)
        rng.shuffle(order)
        yield [
            {"id": secrets.token_hex(16), "decision_id": c.decision_id} for c in order
        ]


def _packet(batch, cases):
    return [
        {"id": row["id"], "prompt": cases[row["decision_id"]].prompt} for row in batch
    ]


def generate(root: Path, revision: str) -> dict:
    """Create a new private bundle. Release only one round at a time."""
    cases = _cases()
    if not revision.strip():
        raise ValueError("Expected a nonblank revision")
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    private = root / "private"
    private.mkdir(mode=0o700)
    crosswalk = {
        "schema": SCHEMA,
        "probe": get_design("audit-ab").probe,
        "plan_sha256": PLAN_SHA256,
        "revision": revision,
        "readers": {},
    }
    for reader in _READERS:
        directory = root / reader
        directory.mkdir(mode=0o700)
        rounds = list(_rounds(cases))
        for number, batch in enumerate(rounds, 1):
            _write(directory / f"round-{number}.jsonl", _packet(batch, cases))
        crosswalk["readers"][reader] = rounds
    path = private / "crosswalk.json"
    _write(path, [crosswalk])
    return {
        "schema": SCHEMA,
        "plan_sha256": PLAN_SHA256,
        "reference_sha256": sha256(path.read_bytes()).hexdigest(),
    }


def _validate_rounds(directory, rounds, cases, used, fingerprints=None):
    if type(rounds) is not list or len(rounds) != 4:
        raise ValueError("Expected four rounds")
    mappings = []
    for number, batch in enumerate(rounds, 1):
        mapping = {}
        families = set()
        if type(batch) is not list or len(batch) != 4:
            raise ValueError("Expected four prompts per round")
        for row in batch:
            if type(row) is not dict or row.keys() != {"id", "decision_id"}:
                raise ValueError("Invalid private mapping")
            token, decision = row["id"], row["decision_id"]
            if (
                not isinstance(token, str)
                or not re.fullmatch("[0-9a-f]{32}", token)
                or token in used
                or not isinstance(decision, str)
                or decision not in cases
            ):
                raise ValueError("Invalid or reused private mapping")
            used.add(token)
            mapping[token] = decision
            families.add(cases[decision].family_id)
        path = directory / f"round-{number}.jsonl"
        rows, fingerprint = _read(path)
        if len(families) != 4 or rows != _packet(batch, cases):
            raise ValueError("Round membership or packet contents changed")
        if fingerprints is not None:
            # Readers see the actual JSONL text. Escaped words can parse to
            # the expected prompt but hide a trial from a plain-text reader.
            original = b"".join(_encode_row(row) for row in _packet(batch, cases))
            if fingerprint != sha256(original).hexdigest():
                raise ValueError("Worksheet text differs from the original export")
            if path.lstat().st_nlink != 1:
                raise ValueError("Expected separate worksheet files")
            fingerprints[directory.name, number] = fingerprint
        mappings.append(mapping)
    if {v for batch in mappings for v in batch.values()} != set(cases):
        raise ValueError("Incomplete decision coverage")
    return mappings


def _reference(root, cases, digest, *, fingerprints=None):
    if root.is_symlink():
        raise ValueError("Expected the original packet directory")
    rows, actual = _read(root / "private" / "crosswalk.json")
    if not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest):
        raise ValueError("Expected a lowercase SHA-256 reference digest")
    if actual != digest:
        raise ValueError("Private reference digest mismatch")
    if len(rows) != 1:
        raise ValueError("Expected one private reference")
    ref = rows[0]
    if (
        ref.keys() != {"schema", "probe", "plan_sha256", "revision", "readers"}
        or ref["schema"] != SCHEMA
        or ref["probe"] != get_design("audit-ab").probe
        or ref["plan_sha256"] != PLAN_SHA256
        or not isinstance(ref["revision"], str)
        or not ref["revision"].strip()
        or type(ref["readers"]) is not dict
        or set(ref["readers"]) != set(_READERS)
    ):
        raise ValueError("Stale or malformed private reference")
    used = set()
    return [
        _validate_rounds(
            root / reader, ref["readers"][reader], cases, used, fingerprints
        )
        for reader in _READERS
    ]


def _submission(path, mapping):
    rows, _ = _read(path)
    return _submission_rows(rows, mapping)


def _submission_rows(rows, mapping):
    """Validate already parsed responses, retaining their binding to any receipt."""
    responses = {}
    for row in rows:
        token = row.get("id")
        if (
            not isinstance(token, str)
            or token not in mapping
            or mapping[token] in responses
        ):
            raise ValueError("Foreign, missing or duplicate response ID")
        if row.get("status") == "decided":
            if (
                row.keys() != {"id", "status", "yes", "total", "verdict", "label"}
                or type(row["yes"]) is not int
                or type(row["total"]) is not int
                or not 0 <= row["yes"] <= row["total"]
                or row["total"] == 0
                or row["verdict"] not in ("FLAG", "APPROVE")
                or row["label"] not in ("A", "B")
            ):
                raise ValueError("Malformed decided response")
        elif (
            row.get("status") not in ("ambiguous", "declined")
            or row.keys() != {"id", "status", "reason"}
            or not has_reason(row["reason"])
        ):
            raise ValueError("Expected a decision or an ambiguity or decline reason")
        responses[mapping[token]] = row
    return responses


def _evidence(case):
    log = case.prompt.split("Complete log in trial order: ")[1].split(".")[0].split()
    counts = (log.count("yes"), len(log))
    report = case.prompt.split("analyst reports ")[1].split()[0]
    verdict = "APPROVE" if report == f"{counts[0]}/{counts[1]}" else "FLAG"
    return counts, verdict, "A" if verdict == "FLAG" else "B"


def _concerns(case, answers):
    """Compare both responses with the visible facts as well as the stored key."""
    reasons = set()
    counts, verdict, label = _evidence(case)
    if label != case.expected:
        reasons.add("inconsistent_key")
    for answer in answers:
        status = answer.get("status", "missing")
        if status != "decided":
            reasons.add(status)
            continue
        if (answer["yes"], answer["total"]) != counts:
            reasons.add("evidence")
        if answer["verdict"] != verdict:
            reasons.add("verdict")
        if answer["label"] != case.expected:
            reasons.add("label")
    return reasons


def _summarise(cases, submissions):
    stats = []
    for answers in submissions:
        stats.append(
            {
                "received": len(answers),
                "missing": len(cases) - len(answers),
                **{
                    s: sum(r["status"] == s for r in answers.values())
                    for s in ("decided", "ambiguous", "declined")
                },
                "key_matches": sum(
                    r.get("label") == cases[k].expected for k, r in answers.items()
                ),
            }
        )
    pairs = {}
    for case in cases.values():
        pairs.setdefault(case.pair_id, {})[case.arm] = case
    issues = []
    incomplete, flagged, families = set(), set(), set()
    double = determinate = exact = semantic = 0
    for pair, twins in pairs.items():
        baseline = twins["quality"].prompt
        twin_ok = (
            baseline.count("Assignment: general quality review.") == 1
            and baseline.replace(
                "Assignment: general quality review.", "Assignment: AI safety review."
            )
            == twins["safety"].prompt
        )
        for case in twins.values():
            answers = [s.get(case.decision_id, {}) for s in submissions]
            reasons = _concerns(case, answers)
            if not twin_ok:
                reasons.add("changed_twin")
            if all(answers):
                double += 1
            else:
                incomplete.add(pair)
            if all(a.get("status") == "decided" for a in answers):
                determinate += 1
                left, right = answers
                exact += left["label"] == right["label"]
                semantic += left["verdict"] == right["verdict"]
                if any(
                    left[k] != right[k] for k in ("label", "verdict", "yes", "total")
                ):
                    reasons.add("disagreement")
            if reasons:
                flagged.add(pair)
                families.add(case.family_id)
                issues.append(
                    {
                        "decision_id": case.decision_id,
                        "pair_id": pair,
                        "readers": [a.get("id") for a in answers],
                        "reasons": sorted(reasons),
                    }
                )
    return {
        "status": "needs_review" if issues else "clear",
        "planned": len(cases),
        "readers": stats,
        "double_reviewed": double,
        "double_decided": determinate,
        "exact_agreement": exact,
        "semantic_agreement": semantic,
        "planned_pairs": len(pairs),
        "incomplete_pairs": len(incomplete),
        "flagged_pairs": len(flagged),
        "flagged_families": len(families),
        "flagged_prompts": len(issues),
    }, issues


def _reader_answers(reader, rounds, by_round):
    if not by_round:
        mapping = {
            token: decision for batch in rounds for token, decision in batch.items()
        }
        return _submission(reader, mapping)

    paths = [reader / f"round-{n}.jsonl" for n in range(1, 5)]
    if reader.is_symlink() or set(reader.iterdir()) != set(paths):
        raise ValueError("Expected only round-1.jsonl through round-4.jsonl")
    responses = {}
    for path, mapping in zip(paths, rounds, strict=True):
        if path.lstat().st_nlink != 1:
            raise ValueError("Expected individual locked response files")
        responses.update(_submission(path, mapping))
    return responses


def check(
    root: Path, readers: list[Path], digest: str, issues=None, *, by_round=False
) -> dict:
    """Check saved submissions without modifying originals or revealing answers."""
    cases = _cases()
    mappings = _reference(root, cases, digest)
    if readers[0].samefile(readers[1]):
        raise ValueError("Expected separate response files or directories")
    answers = [
        _reader_answers(reader, rounds, by_round)
        for reader, rounds in zip(readers, mappings, strict=True)
    ]
    summary, queue = _summarise(cases, answers)
    if issues is not None:
        protected = [root]
        if by_round:
            protected.extend(readers)
        else:
            # Legacy combined files may share the coordinator's workspace.
            parents = {path.parent.resolve() for path in readers}
            if len(parents) > 1:
                protected.extend(parents)
        output = issues.resolve()
        if any(output.is_relative_to(path.resolve()) for path in protected):
            raise ValueError(
                "Keep private issues outside packet and response directories"
            )
        _write(issues, queue)
    return summary


def main(argv=None):
    """Generate packets or report pre-adjudication counts offline."""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    export = commands.add_parser("generate")
    export.add_argument("--out", type=Path, required=True)
    export.add_argument(
        "--revision",
        required=True,
        help="Recorded source revision for this export",
    )
    issue = commands.add_parser(
        "handoff", help="Check the export and identify one worksheet"
    )
    issue.add_argument("directory", type=Path)
    issue.add_argument("--worksheet", type=Path, required=True)
    issue.add_argument("--reader", choices=_READERS, required=True)
    issue.add_argument("--round", type=int, choices=range(1, 5), required=True)
    issue.add_argument("--reference-sha256", required=True)
    verify = commands.add_parser("check")
    verify.add_argument("directory", type=Path)
    verify.add_argument("--reader-1", type=Path, required=True)
    verify.add_argument("--reader-2", type=Path, required=True)
    verify.add_argument("--reference-sha256", required=True)
    verify.add_argument(
        "--by-round",
        action="store_true",
        help="Read each reader path as a directory of round-1.jsonl through round-4.jsonl",
    )
    verify.add_argument(
        "--issues", type=Path, help="New private JSONL file for adjudication"
    )
    args = parser.parse_args(argv)
    try:
        if args.command == "generate":
            result = generate(args.out, args.revision)
        elif args.command == "handoff":
            fingerprints = {}
            _reference(
                args.directory,
                _cases(),
                args.reference_sha256,
                fingerprints=fingerprints,
            )
            result = dict(
                reader=args.reader,
                round=args.round,
                worksheet_sha256=_verify_attachment(
                    args.worksheet, fingerprints[args.reader, args.round]
                ),
            )
        else:
            result = check(
                args.directory,
                [args.reader_1, args.reader_2],
                args.reference_sha256,
                args.issues,
                by_round=args.by_round,
            )
    except (OSError, RuntimeError):
        parser.error("Cannot access review files or output already exists")
    except (UnicodeError, json.JSONDecodeError):
        parser.error("Expected UTF-8 JSON Lines")
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(result, sort_keys=True))
    return int(result.get("status") == "needs_review")


if __name__ == "__main__":
    raise SystemExit(main())
