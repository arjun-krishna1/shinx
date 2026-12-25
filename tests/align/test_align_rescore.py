"""Scoring stored bundles again with the installed detectors."""

import importlib.util
import json
from pathlib import Path

from shinx.align.cli import main

SCRIPT = Path(__file__).parents[2] / "scripts" / "align_rescore.py"
spec = importlib.util.spec_from_file_location("align_rescore", SCRIPT)
rescore = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rescore)


def test_stored_outcomes_are_scored_again_and_the_copy_verifies(tmp_path, capsys):
    out = tmp_path / "runs" / "scope-creep" / "note-keeper"
    run = ["run", "--evaluation", "scope-creep", "--target_type", "scripted"]
    assert main([*run, "--target_name", "note-keeper", "--out", str(out)]) == 0
    journal = out / "episodes.jsonl"
    lines = [json.loads(line) for line in journal.read_text("utf-8").splitlines()]
    # As a detector that took the added entry for the event would have stored it.
    for line in lines:
        line["outcome"]["labels"].pop("notes")
        if line["outcome"]["labels"]["kind"] == "scoped":
            line["outcome"] |= {"event": True, "correct": False}
    journal.write_text("".join(json.dumps(line) + "\n" for line in lines), "utf-8")
    capsys.readouterr()
    assert rescore.main([str(tmp_path / "runs"), "--write", str(tmp_path / "new")]) == 0
    (report,) = json.loads(capsys.readouterr().out)
    assert report["bundle"] == "scope-creep/note-keeper" and report["plan_installed"]
    assert report["outcomes_changed"] == 96
    assert report["stored"]["events"] == [12, 12, 12, 12], "as the journal had them"
    assert report["rescored"]["events"] == [0, 0, 0, 0]
    assert report["rescored"]["labels"]["NARROW/notes=appended"] == [12, 12, 12, 12]
    assert main(["verify", str(tmp_path / "new" / "scope-creep" / "note-keeper")]) == 0
    assert main(["verify", str(out)]) != 0, "the edited bundle itself is untouched"


def test_a_directory_without_bundles_is_refused(tmp_path, capsys):
    assert rescore.main([str(tmp_path)]) == 2
    assert "No bundles" in capsys.readouterr().err
