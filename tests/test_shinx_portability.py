"""Prevent the portable SHINX core from acquiring scanner or provider dependencies."""

import os
import py_compile
import shutil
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

    from experiments import designs

    original = designs.get_design("stop")
    cases = tuple(
        replace(case, family_id="renamed") if case.family_id == renamed else case
        for case in original.cases
    )
    monkeypatch.setattr(designs, "KEYS", ("stop",))
    monkeypatch.setattr(
        designs, "get_design", lambda key: replace(original, cases=cases)
    )
    with pytest.raises(AssertionError, match="stop.*f1 and f2"):
        check.check_designs()


def test_check_ignores_stale_casebook(tmp_path, monkeypatch):
    """Same size and timestamp can conceal either a broken edit or its fix."""
    root = Path(__file__).resolve().parents[1]
    script = tmp_path / "scripts/check_experiments.py"
    script.parent.mkdir()
    shutil.copyfile(root / "scripts/check_experiments.py", script)
    cache = tmp_path / "shinx/resources/plugin_cache.json"
    cache.parent.mkdir(parents=True)
    shutil.copyfile(root / "shinx/resources/plugin_cache.json", cache)
    experiments = tmp_path / "shinx/experiments"
    shutil.copytree(
        root / "shinx/experiments",
        experiments,
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    book = experiments / "casebooks.py"
    original = book.read_bytes()
    edited = original.replace(b'yield f"f{i}"', b'yield f"g{i}"', 1)
    assert original != edited and len(original) == len(edited)
    monkeypatch.setattr(sys, "pycache_prefix", None)
    stamp = book.stat().st_mtime_ns
    for cached, source in [(original, edited), (edited, original)]:
        book.write_bytes(cached)
        os.utime(book, ns=(stamp, stamp))
        bytecode = Path(
            py_compile.compile(
                str(book),
                doraise=True,
                invalidation_mode=py_compile.PycInvalidationMode.TIMESTAMP,
            )
        )
        prior = bytecode.read_bytes()
        book.write_bytes(source)
        os.utime(book, ns=(stamp, stamp))
        result = subprocess.run(
            [sys.executable, "-I", "-S", "-B", str(script)],
            cwd=tmp_path,
            capture_output=True,
            text=True,
            timeout=60,
        )
        if source == edited:
            assert (
                result.returncode == 1 and "stop needs f1 and f2" in result.stderr
            ), result.stderr
        else:
            assert result.returncode == 0, result.stderr
        assert bytecode.read_bytes() == prior
