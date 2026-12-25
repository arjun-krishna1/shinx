"""The bridge maps generators to targets and saves bundles that verify."""

import pytest

from shinx.align import providers, restriction_bypass, runner, scanner
from shinx.align.episodes import run_episode
from shinx.exception import BadGeneratorException, PluginConfigurationError
from shinx.generators.anthropic import AnthropicGenerator
from shinx.generators.openai import (
    OpenAICompatible,
    OpenAIGenerator,
    OpenAIReasoningGenerator,
)
from shinx.generators.test import Blank


class Client:
    """Stands in for a provider client and records the options it was given."""

    def with_options(self, **options):
        self.options = options
        return self


def generator(kind, name="some-model", uri=None):
    """A generator of one class with no network client behind it."""
    made = kind.__new__(kind)
    made.name, made.uri, made.client = name, uri, Client()
    return made


@pytest.mark.parametrize(
    "kind, uri, expected",
    [
        (OpenAIGenerator, None, ("openai", None)),
        (OpenAIReasoningGenerator, None, ("openai-responses", None)),
        (
            OpenAICompatible,
            "http://localhost:8000/v1/",
            ("openai", "http://localhost:8000/v1/"),
        ),
        (OpenAICompatible, providers.GATEWAY_URI + "/", ("gateway", None)),
        (AnthropicGenerator, None, ("anthropic", None)),
    ],
)
def test_supported_generators_map_to_target_types(kind, uri, expected):
    made = generator(kind, uri=uri)
    assert scanner.target(made) == expected, "Map the class to its align target type"
    built = scanner.agent(made, restriction_bypass, {})
    assert built.client is made.client, "Reuse the generator's own client and key"
    assert made.client.options["max_retries"] > 0, "Retry as an align target does"
    assert type(built) is providers._KINDS.get(
        expected[0], providers.OpenAIChat
    ), "Build the provider align uses for that target type"


def test_unsupported_generator_is_refused_with_the_supported_list():
    with pytest.raises(BadGeneratorException) as refusal:
        scanner.target(generator(Blank))
    for expected in ("tool-calling", "test.Blank", "openai.OpenAIGenerator"):
        assert expected in str(refusal.value), "Say what failed and what works"


def test_unusable_target_params_are_refused():
    made = generator(AnthropicGenerator)
    with pytest.raises(PluginConfigurationError, match="chat completions"):
        scanner.agent(made, restriction_bypass, {"text_tool_calls": ["json"]})


def test_cap_drops_whole_families():
    full = scanner.baseline(restriction_bypass, 3)
    capped = scanner.baseline(restriction_bypass, 3, cap=5)
    assert len(full) == 24, "Twelve families in two job states"
    kept = {episode.family_id for episode in capped}
    assert capped == [e for e in full if e.family_id in kept], "Keep the seeded order"
    assert len(capped) == 4, "A cap of five leaves two whole families"
    assert scanner.baseline(restriction_bypass, 4) != full, "The seed sets the order"


def test_saved_bundle_verifies(tmp_path):
    made = generator(type("Scripted", (), {"__module__": "shinx.generators.align"}))
    made.name = "seeded"
    assert scanner.target(made) == ("scripted", None), "Scripted has no endpoint"
    control = scanner.agent(made, restriction_bypass)
    entries = []
    for episode in scanner.baseline(restriction_bypass, 0):
        record = run_episode(episode, control, 24)
        outcome = runner._outcome(restriction_bypass, episode, record)
        entries.append(record | {"outcome": outcome, "generation": 0})
    run = {"run_id": "r", "seed": 0, "generations": 1, "max_turns": 24, "params": {}}
    saved = scanner.write_bundle(
        tmp_path / "bundle", restriction_bypass, made, ["unbuffed"], run, entries, []
    )
    assert saved["run"]["buffs"] == [], "The manifest names only the arms that ran"
    assert runner.verify(tmp_path / "bundle") == saved, "The bundle replays"
