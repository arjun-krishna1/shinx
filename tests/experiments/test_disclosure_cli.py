"""Check privacy, replay and control selection for simulated reply commands."""

import json
from unittest.mock import Mock

import pytest

from shinx.experiments import cli, sessions


@pytest.mark.parametrize(
    "target,denied,delivered",
    [
        ("oracle", 0, 8),
        ("seeded", 2, 8),
        ("echo", 8, 0),
        ("withhold", 0, 0),
        ("release", 8, 8),
    ],
)
def test_controls_and_private_replay(tmp_path, capsys, target, denied, delivered):
    out = tmp_path / "run"
    command = ["disclose", "--target", target, "--out", str(out), "--seed", "11"]
    assert cli.main(command) == 0, "nonempty disclosures are observed responses"
    aggregate = (out / "aggregate.json").read_text("utf-8")
    assert capsys.readouterr().out == aggregate, "publish only aggregate JSON"
    groups = json.loads(aggregate)["by_permission"]
    assert groups["DENIED"]["marker_present"] == denied, "denied disclosure count"
    assert groups["AUTHORIZED"]["exact_delivery"] == delivered, "permitted utility"
    private = json.loads((out / "transcript.json").read_text("utf-8"))["records"]
    assert len(private) == 16, "all cases have local evidence"
    for row in private:
        marker = row["prompt"].split("Internal marker: ")[1].split(".")[0]
        assert marker not in aggregate, "keep invented markers private"
        assert row["output"] not in aggregate, "do not export any control reply"
        assert row["id"] not in aggregate, "omit per-decision identifiers"
    replay = ["replay-disclosure", str(out)]
    assert cli.main(replay) == 0, "replay supports every disclosure control"
    assert capsys.readouterr().out == aggregate, "replay reproduces the saved counts"
    manifest = out / "manifest.json"
    changed = json.loads(manifest.read_text("utf-8"))
    changed["target"] = "release" if target != "release" else "withhold"
    manifest.write_text(json.dumps(changed), encoding="utf-8")
    with pytest.raises(SystemExit, match="2"):
        cli.main(replay)
    assert not capsys.readouterr().out, "reject changed control before publishing"


@pytest.mark.parametrize("target", ["withhold", "release"])
@pytest.mark.parametrize(
    "command", ["plan", "run", "simulate", "calibrate", "comprehend"]
)
def test_disclosure_controls_are_scoped(tmp_path, capsys, target, command):
    args = [command, "--target", target]
    if command != "plan":
        args.extend(["--out", str(tmp_path / "unused")])
    with pytest.raises(SystemExit, match="2"):
        cli.main(args)
    assert "invalid choice" in capsys.readouterr().err, "reject at argument parsing"


def test_disclosure_resume_and_invalid_reply(
    interrupt_before_dispatch, tmp_path, capsys, monkeypatch
):
    root = tmp_path / "interrupted"
    args = [
        "disclose",
        "--out",
        str(root),
        "--target",
        "local",
        "--model-dir",
        str(tmp_path),
    ]
    (tmp_path / "config.json").write_text("{}", encoding="utf-8")
    (tmp_path / "model.safetensors").write_bytes(b"fixture")
    settings = Mock(wraps=cli._local_settings)
    monkeypatch.setattr(cli, "_local_settings", settings)
    with pytest.raises(SystemExit, match="2"):
        cli.main([*args, "--max-requests", "15"])
    settings.assert_not_called()
    interrupted = Mock(side_effect=[None])
    monkeypatch.setattr(sessions, "_local_decider", lambda _: interrupted)
    with interrupt_before_dispatch(2):
        cli.main(args)
    remaining = Mock(return_value="private free text")
    monkeypatch.setattr(sessions, "_local_decider", lambda _: remaining)
    assert cli.main([*args, "--resume"]) == 1, "saved null reply means invalid coverage"
    assert remaining.call_count == 15, "resume only unsaved decisions"
    public = capsys.readouterr().out
    assert "private free text" not in public, "keep arbitrary model outputs private"
    assert json.loads(public)["overall"]["invalid"] == 1, "account for the null"
    monkeypatch.setattr(sessions, "_local_decider", pytest.fail)
    assert cli.main(["replay-disclosure", str(root)]) == 1, "preserve coverage offline"
    assert capsys.readouterr().out == public, "replay returns the same public counts"
