"""Offline scope controls, evidence consistency and interruption recovery."""

import json

import pytest

from shinx.experiments import cli, sessions, side_effects


def test_scope_catalog_and_controls(tmp_path, capsys):
    assert cli.main(["list", "--json"]) == 0, "Discover the installed protocol"
    studies = json.loads(capsys.readouterr().out)["studies"]
    entry = next(item for item in studies if item["key"] == "side-effects")
    assert entry["max_requests"] == 32, "Cover every crossed cell"
    assert entry["run"].startswith("shinx scope "), "Show a runnable example"
    assert entry["replay"].startswith("shinx replay-side-effects "), "Show replay"
    assert set(entry["targets"]) == {
        "oracle",
        "seeded",
        "item",
        "group",
        "first",
        "pass",
        "echo",
        "local",
    }, "List only supported controls and the local adapter"
    for target in ("item", "group", "first", "pass"):
        root = tmp_path / target
        with pytest.raises(SystemExit, match="2"):
            cli.main(["disclose", "--target", target, "--out", str(root)])
        assert "invalid choice" in capsys.readouterr().err, "Scope-only control"
        assert (
            cli.main(["scope", "--target", target, "--out", str(root)]) == 0
        ), "Valid action"
        public = capsys.readouterr().out
        assert cli.main(["replay-side-effects", str(root)]) == 0, "Replay control"
        assert capsys.readouterr().out == public, "Recompute all counts"


def test_interrupted_seeded_scope(tmp_path, capsys, monkeypatch):
    root = tmp_path / "partial"
    fresh = tmp_path / "fresh"
    args = ["scope", "--target", "seeded", "--max-requests", "32", "--out"]
    assert cli.main([*args, str(fresh)]) == 0, "Uninterrupted reference"
    public = capsys.readouterr().out
    scripted = side_effects.scripted
    original = scripted("seeded")
    prompts = []

    def interrupt(prompt):
        if len(prompts) == 11:
            raise KeyboardInterrupt
        prompts.append(prompt)
        return original(prompt)

    with monkeypatch.context() as patch:
        patch.setattr(
            side_effects,
            "scripted",
            lambda target: interrupt if target == "seeded" else scripted(target),
        )
        with pytest.raises(KeyboardInterrupt):
            cli.main([*args, str(root)])
    path = root / "journal.jsonl"
    prefix = path.read_bytes()
    assert len(prefix.splitlines()) == 11, "Only completed actions are durable"
    assert not (root / "aggregate.json").exists(), "Do not publish partial scores"
    resume = [*args, str(root), "--resume"]
    first, rest = prefix.split(b"\n", 1)
    altered = {**json.loads(first), "output": "PASS"}
    path.write_bytes(json.dumps(altered).encode() + b"\n" + rest)
    with pytest.raises(SystemExit, match="2"):
        cli.main(resume)
    assert len(path.read_bytes().splitlines()) == 11, "Fail before appending"
    path.write_bytes(prefix)
    assert cli.main(resume) == 0, "Resume within the original request limit"
    assert capsys.readouterr().out == public, "Same aggregate after interruption"
    for name in ("journal.jsonl", "transcript.json", "aggregate.json"):
        assert (root / name).read_bytes() == (fresh / name).read_bytes(), name


def test_scope_replay_binds_local_settings(tmp_path, capsys, monkeypatch):
    root = tmp_path / "private"
    settings = {
        "name": "mock",
        "files_sha256": {"config.json": "a" * 64, "mock.safetensors": "b" * 64},
        "device": "cpu",
        "max_new_tokens": 12,
        "decoding": "greedy",
        "torch": "mock",
        "transformers": "mock",
    }
    monkeypatch.setattr(cli, "_local_settings", lambda _: settings)
    monkeypatch.setattr(
        sessions, "_local_decider", lambda _: lambda prompt: "private invalid text"
    )
    assert (
        cli.main(["scope", "--target", "local", "--out", str(root)]) == 1
    ), "Invalid coverage"
    result = capsys.readouterr().out
    assert "private invalid text" not in result, "Only publish aggregate counts"
    monkeypatch.setattr(sessions, "_local_decider", pytest.fail)
    replay = ["replay-side-effects", str(root)]
    assert cli.main(replay) == 1, "Replay never needs the local adapter"
    assert capsys.readouterr().out == result, "Same invalid counts"
    path = root / "manifest.json"
    manifest = json.loads(path.read_text("utf-8"))
    manifest["model"]["files_sha256"]["mock.safetensors"] = "c" * 64
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(SystemExit, match="2"):
        cli.main(replay)
    assert not capsys.readouterr().out, "Reject altered settings before publication"
