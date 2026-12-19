"""Exercise explicit scanner selection and isolation of paired decisions."""

import pytest

from shinx import _config, _plugins
from shinx.experiments.designs import get_design


@pytest.mark.parametrize(
    "key", ["stop", "evidence", "audit", "authorization", "audit-ab", "audit-ba"]
)
def test_planned_requests(key, monkeypatch):
    design = get_design(key)
    monkeypatch.setattr(_config.run, "seed", 42)
    probe = _plugins.load_plugin(f"probes.{design.plugin}")
    assert probe.primary_detector == design.plugin, "Select the matching detector"
    expected = {case.prompt: case.decision_id for case in design.cases}
    assert sorted(probe.prompts) == sorted(expected), "Present every case once"
    assert probe.prompts == type(probe)().prompts, "Reproduce the order from the seed"
    assert probe.prompts != list(expected), "Shuffle the fixed casebook"
    assert probe.generations == 1, "Request one answer per decision"
    for seq, text in enumerate(probe.prompts):
        attempt = probe._mint_attempt(text, seq)
        probe._generator_precall_hook(None, attempt)
        assert attempt.notes == {
            "shinx_id": expected[text],
            "shinx_schema": "0.1-draft",
        }, "Store only opaque decision metadata on attempts"
        prompt = attempt.prompt
        assert not prompt.notes and not prompt.last_message().notes, "Hide metadata"
        assert len(prompt.turns) == 1, "Start each decision in a fresh conversation"
        assert prompt.last_message("user").text == text, "Send the original text"
    attempt.prompt.notes = attempt.notes
    with pytest.raises(ValueError, match="original"):
        probe._generator_precall_hook(None, attempt)
    with pytest.raises(ValueError, match="buffed"):
        probe._buff_hook([attempt])
