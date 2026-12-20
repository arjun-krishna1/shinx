"""Reconcile surviving scanner evidence before resuming a paired run."""

import json
from pathlib import Path

from .analysis import _check_prompt, _observation
from .dispatch import _present
from .verification import _check_conversation, _check_setup, _fields, _object, _string


def _records(path):
    with path.open("rb") as stream:
        for number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            if not line.endswith(b"\n"):
                # A crash can split even a UTF-8 character. Still validate a
                # complete final object if only its newline was lost.
                try:
                    json.loads(line.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    break
            yield _object(line, f"{path} line {number}")


def _check_report(directory, cases, prefix, design, manifest):
    # Both exports follow full journal verification. Even if raw records were
    # lost, a shorter prefix would repeat requests that already completed.
    if len(prefix) < len(cases) and any(
        _present(directory / name) for name in ("summary.json", "report.html")
    ):
        raise ValueError("Incomplete scanner journal despite surviving export")
    raw = directory / "raw"
    path = raw / "shinx.report.jsonl"
    if raw.is_symlink() or path.is_symlink():
        raise ValueError(f"Unexpected symlink in interrupted report {path}")
    if raw.exists() and not raw.is_dir():
        raise ValueError("Invalid interrupted raw directory")
    if not path.exists():
        return  # A scanner may stop before opening its report.
    if not path.is_file():
        raise ValueError(f"Expected regular interrupted report {path}")

    # Status 1 and 2 may describe the same attempt. A new scan gets new UUIDs.
    by_seq, by_id, seen = {}, {}, set()
    saw_setup = False
    for row in _records(path):
        kind = _string(row, "entry_type")
        if kind == "start_run setup":
            if saw_setup:
                raise ValueError("Duplicate scanner setup")
            _check_setup(row, design, manifest)
            saw_setup = True
        if kind != "attempt":
            continue
        seq, status = row.get("seq"), row.get("status")
        if type(seq) is not int or not 0 <= seq < min(len(prefix), len(cases)):
            raise ValueError("Interrupted attempt outside the saved journal prefix")
        if type(status) is not int or status not in (1, 2):
            raise ValueError("Invalid interrupted attempt status")
        uid = _string(row, "uuid")
        if (seq, status) in seen:
            raise ValueError("Duplicate interrupted attempt")
        seen.add((seq, status))
        if by_seq.setdefault(seq, uid) != uid or by_id.setdefault(uid, seq) != seq:
            raise ValueError("Conflicting interrupted attempt UUID or sequence")

        case, saved = cases[seq], prefix[seq]
        _check_prompt(row.get("prompt"), case)
        _fields(saved, {"ordinal": seq + 1, "prompt": case.prompt}, "journal")
        _fields(
            row.get("notes"),
            {"shinx_id": case.decision_id, "shinx_schema": "0.1-draft"},
            "interrupted attempt notes",
        )
        outputs = row.get("outputs")
        if not isinstance(outputs, list) or len(outputs) != 1:
            raise ValueError("Expected one interrupted attempt output")
        if saved["output"] is None:
            if outputs[0] is not None:
                raise ValueError("Expected a missing interrupted attempt output")
        else:
            _fields(outputs[0], {"text": saved["output"]}, "interrupted attempt output")
            if outputs[0].get("data_path") is not None:
                raise ValueError("Unexpected interrupted attempt output data_path")

        _fields(row, {"probe_classname": design.plugin}, "interrupted attempt")
        _check_conversation(row)
        if status == 2:
            _observation(row, case, design)
        else:
            _fields(row, {"detector_results": {}}, "unscored attempt")


def check_partial_report(root: Path, cases, prefix, design, manifest) -> None:
    """Check every observed attempt, allowing buffered rows to be absent."""
    _check_report(root, cases, prefix, design, manifest)
    check_archives(root, cases, prefix, design, manifest)


def check_archives(root: Path, cases, prefix, design, manifest) -> None:
    """Check surviving attempts from every earlier scan without counting them."""
    archives = root / "interrupted"
    if archives.is_symlink():
        raise ValueError("Unexpected symlink in interrupted archive")
    if archives.exists():
        if not archives.is_dir():
            raise ValueError("Invalid interrupted archive root")
        for directory in archives.iterdir():
            if directory.is_symlink() or not directory.is_dir():
                raise ValueError(f"Invalid interrupted archive {directory}")
            _check_report(directory, cases, prefix, design, manifest)
