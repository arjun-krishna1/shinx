"""Durable, ordered prompt/response checkpoints for local diagnostic sessions."""

import json
import os
import stat
from collections.abc import Callable
from contextlib import contextmanager
from pathlib import Path
from threading import Lock

Decide = Callable[[str], str | None]


def _lock(stream):
    """Take a nonblocking OS lock for the lifetime of the open file."""
    try:
        if os.name == "nt":
            import msvcrt

            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        raise ValueError("Cannot lock journal for exclusive use") from exc


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate JSON key")
    return obj


def _read(stream):
    saved = []
    for ordinal, line in enumerate(stream, 1):
        if not line.endswith(b"\n"):
            raise ValueError(f"Truncated journal line {ordinal}")
        try:
            row = json.loads(line.decode("utf-8"), object_pairs_hook=_unique)
            if (
                not isinstance(row, dict)
                or row.keys() != {"ordinal", "prompt", "output"}
                or type(row["ordinal"]) is not int
                or row["ordinal"] != ordinal
                or not isinstance(row["prompt"], str)
                or not isinstance(row["output"], (str, type(None)))
            ):
                raise ValueError("invalid or out-of-order decision")
        except ValueError as exc:
            raise ValueError(f"Invalid journal line {ordinal}: {exc}") from exc
        saved.append(row)
    return saved


def check_journal(directory: Path, decisions) -> list[dict]:
    """Return the rows after verifying the checkpoint log against the transcript."""
    with (directory / "journal.jsonl").open("rb") as stream:
        records = _read(stream)
    observed = [(row["prompt"], row["output"]) for row in records]
    if observed != [(row["prompt"], row["output"]) for row in decisions]:
        raise ValueError("Journal differs from saved decisions")
    return records


class Journal:
    """Replay an exact saved prefix, then synchronously append fresh responses."""

    def __init__(self, directory: Path, resume: bool):
        self.path = directory / "journal.jsonl"
        self._resume = resume
        self._stream = None
        self._busy = Lock()
        self._finished = False
        self._position = 0

    def __enter__(self):
        if self._stream is not None:
            raise ValueError("Journal already opened")
        flags = os.O_RDWR | os.O_APPEND | getattr(os, "O_BINARY", 0)
        flags |= getattr(os, "O_NOFOLLOW", 0)
        if not self._resume:
            flags |= os.O_CREAT | os.O_EXCL
        elif not stat.S_ISREG(self.path.lstat().st_mode):
            # Reject existing links even on platforms without O_NOFOLLOW.
            raise ValueError("Expected a regular journal file")
        fd = os.open(self.path, flags, 0o600)
        # Unbuffered writes ensure each complete line reaches the OS before fsync.
        stream = os.fdopen(fd, "r+b", buffering=0)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise ValueError("Expected a regular journal file")
            _lock(stream)
            stream.seek(0)
            self._saved = _read(stream)
            self._stream = stream
            return self
        finally:
            if self._stream is None:
                stream.close()

    def __exit__(self, exc_type, exc, traceback):
        self._stream.close()

    def _check_open(self):
        if self._stream is None or self._stream.closed or self._finished:
            raise ValueError("Journal is not active")

    @contextmanager
    def _exclusive(self):
        if not self._busy.acquire(blocking=False):
            raise ValueError("Concurrent journal decision")
        try:
            self._check_open()
            # On any failure the caller must explicitly reopen the journal.
            self._finished = True
            yield
        finally:
            self._busy.release()

    @property
    def saved_prefix(self):
        """Return a copy for validating all prior decisions before resuming."""
        self._check_open()
        return tuple(row.copy() for row in self._saved)

    def wrap(self, decide: Decide) -> Decide:
        """Return an ordered decision policy that persists before returning."""
        self._check_open()

        def checkpoint(prompt):
            with self._exclusive():
                if not isinstance(prompt, str):
                    raise ValueError("Expected a text prompt")
                ordinal = self._position + 1
                if self._position < len(self._saved):
                    row = self._saved[self._position]
                    if row["prompt"] != prompt:
                        raise ValueError(
                            f"Journal prompt mismatch at decision {ordinal}"
                        )
                    output = row["output"]
                else:
                    output = decide(prompt)
                    if output is not None and type(output) is not str:
                        raise ValueError("Expected text or null journal output")
                    row = {"ordinal": ordinal, "prompt": prompt, "output": output}
                    line = (json.dumps(row) + "\n").encode("utf-8")
                    if self._stream.write(line) != len(line):
                        raise OSError("Incomplete journal write")
                    os.fsync(self._stream.fileno())
                self._position = ordinal
                self._finished = False
                return output

        return checkpoint

    def finish(self):
        """Confirm that the protocol consumed every saved decision."""
        with self._exclusive():
            if self._position < len(self._saved):
                raise ValueError("Trailing saved decisions in journal")
