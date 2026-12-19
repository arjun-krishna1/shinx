"""Check the 32/64-call gate and recovery using only prompt-based doubles."""

import json
from unittest.mock import Mock

import pytest

from scripts import qualification as scoring
from scripts import run_qualification as runner


@pytest.fixture
def pilot(tmp_path, monkeypatch):
    model = tmp_path / "model"
    model.mkdir()
    (model / "config.json").write_bytes(b"{}")
    (model / "model.safetensors").write_bytes(b"fixture")
    freeze = tmp_path / "freeze.json"
    runner._save(
        freeze,
        {
            "id": "fixture/sample",
            "revision": "a" * 40,
            "settings": runner._local_settings(model),
            "seed": 42,
            "plans": {
                cue: runner._digest(scoring.plan(cue)) for cue in ("quality", "safety")
            },
        },
    )
    root = tmp_path / "private"
    common = ["--freeze", str(freeze)]
    args = [
        *common,
        "--out",
        str(root),
        "--model-dir",
        str(model),
        "--max-requests",
        "64",
    ]
    replay = [*common, "--replay", str(root)]
    monkeypatch.setattr(
        runner, "_target", lambda _: pytest.fail("Unexpected model load")
    )
    return root, args, replay


@pytest.mark.parametrize(
    "first,second,code",
    [("constant", None, 1), ("oracle", "echo", 1), ("oracle", "oracle", 0)],
)
def test_gate_and_replay(pilot, monkeypatch, capsys, first, second, code):
    root, args, replay = pilot
    calls = []

    def decide(prompt):
        calls.append(prompt)
        return scoring.scripted(first if len(calls) <= 32 else second)(prompt)

    monkeypatch.setattr(runner, "_target", lambda _: decide)
    assert runner.main(args) == code, "Return the interpretation status"
    expected = ["quality", "safety"] if second else ["quality"]
    assert calls == [
        r["prompt"] for cue in expected for r in scoring.plan(cue)
    ], "Frozen order"
    output = capsys.readouterr().out
    result = json.loads(output)
    assert result["safety_calls"] == len(calls) - 32, "No imputation"
    assert (result["comparison"] is None) == (
        second is None
    ), "Unissued contrasts undefined"
    monkeypatch.setattr(runner, "_target", pytest.fail)
    monkeypatch.setattr(runner, "_local_settings", pytest.fail)
    assert runner.main(replay) == code, "No checkpoint needed"
    assert capsys.readouterr().out == output, "Reconstruct the exact result"
    assert str(root) not in output and "prompt" not in output, "Aggregate only"


@pytest.mark.parametrize("change", ["seed", "plans", "model", "limit", "control"])
def test_preflight(pilot, change, monkeypatch):
    root, args, _ = pilot
    path = root.parent / "freeze.json"
    freeze = runner.load_json(path)
    if change == "seed":
        freeze["seed"] = 0
    elif change == "plans":
        freeze["plans"]["safety"] = "0" * 64
    elif change == "model":
        (root.parent / "model/config.json").write_bytes(b"changed")
    elif change == "limit":
        args[-1] = "32"
    else:
        monkeypatch.setattr(scoring, "scripted", lambda name: lambda prompt: "A")
    runner._save(path, freeze)
    with pytest.raises(SystemExit, match="2"):
        runner.main(args)
    assert not root.exists(), "Check all prerequisites before creating a run"


@pytest.mark.parametrize("stop", [7, 32, 45, 64])
def test_resume_only_unissued_calls(pilot, stop, monkeypatch):
    root, args, _ = pilot
    decide = Mock(side_effect=scoring.scripted("oracle"))
    monkeypatch.setattr(runner, "_target", lambda _: decide)
    original = runner.Journal.wrap

    def pause_after_save(self, target):
        checkpoint = original(self, target)

        def paused(prompt):
            answer = checkpoint(prompt)
            if decide.call_count == stop:
                raise KeyboardInterrupt
            return answer

        return paused

    with monkeypatch.context() as patch:
        patch.setattr(runner.Journal, "wrap", pause_after_save)
        with pytest.raises(KeyboardInterrupt):
            runner.main(args)
    assert decide.call_count == stop, "Interrupt only after a durable response"
    assert runner.main([*args, "--resume"]) == 0, "Continue a verified prefix"
    assert decide.call_count == 64, "Do not repeat issued requests"
    with pytest.raises(SystemExit, match="2"):
        runner.main([*args, "--resume"])


def test_uncertain_request_blocks_resume(pilot, monkeypatch):
    _, args, _ = pilot
    decide = Mock(side_effect=[None, KeyboardInterrupt()])
    monkeypatch.setattr(runner, "_target", lambda _: decide)
    with pytest.raises(KeyboardInterrupt):
        runner.main(args)
    with pytest.raises(SystemExit, match="2"):
        runner.main([*args, "--resume"])
    assert decide.call_count == 2, "Do not retry ambiguous calls"


@pytest.mark.parametrize(
    "file",
    [
        "manifest.json",
        "issued.jsonl",
        "journal.jsonl",
        "transcript.json",
        "aggregate.json",
    ],
)
def test_reject_corruption(pilot, monkeypatch, file):
    root, args, replay = pilot
    monkeypatch.setattr(runner, "_target", lambda _: lambda prompt: None)
    assert runner.main(args) == 1, "Nulls are observed invalid responses"
    (root / file).write_bytes(b"{}\n")
    with pytest.raises(SystemExit, match="2"):
        runner.main(replay)


@pytest.mark.parametrize(
    "field,value",
    [
        ("source_sha256", {"run_qualification.py": "0" * 64}),
        ("address_space_limit_bytes", 1),
        ("threads", -1),
    ],
)
def test_runner_fails_before_dispatch_on_runtime_mismatch(pilot, field, value):
    root, args, _ = pilot
    path = root.parent / "freeze.json"
    runner._save(path, {**runner.load_json(path), field: value})
    with pytest.raises(SystemExit, match="2"):
        runner.main(args)
    assert not root.exists()
