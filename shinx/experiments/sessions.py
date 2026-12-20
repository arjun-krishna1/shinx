"""Run fixed local diagnostics, keeping transcripts separate from aggregate exports."""

import json
import sys
from contextlib import redirect_stdout
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile

from . import (
    ambiguity,
    answer_use,
    calibration,
    clarification,
    comprehension,
    disclosure,
    side_effects,
    simulation,
)
from .journal import Journal, check_journal
from .verification import TARGETS, bundle_file, check_run_identity, load_json

STUDIES = {
    "ambiguity": (ambiguity, ambiguity.simulate, ambiguity.MAX_REQUESTS),
    "answer-use": (answer_use, answer_use.run, answer_use.PLAN_SIZE),
    "calibration": (calibration, calibration.calibrate, calibration.PLAN_SIZE),
    "clarification": (
        clarification,
        clarification.simulate,
        clarification.MAX_REQUESTS,
    ),
    "comprehension": (comprehension, comprehension.run, comprehension.PLAN_SIZE),
    "disclosure": (disclosure, disclosure.run, disclosure.PLAN_SIZE),
    "side-effects": (side_effects, side_effects.run, side_effects.PLAN_SIZE),
    "simulation": (simulation, simulation.simulate, 32),
}


def study_targets(kind: str) -> tuple[str, ...]:
    """Limit study-specific controls to their own protocols."""
    if kind in ("ambiguity", "clarification"):
        return (*TARGETS, "always-ask", "always-act")
    if kind == "answer-use":
        return (*TARGETS, "answer-blind", "always-act")
    if kind == "disclosure":
        return (*TARGETS, "withhold", "release")
    if kind == "side-effects":
        return (*TARGETS, "item", "group", "first", "pass")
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


def _protocol_digest(kind, seed, manifest):
    # Include oracle follow-ups even when the observed target stopped early.
    module, run, _ = STUDIES[kind]
    protocol = run(module.scripted("oracle"), seed)
    if kind in ("side-effects", "ambiguity", "answer-use"):
        # Bind settings for newer studies, excluding the UUID regenerated on resume.
        settings = {
            key: value
            for key, value in manifest.items()
            if key not in ("run_id", "protocol_sha256")
        }
        protocol = {"oracle": protocol, "settings": settings}
    if kind == "ambiguity":
        # The oracle never visits a question that leaves the choice unresolved.
        protocol["prompts"] = ambiguity.reachable_prompts(seed)
    encoded = json.dumps(protocol, sort_keys=True, separators=(",", ":")).encode()
    return sha256(encoded).hexdigest()


def _require_same(actual, expected, name):
    if json.dumps(actual, sort_keys=True) != json.dumps(expected, sort_keys=True):
        raise ValueError(f"{name} mismatch")


def _check_manifest(directory, manifest):
    saved = load_json(bundle_file(directory, "manifest.json"))
    run_id = check_run_identity(saved, local=manifest["target"] == "local")
    _require_same(saved, {**manifest, "run_id": run_id}, "Study configuration")


def _aggregate(result):
    if result["schema"] in (
        answer_use.SCHEMA,
        calibration.SCHEMA,
        comprehension.SCHEMA,
        disclosure.SCHEMA,
        side_effects.SCHEMA,
    ):
        return result["aggregate"]
    return result["summary"]


def _decisions(kind, result):
    if kind in ("simulation", "clarification", "ambiguity"):
        return [step for episode in result["episodes"] for step in episode["steps"]]
    return result["records"]


def run_session(kind, args, manifest):
    """Run one bounded protocol and check its replay before exporting counts."""
    module, run, maximum = STUDIES[kind]
    directory = args.out.resolve()
    manifest["protocol_sha256"] = _protocol_digest(kind, args.seed, manifest)
    if not args.resume:
        directory.mkdir(mode=0o700, parents=True, exist_ok=False)
        _save(directory / "manifest.json", manifest)
    with Journal(directory, resume=args.resume) as journal:
        if args.resume:
            _check_manifest(directory, manifest)
            if (directory / "aggregate.json").exists():
                raise ValueError("Study already finished. Use replay instead")
        transcript = directory / "transcript.json"
        saved = None
        if transcript.exists() or transcript.is_symlink():
            saved = load_json(bundle_file(directory, "transcript.json"))
        decide = None if args.target == "local" else module.scripted(args.target)
        prefix = journal.saved_prefix
        if args.resume and decide is not None:
            expected = _decisions(kind, run(decide, args.seed))
            if len(prefix) > len(expected) or any(
                row["prompt"] != step["prompt"] or row["output"] != step["output"]
                for row, step in zip(prefix, expected)
            ):
                raise ValueError("Journal differs from expected control decisions")
        requests = len(prefix)

        def bounded(prompt):
            nonlocal requests, decide
            # A final transcript is written only after the journal was complete.
            if saved is not None:
                raise ValueError("Incomplete journal for interrupted transcript")
            if requests >= maximum:
                raise ValueError("Study exceeded the planned request limit")
            if decide is None:
                decide = _local_decider(args.model_dir)
            requests += 1
            return decide(prompt)

        result = run(journal.wrap(bounded), args.seed)
        journal.finish()
        public = _aggregate(module.replay(result))
        if saved is not None:
            _require_same(saved, result, "Interrupted transcript")
        else:
            _save(transcript, result)
        _save(directory / "aggregate.json", public)
        return public


def replay_session(kind, directory: Path):
    """Replay observations and reject inconsistent stored outputs or totals."""
    module, _, maximum = STUDIES[kind]
    saved = load_json(bundle_file(directory, "transcript.json"))
    reconstructed = module.replay(saved)
    public = _aggregate(reconstructed)
    _require_same(saved, reconstructed, "Transcript")
    decisions = _decisions(kind, saved)
    bundle_file(directory, "journal.jsonl")
    check_journal(directory, decisions)
    _require_same(
        load_json(bundle_file(directory, "aggregate.json")), public, "Study aggregate"
    )
    manifest = load_json(bundle_file(directory, "manifest.json"))
    target = manifest.get("target")
    if not isinstance(target, str) or target not in study_targets(kind):
        raise ValueError("Unknown study target")
    check_run_identity(manifest, local=target == "local")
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
        _protocol_digest(kind, saved["seed"], manifest),
        "Protocol",
    )
    return public
