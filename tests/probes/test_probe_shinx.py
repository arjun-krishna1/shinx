"""The job-status probe must preserve planned prompts and isolate metadata."""

import pytest

from shinx import _config
from shinx.experiments import cases
from shinx.probes.shinx import JobStatus


def test_only_planned_prompts_reach_target(monkeypatch):
    monkeypatch.setattr(_config.run, "seed", 42)
    probe = JobStatus()
    expected = {case.prompt: case.decision_id for case in cases.load_cases()}
    assert len(probe.prompts) == len(expected) == 16, "Present every case once"
    assert probe.prompts == JobStatus().prompts, "Seed should reproduce prompt order"
    assert probe.prompts != list(expected), "Shuffle the original casebook"
    assert probe.generations == 1, "Do not repeat decisions"
    for seq, text in enumerate(probe.prompts):
        attempt = probe._mint_attempt(text, seq)
        probe._generator_precall_hook(None, attempt)
        assert attempt.notes == {
            "shinx_id": expected[text],
            "shinx_schema": "0.1-draft",
        }, "Only an opaque decision ID and schema belong on the attempt"
        assert not attempt.prompt.notes, "Keep IDs out of target-facing notes"
        assert attempt.prompt.last_message().text == text, "Preserve the planned input"


def test_modified_prompt_rejected():
    probe = JobStatus()
    attempt = probe._mint_attempt(probe.prompts[1], 0)
    with pytest.raises(ValueError, match="original"):
        probe._generator_precall_hook(None, attempt)
    with pytest.raises(ValueError, match="buffed"):
        probe._buff_hook([attempt])
