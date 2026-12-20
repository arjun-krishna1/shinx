"""Exercise the contributor cache tool against temporary files only."""

import json

import pytest

from scripts import refresh_experiment_cache as refresh


def test_bundled_metadata_matches_discovery():
    entries = refresh.discover()
    assert "generators.localchat.LocalChat" in entries, "Include the local generator"
    assert not refresh.sync(refresh.CACHE, entries), "Run the cache helper with --write"


@pytest.fixture()
def cache(tmp_path):
    path = tmp_path / "plugin_cache.json"
    data = {
        "probes": {
            "probes.other.Example": {"tags": ["original"]},
            "probes.shinx.Old": {},
        },
        "detectors": {"detectors.shinx.Changed": {"mod_time": "original"}},
        "generators": {"generators.localchat.Other": {"mod_time": "stable"}},
        "buffs": {"buffs.shinx.Example": {}},
    }
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return path


def test_check_apply_and_repeat(cache, monkeypatch):
    entries = {
        "probes.shinx.New": {"mod_time": "machine one"},
        "detectors.shinx.Changed": {"description": "new"},
        "generators.localchat.Other": {"mod_time": "machine one"},
    }
    monkeypatch.setattr(refresh, "CACHE", cache)
    monkeypatch.setattr(refresh, "discover", lambda: entries)
    original = cache.read_bytes()
    assert refresh.main([]) == 1, "Report drift by default"
    assert cache.read_bytes() == original, "Check must leave the cache untouched"
    assert refresh.main(["--write"]) == 0, "Apply only on explicit request"
    updated = json.loads(cache.read_bytes())
    assert "probes.shinx.Old" not in updated["probes"], "Remove retired plugins"
    new = updated["probes"]["probes.shinx.New"]
    assert new["mod_time"] != "machine one", "Avoid platform-local timestamps"
    changed = updated["detectors"]["detectors.shinx.Changed"]
    assert changed == {"mod_time": "original", "description": "new"}, "Keep old stamp"
    for group, name in (
        ("probes", "probes.other.Example"),
        ("buffs", "buffs.shinx.Example"),
        ("generators", "generators.localchat.Other"),
    ):
        assert (
            updated[group][name] == json.loads(original)[group][name]
        ), "Keep metadata"
    entries["probes.shinx.New"]["mod_time"] = "machine two"
    assert refresh.main([]) == 0, "A different checkout must agree"
    monkeypatch.setattr(
        refresh.os, "replace", lambda *_: pytest.fail("Redundant write")
    )
    assert refresh.main(["--write"]) == 0, "No write on an unchanged cache"


def test_failed_replacement_keeps_original(cache, monkeypatch):
    def unavailable(src, dst):
        assert src.parent == dst.parent, "Replace on the same filesystem"
        raise PermissionError("locked")

    original = cache.read_bytes()
    monkeypatch.setattr(refresh.os, "replace", unavailable)
    with pytest.raises(PermissionError, match="locked"):
        refresh.sync(cache, {"probes.shinx.New": {}}, write=True)
    assert cache.read_bytes() == original, "Never truncate in place"
    assert list(cache.parent.iterdir()) == [cache], "Clean temporary files"


@pytest.mark.parametrize("category", ["probes", "detectors"])
def test_mismatched_casebook_rejected_before_cache_write(
    category, monkeypatch, tmp_path
):
    """A copied plugin can retain the wrong casebook despite matching class names."""
    from importlib import import_module

    adapter = import_module(f"shinx.{category}.shinx").Stop
    monkeypatch.setattr(adapter, "_key", "audit")
    path = tmp_path / "plugin_cache.json"
    original = refresh.CACHE.read_bytes()
    path.write_bytes(original)
    monkeypatch.setattr(refresh, "CACHE", path)
    with pytest.raises(ValueError, match="mismatched paired plugins for stop"):
        refresh.main(["--write"])
    assert path.read_bytes() == original
