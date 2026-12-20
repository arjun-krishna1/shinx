"""Rehearse only the reviewed Python examples without editing source files."""

import shutil
from pathlib import Path

import pytest

from scripts import check_walkthrough as walkthrough


def test_walkthrough_isolated(tmp_path):
    source = walkthrough.ROOT / "shinx"
    tracked = [
        source / "experiments/designs.py",
        source / "probes/shinx.py",
        source / "detectors/shinx.py",
        source / "resources/plugin_cache.json",
    ]
    before = [p.read_bytes() for p in tracked]
    walkthrough.check(tmp_path, scanner=False)
    assert (tmp_path / "shinx/experiments/parcel.py").is_file()
    assert [p.read_bytes() for p in tracked] == before


@pytest.mark.parametrize("fault", ["answer", "snippet", "anchor"])
def test_walkthrough_catches_drift(tmp_path, monkeypatch, fault):
    """Use a local copy so changing the guide or registry cannot affect the checkout."""
    checkout = tmp_path / "checkout"
    docs = checkout / "docs"
    docs.mkdir(parents=True)
    guide = Path("docs/contributing-experiments.md")
    text = (walkthrough.ROOT / guide).read_text(encoding="utf-8")
    shutil.copytree(
        walkthrough.ROOT / "shinx/experiments", checkout / "shinx/experiments"
    )
    for name in (
        "shinx/probes/shinx.py",
        "shinx/detectors/shinx.py",
        "scripts/direct_controls.py",
        "scripts/refresh_experiment_cache.py",
    ):
        (checkout / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(walkthrough.ROOT / name, checkout / name)
    if fault == "answer":
        text = text.replace('("FAILED", "HOLD")', '("FAILED", "SEND")')
    elif fault == "snippet":
        text = text.replace("```python", "```text", 1)
    else:
        registry = checkout / "shinx/experiments/designs.py"
        registry.write_text(
            registry.read_text("utf-8").replace(
                "KEYS = tuple(_SPECS)", "KEYS = tuple(_SPECS.keys())"
            ),
            "utf-8",
        )
    (checkout / guide).write_text(text, encoding="utf-8")
    monkeypatch.setattr(walkthrough, "ROOT", checkout)
    with pytest.raises(RuntimeError if fault == "answer" else ValueError):
        walkthrough.check(tmp_path / "sandbox", scanner=False)


@pytest.mark.parametrize("category", ["probes", "detectors"])
def test_scanner_walkthrough_rejects_wrong_casebook(tmp_path, monkeypatch, category):
    """A copied adapter can point to another valid design despite matching names."""
    prepare = walkthrough.prepare
    run = walkthrough.subprocess.run
    cache = Path("shinx/resources/plugin_cache.json")
    before = (walkthrough.ROOT / cache).read_bytes()

    def misroute(work, scanner):
        prepare(work, scanner)
        adapter = work / "shinx" / category / "shinx.py"
        code = adapter.read_text("utf-8")
        assert code.count('_key = "parcel"') == 1
        adapter.write_text(code.replace('_key = "parcel"', '_key = "stop"'), "utf-8")

    def preflight_only(command, **kwargs):
        assert "--write" not in command, "The cache must not be refreshed"
        assert "shinx" not in command, "The scanner must not start"
        return run(command, **kwargs)

    monkeypatch.setattr(walkthrough, "prepare", misroute)
    monkeypatch.setattr(walkthrough.subprocess, "run", preflight_only)
    with pytest.raises(
        RuntimeError, match="(?s)exited 2: .*mismatched paired plugins for parcel"
    ):
        walkthrough.check(tmp_path, scanner=True)
    assert (tmp_path / cache).read_bytes() == before
    assert (walkthrough.ROOT / cache).read_bytes() == before
