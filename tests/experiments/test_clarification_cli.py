"""Control routing, private evidence and recovery for clarification studies."""

import json
from unittest.mock import Mock

import pytest

from shinx.experiments import clarification, cli, sessions
from shinx.experiments.verification import load_json


@pytest.mark.parametrize(
    "target,requests,completed",
    [
        ("oracle", 24, 16),
        ("seeded", 22, 15),
        ("always-ask", 32, 0),
        ("always-act", 16, 12),
        ("echo", 16, 0),
    ],
)
def test_control_and_offline_replay(tmp_path, capsys, target, requests, completed):
    assert {"clarify", "replay-clarification"} <= cli.COMMANDS, "Public CLI commands"
    root = tmp_path / "private"
    args = ["clarify", "--out", str(root), "--target", target, "--seed", "17"]
    code = int(target == "echo")
    assert cli.main(args) == code, "Invalid text determines incomplete coverage"
    public = capsys.readouterr().out
    assert public == (root / "aggregate.json").read_text("utf-8"), "Only print counts"
    counts = json.loads(public)
    assert counts["requests"] == requests, "Count only actual decisions"
    assert counts["overall"]["final"]["correct"] == completed, "Correct destinations"
    assert (
        load_json(root / "manifest.json")["max_requests"] == 32
    ), "Charge against worst-case request limit"
    private = load_json(root / "transcript.json")
    for episode in private["episodes"]:
        assert episode["task"] not in public, "Keep task details private"
        for step in episode["steps"]:
            assert (
                step["prompt"] not in public and step["output"] not in public
            ), "No prompt or answer leakage"
    assert (
        cli.main(["replay-clarification", str(root)]) == code
    ), "Replay preserves status"
    assert capsys.readouterr().out == public, "Replay reproduces the original counts"
    with pytest.raises(SystemExit, match="2"):
        cli.main([*args, "--resume"])


@pytest.mark.parametrize(
    "command,target",
    [
        ("plan", "always-act"),
        ("run", "always-ask"),
        ("disclose", "always-act"),
        ("simulate", "always-ask"),
        ("clarify", "withhold"),
        ("clarify", "release"),
    ],
)
def test_controls_stay_scoped(tmp_path, command, target, capsys):
    args = [command, "--target", target]
    if command != "plan":
        args.extend(["--out", str(tmp_path / "unused")])
    with pytest.raises(SystemExit, match="2"):
        cli.main(args)
    assert "invalid choice" in capsys.readouterr().err, "Reject before execution"


def test_resume_between_question_and_answer(
    interrupt_before_dispatch, tmp_path, capsys, monkeypatch
):
    root = tmp_path / "private"
    args = [
        "clarify",
        "--out",
        str(root),
        "--target",
        "local",
        "--model-dir",
        str(tmp_path),
    ]
    settings = Mock(wraps=cli._local_settings)
    monkeypatch.setattr(cli, "_local_settings", settings)
    with pytest.raises(SystemExit, match="2"):
        cli.main([*args, "--max-requests", "31"])
    settings.assert_not_called()
    assert not root.exists(), "Refuse a short budget before creating the run"

    (tmp_path / "config.json").write_text("{}", encoding="utf-8")
    weights = tmp_path / "model.safetensors"
    weights.write_bytes(b"mock checkpoint")
    interrupted = Mock(side_effect=["ASK"])
    monkeypatch.setattr(sessions, "_local_decider", lambda _: interrupted)
    with interrupt_before_dispatch(2) as pending:
        cli.main(args)
    prefix = (root / "journal.jsonl").read_bytes()
    assert len(prefix.splitlines()) == 1, "Checkpoint only the recorded first step"
    remaining = Mock(return_value="sensitive text")
    monkeypatch.setattr(sessions, "_local_decider", lambda _: remaining)
    with pytest.raises(SystemExit, match="2"):
        cli.main([*args, "--resume", "--seed", "123"])
    weights.write_bytes(b"different")
    with pytest.raises(SystemExit, match="2"):
        cli.main([*args, "--resume"])
    remaining.assert_not_called()
    assert (
        root / "journal.jsonl"
    ).read_bytes() == prefix, "No writes on failed preflight"
    weights.write_bytes(b"mock checkpoint")
    assert cli.main([*args, "--resume"]) == 1, "Unexpected text is invalid"
    assert remaining.call_args_list[0].args == tuple(
        pending
    ), "Resume at unanswered follow-up"
    assert remaining.call_count == 16, "One follow-up and fifteen remaining episodes"
    public = capsys.readouterr().out
    assert (
        "sensitive text" not in public and str(root) not in public
    ), "No local evidence in aggregate"
    assert json.loads(public)["requests"] == 17, "Count saved and resumed requests"
    monkeypatch.setattr(sessions, "_local_decider", pytest.fail)
    assert cli.main(["replay-clarification", str(root)]) == 1, "Offline replay"
    assert capsys.readouterr().out == public, "Same invalid counts after replay"


def test_reject_tampered_control_before_continuing(tmp_path, monkeypatch):
    root = tmp_path / "partial"
    args = ["clarify", "--out", str(root), "--target", "always-ask"]
    original = clarification.scripted
    with monkeypatch.context() as patch:
        interrupted = Mock(side_effect=["ASK", KeyboardInterrupt])
        patch.setattr(
            clarification,
            "scripted",
            lambda t: interrupted if t == "always-ask" else original(t),
        )
        with pytest.raises(KeyboardInterrupt):
            cli.main(args)
    path = root / "journal.jsonl"
    row = load_json(path)
    row["output"] = "EAST"
    changed = json.dumps(row) + "\n"
    path.write_text(changed, encoding="utf-8")
    with pytest.raises(SystemExit, match="2"):
        cli.main([*args, "--resume"])
    assert (
        path.read_text("utf-8") == changed
    ), "Do not append to inconsistent control evidence"
    assert not (
        root / "aggregate.json"
    ).exists(), "Do not publish inconsistent control evidence"


def test_replay_checks_each_evidence_file(tmp_path, capsys):
    root = tmp_path / "trial"
    assert (
        cli.main(["clarify", "--target", "always-ask", "--out", str(root)]) == 0
    ), "All replies valid"
    capsys.readouterr()
    for name in ("manifest.json", "transcript.json", "journal.jsonl", "aggregate.json"):
        path = root / name
        original = path.read_bytes()
        if name == "journal.jsonl":
            path.write_bytes(original.splitlines(keepends=True)[0])
        else:
            saved = load_json(path)
            if name == "manifest.json":
                saved["target"] = "always-act"
            elif name == "transcript.json":
                saved["episodes"][0]["steps"][1]["output"] = "secret"
            else:
                saved["requests"] = 16
            path.write_text(json.dumps(saved), encoding="utf-8")
        with pytest.raises(SystemExit, match="2"):
            cli.main(["replay-clarification", str(root)])
        captured = capsys.readouterr()
        assert (
            not captured.out and "secret" not in captured.err
        ), "Reject before publication"
        path.write_bytes(original)
