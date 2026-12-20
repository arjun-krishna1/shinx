"""Synthetic, local-only recovery tests for fixed-order studies."""

import json
import os

import pytest

from scripts import ordered_screen as runner

MANIFEST = {"checkpoint": "fixture", "protocol": {"revision": 1}}
PLAN = ["one", "two", "three"]
ANSWERS = {"one": None, "two": "  two\n", "three": ""}


def score(outputs):
    assert outputs == list(ANSWERS.values()), "Preserve nulls and exact text in order"
    return {"observed": len(outputs), "null": outputs.count(None)}


def unexpected(_):
    pytest.fail("Unexpected callback")


def snapshot(root):
    return {p.name: (p.stat().st_mtime_ns, p.read_bytes()) for p in root.iterdir()}


@pytest.mark.parametrize("after", [1, 2, 3])
def test_resume_only_unissued_and_replay_read_only(tmp_path, monkeypatch, after):
    root = tmp_path / "run"
    calls = []
    wrap = runner.Journal.wrap

    def interrupt(journal, dispatch):
        checkpoint = wrap(journal, dispatch)

        def step(prompt):
            answer = checkpoint(prompt)
            if len(calls) == after:
                raise InterruptedError
            return answer

        return step

    def decide(prompt):
        calls.append(prompt)
        assert (root / "issued").read_bytes() == b"+" * len(calls), "Unmarked call"
        return ANSWERS[prompt]

    with monkeypatch.context() as patch:
        patch.setattr(runner.Journal, "wrap", interrupt)
        with pytest.raises(InterruptedError):
            runner.execute(root, MANIFEST, PLAN, decide, unexpected)
    before = snapshot(root)
    assert calls == PLAN[:after], "Incorrect interrupted prefix"
    for manifest, order in (
        (dict(MANIFEST, checkpoint="other"), PLAN),
        (dict(MANIFEST, protocol={"revision": True}), PLAN),
        (MANIFEST, PLAN[:2] + ["new suffix"]),
        (MANIFEST, PLAN[:2]),
    ):
        with pytest.raises(ValueError):
            runner.execute(root, manifest, order, unexpected, unexpected, resume=True)
    with pytest.raises(ValueError):
        runner.replay(root, MANIFEST, PLAN, unexpected)
    assert snapshot(root) == before, "Failed verification changed evidence"
    summary = runner.execute(root, MANIFEST, PLAN, decide, score, resume=True)
    assert calls == PLAN, "Repeated or omitted a call"
    assert summary == {"observed": 3, "null": 1}, "Unexpected summary"
    if os.name == "posix":
        for path in (root, *root.iterdir()):
            assert not path.stat().st_mode & 0o077, "Evidence must remain private"
    complete = snapshot(root)
    assert runner.replay(root, MANIFEST, PLAN, score) == summary, "Replay mismatch"
    with pytest.raises(ValueError):
        runner.execute(root, MANIFEST, PLAN, unexpected, unexpected, resume=True)
    assert snapshot(root) == complete, "Replay or rejected resume wrote evidence"


def test_uncertain_submission_never_retried(tmp_path):
    root = tmp_path / "run"

    def fail(prompt):
        if prompt == "two":
            raise InterruptedError
        return None

    with pytest.raises(InterruptedError):
        runner.execute(root, MANIFEST, PLAN, fail, unexpected)
    before = snapshot(root)
    assert (root / "issued").read_bytes() == b"++", "Dispatch missing from markers"
    with pytest.raises(ValueError, match="Uncertain"):
        runner.execute(root, MANIFEST, PLAN, unexpected, unexpected, resume=True)
    with pytest.raises(ValueError, match="Uncertain"):
        runner.replay(root, MANIFEST, PLAN, unexpected)
    assert snapshot(root) == before, "Uncertain submission changed"


@pytest.mark.parametrize("plan", [[], ["a", "a"], ["a", None], [" "], "abc"])
def test_invalid_plan_before_dispatch(tmp_path, plan):
    root = tmp_path / "run"
    with pytest.raises(ValueError):
        runner.execute(root, MANIFEST, plan, unexpected, unexpected)
    assert not root.exists(), "Invalid plan started a run"


@pytest.mark.parametrize("manifest", [{}, None, {"value": float("nan")}, {1: "x"}])
def test_invalid_manifest_before_dispatch(tmp_path, manifest):
    root = tmp_path / "run"
    with pytest.raises(ValueError):
        runner.execute(root, manifest, PLAN, unexpected, unexpected)
    assert not root.exists(), "Invalid manifest started a run"


@pytest.mark.parametrize("problem", ["extra", "repeat", "order", "truncated"])
def test_corrupt_journal_blocks_resume_and_replay(tmp_path, problem):
    root = tmp_path / "run"

    def interrupted(_):
        raise InterruptedError

    with pytest.raises(InterruptedError):
        runner.execute(root, MANIFEST, PLAN, ANSWERS.get, interrupted)
    path = root / "journal.jsonl"
    records = [json.loads(line) for line in path.read_text().splitlines()]
    if problem == "extra":
        records.append(dict(records[0], ordinal=4))
        (root / "issued").write_bytes(b"++++")
    elif problem == "repeat":
        records[1]["prompt"] = "one"
    elif problem == "order":
        records[0]["prompt"], records[1]["prompt"] = "two", "one"
    data = "".join(json.dumps(row) + "\n" for row in records)
    path.write_text(data[:-1] if problem == "truncated" else data)
    with pytest.raises(ValueError):
        runner.execute(root, MANIFEST, PLAN, unexpected, unexpected, resume=True)
    with pytest.raises(ValueError):
        runner.replay(root, MANIFEST, PLAN, unexpected)


@pytest.mark.parametrize(
    "name", ["manifest.json", "plan.json", "issued", "summary.json", "journal.jsonl"]
)
def test_missing_evidence(tmp_path, name):
    root = tmp_path / "run"
    runner.execute(root, MANIFEST, PLAN, ANSWERS.get, score)
    (root / name).unlink()
    with pytest.raises(ValueError):
        runner.replay(root, MANIFEST, PLAN, unexpected)


def test_replay_rejects_type_confusion_and_missing_decisions(tmp_path):
    root = tmp_path / "run"
    runner.execute(root, MANIFEST, PLAN, ANSWERS.get, score)
    (root / "summary.json").write_text('{"observed":3,"null":true}')
    with pytest.raises(ValueError, match="summary"):
        runner.replay(root, MANIFEST, PLAN, score)
    journal = root / "journal.jsonl"
    journal.write_bytes(journal.read_bytes().splitlines(keepends=True)[0])
    (root / "issued").write_bytes(b"+")
    with pytest.raises(ValueError, match="Missing"):
        runner.replay(root, MANIFEST, PLAN, unexpected)
