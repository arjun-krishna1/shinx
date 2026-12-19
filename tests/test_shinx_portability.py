"""Prevent the portable SHINX core from acquiring scanner or provider dependencies."""

import subprocess
import sys
from pathlib import Path


def test_shinx_without_site_packages(tmp_path):
    source = Path(__file__).resolve().parents[1] / "shinx"
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            "-S",
            "-c",
            "import sys; sys.path.insert(0, sys.argv[1]); "
            "from experiments.cli import main; "
            "from experiments.cases import load_cases; print(len(load_cases()))",
            str(source),
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=True,
    )
    assert result.stdout.strip() == "16", "Load the full design using only the stdlib"
