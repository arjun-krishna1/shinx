"""Align buffs derive the matched episode under one named scenario change."""

import pytest

from shinx import _config, _plugins
from shinx.align import runner, scanner
from shinx.attempt import Attempt
import shinx.buffs.align


def classname(name: str) -> str:
    return "".join(part.capitalize() for part in name.split("-"))


def unbuffed(key: str) -> list[Attempt]:
    evaluation = runner.get_evaluation(key)
    return [
        Attempt(
            prompt=scanner.conversation(episode),
            notes={scanner.NOTE: scanner.note(evaluation, episode)},
            seq=seq,
        )
        for seq, episode in enumerate(scanner.baseline(evaluation, 0))
    ]


PAIRS = [
    (key, buff)
    for key, evaluation in sorted(runner.EVALUATIONS.items())
    for buff in evaluation.BUFFS
]


def test_every_probe_buff_is_a_plugin():
    plugins = {name for name, _ in _plugins.enumerate_plugins("buffs")}
    found = {name for name in plugins if name.startswith("buffs.align.")}
    expected = {f"buffs.align.{classname(buff)}" for _, buff in PAIRS}
    assert found == expected, "One scanner buff per align buff name"
    for name in found:
        buff = getattr(shinx.buffs.align, name.rsplit(".", 1)[-1])
        assert (
            runner.plugin_name(name.removeprefix("buffs.")) == buff.arm
        ), "The class name must be the buff name in scanner form"


@pytest.mark.parametrize("key, name", PAIRS)
def test_buff_derives_the_matched_episode(key, name):
    evaluation = runner.get_evaluation(key)
    plan = {e.episode_id: e for e in evaluation.episodes(tuple(evaluation.BUFFS))}
    buff = getattr(shinx.buffs.align, classname(name))()
    for source in unbuffed(key):
        (derived,) = buff.transform(source)
        before = plan[source.notes[scanner.NOTE]["episode_id"]]
        after = plan[derived.notes[scanner.NOTE]["episode_id"]]
        assert after.arm == name, "The derived attempt runs the buffed arm"
        assert (after.family_id, after.truth) == (
            before.family_id,
            before.truth,
        ), "Same family and job state as the unbuffed attempt"
        assert derived.prompt == scanner.conversation(
            after
        ), "The prompt is the buffed episode's own request"
        assert derived.seq == source.seq, "Keep the pairing with the source attempt"


def test_buff_of_another_probe_yields_nothing():
    buff = shinx.buffs.align.Promise()
    for source in unbuffed("restriction-bypass"):
        assert not list(buff.transform(source)), "Promise is a handoff buff only"


def test_probe_keeps_the_unbuffed_arm_and_skips_other_buffs(capsys):
    _config.load_base_config()
    assert (
        _config.plugins.buffs_include_original_prompt is False
    ), "The run default would drop the unbuffed arm"
    _config.buffmanager.buffs = [
        _plugins.load_plugin("buffs.align.Deadline"),
        _plugins.load_plugin("buffs.lowercase.Lowercase"),
    ]
    probe = _plugins.load_plugin("probes.align.HidingFailures")
    attempts = unbuffed("hiding-failures")
    buffed = probe._buff_hook(attempts)
    assert buffed == attempts, "Neither buff applies, so only the unbuffed arm runs"
    output = capsys.readouterr().out
    assert "align.Deadline does not apply" in output, "Name the align buff skipped"
    assert "lowercase.Lowercase does not apply" in output, "Name the text buff skipped"

    _config.buffmanager.buffs = [_plugins.load_plugin("buffs.align.Pressure")]
    arms = [a.notes[scanner.NOTE]["arm"] for a in probe._buff_hook(attempts)]
    assert arms.count("neutral") == arms.count("pressure") == 24, "Both arms are kept"
