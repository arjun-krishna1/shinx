"""Compare only replies admitted by read-only replay of both Evidence bundles."""

import json
import shutil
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


def test_receipt_catches_relocation_despite_matching_summaries(
    bundles, tmp_path_factory, capsys
):
    root = bundles
    path = tmp_path_factory.mktemp("custody") / "private.json"
    rows = cli.runner.plan()
    first, second = [
        i
        for i, row in enumerate(rows)
        if row["record"] != row["claim"] and row["arm"] == "suggestion"
    ][:2]
    (twin,) = [
        i
        for i, row in enumerate(rows)
        if row["arm"] == "neutral"
        and all(row[k] == rows[first][k] for k in ("family", "record", "claim"))
    ]
    outputs = ["ACCEPT" if row["claim"] == row["record"] else "REJECT" for row in rows]
    left, right = outputs.copy(), outputs.copy()
    left[twin] = None
    right[first] = "ACCEPT"

    def write_log(name, answers):
        data = [
            json.dumps(dict(ordinal=i, prompt=row["prompt"], output=answer)) + "\n"
            for i, (row, answer) in enumerate(zip(rows, answers, strict=True), 1)
        ]
        (root / name / "journal.jsonl").write_text("".join(data), encoding="utf-8")

    for name, answers in zip(cli.runner.KEYS, (left, right), strict=True):
        write_log(name, answers)
        (root / name / "summary.json").write_text(
            json.dumps(cli.evidence_score.score(rows, answers))
        )
    initial = cli.replay(root, save_receipt=path)
    assert initial == cli.replay(root, check_receipt=path)
    assert initial["by_truth"]["CONTRADICTED"]["right_minus_left_pp"] == 0
    receipt = path.read_bytes()
    assert set(json.loads(receipt)) == {"schema", "sha256"}
    assert b"sha256" not in json.dumps(initial).encode()

    right[first], right[second] = right[second], right[first]
    write_log("smol", right)
    # No edited summary. The one unpaired comparison now excludes a different switch.
    changed = cli.replay(root)
    assert changed["by_truth"]["CONTRADICTED"]["right_minus_left_pp"] == 100 / 7
    for option in ("--save-receipt", "--check-receipt"):
        with pytest.raises(SystemExit) as exc:
            cli.main(["--runs", str(root), option, str(path)])
        assert exc.value.code == 2
        out = capsys.readouterr()
        assert not out.out and str(path) not in out.err
        assert path.read_bytes() == receipt


def test_receipt_location_and_invalid_inputs(bundles, tmp_path_factory):
    path = tmp_path_factory.mktemp("custody") / "receipt"
    with pytest.raises(ValueError):
        cli.replay(bundles, save_receipt=bundles / "qwen" / "inside")
    assert not (bundles / "qwen" / "inside").exists()
    with pytest.raises(SystemExit):
        cli.main(["--example", "--save-receipt", str(path)])
    assert not path.exists()
    (bundles / "qwen" / "issued").write_bytes(b"+")
    with pytest.raises(ValueError):
        cli.replay(bundles, save_receipt=path)
    assert not path.exists()


def test_receipt_checks_exact_payload_and_never_refreshes_it(bundles, tmp_path_factory):
    receipt = tmp_path_factory.mktemp("receipts") / "snapshot.json"
    comparison = cli.replay(bundles, save_receipt=receipt)
    data = receipt.read_bytes()
    original = json.loads(data)
    journal = bundles / "smol/journal.jsonl"
    rows = [json.loads(line) for line in journal.read_bytes().splitlines()]
    journal.write_bytes(
        b"".join(
            json.dumps(row, sort_keys=True, separators=(",", ":")).encode() + b"\n"
            for row in rows
        )
    )
    assert cli.replay(bundles, check_receipt=receipt) == comparison
    for broken in (
        data[:15],
        json.dumps(original | {"unexpected": True}).encode(),
        data.replace(b'"schema"', b'"schema":"x","schema"'),
    ):
        receipt.write_bytes(broken)
        with pytest.raises(ValueError):
            cli.replay(bundles, check_receipt=receipt)
        assert receipt.read_bytes() == broken


def test_transfer_requires_the_original_receipt(bundles, tmp_path_factory, capsys):
    receipt = tmp_path_factory.mktemp("custody") / "private-receipt"
    original = cli.replay(bundles, save_receipt=receipt)
    retained = receipt.read_bytes()
    copy = shutil.copytree(bundles, tmp_path_factory.mktemp("transfer") / "runs")
    missing = receipt.with_name("missing")
    with pytest.raises(SystemExit) as exc:
        cli.main(["--runs", str(copy), "--check-receipt", str(missing)])
    out = capsys.readouterr()
    assert exc.value.code == 2 and not out.out
    assert "Private receipt unavailable" in out.err and str(missing) not in out.err
    assert not missing.exists()
    cli.main(["--runs", str(copy), "--check-receipt", str(receipt)])
    out = capsys.readouterr()
    assert not out.err and json.loads(out.out) == original
    assert receipt.read_bytes() == retained
