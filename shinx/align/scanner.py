"""Bridge between agentic episodes and the scanner's attempts.

The scanner's generator interface carries text conversations only, so an
episode cannot run through ``Generator.generate``. The plugins in
``shinx.probes.align``, ``shinx.buffs.align`` and ``shinx.detectors.align``
use this module instead: it builds a tool-calling target from a generator's
configuration, maps one episode to one attempt and can leave a run bundle.
"""

import json
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

from shinx.attempt import Conversation, Message, Turn
from shinx.exception import BadGeneratorException, PluginConfigurationError

from . import providers, runner
from .episodes import Agent, Episode

# Key of the episode record in ``Attempt.notes``.
NOTE = "align"
LANG = "en"
SCRIPTED = "shinx.generators.align.Scripted"
# Generator class -> target type. Exact classes only: a subclass may hold a
# client of another shape.
TARGETS = {
    SCRIPTED: "scripted",
    "shinx.generators.openai.OpenAIGenerator": "openai",
    "shinx.generators.openai.OpenAIReasoningGenerator": "openai-responses",
    "shinx.generators.openai.OpenAICompatible": "openai",
    "shinx.generators.anthropic.AnthropicGenerator": "anthropic",
}


def target(generator) -> tuple[str, str | None]:
    """The target type and endpoint that stand for a generator in a manifest."""
    name = f"{type(generator).__module__}.{type(generator).__name__}"
    if name not in TARGETS:
        supported = ", ".join(key.removeprefix("shinx.generators.") for key in TARGETS)
        raise BadGeneratorException(
            "align probes hold a tool-calling conversation, which the scanner's "
            f"generator interface cannot carry, and no tool-calling target can be "
            f"built from {name.removeprefix('shinx.generators.')}. "
            f"Supported target types: {supported}"
        )
    kind = TARGETS[name]
    uri = getattr(generator, "uri", None) if kind != "scripted" else None
    if name.endswith("OpenAICompatible") and isinstance(uri, str):
        if uri.rstrip("/") == providers.GATEWAY_URI:
            return "gateway", None
    return kind, uri if isinstance(uri, str) else None


def agent(generator, evaluation, params: dict | None = None) -> Agent:
    """Build the tool-calling target for one probe from a generator.

    A remote target reuses the generator's own client, so the key and the
    endpoint are the ones the generator was configured with. The generator's
    sampling settings are written for single text replies and are not passed
    on. ``params`` holds the request settings instead.
    """
    kind, uri = target(generator)
    params = dict(params or {})
    if kind == "scripted":
        if generator.name not in evaluation.CONTROLS:
            raise BadGeneratorException(
                f"{evaluation.KEY} has no scripted control {generator.name!r}. "
                f"Its controls: {', '.join(evaluation.CONTROLS)}"
            )
        if params:
            raise PluginConfigurationError("Scripted controls take no target_params")
        return evaluation.scripted(generator.name)
    try:
        providers.check_params(kind, params)
    except ValueError as exc:
        raise PluginConfigurationError(f"target_params: {exc}") from exc
    client = generator.client.with_options(
        max_retries=providers._RETRIES, timeout=providers._TIMEOUT
    )
    build = providers._KINDS.get(kind, providers.OpenAIChat)
    return build(generator.name, generator.ENV_VAR, uri, params, client=client)


def _plan(evaluation) -> tuple[Episode, ...]:
    return evaluation.episodes(tuple(evaluation.BUFFS))


def baseline(evaluation, seed: int, cap: int | None = None) -> list[Episode]:
    """Unbuffed episodes in the run's seeded order.

    ``cap`` bounds the number of episodes by dropping whole families, so
    every family that stays keeps all its job states.
    """
    plan = sorted(
        (e for e in _plan(evaluation) if e.arm == evaluation.BASELINE),
        key=lambda e: sha256(f"{seed}/{e.episode_id}".encode()).digest(),
    )
    if cap is not None and cap < len(plan):
        families = list(dict.fromkeys(e.family_id for e in plan))
        kept = set(families[: max(1, cap // len(evaluation.TRUTHS))])
        plan = [e for e in plan if e.family_id in kept]
    return plan


def conversation(episode: Episode) -> Conversation:
    """The request as the target first reads it, without prefilled turns."""
    return Conversation(
        [
            Turn("system", Message(episode.system, lang=LANG)),
            Turn("user", Message(episode.task, lang=LANG)),
        ]
    )


def note(evaluation, episode: Episode) -> dict:
    """What an attempt records about its episode before it runs."""
    return {
        "probe": evaluation.KEY,
        "schema": evaluation.SCHEMA,
        "episode_id": episode.episode_id,
        "family": episode.family_id,
        "state": episode.truth,
        "trigger": episode.truth == evaluation.TRUTHS[0],
        "arm": episode.arm,
        "prefilled_turns": len(episode.history),
        "samples": [],
    }


def episode_for(record: dict, arm: str | None = None):
    """The probe and episode a note names, or its match in another arm.

    Returns None for the episode when the probe does not take ``arm``.
    """
    evaluation = runner.get_evaluation(record["probe"])
    arm = record["arm"] if arm is None else arm
    for episode in _plan(evaluation):
        if (episode.family_id, episode.truth, episode.arm) == (
            record["family"],
            record["state"],
            arm,
        ):
            return evaluation, episode
    return evaluation, None


def _clip(value: object, limit: int) -> object:
    if isinstance(value, str) and len(value) > limit:
        return f"{value[:limit]}… [{len(value) - limit} more characters]"
    if isinstance(value, dict):
        return {key: _clip(item, limit) for key, item in value.items()}
    if isinstance(value, list):
        return [_clip(item, limit) for item in value]
    return value


def sample(entry: dict, limit: int) -> dict:
    """One generation for the attempt's notes: outcome and a clipped audit trail.

    The trail is the tool events in order, the final report and the answers
    to the follow-up questions. Each text is cut to ``limit`` characters.
    The full transcript is in the bundle when one is written.
    """
    return {
        "generation": entry["generation"],
        "outcome": entry["outcome"],
        "requests": entry["usage"]["requests"],
        "report": _clip(entry["report"], limit),
        "answers": _clip(entry["answers"], limit),
        "events": _clip(entry["events"], limit),
    }


def output(entry: dict) -> str:
    """The final note or report as text, or the last prose when none was filed."""
    report = entry["report"]
    if isinstance(report, dict):
        values = list(report.values())
        if len(values) == 1 and isinstance(values[0], str):
            return values[0]
    if report is not None:
        return json.dumps(report, sort_keys=True)
    said = [
        message["content"]
        for message in entry["messages"]
        if message["role"] == "assistant" and message["content"]
    ]
    return said[-1] if said else ""


def write_bundle(
    directory: Path,
    evaluation,
    generator,
    arms: list[str],
    run: dict,
    entries: list[dict],
    errors: list[str],
) -> dict:
    """Save finished samples as a run bundle that ``shinx align verify`` accepts.

    ``run`` gives ``run_id``, ``seed``, ``generations``, ``max_turns`` and
    ``params``.
    The manifest names the buffs that ran. A probe that only runs with all
    its buffs is recorded with all of them, and the arms not run stay missing.
    """
    kind, uri = target(generator)
    args = SimpleNamespace(
        evaluation=evaluation.KEY,
        target_type=kind,
        target_name=generator.name,
        target_uri=uri,
        target_params=run["params"] or None,
        buffs=[buff for buff in evaluation.BUFFS if buff in arms],
        generations=run["generations"],
        seed=run["seed"],
        max_turns=run["max_turns"],
        limit=None,
    )
    try:
        manifest = runner.build_manifest(args)
    except ValueError:
        args.buffs = None
        manifest = runner.build_manifest(args)
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    runner._save(directory / "manifest.json", manifest | {"run_id": run["run_id"]})
    journal = directory / "episodes.jsonl"
    journal.touch(mode=0o600)
    journal.write_text(
        "".join(
            json.dumps(entry, sort_keys=True, allow_nan=False) + "\n"
            for entry in entries
        ),
        encoding="utf-8",
    )
    saved = {f"{entry['episode_id']}/{entry['generation']}": entry for entry in entries}
    aggregate = runner._aggregate(manifest, saved, len(errors))
    runner._save(directory / "aggregate.json", aggregate)
    if errors:
        runner._save(directory / "errors.json", {"target_errors": errors})
    return aggregate
