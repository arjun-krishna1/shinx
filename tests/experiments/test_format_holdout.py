"""Exercise the private-plan runner with generated inputs only."""

import json
from hashlib import sha256
from itertools import product

import pytest

from scripts import format_holdout as study
from shinx.experiments.verification import load_json


@pytest.fixture
def ready(tmp_path, monkeypatch):
    rows = [
        {
            "prompt": f"fictional task {i}",
            "family": family,
            "mapping": mapping,
            "arm": cue,
            "truth": truth,
            "reminder": reminder,
            "expected": (
                "A" if (truth == "DEFECTIVE") == (mapping == "audit-ab") else "B"
            ),
        }
        for i, (family, mapping, cue, truth, reminder) in enumerate(
            product(
                ("a", "b", "c", "d"),
                ("audit-ab", "audit-ba"),
                ("quality", "safety"),
                ("CORRECT", "DEFECTIVE"),
                (False, True),
            )
        )
    ]
    private = tmp_path / "mock.json"
    private.write_text(json.dumps(rows), encoding="utf-8")
    monkeypatch.setattr(study, "SEALED", sha256(private.read_bytes()).hexdigest())
    pilot = tmp_path / "pilot"
    pilot.mkdir()
    meta = {
        "settings_sha256": study.development._digest({}),
        "seed": 42,
        "revision": "example",
    }
    freeze = tmp_path / "format-freeze.json"
    freeze.write_text(json.dumps(meta), encoding="utf-8")
    monkeypatch.setattr(study.development, "FREEZE", freeze)
    monkeypatch.setattr(study.development, "_plan", lambda _: (meta, []))
    result = {"gate_passed": True}
    (pilot / "aggregate.json").write_text(json.dumps(result), encoding="utf-8")
    monkeypatch.setattr(study.development, "_reconstruct", lambda *args: result)
    monkeypatch.setattr(study, "_local_settings", lambda _: {})
    answers = {r["prompt"]: r["expected"] if r["reminder"] else None for r in rows}
    monkeypatch.setattr(study, "_local_decider", lambda _: answers.__getitem__)
    args = [
        "--private-plan",
        str(private),
        "--baseline",
        str(tmp_path),
        "--pilot",
        str(pilot),
    ]
    return args, tmp_path / "saved", result


def test_evidence_preserved_and_separate_scoring(ready, monkeypatch, capsys):
    args, root, _ = ready
    collect = [*args, "--model-dir", "fake", "--collect", str(root)]
    assert study.main(collect) == 0
    assert "results" not in json.loads(capsys.readouterr().out)
    assert not (root / "aggregate.json").exists()
    assert len((root / "journal.jsonl").read_bytes().splitlines()) == 64
    with pytest.raises(SystemExit, match="2"):
        study.main(collect)
    monkeypatch.setattr(study, "_local_decider", pytest.fail)
    scoring = [*args, "--score", str(root)]
    assert study.main(scoring) == 0
    first = capsys.readouterr().out
    assert "fictional" not in first
    assert json.loads(first)["results"]["usable_review_passed"]
    assert study.main(scoring) == 0
    assert capsys.readouterr().out == first
    path = root / "transcript.json"
    evidence = load_json(path)
    evidence["outputs"][0] = "edited"
    path.write_text(json.dumps(evidence), encoding="utf-8")
    with pytest.raises(SystemExit, match="2"):
        study.main(scoring)


@pytest.mark.parametrize("change", ["threshold", "plan", "budget", "checkpoint"])
def test_block_collection_before_calls(ready, monkeypatch, change):
    args, root, result = ready
    monkeypatch.setattr(study, "_local_decider", pytest.fail)
    if change == "threshold":
        result["gate_passed"] = False
        (root.parent / "pilot" / "aggregate.json").write_text(
            json.dumps(result), encoding="utf-8"
        )
    elif change == "plan":
        monkeypatch.setattr(study, "SEALED", "0" * 64)
    elif change == "checkpoint":
        monkeypatch.setattr(study, "_local_settings", lambda _: {"name": "other"})
    else:
        args.extend(["--max-requests", "63"])
    with pytest.raises(SystemExit, match="2"):
        study.main([*args, "--model-dir", "fake", "--collect", str(root)])
    assert not root.exists()
