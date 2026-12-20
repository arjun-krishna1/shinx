"""Collect complete scanner output without letting a helper hold the run lock."""

import queue
import subprocess
import threading
import time


def _drain(pipe, chunks, cancelled):
    """Own the pipe. Never access the log or the scanner from this thread."""
    with pipe:
        while not cancelled.is_set():
            try:
                item = pipe.read1(64 * 1024)
            except BaseException as error:
                item = error
            while not cancelled.is_set():
                try:
                    chunks.put(item, timeout=0.1)
                    break
                except queue.Full:
                    continue
            if not item or isinstance(item, BaseException):
                return


def run_scanner(command, *, stream, env, drain_seconds=5.0):
    """Reap the scanner promptly. Bound only the post-exit wait for writers."""
    # Multiprocessing can log cleanup warnings after the scanner exits.
    # The coordinator alone owns the log, so an inherited descriptor cannot
    # change archived evidence later. Keep at most eight queued 64 KiB chunks.
    chunks = queue.Queue(maxsize=8)
    cancelled = threading.Event()
    deadline = None
    reader = None
    process = subprocess.Popen(
        command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env
    )
    # A helper can wait for its parent to be reaped before closing stderr.
    # Poll independently of reads. A stuck reader on timeout owns only the
    # pipe until the writer closes it or this interpreter exits.
    # Popen.__exit__ would close a buffered reader mid-read and block on its lock.
    try:
        reader = threading.Thread(
            target=_drain, args=(process.stdout, chunks, cancelled), daemon=True
        )
        reader.start()
        while True:
            if deadline is None and process.poll() is not None:
                deadline = time.monotonic() + drain_seconds
            if deadline is not None and time.monotonic() >= deadline:
                raise TimeoutError(
                    f"Scanner exited with code {process.returncode}. "
                    "Output pipe did not close. Console log may be incomplete."
                )
            try:
                chunk = chunks.get(timeout=0.1)
            except queue.Empty:
                continue
            if isinstance(chunk, BaseException):
                raise chunk
            if not chunk:
                return process.wait()
            stream.write(chunk)
            stream.flush()
    except BaseException:
        cancelled.set()
        if process.poll() is None:
            process.kill()
        process.wait()
        if reader is None or reader.ident is None:
            process.stdout.close()
        raise
