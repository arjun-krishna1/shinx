"""Check the scanner's bounded wait for inherited console writers."""

import io
import os
import sys

import pytest

from shinx.experiments.scan_console import run_scanner


def _run(program, log, deadline):
    return run_scanner(
        [sys.executable, "-I", "-S", "-c", program],
        stream=log,
        env=os.environ.copy(),
        drain_seconds=deadline,
    )


def _with_helper(source):
    return f"""
import os, subprocess, sys
sys.stdout.buffer.write(b'start')
sys.stdout.buffer.flush()
subprocess.Popen([sys.executable, '-I', '-S', '-c', {source!r}, str(os.getpid())],
                 stdout=subprocess.DEVNULL, stderr=sys.stderr)
os._exit(87)
"""


def test_helper_retains_stderr(tmp_path):
    release = tmp_path / "release"
    helper = f"""
import time, pathlib
for _ in range(200):
    if pathlib.Path({str(release)!r}).exists():
        break
    time.sleep(.05)
"""
    log = io.BytesIO()
    try:
        with pytest.raises(TimeoutError, match="code 87"):
            _run(_with_helper(helper), log, 0.3)
        assert log.getvalue() == b"start"
    finally:
        release.touch()


@pytest.mark.skipif(os.name != "posix", reason="POSIX process existence check")
def test_helper_waits_for_scanner_to_be_reaped():
    helper = """
import sys, os, time
for _ in range(200):
    try:
        os.kill(int(sys.argv[1]), 0)
    except ProcessLookupError:
        os.write(2, b'reaped')
        break
    time.sleep(.025)
"""
    log = io.BytesIO()
    assert _run(_with_helper(helper), log, 4) == 87
    assert log.getvalue() == b"startreaped"


def test_post_exit_deadline_does_not_limit_generation():
    log = io.BytesIO()
    assert _run("import time; time.sleep(.3); print('done')", log, 0.2) == 0
    assert log.getvalue().strip() == b"done"


def test_log_failure_stops_scanner():
    class Unwritable:
        def write(self, data):
            raise OSError("disk full")

    with pytest.raises(OSError, match="disk full"):
        _run("import time; print('start', flush=True); time.sleep(2)", Unwritable(), 1)
