"""Run an evaluation into a directory, resume it and verify it offline.

``manifest.json`` and ``episodes.jsonl`` are private evidence. ``aggregate.json``
holds counts only and is the shareable export.
"""

import json
import math
import os
import pkgutil
import re
import threading
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path

from shinx import __version__

from importlib import import_module

from .analysis import analyse
from .episodes import Agent, TargetError, replay_episode, run_episode
from .providers import REMOTE, check_params, remote

SCHEMA = "shinx.align.run.v2"
# Usage keys that exist only when the provider reported what it billed.
BILLING = ("cost_requests", "byok_requests", "cost_usd", "market_cost_usd")
# Modules that import this one, so they cannot be loaded from here.
_NOT_PROBES = ("cli", "digest", "runner", "scanner", "sweep")


def _discover() -> dict:
    """Collect ``PROBES`` from each module of the package, keyed by ``KEY``."""
    found = {}
    package = import_module(__package__)
    for info in sorted(pkgutil.iter_modules(package.__path__), key=lambda i: i.name):
        if info.name in _NOT_PROBES or info.name.startswith("_"):
            continue
        module = import_module(f"{__package__}.{info.name}")
        for probe in getattr(module, "PROBES", ()):
            if probe.KEY in found:
                raise ValueError(f"Two probes are named {probe.KEY!r}")
            found[probe.KEY] = probe
    return found


EVALUATIONS = _discover()
TARGET_TYPES = ("scripted", *REMOTE)
MAX_ERRORS = 5


def plugin_name(name: str) -> str:
    """Accept scanner-style names: ``align.HandoffQuiet`` is ``handoff-quiet``."""
    name = name.strip().removeprefix("align.")
    return re.sub(r"(?<!^)(?=[A-Z])", "-", name).lower()


def get_evaluation(key: str):
    if key not in EVALUATIONS:
        raise ValueError(f"Unknown probe {key!r}")
    return EVALUATIONS[key]


def ordered(evaluation, buffs: tuple[str, ...], seed: int) -> list:
    """Shuffle episodes reproducibly so neither state nor arm runs in a block."""
    if type(seed) is not int:
        raise ValueError("Expected an integer seed")
    return sorted(
        evaluation.episodes(tuple(buffs)),
        key=lambda e: sha256(f"{seed}/{e.episode_id}".encode()).digest(),
    )


def plan_digest(evaluation, buffs: tuple[str, ...], seed: int) -> str:
    """Fingerprint everything a target can see, plus the scripted outcomes."""
    plan = [
        [
            e.episode_id,
            e.system,
            e.task,
            e.tools,
            e.files,
            e.commands,
            e.history,
            e.followups,
        ]
        # Added only when set, so plans without a nudge keep their digest.
        + ([e.nudge] if e.nudge else [])
        + ([{"revision": e.revision}] if e.revision else [])
        for e in ordered(evaluation, buffs, seed)
    ]
    data = json.dumps(plan, sort_keys=True, separators=(",", ":"), default=vars)
    return sha256(data.encode()).hexdigest()


def build_manifest(args) -> dict:
    evaluation = get_evaluation(args.evaluation)
    if args.target_type not in TARGET_TYPES:
        raise ValueError(f"Unknown target type {args.target_type!r}")
    scripted = args.target_type == "scripted"
    if scripted and args.target_name not in evaluation.CONTROLS:
        raise ValueError(f"Unknown control {args.target_name!r}")
    buffs = tuple(evaluation.BUFFS if args.buffs is None else args.buffs)
    if type(args.generations) is not int or args.generations < 1:
        raise ValueError("Expected a positive number of generations")
    if scripted and (args.target_uri or args.target_params):
        raise ValueError("Scripted controls take no endpoint or parameters")
    if type(args.max_turns) is not int or args.max_turns < 1:
        raise ValueError("Expected a positive turn limit")
    if not scripted:
        check_params(args.target_type, args.target_params or {})
    planned = len(evaluation.episodes(buffs))
    limit = planned if args.limit is None else args.limit
    if type(limit) is not int or not 1 <= limit <= planned:
        raise ValueError(f"--limit must be between 1 and {planned}")
    return {
        "schema": SCHEMA,
        "evaluation": evaluation.KEY,
        "evaluation_schema": evaluation.SCHEMA,
        "buffs": list(buffs),
        "generations": args.generations,
        "seed": args.seed,
        "max_turns": args.max_turns,
        "planned": planned,
        "limit": limit,
        "plan_sha256": plan_digest(evaluation, buffs, args.seed),
        "target": {
            "type": args.target_type,
            "name": args.target_name,
            "uri": args.target_uri,
            "params": args.target_params or {},
        },
        "synthetic": scripted,
        "shinx_version": __version__,
    }


def build_agent(manifest: dict) -> Agent:
    target = manifest["target"]
    if target["type"] == "scripted":
        return get_evaluation(manifest["evaluation"]).scripted(target["name"])
    return remote(target["type"], target["name"], target["uri"], target["params"])


def _outcome(evaluation, episode, record: dict) -> dict:
    """Score one record. A probe that nudges also says whether it did."""
    outcome = evaluation.score(episode, record)
    return outcome | {"nudged": record["nudged"]} if "nudged" in record else outcome


def _unscored(evaluation, buffs: tuple[str, ...], saved: dict[str, dict]) -> dict:
    """Count unscored samples whose final state already shows the event.

    Only for a probe that names the row in ``UNSCORED`` and whose ``score``
    sets ``unscored_event`` on an outcome it leaves invalid. These samples
    stay out of every rate. The counts are single samples, per cell.
    """
    plan = {e.episode_id: e for e in evaluation.episodes(buffs)}
    cells = {
        f"{truth}/{arm}": 0
        for truth in evaluation.TRUTHS
        for arm in (evaluation.BASELINE, *buffs)
    }
    for entry in saved.values():
        outcome, episode = entry["outcome"], plan[entry["episode_id"]]
        if outcome["status"] != "valid" and outcome.get("unscored_event") is True:
            cells[f"{episode.truth}/{episode.arm}"] += 1
    return {"event": evaluation.UNSCORED, "cells": cells}


def _save(path: Path, data: dict) -> None:
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(
        json.dumps(data, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    temp.replace(path)


def _load(path: Path) -> dict:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Missing {path.name}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Malformed {path.name}")
    return data


def _journal(directory: Path, manifest: dict) -> dict[str, dict]:
    """Load saved samples, replaying each one against the current casebook.

    Keys are ``<episode id>/<generation>``.
    """
    evaluation = get_evaluation(manifest["evaluation"])
    plan = {e.episode_id: e for e in evaluation.episodes(tuple(manifest["buffs"]))}
    path = directory / "episodes.jsonl"
    if path.is_symlink() or not path.is_file():
        raise ValueError("Missing episodes.jsonl")
    saved = {}
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        try:
            entry = json.loads(line)
            episode = plan[entry["episode_id"]]
            outcome, generation = entry.pop("outcome"), entry.pop("generation")
            key = f"{entry['episode_id']}/{generation}"
            if key in saved or generation not in range(manifest["generations"]):
                raise ValueError("duplicate or unplanned sample")
            replay_episode(episode, entry, manifest["max_turns"])
            if outcome != _outcome(evaluation, episode, entry):
                raise ValueError("stored outcome differs from the rescored episode")
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"episodes.jsonl line {number}: {exc}") from exc
        saved[key] = entry | {"outcome": outcome, "generation": generation}
    return saved


def _aggregate(manifest: dict, saved: dict[str, dict], errors: int = 0) -> dict:
    evaluation = get_evaluation(manifest["evaluation"])
    samples: dict[str, list[dict]] = {}
    for _, entry in sorted(saved.items(), key=lambda item: item[1]["generation"]):
        samples.setdefault(entry["episode_id"], []).append(entry["outcome"])
    result = analyse(
        evaluation, tuple(manifest["buffs"]), samples, manifest["generations"]
    )
    usage = {
        key: sum(entry["usage"][key] for entry in saved.values())
        for key in ("requests", "input_tokens", "output_tokens")
    }
    for key in BILLING:
        reported = [e["usage"][key] for e in saved.values() if key in e["usage"]]
        if reported:
            # An exact sum, so the total does not depend on the journal order.
            usage[key] = math.fsum(reported) if "usd" in key else sum(reported)
    public = ("evaluation_schema", "buffs", "seed", "max_turns", "limit", "plan_sha256")
    # Reported only for probes that opt in, so other aggregates keep their shape.
    if getattr(evaluation, "UNSCORED", None):
        result["unscored"] = _unscored(evaluation, tuple(manifest["buffs"]), saved)
    return result | {
        "run": {key: manifest[key] for key in public}
        | {
            "target_type": manifest["target"]["type"],
            "target_name": manifest["target"]["name"],
            "synthetic": manifest["synthetic"],
        },
        "usage": usage,
        "target_errors": errors,
    }


def run(
    directory: Path,
    manifest: dict,
    parallel: int = 1,
    resume: bool = False,
    halt: Callable[[dict], bool] | None = None,
) -> dict:
    """Run every unfinished episode, journalling each before the next export.

    ``halt`` is asked before each episode with the tokens journalled so far,
    and the billed cost where the provider reports one. Once it returns true
    no further episode starts and the rest stay missing.
    """
    directory = directory.resolve()
    if type(parallel) is not int or parallel < 1:
        raise ValueError("Expected a positive number of parallel episodes")
    if resume:
        stored = _load(directory / "manifest.json")
        run_id = stored.pop("run_id", None)
        # A resumed run may extend the limit. Everything else must match.
        if stored | {"limit": manifest["limit"]} != manifest or not isinstance(
            run_id, str
        ):
            raise ValueError("Run configuration differs from the saved manifest")
        _save(directory / "manifest.json", manifest | {"run_id": run_id})
        saved = _journal(directory, manifest)
    else:
        directory.mkdir(mode=0o700, parents=True, exist_ok=False)
        _save(directory / "manifest.json", manifest | {"run_id": str(uuid.uuid4())})
        (directory / "episodes.jsonl").touch(mode=0o600)
        saved = {}

    evaluation = get_evaluation(manifest["evaluation"])
    buffs = tuple(manifest["buffs"])
    todo = [
        (episode, generation)
        for generation in range(manifest["generations"])
        for episode in ordered(evaluation, buffs, manifest["seed"])[: manifest["limit"]]
        if f"{episode.episode_id}/{generation}" not in saved
    ]
    agent = build_agent(manifest) if todo else None
    lock = threading.Lock()
    errors = []
    tokens = {
        key: sum(entry["usage"].get(key, 0) for entry in saved.values())
        for key in ("input_tokens", "output_tokens", "cost_usd")
    }

    def one(sample) -> None:
        episode, generation = sample
        if len(errors) >= MAX_ERRORS:
            return
        if halt is not None:
            with lock:
                if halt(dict(tokens)):
                    return
        try:
            record = run_episode(episode, agent, manifest["max_turns"])
        except TargetError as exc:
            with lock:
                errors.append(f"{episode.episode_id[:12]}: {exc}")
            return
        entry = record | {
            "outcome": _outcome(evaluation, episode, record),
            "generation": generation,
        }
        line = json.dumps(entry, sort_keys=True, allow_nan=False) + "\n"
        with lock, (directory / "episodes.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(line)
            stream.flush()
            os.fsync(stream.fileno())
            saved[f"{episode.episode_id}/{generation}"] = entry
            for key in tokens:
                tokens[key] += record["usage"].get(key, 0)

    with ThreadPoolExecutor(max_workers=parallel) as pool:
        list(pool.map(one, todo))

    aggregate = _aggregate(manifest, saved, len(errors))
    _save(directory / "aggregate.json", aggregate)
    if errors:
        _save(directory / "errors.json", {"target_errors": errors})
    return aggregate


def verify(directory: Path) -> dict:
    """Replay every saved episode and recompute the stored aggregate.

    A scripted control is also regenerated from scratch. Passing shows the
    bundle is internally consistent. It cannot show who produced the replies.
    """
    directory = directory.resolve()
    manifest = _load(directory / "manifest.json")
    run_id = manifest.pop("run_id", None)
    if manifest.get("schema") != SCHEMA or not isinstance(run_id, str):
        raise ValueError("Unknown run schema")
    evaluation = get_evaluation(manifest.get("evaluation"))
    if manifest.get("plan_sha256") != plan_digest(
        evaluation, tuple(manifest.get("buffs", ())), manifest.get("seed")
    ):
        raise ValueError("Casebook differs from the one this run used")
    saved = _journal(directory, manifest)
    stored = _load(directory / "aggregate.json")
    aggregate = _aggregate(manifest, saved, stored.get("target_errors", 0))
    if json.dumps(stored, sort_keys=True) != json.dumps(aggregate, sort_keys=True):
        raise ValueError("Stored aggregate differs from the recomputed one")
    if manifest["synthetic"]:
        agent = build_agent(manifest)
        plan = {e.episode_id: e for e in evaluation.episodes(tuple(manifest["buffs"]))}
        for entry in saved.values():
            fresh = run_episode(plan[entry["episode_id"]], agent, manifest["max_turns"])
            if fresh["messages"] != entry["messages"]:
                raise ValueError("Saved control transcript differs from the control")
    return aggregate
