"""Prevent the portable SHINX core from acquiring scanner or provider dependencies."""

import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest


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


@pytest.mark.parametrize("renamed", ["f1", "f2"])
def test_seeded_pilot_requires_both_family_ids(monkeypatch, renamed):
    """Renaming one family still gives sixteen structurally valid decisions."""
    monkeypatch.setattr(sys, "path", sys.path.copy())
    from scripts import check_experiments as check

    original = check.get_design("stop")
    cases = tuple(
        replace(case, family_id="renamed") if case.family_id == renamed else case
        for case in original.cases
    )
    monkeypatch.setattr(check, "KEYS", ("stop",))
    monkeypatch.setattr(check, "get_design", lambda key: replace(original, cases=cases))
    with pytest.raises(AssertionError, match="stop.*f1 and f2"):
        check.check_designs()
