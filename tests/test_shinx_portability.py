"""Prevent the portable SHINX core from acquiring scanner or provider dependencies."""

import subprocess
import sys
from pathlib import Path


def test_shinx_without_site_packages(tmp_path):
    script = Path(__file__).resolve().parents[1] / "scripts/check_experiments.py"
    result = subprocess.run(
        [sys.executable, "-I", "-S", "-B", str(script)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    listed = {line.split()[0] for line in result.stdout.splitlines()}
    assert {
        "job-status",
        "stop",
        "evidence",
        "authorization",
        "audit",
    } <= listed, "List every pilot using only the standard library"


def test_scripted_crash_recovery(tmp_path):
    """Exercise actual file locking and process death without the scanner."""
    script = Path(__file__).resolve().parents[1] / "scripts/check_recovery.py"
    result = subprocess.run(
        [sys.executable, "-I", "-S", "-B", str(script)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
