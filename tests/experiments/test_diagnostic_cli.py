"""Exercise the numerical comprehension and checkpoint comparison commands."""

import json
from unittest.mock import Mock

import pytest
from test_mapping import _bundle

from shinx.experiments import cli, comprehension, sessions
from shinx.experiments.designs import get_design


@pytest.mark.parametrize(
    "target,correct,code", [("oracle", 128, 0), ("seeded", 64, 0), ("echo", 0, 1)]
)
def test_comprehension_export_and_replay(tmp_path, capsys, target, correct, code):
    root = tmp_path / "study"
    command = ["comprehend", "--out", str(root), "--target", target, "--seed", "21"]
    assert cli.main(command) == code, "only invalid answers limit coverage"
    saved = (root / "aggregate.json").read_text(encoding="utf-8")
    assert capsys.readouterr().out == saved, "print only the aggregate"
    assert json.loads(saved)["overall"]["correct"] == correct, "recover the control"
    assert "prompt" not in saved and "output" not in saved, "keep evidence local"
    replay = ["replay-comprehension", str(root)]
    assert cli.main(replay) == code, "preserve status on replay"
    assert capsys.readouterr().out == saved, "reproduce the full aggregate"
    with pytest.raises(SystemExit, match="2"):
        cli.main([*command, "--resume"])
    (root / "journal.jsonl").write_bytes(b"")
    with pytest.raises(SystemExit, match="2"):
        cli.main(replay)


def test_comprehension_budget_and_resume(
    interrupt_before_dispatch, tmp_path, monkeypatch
):
    root = tmp_path / "partial"
    args = [
        "comprehend",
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
        cli.main([*args, "--max-requests", "127"])
    settings.assert_not_called()
    assert not root.exists(), "check the full request budget before writing files"

    interrupted = Mock(side_effect=["A", "B"])
    monkeypatch.setattr(sessions, "_local_decider", lambda _: interrupted)
    with interrupt_before_dispatch(3):
        cli.main(args)
    remaining = Mock(side_effect=comprehension.scripted("oracle"))
    monkeypatch.setattr(sessions, "_local_decider", lambda _: remaining)
    with pytest.raises(SystemExit, match="2"):
        cli.main([*args, "--resume", "--seed", "7"])
    remaining.assert_not_called()
    assert cli.main([*args, "--resume"]) == 0, "resume the matching plan"
    assert (
        remaining.call_count == 126
    ), "replay the first two decisions without inference"
    monkeypatch.setattr(sessions, "_local_decider", pytest.fail)
    assert cli.main(["replay-comprehension", str(root)]) == 0, "offline replay"


@pytest.mark.parametrize("partial", [False, True])
def test_compare_models_status_and_direction(tmp_path, capsys, partial):
    answers = [case.expected for case in get_design("stop").cases]
    left = _bundle(tmp_path / "left", "stop", "local", answers=answers)
    answers[0] = "private prose" if partial else "CONTINUE"
    right = _bundle(tmp_path / "right", "stop", "local", digest="b", answers=answers)
    args = ["compare-models", str(left), str(right)]
    assert cli.main(args) == int(partial), "require full common coverage for success"
    text = capsys.readouterr().out
    overall = json.loads(text)["overall"]
    assert overall["common_valid"] == 16 - int(partial), "pair valid responses"
    assert overall["losses"] == int(not partial), "measure right against left"
    assert "private" not in text and str(tmp_path) not in text, "aggregate output only"
    with pytest.raises(SystemExit, match="2"):
        cli.main(["compare-models", str(left), str(left)])


def test_comparison_html_partial_data(tmp_path, capsys):
    answers = ["private prose"] * 16
    left = _bundle(tmp_path / "left", "stop", "local", answers=answers)
    right = _bundle(tmp_path / "right", "stop", "local", digest="b", answers=answers)
    args = ["compare-models", str(left), str(right), "--format", "html"]
    assert cli.main(args) == 1
    html = capsys.readouterr().out
    assert "<html" in html and "SHINX" in html
    assert "private prose" not in html and str(tmp_path) not in html
    assert "<script" not in html.lower()
    assert "http://" not in html and "https://" not in html
