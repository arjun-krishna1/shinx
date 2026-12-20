"""A comparison must use the evidence it verified, even if files change."""

import json
from pathlib import Path

import pytest
from test_mapping import _bundle

from shinx.experiments.comparison import compare_models
from shinx.experiments.mapping import compare_audits


@pytest.mark.parametrize("compare", [compare_models, compare_audits])
def test_comparison_reads_each_input_once(tmp_path, monkeypatch, compare):
    left = _bundle(tmp_path / "left", "audit-ab", "local")
    if compare is compare_models:
        right = _bundle(tmp_path / "right", "audit-ab", "local", digest="b")
    else:
        right = _bundle(tmp_path / "right", "audit-ba", "local")

    # Both manifests still agree after replacement. The summary retains
    # the original decision keys but now claims every response was wrong.
    reads = {}
    replacements = {}
    for root in (left, right):
        reads[root / "raw" / "shinx.report.jsonl"] = 0
        for name in ("manifest.json", "summary.json"):
            path = root / name
            changed = json.loads(path.read_text(encoding="utf-8"))
            if name == "manifest.json":
                changed["seed"] = 99
            else:
                for decision in changed["decisions"]:
                    decision["score"] = 1
            reads[path] = 0
            replacements[path] = tmp_path / f"{root.name}-{name}"
            replacements[path].write_text(json.dumps(changed), encoding="utf-8")

    original = Path.open

    def tracked_open(path, *args, **kwargs):
        if path in reads:
            reads[path] += 1
            if reads[path] > 1:
                path = replacements.get(path, path)
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", tracked_open)
    result = compare(left, right)
    counts = result.get("overall", result)
    assert (result["seed"], counts["both_correct"]) == (7, 16)
    assert reads == dict.fromkeys(reads, 1)
