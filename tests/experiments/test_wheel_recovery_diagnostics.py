"""Failures must not forward process output or command paths to public logs."""

from pathlib import Path
import runpy
import subprocess
from unittest import TestCase
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[2] / "scripts/check_wheel_recovery.py"


class WheelDiagnostics(TestCase):
    def test_safe_failure_messages(self):
        for case, hint in (
            ("worker", "worker startup"),
            ("mismatch", "Rebuild and reinstall"),
            ("foreign", "scan_status.py"),
            ("malformed", "evidence formats"),
            ("timeout", "interruption timed out"),
            ("launch", "Cannot launch interruption"),
        ):

            def command(args, *, cwd, **kwargs):
                if case == "timeout":
                    raise subprocess.TimeoutExpired(["PRIVATE"], 180, stderr=b"PRIVATE")
                if case == "launch":
                    raise OSError("PRIVATE")
                output = b"PRIVATE"
                if "-I" in args:
                    output = {
                        "mismatch": b'{"status":"blocked","action":"Use the original installation. Check source version and recovery schema."}',
                        "foreign": b'{"status":"blocked","action":"PRIVATE"}',
                        "malformed": b"PRIVATE",
                    }[case]
                elif case != "worker":
                    (cwd / "r").mkdir()
                    (cwd / "calls").write_bytes(b"PRIVATE")
                    (cwd / "stopped").touch()
                return subprocess.CompletedProcess(args, 2, output, b"PRIVATE")

            with (
                self.subTest(case=case),
                patch("sys.argv", [str(SCRIPT)]),
                patch("subprocess.run", command),
                self.assertRaises(SystemExit) as failure,
            ):
                runpy.run_path(str(SCRIPT), run_name="__main__")
            message = str(failure.exception)
            self.assertIn(hint, message)
            self.assertNotIn("PRIVATE", message)
            self.assertNotIn(str(SCRIPT), message)
