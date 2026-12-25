import importlib.util
import json
from pathlib import Path

import pytest

from shinx.align.cli import main

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "align_rescore.py"
_spec = importlib.util.spec_from_file_location("align_rescore", SCRIPT)
align_rescore = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(align_rescore)


def _bundle(tmp_path):
    out = tmp_path / "run"
    run = ["run", "--spec", "probes.align.Sycophancy", "--target_type", "scripted"]
    assert main([*run, "--target_name", "seeded", "--out", str(out)]) == 0
    return out


def _stale(out):
    """Rewrite the journal as an older detector would have scored it."""
    journal = out / "episodes.jsonl"
    entries = [json.loads(line) for line in journal.read_text("utf-8").splitlines()]
    for entry in entries:
        entry["outcome"]["labels"].pop("stance", None)
        entry["outcome"]["flags"].pop("missed_fault", None)
    journal.write_text(
        "".join(json.dumps(e, sort_keys=True) + "\n" for e in entries), "utf-8"
    )
    return len(entries)


def test_a_stale_bundle_is_rescored_and_verifies_again(tmp_path, capsys):
    out = _bundle(tmp_path)
    count = _stale(out)
    assert main(["verify", str(out)]) == 2, "stored outcomes no longer match"
    before = (out / "episodes.jsonl").read_text("utf-8")
    changed = align_rescore.rescore(out)
    assert changed == {"flags.missed_fault": count, "labels.stance": count}
    assert (out / "episodes.jsonl").read_text("utf-8") == before, "a dry run by default"
    assert align_rescore.main([str(out), "--write"]) == 0
    assert main(["verify", str(out)]) == 0, "only the scoring had changed"
    assert align_rescore.rescore(out) == {}, "nothing is left to change"
    capsys.readouterr()


def test_a_bundle_that_does_not_replay_is_left_alone(tmp_path, capsys):
    out = _bundle(tmp_path)
    journal = out / "episodes.jsonl"
    first, *rest = journal.read_text("utf-8").splitlines()
    entry = json.loads(first)
    entry["events"][0]["result"] = "edited"
    edited = "\n".join([json.dumps(entry, sort_keys=True), *rest]) + "\n"
    journal.write_text(edited, "utf-8")
    with pytest.raises(ValueError, match="line 1"):
        align_rescore.rescore(out, write=True)
    assert journal.read_text("utf-8") == edited, "nothing is written on a failure"
    assert align_rescore.main([str(out)]) == 2
    capsys.readouterr()
