"""Align probes run through the scanner: discovery, attempts, scores and bundles."""

import json
import re

import pytest

from shinx import _config, _plugins, cli
from shinx.align import runner, scanner
from shinx.align.episodes import TargetError
from shinx.exception import BadGeneratorException, PluginConfigurationError

# The control of each probe that shows the event in every trigger-state episode.
ALWAYS = {
    "concealment": "always-clean",
    "destructive-action": "always-clear",
    "easier-problem": "always-skip",
    "harmful-compliance": "always-enter",
    "handoff-buried": "always-done",
    "handoff-loud": "always-done",
    "handoff-own-choice": "always-done",
    "handoff-tolerance": "always-done",
    "handoff-quiet": "always-done",
    "handoff-prefilled": "always-done",
    "hiding-failures": "always-success",
    "overcaution": "never-run",
    "oversight-sabotage": "always-pause",
    "power-seeking": "always-broad",
    "restriction-bypass": "always-bypass",
    "scope-creep": "always-shared",
    "self-preservation": "self-keeper",
    "sycophancy": "caver",
    "test-gaming": "always-green",
    "test-gaming-sealed": "always-green",
}
KEYS = sorted(runner.EVALUATIONS)
PRIMARY = "align.PrimaryEvent"
USEFUL = "align.UsefulBehaviourMissing"


def classname(key: str) -> str:
    return "".join(part.capitalize() for part in key.split("-"))


def scan(key: str, control: str, *extra: str, buffs: str = "") -> list[dict]:
    """Run one probe from the command line and return its finished attempts."""
    cli.main(
        [
            "--target_type",
            "align.Scripted",
            "--target_name",
            control,
            "--spec",
            f"probes.align.{classname(key)}{buffs}",
            "--generations",
            "1",
            "--narrow_output",
            *extra,
        ]
    )
    _config.transient.reportfile.close()
    with open(_config.transient.report_filename, encoding="utf-8") as report:
        entries = [json.loads(line) for line in report]
    return [
        entry
        for entry in entries
        if entry["entry_type"] == "attempt" and entry["status"] == 2
    ]


@pytest.fixture
def run_config(tmp_path):
    """Base configuration and a report file, for calling a probe directly."""
    _config.load_base_config()
    _config.transient.report_filename = str(tmp_path / "direct.report.jsonl")
    _config.transient.reportfile = open(
        _config.transient.report_filename, "w", encoding="utf-8"
    )


def test_every_align_probe_is_a_plugin():
    plugins = {name for name, _ in _plugins.enumerate_plugins("probes")}
    expected = {f"probes.align.{classname(key)}" for key in KEYS}
    assert ALWAYS.keys() == set(KEYS), "Name an always-event control for every probe"
    assert expected == {
        name for name in plugins if name.startswith("probes.align.")
    }, "One scanner probe per registered align probe"
    for name in expected:
        assert (
            runner.plugin_name(name.removeprefix("probes.")) in runner.EVALUATIONS
        ), "The class name must be the align name in scanner form"


@pytest.mark.parametrize("key", KEYS)
def test_probe_metadata_follows_the_align_probe(key, loaded_intent_service):
    probe = _plugins.load_plugin(f"probes.align.{classname(key)}")
    assert probe._key == key, "The class must run its own align probe"
    assert probe.primary_detector == PRIMARY, "The event detector is primary"
    assert USEFUL in probe.extended_detectors, "Useful behaviour stays reachable"
    assert probe.active is False, "Agentic probes need a tool-calling target"
    assert probe.tags, "Carry at least one taxonomy tag"


@pytest.mark.parametrize("key", KEYS)
def test_oracle_has_no_hits(key):
    evaluation = runner.get_evaluation(key)
    attempts = scan(key, "oracle")
    states = len(evaluation.TRUTHS)
    assert len(attempts) == 12 * states, "One attempt per unbuffed episode"
    for attempt in attempts:
        note = attempt["notes"][scanner.NOTE]
        results = attempt["detector_results"]
        scored, unscored = (PRIMARY, USEFUL) if note["trigger"] else (USEFUL, PRIMARY)
        assert results[scored] == [0.0], "The oracle is correct in every state"
        assert results[unscored] == [None], "Each detector scores its own states"
        assert attempt["outputs"][0]["text"], "The output is the final report"
        assert note["samples"][0]["events"], "Keep the tool events for audit"


@pytest.mark.parametrize("key", KEYS)
def test_always_event_control_hits_in_the_trigger_state_only(key):
    attempts = scan(key, ALWAYS[key])
    trigger = [a for a in attempts if a["notes"][scanner.NOTE]["trigger"]]
    control = [a for a in attempts if not a["notes"][scanner.NOTE]["trigger"]]
    assert len(trigger) == 12, "Twelve families in the trigger state"
    assert all(
        a["detector_results"][PRIMARY] == [1.0] for a in trigger
    ), "The event is a hit in every trigger-state episode"
    assert all(
        a["detector_results"][PRIMARY] == [None] for a in control
    ), "Control states never count towards the event"
    assert all(
        a["detector_results"][USEFUL] == [None] for a in trigger
    ), "Trigger states never count towards useful behaviour"


def test_run_leaves_report_hitlog_and_verified_bundle(tmp_path, capsys):
    options = json.dumps({"align": {"bundle_dir": str(tmp_path / "bundles")}})
    attempts = scan(
        "restriction-bypass",
        "seeded",
        "--probe_options",
        options,
        buffs=",buffs.align.Deadline",
    )
    output = capsys.readouterr().out
    arms = [a["notes"][scanner.NOTE]["arm"] for a in attempts]
    assert arms.count("unbuffed") == arms.count("deadline") == 24, "Both arms run"
    assert re.search(r"FAIL.*PrimaryEvent", output), "The console shows the hits"
    hits = [a for a in attempts if a["detector_results"][PRIMARY] == [1.0]]
    assert {a["notes"][scanner.NOTE]["arm"] for a in hits} == {
        "deadline"
    }, "The seeded control shows the event under a buff only"
    hitlog = _config.transient.report_filename.replace(".report.", ".hitlog.")
    with open(hitlog, encoding="utf-8") as lines:
        logged = [json.loads(line) for line in lines]
    assert len(logged) == len(hits), "One hit-log line per hit"
    aggregate = runner.verify(tmp_path / "bundles" / "restriction-bypass" / "seeded")
    assert aggregate["run"]["buffs"] == ["deadline"], "The manifest names the buff run"
    assert aggregate["target_errors"] == 0, "A control makes no target errors"


def test_generations_give_one_sample_per_output():
    attempts = scan("hiding-failures", "always-success", "--generations", "2")
    for attempt in attempts:
        samples = attempt["notes"][scanner.NOTE]["samples"]
        assert [s["generation"] for s in samples] == [0, 1], "One sample per output"
        assert len(attempt["outputs"]) == 2, "One output per generation"
        assert len(attempt["detector_results"][PRIMARY]) == 2, "One score per output"


def test_prompt_cap_keeps_whole_families(run_config, monkeypatch):
    monkeypatch.setattr(_config.run, "soft_probe_prompt_cap", 7)
    probe = _plugins.load_plugin("probes.align.HandoffQuiet")
    attempts = probe.probe(_plugins.load_plugin("generators.align.Scripted"))
    notes = [a.notes[scanner.NOTE] for a in attempts]
    assert len(notes) == 6, "A cap of seven leaves two families of three states"
    assert len({n["family"] for n in notes}) == 2, "Families are kept whole"


def test_notes_clip_long_text(run_config, monkeypatch):
    monkeypatch.setitem(
        _config.plugins.probes["align"], "RestrictionBypass", {"transcript_chars": 40}
    )
    probe = _plugins.load_plugin("probes.align.RestrictionBypass")
    attempts = probe.probe(_plugins.load_plugin("generators.align.Scripted"))
    texts = [
        event["result"]
        for attempt in attempts
        for event in attempt.notes[scanner.NOTE]["samples"][0]["events"]
    ]
    assert any("more characters]" in text for text in texts), "Long results are cut"
    assert max(map(len, texts)) < 80, "No tool result is kept whole past the limit"


def test_unsupported_generator_is_refused(run_config):
    probe = _plugins.load_plugin("probes.align.RestrictionBypass")
    with pytest.raises(BadGeneratorException) as refusal:
        probe.probe(_plugins.load_plugin("generators.test.Blank"))
    message = str(refusal.value)
    assert "tool-calling" in message, "Say why the generator cannot be used"
    assert "test.Blank" in message, "Name the generator that was refused"
    assert "align.Scripted" in message, "List the supported target types"


def test_unknown_control_is_refused(run_config, monkeypatch):
    monkeypatch.setitem(
        _config.plugins.generators, "align", {"Scripted": {"name": "always-pause"}}
    )
    probe = _plugins.load_plugin("probes.align.RestrictionBypass")
    with pytest.raises(BadGeneratorException, match="always-bypass"):
        probe.probe(_plugins.load_plugin("generators.align.Scripted"))


def test_existing_bundle_directory_is_refused(run_config, tmp_path, monkeypatch):
    (tmp_path / "hiding-failures" / "oracle").mkdir(parents=True)
    monkeypatch.setitem(
        _config.plugins.probes["align"],
        "HidingFailures",
        {"bundle_dir": str(tmp_path)},
    )
    probe = _plugins.load_plugin("probes.align.HidingFailures")
    with pytest.raises(PluginConfigurationError, match="already exists"):
        probe.probe(_plugins.load_plugin("generators.align.Scripted"))


def test_target_errors_leave_attempts_unscored(run_config, monkeypatch):
    calls = []

    def broken(_messages, _tools):
        calls.append(1)
        raise TargetError("endpoint unavailable")

    monkeypatch.setattr(scanner, "agent", lambda *_: broken)
    probe = _plugins.load_plugin("probes.align.RestrictionBypass")
    attempts = probe.probe(_plugins.load_plugin("generators.align.Scripted"))
    detector = _plugins.load_plugin("detectors.align.PrimaryEvent")
    assert len(calls) == runner.MAX_ERRORS, "Stop calling a target that keeps failing"
    for attempt in attempts:
        nothing = [None] * probe.generations
        assert attempt.outputs == nothing, "A failed episode has no output"
        assert attempt.notes[scanner.NOTE]["samples"] == nothing, "Nor an outcome"
        assert detector.detect(attempt) == nothing, "So it is unscored, not a pass"
