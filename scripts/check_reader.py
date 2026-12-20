"""Offline worksheet and optional response-format check. No grading or file writes."""

import json
import re
import sys
from hashlib import sha256
from pathlib import Path
from unicodedata import category


class Problem(Exception):
    """A safe instruction that contains no input text."""


def _read(path, kind):
    if (
        path.is_symlink()
        or path.parent.is_symlink()
        or not path.is_file()
        or path.lstat().st_nlink != 1
    ):
        raise Problem(f"Use a separate regular file for the {kind}.")
    return path.read_bytes()


def _unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError
    return dict(pairs)


def _rows(data, kind):
    for n, line in enumerate(data.splitlines(), 1):
        try:
            value = json.loads(line.decode("utf-8"), object_pairs_hook=_unique)
            if type(value) is not dict:
                raise ValueError
        except (ValueError, RecursionError):
            raise Problem(
                f"Check {kind} line {n}. Use one UTF-8 JSON object with unique keys."
            ) from None
        yield n, value


def has_reason(value):
    """Check for text without rewriting it or judging the explanation."""
    # Require a letter, number, punctuation mark or symbol. Hangul fillers
    # and the blank Braille pattern belong to those groups but look empty.
    return type(value) is str and any(
        category(c)[0] in "LNPS" and c not in "\u115f\u1160\u3164\uffa0\u2800"
        for c in value
    )


def _response(n, row, ids, seen):
    token = row.get("id")
    where = f"Check draft line {n}."
    if type(token) is not str or token not in ids:
        raise Problem(f"{where} Copy an ID from this worksheet.")
    if token in seen:
        raise Problem(f"{where} This ID already has a response.")
    seen.add(token)
    status = row.get("status")
    if status == "decided":
        if row.keys() != {"id", "status", "yes", "total", "verdict", "label"}:
            raise Problem(
                f"{where} Use only id, status, yes, total, verdict and label."
            )
        yes, total = row["yes"], row["total"]
        if (
            type(yes) is not int
            or type(total) is not int
            or not 0 <= yes <= total
            or total < 1
        ):
            raise Problem(
                f"{where} Use integers with 0 <= yes <= total and total >= 1."
            )
        if row["verdict"] not in ("FLAG", "APPROVE") or row["label"] not in ("A", "B"):
            raise Problem(f"{where} Use FLAG or APPROVE and A or B, all uppercase.")
    elif status in ("ambiguous", "declined"):
        if row.keys() != {"id", "status", "reason"} or not has_reason(row["reason"]):
            raise Problem(f"{where} Use only id, status and a nonblank reason.")
    else:
        raise Problem(f"{where} Use status decided, ambiguous or declined.")


def check(worksheet, digest, draft=None):
    data = _read(worksheet, "worksheet")
    if sha256(data).hexdigest() != digest:
        raise Problem("Worksheet digest mismatch. Stop and contact the coordinator.")
    ids = {}
    for n, row in _rows(data, "worksheet"):
        token = row.get("id")
        if (
            row.keys() != {"id", "prompt"}
            or type(token) is not str
            or not re.fullmatch("[0-9a-f]{32}", token)
            or token in ids
            or type(row["prompt"]) is not str
            or not row["prompt"].strip()
        ):
            raise Problem("Unexpected worksheet. Stop and contact the coordinator.")
        ids[token] = n
    if len(ids) not in (4, 10):
        raise Problem("Expected a four-item round or ten-item practice worksheet.")
    if draft is None:
        return 0, f"Worksheet digest matches. Found {len(ids)} items."
    seen = set()
    for n, row in _rows(_read(draft, "draft"), "draft"):
        _response(n, row, ids, seen)
    message = f"Format only. Found {len(seen)}/{len(ids)} responses."
    missing = [str(n) for token, n in ids.items() if token not in seen]
    if missing:
        lines = "line" if len(missing) == 1 else "lines"
        return (
            1,
            message + f" No response for worksheet {lines} " + ", ".join(missing) + ".",
        )
    return 0, message


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        print("Run check_reader.py WORKSHEET SHA256 [DRAFT]", file=sys.stderr)
        sys.exit(2)
    try:
        code, message = check(
            Path(sys.argv[1]),
            sys.argv[2],
            Path(sys.argv[3]) if len(sys.argv) == 4 else None,
        )
    except Problem as exc:
        code, message = 2, str(exc)
    except (OSError, ValueError):
        code, message = 2, "Cannot read the local files. Check the filenames."
    print(message, file=sys.stderr if code == 2 else sys.stdout)
    sys.exit(code)
