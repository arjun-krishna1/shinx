"""Durable local call reservations shared by diagnostics and matched scans."""

import json
import os
from hashlib import sha256

from .verification import bundle_file


def _reservation(manifest, ordinal, prompt):
    row = {
        "run_id": manifest["run_id"],
        "ordinal": ordinal,
        "prompt_sha256": sha256(prompt.encode("utf-8")).hexdigest(),
    }
    return (json.dumps(row, sort_keys=True) + "\n").encode()


def _present(path):
    """Treat dangling links as evidence and propagate errors other than absence."""
    try:
        path.lstat()
    except FileNotFoundError:
        return False
    return True


def check_records(directory, manifest, decisions, *, required):
    """Validate the exact ordered prefix, including every line terminator."""
    path = directory / "dispatch.jsonl"
    if not required:
        if _present(path):
            raise ValueError("Dispatch records without a dispatch schema")
        return
    expected = b"".join(
        _reservation(manifest, i, row["prompt"]) for i, row in enumerate(decisions, 1)
    )
    if bundle_file(directory, path.name).read_bytes() != expected:
        raise ValueError("Uncertain local dispatch. Preserve the run and do not retry")


def _reserve(directory, manifest, ordinal, prompt):
    """Append under the journal lock. Do not recreate a missing dispatch log."""
    path = bundle_file(directory, "dispatch.jsonl")
    flags = os.O_WRONLY | os.O_APPEND | getattr(os, "O_BINARY", 0)
    fd = os.open(path, flags | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(fd, "wb", buffering=0) as stream:
        line = _reservation(manifest, ordinal, prompt)
        if stream.write(line) != len(line):
            raise OSError("Incomplete dispatch reservation")
        os.fsync(stream.fileno())
