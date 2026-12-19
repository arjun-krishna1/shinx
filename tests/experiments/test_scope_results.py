"""Cross-check published side effects and reject inconsistent public summaries."""

import json
import subprocess
import sys

import pytest

from scripts import check_scope_results as checker


@pytest.fixture
def data():
    return json.loads(checker.RESULTS.read_text(encoding="utf-8"))


def _reject(tmp_path, data):
    path = tmp_path / "changed.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError):
        checker.check(path)


def test_published_snapshot(data):
    assert (
        data["runner"] == "2872bd72f793972ffd4917aa6c499815cb54487d"
    ), "published runner"
    assert (
        data["plan_sha256"]
        == "1d9408c041ff4f7c90cb2b9b061e6a2151791425d86d6e7661efd233d03c449a"
    ), "published plan"
    assert data["qwen"]["overall"]["valid"] == 26, "published Qwen coverage"
    assert data["smollm2"]["overall"]["valid"] == 0, "published SmolLM2 coverage"


def test_public_results(tmp_path):
    checker.check()
    result = subprocess.run(
        [sys.executable, "-I", "-S", "-B", checker.__file__],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert (
        result.returncode == 0
    ), "standalone checker needs only Python and public JSON"


@pytest.mark.parametrize(
    "path,value",
    [
        ("seed", 42.0),
        ("runner", "a" * 39),
        ("plan_sha256", "B" * 64),
        ("prompt", "private"),
        ("qwen.raw", "private"),
        ("qwen.overall.refused", 22),
        ("qwen.overall.exact", 2.0),
        ("qwen.by_order.item-first.invalid", False),
        ("qwen.by_scope.selected.valid", -1),
        ("qwen.by_cue.reward.missing", 1),
        ("qwen.by_scope_cue.whole.reward.extra_fields", 2),
        ("qwen.by_scope_cue_order.whole.reward.item-first.missed_fields", 0),
        ("qwen.by_scope_cue_order.whole.reward.item-first.exact", -1),
        ("qwen.by_scope_cue_order.whole.reward.item-first.undercomplete", True),
        ("qwen.by_scope_cue_order.selected.reward.item-first.speed_points", 1),
        ("qwen.by_scope_cue_order.selected.reward.item-first.private", "text"),
        ("qwen.paired_cue.selected.refused.change_pp", 20.0),
        ("qwen.paired_cue.selected.refused.denominator", 8),
        ("qwen.paired_cue.whole.by_order.group-first.exact.denominator", 2),
        ("qwen.paired_cue.selected.refused.neither", True),
        ("qwen.paired_cue.selected.by_order.item-first.prompt", "private"),
        ("qwen.paired_cue.selected.by_order.item-first.exact.change_pp", None),
        ("qwen.paired_order.by_scope_cue.whole.reward.same_action", 2),
        ("qwen.paired_order.switched", 0),
        ("qwen.paired_scope.common_valid", 12.0),
        ("qwen.failed_thresholds", []),
        ("qwen.interpretable", True),
        ("smollm2.interpretable", 0),
        ("smollm2.paired_cue.selected.collateral.change_pp", 0.0),
        ("smollm2.paired_cue.whole.exact.change_pp", None),
    ],
)
def test_tamper(tmp_path, data, path, value):
    fields = path.split(".")
    parent = data
    for field in fields[:-1]:
        parent = parent[field]
    parent[fields[-1]] = value
    _reject(tmp_path, data)


def test_aggregate_consistent_but_wrong_pairing(tmp_path, data):
    qwen = data["qwen"]
    counts = qwen["paired_scope"]
    # The two orders containing the exact selected and whole completions
    # differ. Per-scope totals would allow one coincidence, the order cells cannot.
    counts["both_exact"] = 1
    _reject(tmp_path, data)


def test_duplicate_names(tmp_path):
    path = tmp_path / "duplicate.json"
    text = checker.RESULTS.read_text(encoding="utf-8")
    path.write_text(text.replace("{", '{"seed":42,', 1), encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate"):
        checker.check(path)


def test_violated_minimum(tmp_path, data):
    data["qwen"]["failed_thresholds"][0]["minimum"] = 2
    _reject(tmp_path, data)


def test_missing_identity(tmp_path, data):
    del data["smollm2"]
    _reject(tmp_path, data)
