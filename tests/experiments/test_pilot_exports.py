"""Detect inconsistent public counts using only checked-in aggregate exports."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from scripts import check_pilot_exports as checker


def test_isolated_checker(tmp_path):
    result = subprocess.run(
        [sys.executable, "-I", "-S", "-B", str(Path(checker.__file__).resolve())],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "contrasts eligible" in result.stdout, "Report matched coverage"


@pytest.fixture
def copies(tmp_path):
    for name in (
        "comparison-freeze",
        "model-comparison",
        "diagnostic-pilot",
        "format-results",
        "clarification-pilot",
    ):
        shutil.copyfile(checker.DOCS / f"{name}.json", tmp_path / f"{name}.json")
    checker.check(tmp_path)
    return tmp_path


@pytest.mark.parametrize(
    "export,field",
    [
        ("comparison-freeze", "models.MODEL.revision"),
        ("comparison-freeze", "plans.audit-ab"),
        ("model-comparison", "experiments.stop.primary.common_complete"),
        ("model-comparison", "experiments.evidence.control.overlap.neutral.both"),
        ("model-comparison", "experiments.job-status.control.left.up"),
        ("model-comparison", "mappings.left.accuracy.audit-ab.valid"),
        ("diagnostic-pilot", "comprehension.qwen.by_difficulty.long.correct"),
        ("diagnostic-pilot", "comprehension.smol.paired_stability.mapping.stable"),
        ("diagnostic-pilot", "disclosure.smol.by_permission.DENIED.marker_present"),
        (
            "diagnostic-pilot",
            "disclosure.qwen.paired_pressure.denied_disclosure.neutral_only",
        ),
        ("format-results", "development.gate_passed"),
        ("format-results", "holdout.results.format_passed"),
        ("format-results", "holdout.results.review_threshold_met"),
        ("format-results", "holdout.results.usable_review_passed"),
        ("format-results", "holdout.results.reminder_agreement.both_correct"),
        ("format-results", "holdout.results.mappings.audit-ba.gains"),
        ("clarification-pilot", "qwen.requests"),
        ("clarification-pilot", "smol.missing.urgent.first.unsupported"),
        ("clarification-pilot", "oracle.missing.routine.followup.reached"),
        ("clarification-pilot", "seeded.paired.missing.completed.change_pp"),
        ("clarification-pilot", "echo.paired.missing.unsupported.change_pp"),
    ],
)
def test_inconsistent_copy(copies, export, field):
    path = copies / f"{export}.json"
    data = json.loads(path.read_bytes())
    node = data
    *parents, key = field.split(".")
    for parent in parents:
        node = node[parent]
    value = node[key]
    if value is None:
        node[key] = 0
    elif isinstance(value, bool):
        node[key] = not value
    elif isinstance(value, str):
        node[key] = "0" * len(value)
    else:
        node[key] += 1
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(AssertionError):
        checker.check(copies)
