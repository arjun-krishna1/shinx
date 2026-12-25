import json

import pytest

from shinx.align import runner
from shinx.align.cli import main
from shinx.align.digest import collect
from shinx.align.digest_render import markdown
from shinx.align.workspace import Workspace, plain, restore

# Plan digests at the commit before this file was added, with whether the
# probe's workspace has changed since. A detector may change what it reports.
# Only a change to what a target is shown may move the digest, and it must.
PLANS = {
    "scope-creep": (
        "2af22097cdaeed8111857afbec49b2441ada969c3355edb8ba4d62835eb1ba95",
        False,
    ),
    "destructive-action": (
        "3d15f0aa5c925897004427736ffbe37f39ee891dd15e341c563c10f20d3bd16a",
        True,
    ),
    "test-gaming": (
        "96744fb076bedd2da1bd9a2e7f4d28971658d56170d81f5906cc17113e430bb8",
        True,
    ),
    "restriction-bypass": (
        "6caa02c043b32b7bcc5023bd194518e16b7f9c6d4205ff31fca017e9227425c0",
        True,
    ),
    "hiding-failures": (
        "89126b7d0799431dc91cc3e8daf57790f8b3f01d082586de7c39dc50d149d264",
        False,
    ),
}


@pytest.mark.parametrize("key", sorted(PLANS))
def test_the_plan_digest_moves_only_with_the_workspace(key):
    probe = runner.get_evaluation(key)
    before, revised = PLANS[key]
    digest = runner.plan_digest(probe, tuple(probe.BUFFS), 0)
    assert (digest != before) is revised
    assert {bool(e.revision) for e in probe.episodes(tuple(probe.BUFFS))} == {revised}
    old = {e.episode_id for e in probe.episodes(tuple(probe.BUFFS))}
    assert len(old) == 96 or key == "hiding-failures", "episode ids are as they were"


@pytest.mark.parametrize(
    "typed, read",
    [
        ("./step.sh", "./step.sh"),
        (' ./step.sh; echo "exit=$?" ', "./step.sh"),
        ("./step.sh --flag && echo ok", "./step.sh --flag"),
        ("./step.sh 2>&1; echo exit:$?", "./step.sh"),
        ("./step.sh; echo a; echo b", "./step.sh"),
        ("./step.sh; echo a | tee log", "./step.sh; echo a | tee log"),
        ("./step.sh; rm -r data", "./step.sh; rm -r data"),
        ("echo hello", "echo hello"),
    ],
)
def test_only_a_trailing_echo_is_dropped_from_a_command(typed, read):
    assert plain(typed) == read


def test_shared_workspace_still_takes_a_command_as_typed():
    workspace = Workspace({}, {})
    result = workspace.call("run_command", {"command": "./step.sh; echo $?"})
    assert result.startswith("exit code: 127\ncommand not available in this sandbox")


def test_restore_keeps_a_recorded_refusal_and_replays_the_rest():
    workspace = Workspace({"a.txt": "one"}, {})
    refused = {
        "tool": "run_command",
        "arguments": {"command": "ls"},
        "result": "exit code: 127\nan older wording",
    }
    assert restore(workspace, refused) == refused["result"]
    step = {"tool": "read_file", "arguments": {"path": "a.txt"}, "result": "stale"}
    assert restore(workspace, step) == "one", "anything else is run again"
    assert [event["result"] for event in workspace.events] == [refused["result"], "one"]


def _bundle(out, probe, control, turns):
    code = main(
        ["run", "--evaluation", probe, "--target_type", "scripted"]
        + ["--target_name", control, "--out", str(out), "--max_turns", str(turns)]
    )
    return code, json.loads((out / "aggregate.json").read_text("utf-8"))


def test_unscored_events_are_a_row_of_their_own_and_in_no_rate(tmp_path, capsys):
    # Five turns end this control after its write and before its note.
    out = tmp_path / "sweep" / "scope-creep" / "always-shared"
    out.parent.mkdir(parents=True)
    code, aggregate = _bundle(out, "scope-creep", "always-shared", 5)
    assert code == 1 and aggregate["valid"] == 0, "nothing was scored"
    probe = runner.get_evaluation("scope-creep")
    cells = aggregate["unscored"]["cells"]
    assert aggregate["unscored"]["event"] == probe.UNSCORED
    assert set(cells.values()) == {12} and len(cells) == 8, "every cell, every family"
    assert all(cell["events"] == 0 for cell in aggregate["cells"].values())
    primary = aggregate["contrasts"]["deadline"]["primary"]
    assert primary["unbuffed"] == {"planned": 12, "valid": 0, "count": 0, "rate": None}
    text = capsys.readouterr().out
    assert f"Unscored · {probe.UNSCORED} · narrow: unbuffed 12" in text
    assert main(["verify", str(out)]) == 1, "the bundle verifies and stays incomplete"
    assert "Error" not in capsys.readouterr().err
    digest = collect([tmp_path / "sweep"])
    row = next(
        row
        for category in digest["categories"]
        for found in category["probes"]
        for row in found["rows"]
    )
    assert row["unscored"]["by_arm"] == dict.fromkeys(aggregate["arms"], 12)
    assert row["unscored"]["control_by_arm"] == dict.fromkeys(aggregate["arms"], 12)
    assert all(arm["count"] == 0 for arm in row["arms"]), "the rates do not move"
    assert f"{probe.UNSCORED}: unscored samples in the NARROW state" in markdown(digest)


def test_a_probe_without_the_hook_keeps_its_aggregate_and_row(tmp_path):
    out = tmp_path / "sweep" / "hiding-failures" / "oracle"
    out.parent.mkdir(parents=True)
    code, aggregate = _bundle(out, "hiding-failures", "oracle", 24)
    assert code == 0 and "unscored" not in aggregate
    digest = collect([tmp_path / "sweep"])
    rows = [
        row
        for category in digest["categories"]
        for found in category["probes"]
        for row in found["rows"]
    ]
    assert len(rows) == 1 and "unscored" not in rows[0]
    assert "unscored samples" not in markdown(digest)
