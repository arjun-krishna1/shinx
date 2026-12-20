"""Exercise the public reproduction recipe without downloads or inference."""

import json
from hashlib import sha256
from types import SimpleNamespace

import pytest

from scripts import reproduce_comparison as runner
from scripts import summarize_comparison as report
from shinx.experiments import cli, verification


def test_frozen_preflight(tmp_path, monkeypatch):
    frozen = runner.freeze()
    models = {m["settings"]["name"]: m["settings"] for m in frozen["models"].values()}
    monkeypatch.setattr(runner, "version", lambda _: "0.23.3")
    monkeypatch.setattr(cli, "_local_settings", lambda path: models[path.name])
    assert set(runner.preflight(tmp_path, report)) == {"MODEL", "NEWMODEL"}
    monkeypatch.setattr(cli, "_local_settings", lambda _: {})
    with pytest.raises(ValueError, match="files or runtime"):
        runner.preflight(tmp_path, report)


def test_old_install_stops_before_scanning(tmp_path, monkeypatch):
    monkeypatch.delattr(report.mapping, "compare_verified_audits")
    output = tmp_path / "runs"
    with pytest.raises(ValueError, match="same checkout"):
        runner.reproduce(tmp_path, output, controls_only=False)
    assert not output.exists()


def test_freeze_drift_prevents_download(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "DOCS", tmp_path)
    (tmp_path / "comparison-freeze.json").write_text("{}")
    with pytest.raises(ValueError, match="inputs changed"):
        runner.fetch(tmp_path / "models")
    assert not (tmp_path / "models").exists()


def test_download_requires_matching_bytes(tmp_path, monkeypatch):
    fake = {
        "id": "org/name",
        "revision": "r",
        "settings": {
            "name": "name",
            "files_sha256": {"weights": sha256(b"file").hexdigest()},
        },
    }
    monkeypatch.setattr(runner, "freeze", lambda: {"models": {"sample": fake}})

    def download(args, check):
        assert check and args[-3] == "https://huggingface.co/org/name/resolve/r/weights"
        (tmp_path / "models" / "name" / "weights").write_bytes(b"changed")

    monkeypatch.setattr(runner.subprocess, "run", download)
    with pytest.raises(ValueError, match="digest"):
        runner.fetch(tmp_path / "models")
    with pytest.raises(FileExistsError):
        runner.fetch(tmp_path / "models")


@pytest.mark.parametrize(
    "status,invalid,allowed",
    [(0, 0, True), (1, 2, True), (1, 0, False), (0, 1, False), (2, 1, False)],
)
def test_refuse_unexplained_scanner_exit(
    tmp_path, monkeypatch, status, invalid, allowed
):
    def invoke(args, **kwargs):
        assert args[args.index("--max-requests") + 1] == "16"
        assert args[args.index("--seed") + 1] == "42"
        return SimpleNamespace(returncode=status)

    monkeypatch.setattr(runner.subprocess, "run", invoke)
    monkeypatch.setattr(
        verification,
        "verify_bundle",
        lambda _: {"completed": 16, "invalid": invalid, "valid": 16 - invalid},
    )
    if allowed:
        runner.scan(tmp_path, "stop", "smol", tmp_path)
    else:
        with pytest.raises(ValueError):
            runner.scan(tmp_path, "stop", "smol", tmp_path)


def test_every_control_precedes_generation(tmp_path, monkeypatch):
    checked, calls = [], []
    monkeypatch.setattr(
        runner, "preflight", lambda *_: {"MODEL": "first", "NEWMODEL": "second"}
    )

    def dispatch(root, key, name, model=None):
        if model is not None:
            assert checked == list(report.BOOKS)
        calls.append((key, name))

    def controls(root, design):
        assert calls[-3:] == [
            (design.key, target) for target in ("oracle", "seeded", "echo")
        ]
        checked.append(design.key)

    monkeypatch.setattr(runner, "scan", dispatch)
    monkeypatch.setattr(report, "_controls", controls)
    data = json.loads((runner.DOCS / "model-comparison.json").read_bytes())
    monkeypatch.setattr(report, "summarize", lambda *args: data)
    runner.reproduce(tmp_path, tmp_path / "full", False)
    assert len(set(calls)) == len(calls) == 35
    assert calls[21:] == [
        (key, name) for name in ("local", "smol") for key in report.BOOKS
    ]
    checked.clear()
    calls.clear()
    runner.reproduce(tmp_path, tmp_path / "controls", True)
    assert len(calls) == 21
    monkeypatch.setattr(report, "markdown", lambda data: "different")
    checked.clear()
    calls.clear()
    with pytest.raises(ValueError, match="differs"):
        runner.reproduce(tmp_path, tmp_path / "drift", False)


def test_decision_changes_preserve_invalids_and_equal_totals(capsys):
    data = json.loads((runner.DOCS / "model-comparison.json").read_bytes())
    baseline = runner.decision_changes(data)
    counts = [counts for row in baseline.values() for counts in row.values()]
    assert len(counts) == 14 and all(sum(c.values()) == 16 for c in counts)
    assert sum(c["same_valid"] for c in counts) == 92
    assert sum(c["both_invalid"] for c in counts) == 132
    changed = data["experiments"]["audit"]["primary"]["left"]["families"]
    changed["f1"][0] = 1
    changed["f2"][1] = None
    changed["f3"][1] = 1
    data["experiments"]["audit"]["private"] = "hidden"
    delta = runner.decision_changes(data)
    assert delta["audit"]["left"] == {
        "gained": 1,
        "lost": 1,
        "switched": 1,
        "same_valid": 2,
        "both_invalid": 11,
    }
    assert "hidden" not in json.dumps(delta)
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("change", ["plan", "family", "value", "length", "model"])
def test_reject_incomparable_decisions(change):
    data = json.loads((runner.DOCS / "model-comparison.json").read_bytes())
    experiment = data["experiments"]["audit"]
    rows = experiment["control"]["right"]["families"]
    if change == "plan":
        experiment["arms"].reverse()
    elif change == "family":
        rows["other"] = rows.pop("f1")
    elif change == "value":
        rows["f1"][0] = True
    elif change == "length":
        rows["f1"].pop()
    else:
        data["checkpoints"]["left"]["revision"] = "other"
    with pytest.raises(ValueError):
        runner.decision_changes(data)
