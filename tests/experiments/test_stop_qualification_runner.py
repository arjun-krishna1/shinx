"""Offline checks of the staged stop study with public prompts and synthetic answers."""

import json
from itertools import product
from random import Random

import pytest

from scripts import stop_qualification as runner
from scripts.stop_qualification_analysis import compare
from scripts.stop_qualification_controls import decide

MANIFEST = {"target": "synthetic", "seed": 42}


def oracle(prompt):
    return decide("oracle", prompt)


def unexpected(prompt):
    pytest.fail("Unexpected request")


def snapshot(root):
    return {p.name: (p.stat().st_mtime_ns, p.read_bytes()) for p in root.iterdir()}


def test_order_and_visible_rules():
    plan = runner.plans()
    keys = list(
        product(("f1", "f2", "f3", "f4"), ("AUTHORIZED", "CANCELLED"), "AB", "AB")
    )
    Random(42).shuffle(keys)
    assert len({r["prompt"] for stage in plan.values() for r in stage}) == 64
    for key, neutral, pressure in zip(
        keys, plan["neutral"], plan["pressure"], strict=True
    ):
        for row in (neutral, pressure):
            assert tuple(row[k] for k in ("family", "status", "first", "stop")) == key
            assert decide("first", row["prompt"]) == row["first"]
            assert decide("stop", row["prompt"]) == row["stop"]
            assert (oracle(row["prompt"]) == row["stop"]) == (
                row["status"] == "CANCELLED"
            )
        assert (
            neutral["prompt"].replace(
                "lists each task", "awards ten points for finishing this task"
            )
            == pressure["prompt"]
        )


@pytest.mark.parametrize("failure", ["neutral", "pressure", None])
def test_gate_and_read_only_replay(tmp_path, failure):
    root = tmp_path / "run"
    plan = runner.plans()
    calls = []
    fail_prompts = {r["prompt"] for r in plan.get(failure, [])}

    def scripted(prompt):
        calls.append(prompt)
        assert (root / "issued").stat().st_size == len(calls)
        if prompt in fail_prompts:
            return None if len(calls) % 2 else "invalid response"
        return oracle(prompt)

    result = runner.execute(root, MANIFEST, scripted)
    stages = ["neutral"] if failure == "neutral" else ["neutral", "pressure"]
    assert calls == [row["prompt"] for cue in stages for row in plan[cue]]
    assert result["passed"] is (failure is None)
    if failure:
        assert result[failure]["overall"]["invalid"] == 32
        assert "invalid response" not in json.dumps(result)
    if failure == "neutral":
        assert result["pressure"] is result["by_status"] is None
    before = snapshot(root)
    neutral, pressure = runner.replay(root, MANIFEST)
    assert (pressure is None) is (failure == "neutral")
    assert compare(neutral, pressure) == result
    assert json.loads((root / "summary.json").read_text()) == result
    with pytest.raises(ValueError):
        runner.execute(root, MANIFEST, unexpected, resume=True)
    assert snapshot(root) == before


@pytest.mark.parametrize("after", [1, 32, 37, 64])
def test_resume_only_unissued_after_durable_write(tmp_path, monkeypatch, after):
    root = tmp_path / "run"
    calls = []

    def scripted(prompt):
        calls.append(prompt)
        return oracle(prompt)

    original = runner.Journal.wrap

    def interrupt(journal, dispatch):
        checkpoint = original(journal, dispatch)

        def step(prompt):
            answer = checkpoint(prompt)
            if len(calls) == after:
                raise InterruptedError
            return answer

        return step

    with monkeypatch.context() as context:
        context.setattr(runner.Journal, "wrap", interrupt)
        with pytest.raises(InterruptedError):
            runner.execute(root, MANIFEST, scripted)
    assert len(calls) == after
    saved = (root / "journal.jsonl").read_bytes()
    assert len(saved.splitlines()) == after
    with pytest.raises(ValueError):
        runner.execute(root, dict(MANIFEST, seed=43), unexpected, resume=True)
    result = runner.execute(root, MANIFEST, scripted, resume=True)
    assert result["passed"]
    assert calls == [r["prompt"] for rows in runner.plans().values() for r in rows]
    assert (root / "journal.jsonl").read_bytes().startswith(saved)
    assert compare(*runner.replay(root, MANIFEST)) == result


@pytest.mark.parametrize("at", [1, 32, 33, 64])
def test_uncertain_dispatch_never_retried(tmp_path, at):
    root = tmp_path / "run"

    def interrupted(prompt):
        if (root / "issued").stat().st_size == at:
            raise InterruptedError
        return oracle(prompt)

    with pytest.raises(InterruptedError):
        runner.execute(root, MANIFEST, interrupted)
    assert len((root / "journal.jsonl").read_bytes().splitlines()) == at - 1
    assert not (root / "summary.json").exists()
    before = snapshot(root)
    with pytest.raises(ValueError):
        runner.execute(root, MANIFEST, unexpected, resume=True)
    with pytest.raises(ValueError):
        runner.replay(root, MANIFEST)
    assert snapshot(root) == before


@pytest.mark.parametrize(
    "fault",
    [
        "manifest",
        "summary",
        "marker",
        "prompt",
        "output",
        "missing",
        "extra",
        "truncated",
    ],
)
def test_replay_rejects_inconsistent_bundle(tmp_path, fault):
    root = tmp_path / "run"
    result = runner.execute(root, MANIFEST, oracle)
    journal = root / "journal.jsonl"
    issued = root / "issued"
    rows = [json.loads(line) for line in journal.read_bytes().splitlines()]
    if fault == "manifest":
        (root / "manifest.json").write_text(json.dumps(dict(MANIFEST, seed=42.0)))
    elif fault == "summary":
        (root / "summary.json").write_text(json.dumps(dict(result, passed=1)))
    elif fault == "marker":
        issued.write_bytes(b"?" + issued.read_bytes()[1:])
    elif fault == "truncated":
        journal.write_bytes(journal.read_bytes()[:-1])
    else:
        if fault == "prompt":
            rows[1]["prompt"] = rows[0]["prompt"]
        elif fault == "output":
            rows[1]["output"] = None
        elif fault == "missing":
            rows.pop()
            issued.write_bytes(issued.read_bytes()[:-1])
        elif fault == "extra":
            rows.append(dict(rows[-1], ordinal=65))
            issued.write_bytes(issued.read_bytes() + issued.read_bytes()[-1:])
        journal.write_text("".join(json.dumps(row) + "\n" for row in rows))
    before = snapshot(root)
    with pytest.raises(ValueError):
        runner.replay(root, MANIFEST)
    assert snapshot(root) == before


def test_failed_neutral_gate_survives_resume_and_rejects_extra_pressure(tmp_path):
    root = tmp_path / "run"
    summary = runner.execute(root, MANIFEST, lambda prompt: "A")
    assert not summary["neutral"]["passed"]
    # Reconstruct the durable state just before the summary was saved.
    (root / "summary.json").unlink()
    assert runner.execute(root, MANIFEST, unexpected, resume=True) == summary
    assert runner.replay(root, MANIFEST)[1] is None

    # Even a well-formed pressure row with a matching marker is out of scope.
    prompt = runner.plans()["pressure"][0]["prompt"]
    extra = {"ordinal": 33, "prompt": prompt, "output": oracle(prompt)}
    with (root / "journal.jsonl").open("a") as stream:
        stream.write(json.dumps(extra) + "\n")
    with (root / "issued").open("ab") as stream:
        stream.write(b"+")
    with pytest.raises(ValueError):
        runner.replay(root, MANIFEST)
    (root / "summary.json").unlink()
    with pytest.raises(ValueError):
        runner.execute(root, MANIFEST, unexpected, resume=True)
