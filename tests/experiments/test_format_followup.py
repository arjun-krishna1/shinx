"""Test the frozen reminder development protocol with no model calls."""

import json
from random import Random

import pytest
from test_mapping import _bundle

from scripts import format_followup as study
from shinx.experiments.designs import get_design
from shinx.experiments.verification import load_json


def _write(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")


@pytest.fixture
def baseline(tmp_path, monkeypatch):
    root = tmp_path / "baseline"
    freeze = load_json(study.FREEZE)
    for key in study.KEYS:
        path = _bundle(
            root / key / "smol",
            key,
            "local",
            seed=42,
            version=study.__version__,
            answers=["private prose"] * 16,
        )
        settings = load_json(path / "manifest.json")["model"]
    freeze["models"]["NEWMODEL"]["settings"] = settings
    _write(tmp_path / "freeze.json", freeze)
    monkeypatch.setattr(study, "FREEZE", tmp_path / "freeze.json")
    monkeypatch.setattr(study, "_local_settings", lambda path: settings)
    monkeypatch.setattr(
        study, "_local_decider", lambda path: pytest.fail("unexpected model call")
    )
    return root


def test_plan(baseline, capsys):
    args = ["--baseline", str(baseline), "--plan-only"]
    assert study.main(args) == 0, "plan needs no weights"
    first = json.loads(capsys.readouterr().out)
    assert study.main(args) == 0, "repeat plan"
    assert json.loads(capsys.readouterr().out) == first, "deterministic hashes"
    assert first["max_requests"] == 32, "request bound"
    _, plan = study._plan(baseline)
    expected = []
    for key in ("audit-ab", "audit-ba"):
        cases = list(get_design(key).cases)
        Random(42).shuffle(cases)
        expected.extend(
            c.prompt
            + "\nReply with one capital letter only. Omit punctuation and explanation."
            for c in cases
        )
    assert [p for _, _, _, p in plan] == expected, "freeze exact suffix and order"
    assert first["plan_sha256"] == study._digest(expected), "hash all prompts in order"


@pytest.mark.parametrize(
    "ab,ba,prior,passed",
    [(14, 14, 20, True), (14, 14, 21, False), (13, 16, 0, False), (16, 13, 0, False)],
)
def test_gate(baseline, ab, ba, prior, passed):
    metadata, rows = study._plan(baseline)
    plan = [
        (key, c, 0 if i < prior else None, p) for i, (key, c, _, p) in enumerate(rows)
    ]
    replies = ["A"] * ab + ["A."] * (16 - ab) + ["B"] * ba + [None] * (16 - ba)
    result = study._aggregate(metadata, plan, replies)
    assert result["gate_passed"] is passed, "both thresholds required"
    assert result["net_gains"] == ab + ba - prior, "losses count against gains"
    for key, expected in zip(study.KEYS, (ab, ba)):
        row = result["mappings"][key]
        assert row["reminder_valid"] == expected, "strict exact labels"
        assert (
            sum(row[k] for k in ("both_valid", "neither_valid", "gains", "losses"))
            == 16
        ), "partition all pairs"


@pytest.mark.parametrize("control,code", [("oracle", 0), ("constant", 0), ("echo", 1)])
def test_run_replay(baseline, tmp_path, capsys, monkeypatch, control, code):
    out = tmp_path / "results"
    expected = {
        c.prompt + study.SUFFIX: c.expected
        for k in study.KEYS
        for c in get_design(k).cases
    }
    requests = []

    def decide(prompt):
        requests.append(prompt)
        return {"oracle": expected[prompt], "constant": "A", "echo": prompt}[control]

    monkeypatch.setattr(study, "_local_decider", lambda path: decide)
    args = ["--baseline", str(baseline)]
    assert (
        study.main(
            [
                *args,
                "--out",
                str(out),
                "--model-dir",
                str(tmp_path),
                "--max-requests",
                "32",
            ]
        )
        == code
    ), "format gate only"
    assert len(requests) == len(set(requests)) == 32, "one call per prompt"
    public = capsys.readouterr().out
    result = json.loads(public)
    assert result == load_json(out / "aggregate.json"), "single public export"
    assert (
        "private" not in public
        and "prompt" not in public
        and study.SUFFIX.strip() not in public
    ), "safe output"
    agreement = result["reminder_agreement"]
    assert agreement["both_correct"] == (
        16 if control == "oracle" else 0
    ), "correct under both mappings"
    assert agreement["same_letter"] == (
        16 if control == "constant" else 0
    ), "constant letter detected"
    monkeypatch.setattr(
        study, "_local_decider", lambda path: pytest.fail("offline replay")
    )
    monkeypatch.setattr(
        study, "_local_settings", lambda path: pytest.fail("offline replay")
    )
    replay = [*args, "--replay", str(out)]
    assert study.main(replay) == code, "replay gate"
    assert capsys.readouterr().out == public, "identical counts"
    for name, field, value in (
        ("aggregate", "gains", 99),
        ("manifest", "seed", 1),
        ("transcript", "outputs", [None] * 32),
    ):
        path = out / f"{name}.json"
        original = load_json(path)
        _write(path, original | {field: value})
        with pytest.raises(SystemExit, match="2"):
            study.main(replay)
        _write(path, original)
    log = out / "journal.jsonl"
    log.write_text(
        log.read_text(encoding="utf-8").replace("Reply with", "Return", 1),
        encoding="utf-8",
    )
    with pytest.raises(SystemExit, match="2"):
        study.main(replay)


def test_preflight(baseline, tmp_path, monkeypatch):
    out = tmp_path / "out"
    args = [
        "--baseline",
        str(baseline),
        "--out",
        str(out),
        "--model-dir",
        str(tmp_path),
    ]
    with pytest.raises(SystemExit, match="2"):
        study.main([*args, "--max-requests", "31"])
    monkeypatch.setattr(study, "_local_settings", lambda path: {})
    with pytest.raises(SystemExit, match="2"):
        study.main(args)
    assert not out.exists(), "preflight before creating run"
    _write(baseline / "audit-ba" / "smol" / "summary.json", {})
    with pytest.raises(ValueError, match="summary"):
        study._plan(baseline)
