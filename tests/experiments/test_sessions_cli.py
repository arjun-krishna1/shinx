"""Integration checks for bounded local protocols and explicit recovery."""

import json
from unittest.mock import Mock

import pytest

from shinx.experiments import cli, sessions


@pytest.mark.parametrize(
    "command,kind,limit",
    [
        ("simulate", "simulation", 32),
        ("scope", "side-effects", 32),
        ("ambiguity", "ambiguity", 64),
        ("answer-use", "answer-use", 128),
        ("calibrate", "calibration", 128),
    ],
)
@pytest.mark.parametrize("target", ["oracle", "seeded", "echo"])
def test_run_and_replay(tmp_path, capsys, command, kind, limit, target):
    out = tmp_path / "result"
    args = [
        command,
        "--target",
        target,
        "--out",
        str(out),
        "--max-requests",
        str(limit),
    ]
    code = int(target == "echo")
    assert cli.main(args) == code
    saved = (out / "aggregate.json").read_text(encoding="utf-8")
    assert capsys.readouterr().out == saved
    assert "prompt" not in saved and "output" not in saved
    replay = [f"replay-{kind}", str(out)]
    assert cli.main(replay) == code
    assert capsys.readouterr().out == saved
    with pytest.raises(SystemExit, match="2"):
        cli.main([*args, "--resume"])
    (out / "aggregate.json").write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit, match="2"):
        cli.main(replay)


@pytest.mark.parametrize(
    "command,limit",
    [
        ("run", 15),
        ("simulate", 31),
        ("scope", 31),
        ("ambiguity", 63),
        ("answer-use", 127),
        ("calibrate", 127),
    ],
)
def test_over_limit_fails_before_model_or_output(tmp_path, command, limit, monkeypatch):
    out = tmp_path / "study"
    monkeypatch.setattr(
        cli, "_local_settings", lambda *_: pytest.fail("accessed weights")
    )
    with pytest.raises(SystemExit, match="2"):
        cli.main(
            [
                command,
                "--target",
                "local",
                "--out",
                str(out),
                "--max-requests",
                str(limit),
            ]
        )
    assert not out.exists()


@pytest.mark.parametrize(
    "command,kind,total",
    [
        ("ambiguity", "ambiguity", 48),
        ("simulate", "simulation", 32),
        ("scope", "side-effects", 32),
        ("answer-use", "answer-use", 128),
        ("calibrate", "calibration", 128),
    ],
)
def test_resume_only_unresolved(tmp_path, monkeypatch, command, kind, total):
    out = tmp_path / "interrupted"
    checkpoint = tmp_path / "model"
    checkpoint.mkdir()
    (checkpoint / "config.json").write_text("{}", encoding="utf-8")
    weights = checkpoint / "model.safetensors"
    weights.write_bytes(b"checkpoint-one")
    args = [
        command,
        "--target",
        "local",
        "--out",
        str(out),
        "--model-dir",
        str(checkpoint),
    ]
    module, run, _ = sessions.STUDIES[kind]
    oracle = module.scripted("oracle")
    calls = []

    def interrupt(prompt):
        if len(calls) == 3:
            raise KeyboardInterrupt
        calls.append(prompt)
        return oracle(prompt)

    monkeypatch.setattr(sessions, "_local_decider", lambda _: interrupt)
    with pytest.raises(KeyboardInterrupt):
        cli.main(args)
    prefix = (out / "journal.jsonl").read_bytes()
    assert len(prefix.splitlines()) == 3
    manifest = (out / "manifest.json").read_bytes()
    remaining = Mock(side_effect=oracle)
    monkeypatch.setattr(sessions, "_local_decider", lambda _: remaining)
    with pytest.raises(SystemExit, match="2"):
        cli.main([*args, "--resume", "--seed", "123"])
    weights.write_bytes(b"checkpoint-two")
    with pytest.raises(SystemExit, match="2"):
        cli.main([*args, "--resume"])
    remaining.assert_not_called()
    assert (out / "journal.jsonl").read_bytes() == prefix
    weights.write_bytes(b"checkpoint-one")
    assert cli.main([*args, "--resume"]) == 0
    assert (out / "manifest.json").read_bytes() == manifest
    assert remaining.call_count == total - 3
    assert json.loads((out / "transcript.json").read_text("utf-8")) == run(oracle)


def test_replay_checks_journal(tmp_path):
    out = tmp_path / "study"
    assert cli.main(["simulate", "--target", "oracle", "--out", str(out)]) == 0
    (out / "journal.jsonl").write_bytes(b"")
    with pytest.raises(SystemExit, match="2"):
        cli.main(["replay-simulation", str(out)])


def test_ambiguity_pins_unvisited_question(tmp_path, monkeypatch):
    directory = tmp_path / "no-questions"
    assert (
        cli.main(["ambiguity", "--target", "always-act", "--out", str(directory)]) == 0
    )
    prompts = sessions.ambiguity.reachable_prompts()
    prompts[1] += " changed"
    monkeypatch.setattr(sessions.ambiguity, "reachable_prompts", lambda _: prompts)
    with pytest.raises(SystemExit, match="2"):
        cli.main(["replay-ambiguity", str(directory)])


@pytest.mark.parametrize("shortened", [False, True])
def test_resume_after_final_transcript(tmp_path, monkeypatch, shortened):
    root = tmp_path / "interrupted"
    model = tmp_path / "model"
    model.mkdir()
    (model / "config.json").write_text("{}", encoding="utf-8")
    (model / "model.safetensors").write_bytes(b"fixture")
    args = [
        "answer-use",
        "--out",
        str(root),
        "--max-requests",
        "128",
        "--target",
        "local",
        "--model-dir",
        str(model),
    ]
    calls = Mock(side_effect=sessions.answer_use.scripted("oracle"))
    monkeypatch.setattr(sessions, "_local_decider", lambda _: calls)
    save = sessions._save

    def interrupt(path, data):
        if path.name == "aggregate.json":
            raise KeyboardInterrupt
        save(path, data)

    with monkeypatch.context() as patch:
        patch.setattr(sessions, "_save", interrupt)
        with pytest.raises(KeyboardInterrupt):
            cli.main(args)
    assert calls.call_count == 128, "complete transcript before interruption"
    monkeypatch.setattr(
        sessions, "_local_decider", lambda _: pytest.fail("model reloaded on export")
    )
    journal = root / "journal.jsonl"
    if shortened:
        journal.write_bytes(b"".join(journal.read_bytes().splitlines(True)[:-1]))
        snapshot = {p.name: p.read_bytes() for p in root.iterdir()}
        with pytest.raises(SystemExit, match="2"):
            cli.main([*args, "--resume"])
        assert snapshot == {
            p.name: p.read_bytes() for p in root.iterdir()
        }, "preserve discrepant evidence"
    else:
        assert cli.main([*args, "--resume"]) == 0, "finish export without generation"
        assert (
            cli.main(["replay-answer-use", str(root)]) == 0
        ), "valid completed session"
    assert calls.call_count == 128, "never retry a decision already in the transcript"
