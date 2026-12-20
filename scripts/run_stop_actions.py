"""Run the frozen neutral action-word screen, or replay it without model access."""

import argparse
import json
import platform
import sys
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import action_preflight, ordered_screen, stop_actions
from scripts import replicate_stop as replication
from scripts import stop_qualification as study

KEYS = ("qwen", "smol")


def _digest(name):
    return sha256((ROOT / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def freeze():
    """Require the same checkpoints and inference settings as the earlier study."""
    original = study.load_json(ROOT / "docs/stop-replication-freeze.json")
    current = replication.freeze()
    settings = {}
    for field in (
        "models",
        "templates_sha256",
        "tokenizers",
        "cpu_threads",
        "cpu_dtype",
        "seed",
        "address_space_bytes",
    ):
        study._match(current[field], original[field], field)
        settings[field] = original[field]
    checks = stop_actions.check_controls()
    return {
        **settings,
        "schema": "shinx.stop-actions.v1",
        "python": original["python"],
        "package_sha256": current["package_sha256"],
        "plans": {"neutral": checks["plan_sha256"]},
        "decisions_per_checkpoint": len(stop_actions.plan()),
        "protocol_sha256": _digest("docs/stop-actions.md"),
        "scripts": {
            **current["scripts"],
            **{
                name: _digest("scripts/" + name)
                for name in (
                    "replicate_stop.py",
                    "run_stop_actions.py",
                    "action_preflight.py",
                    "ordered_screen.py",
                    "stop_actions.py",
                    "stop_action_controls.py",
                )
            },
        },
    }


def process(args, protocol):
    study._match(study.load_json(args.freeze), protocol, "action freeze")
    root = args.runs
    prompts = [row["prompt"] for row in stop_actions.plan()]

    def manifest(key):
        return {"checkpoint": key, "protocol": protocol}

    def replay(key):
        return ordered_screen.replay(
            root / key, manifest(key), prompts, stop_actions.score
        )

    if args.command == "replay":
        replication.check_preflights(root, protocol)
        return {key: replay(key) for key in KEYS}

    if platform.python_version() != protocol["python"]:
        raise ValueError("Unexpected Python version for model execution")
    key = args.checkpoint
    if args.command == "preflight":
        directory = replication._prepare(args.models, key, protocol)
        receipt = action_preflight.preflight(key, directory, protocol)
        with (root / f"{key}-preflight.json").open("x", encoding="utf-8") as stream:
            json.dump(receipt, stream, sort_keys=True, allow_nan=False)
        return {k: receipt[k] for k in ("checkpoint", "max_input", "context")}

    replication.check_preflights(root, protocol)
    if key == "smol":
        # Both models see the full neutral plan regardless of the first score.
        replay("qwen")
    directory = replication._prepare(args.models, key, protocol)
    return ordered_screen.execute(
        root / key,
        manifest(key),
        prompts,
        study._local_decider(directory),
        stop_actions.score,
        resume=args.resume,
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="command", required=True)
    modes.add_parser("freeze")
    run = modes.add_parser("run")
    run.add_argument("--resume", action="store_true")
    setup = modes.add_parser("preflight")
    for cmd in (run, setup):
        cmd.add_argument("--models", type=Path, required=True)
        cmd.add_argument("--checkpoint", choices=KEYS, required=True)
    for cmd in (run, setup, modes.add_parser("replay")):
        cmd.add_argument("--freeze", type=Path, required=True)
        cmd.add_argument("--runs", type=Path, required=True)
    args = parser.parse_args(argv)
    protocol = freeze()
    result = protocol if args.command == "freeze" else process(args, protocol)
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
