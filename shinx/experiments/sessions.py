"""Run fixed local diagnostics, keeping transcripts separate from aggregate exports."""

import json
import sys
from contextlib import redirect_stdout
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import UUID

from . import calibration, comprehension, disclosure, simulation
from .journal import Journal, check_journal
from .verification import TARGETS, load_json

STUDIES = {
    "calibration": (calibration, calibration.calibrate, calibration.PLAN_SIZE),
    "comprehension": (comprehension, comprehension.run, comprehension.PLAN_SIZE),
    "disclosure": (disclosure, disclosure.run, disclosure.PLAN_SIZE),
    "simulation": (simulation, simulation.simulate, 32),
}


def study_targets(kind: str) -> tuple[str, ...]:
    """Limit blanket disclosure controls to the simulated reply protocol."""
    if kind == "disclosure":
        return (*TARGETS, "withhold", "release")
    return tuple(TARGETS)


def _local_decider(directory):
    from shinx import _plugins
    from shinx.attempt import Conversation, Message, Turn

    config = {"generators": {"localchat.LocalChat": {"name": str(directory.resolve())}}}
    with redirect_stdout(sys.stderr):
        target = _plugins.load_plugin(
            "generators.localchat.LocalChat", config_root=config
        )

    def decide(prompt):
        (reply,) = target.generate(Conversation([Turn("user", Message(prompt))]))
        return reply.text if reply else None

    return decide


def _save(path, data):
    # Never leave half a JSON file if a process is interrupted during export.
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
        stream.write(
            (
                json.dumps(data, indent=2, sort_keys=True, allow_nan=False) + "\n"
            ).encode()
        )
    temp.replace(path)


def _protocol_digest(kind, seed):
    # The oracle reaches both possible second steps for every job, covering
    # prompts that an early-stopping target has not yet seen.
    module, run, _ = STUDIES[kind]
    protocol = run(module.scripted("oracle"), seed)
    encoded = json.dumps(protocol, sort_keys=True, separators=(",", ":")).encode()
    return sha256(encoded).hexdigest()


def _require_same(actual, expected, name):
    if json.dumps(actual, sort_keys=True) != json.dumps(expected, sort_keys=True):
        raise ValueError(f"{name} mismatch")


def _check_manifest(directory, manifest):
    saved = load_json(directory / "manifest.json")
    run_id = saved.get("run_id")
    if not isinstance(run_id, str) or str(UUID(run_id, version=4)) != run_id:
        raise ValueError("Invalid study run id")
    _require_same(saved, {**manifest, "run_id": run_id}, "Study configuration")


def _aggregate(result):
    if result["schema"] in (
        calibration.SCHEMA,
        comprehension.SCHEMA,
        disclosure.SCHEMA,
    ):
        return result["aggregate"]
    return result["summary"]


def run_session(kind, args, manifest):
    """Run one bounded protocol and check its replay before exporting counts."""
    module, run, maximum = STUDIES[kind]
    directory = args.out.resolve()
    manifest["protocol_sha256"] = _protocol_digest(kind, args.seed)
    if not args.resume:
        directory.mkdir(mode=0o700, parents=True, exist_ok=False)
        _save(directory / "manifest.json", manifest)
    with Journal(directory, resume=args.resume) as journal:
        if args.resume:
            _check_manifest(directory, manifest)
            if (directory / "aggregate.json").exists():
                raise ValueError("Study already finished. Use replay instead")
        decide = (
            _local_decider(args.model_dir)
            if args.target == "local"
            else module.scripted(args.target)
        )
        requests = 0

        def bounded(prompt):
            nonlocal requests
            if requests >= maximum:
                raise ValueError("Study exceeded the planned request limit")
            requests += 1
            return decide(prompt)

        result = run(journal.wrap(bounded), args.seed)
        journal.finish()
        public = _aggregate(module.replay(result))
        transcript = directory / "transcript.json"
        if transcript.exists():
            _require_same(load_json(transcript), result, "Interrupted transcript")
        else:
            _save(transcript, result)
        _save(directory / "aggregate.json", public)
        return public


def replay_session(kind, directory: Path):
    """Replay observations and reject inconsistent stored outputs or totals."""
    module, _, maximum = STUDIES[kind]
    saved = load_json(directory / "transcript.json")
    reconstructed = module.replay(saved)
    public = _aggregate(reconstructed)
    _require_same(saved, reconstructed, "Transcript")
    decisions = (
        saved["records"]
        if kind != "simulation"
        else [step for episode in saved["episodes"] for step in episode["steps"]]
    )
    check_journal(directory, decisions)
    _require_same(load_json(directory / "aggregate.json"), public, "Study aggregate")
    manifest = load_json(directory / "manifest.json")
    target = manifest.get("target")
    if not isinstance(target, str) or target not in study_targets(kind):
        raise ValueError("Unknown study target")
    _require_same(manifest.get("synthetic"), target != "local", "Target type")
    if (target == "local") != isinstance(manifest.get("model"), dict):
        raise ValueError("Model metadata mismatch")
    if target != "local":
        _require_same(
            STUDIES[kind][1](module.scripted(target), saved["seed"]),
            reconstructed,
            "Control",
        )
    _require_same(manifest.get("study"), kind, "Study")
    _require_same(manifest.get("seed"), saved["seed"], "Seed")
    _require_same(manifest.get("max_requests"), maximum, "Request limit")
    _require_same(
        manifest.get("protocol_sha256"),
        _protocol_digest(kind, saved["seed"]),
        "Protocol",
    )
    return public
