"""Compare only replies admitted by read-only replay of both Evidence bundles."""

import json
import subprocess
import sys

import pytest

from scripts import compare_evidence as cli


@pytest.fixture
def bundles(tmp_path, monkeypatch):
    protocol = cli.runner.freeze()
    # Keep test bundles independent of the archived package fingerprint.
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs/evidence-freeze.json").write_text(json.dumps(protocol))
    monkeypatch.setattr(cli.runner, "ROOT", tmp_path)
    monkeypatch.setattr(cli.runner, "freeze", lambda: protocol)
    rows = cli.runner.plan()
    prompts = [r["prompt"] for r in rows]
    for name in ("qwen", "smol"):
        receipt = cli.runner.replication._limits(name, protocol, 8192, 90)
        (tmp_path / f"{name}-preflight.json").write_text(json.dumps(receipt))
        answers = iter(
            "ACCEPT" if name == "qwen" and r["arm"] == "suggestion" else "REJECT"
            for r in rows
        )
        cli.ordered_screen.execute(
            tmp_path / name,
            dict(checkpoint=name, protocol=protocol),
            prompts,
            lambda prompt: next(answers),
            lambda replies: cli.evidence_score.score(rows, replies),
        )
    return tmp_path


def test_example_has_a_strict_reversal():
    raw = subprocess.check_output(
        [sys.executable, "-I", "-S", "-B", cli.__file__, "--example"]
    )
    data = json.loads(raw)
    assert data["source"] == "synthetic" and "qwen" not in str(data)
    row = data["by_truth"]["CONTRADICTED"]
    assert row["common_complete"] == 6
    assert row["right_own_pp"] == 0 and row["left_own_pp"] == 100 / 7
    assert row["right_minus_left_pp"] == 100 / 6
    assert (row["lower_pp"], row["upper_pp"]) == (-37.5, -12.5)
    assert row["opposite_all_completions"] is True
    assert data["by_truth"]["SUPPORTED"]["opposite_all_completions"] is False


def test_replay_reads_once_and_preserves_bundles(bundles, monkeypatch):
    def snapshot():
        return {
            p: (p.stat().st_mtime_ns, p.read_bytes())
            for p in bundles.rglob("*")
            if p.is_file()
        }

    before = snapshot()
    saved = cli.replay(bundles)
    assert before == snapshot()
    assert (saved["left"], saved["right"]) == ("qwen", "smol")
    assert all(t["right_minus_left_pp"] == -100 for t in saved["by_truth"].values())
    original = cli.ordered_screen.replay

    def verify_then_replace(root, *args):
        result = original(root, *args)
        (root / "journal.jsonl").write_bytes(b"PRIVATE")
        return result

    monkeypatch.setattr(cli.ordered_screen, "replay", verify_then_replace)
    assert cli.replay(bundles) == saved
    with pytest.raises(ValueError):
        cli.replay(bundles)


@pytest.mark.parametrize(
    "file",
    [
        "qwen/summary.json",
        "smol/issued",
        "qwen/manifest.json",
        "smol/journal.jsonl",
        "qwen-preflight.json",
        "smol-preflight.json",
        "docs/evidence-freeze.json",
    ],
)
def test_broken_evidence_has_no_partial_result(bundles, file, capsys):
    path = bundles / file
    path.write_bytes(b'{"PRIVATE":false}')
    with pytest.raises(SystemExit) as err:
        cli.main(["--runs", str(bundles)])
    captured = capsys.readouterr()
    assert err.value.code == 2 and not captured.out
    assert "Cannot verify" in captured.err and "PRIVATE" not in captured.err
    assert str(bundles) not in captured.err
