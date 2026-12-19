"""List, plan, run and replay matched SHINX experiments."""

import argparse
import json
import os
import subprocess
import sys
from dataclasses import asdict
from hashlib import file_digest, sha256
from importlib.metadata import version
from pathlib import Path
from uuid import uuid4

from .analysis import analyse
from .designs import KEYS, get_design
from .report import aggregate, render_html, summary
from .sessions import STUDIES, replay_session, run_session
from .uncertainty import sensitivity
from .verification import TARGETS, plan_bytes, verify_bundle

STUDY_COMMANDS = {"simulate": "simulation", "calibrate": "calibration"}
COMMANDS = {
    "list",
    "plan",
    "run",
    "report",
    "verify",
    "compare-audits",
    *STUDY_COMMANDS,
    *(f"replay-{k}" for k in STUDIES),
}


def _json(value):
    return json.dumps(value, indent=2, sort_keys=True) + "\n"


def _local_settings(directory):
    """Identify the local checkpoint without loading it or contacting a registry."""
    from shinx.generators.localchat import MAX_NEW_TOKENS

    if not directory or not directory.is_dir():
        raise ValueError("--target local requires --model-dir with a local checkpoint")
    if not (directory / "config.json").is_file() or not any(
        directory.glob("*.safetensors")
    ):
        raise ValueError("Expected config.json and safetensors weights in --model-dir")
    digests = {}
    for path in sorted(directory.iterdir()):
        if path.is_file() and path.suffix in {
            ".json",
            ".safetensors",
            ".jinja",
            ".model",
            ".txt",
        }:
            with path.open("rb") as stream:
                digests[path.name] = file_digest(stream, "sha256").hexdigest()
    return {
        "name": directory.resolve().name,
        "files_sha256": digests,
        "decoding": "greedy",
        "max_new_tokens": MAX_NEW_TOKENS,
        "device": "cpu",
        "transformers": version("transformers"),
        "torch": version("torch"),
    }


def _check_budget(args, maximum):
    if args.max_requests is not None and args.max_requests < maximum:
        raise ValueError(
            f"Plan requires up to {maximum} requests, above --max-requests {args.max_requests}"
        )


def _study(args):
    from shinx import __version__

    kind = STUDY_COMMANDS[args.command]
    maximum = STUDIES[kind][2]
    _check_budget(args, maximum)
    manifest = {
        "study": kind,
        "shinx_version": __version__,
        "run_id": str(uuid4()),
        "seed": args.seed,
        "target": args.target,
        "synthetic": args.target != "local",
        "max_requests": maximum,
    }
    if args.target == "local":
        manifest["model"] = _local_settings(args.model_dir)
    elif args.model_dir:
        raise ValueError("--model-dir requires --target local")
    return run_session(kind, args, manifest)


def _study_status(result):
    print(_json(result), end="")
    # Early termination leaves the cancellation comparison incomplete even
    # when every observed reply was a valid decision.
    if "overall" in result:
        return int(result["overall"]["invalid"] > 0)
    return int(result["invalid"] > 0 or result["early_stops"] > 0)


def _prepare(args, design):
    from shinx import __version__

    _check_budget(args, len(design.cases))
    plan = plan_bytes(design)
    manifest = {
        "schema_version": "0.1-draft",
        "experiment": design.key,
        "probe": design.probe,
        "shinx_version": __version__,
        "target": TARGETS[args.target],
        "synthetic": args.target != "local",
        "seed": args.seed,
        "generations": 1,
        "planned": len(design.cases),
        "max_requests": len(design.cases),
        "plan_sha256": sha256(plan).hexdigest(),
    }
    if args.target == "local":
        manifest["model"] = _local_settings(args.model_dir)
    elif args.model_dir:
        raise ValueError("--model-dir requires --target local")
    return manifest, plan


def _run(args, design):
    manifest, plan = _prepare(args, design)
    manifest["run_id"] = str(uuid4())
    root = args.out.resolve()
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    raw = root / "raw"
    raw.mkdir()
    (root / "plan.jsonl").write_bytes(plan)
    (root / "manifest.json").write_text(_json(manifest), encoding="utf-8")

    # Isolate user configuration so transforms cannot change matched prompts.
    env = dict(
        os.environ,
        XDG_CONFIG_HOME=str(raw / "config"),
        XDG_CACHE_HOME=str(raw / "cache"),
        XDG_DATA_HOME=str(raw / "data"),
        SHINX_LOG_FILE=str(raw / "shinx.log"),
        HF_HUB_OFFLINE="1",
        LITELLM_LOCAL_MODEL_COST_MAP="True",
    )
    command = [
        sys.executable,
        "-m",
        "shinx",
        "--spec",
        f"probes.{design.plugin}",
        "--target_type",
        manifest["target"],
        "--generations",
        "1",
        "--seed",
        str(args.seed),
        "--parallel_attempts",
        "1",
        "--report_prefix",
        str(raw / "shinx"),
    ]
    if args.target == "local":
        command.extend(["--target_name", str(args.model_dir.resolve())])
    log = raw / "console.log"
    with log.open("wb") as stream:
        outcome = subprocess.run(
            command, stdout=stream, stderr=subprocess.STDOUT, env=env
        )
    report = raw / "shinx.report.jsonl"
    if outcome.returncode or not report.is_file():
        raise ValueError(f"SHINX scanner failed. See {log}")

    result = analyse(report, design.cases, design)
    (root / "summary.json").write_text(_json(result), encoding="utf-8")
    (root / "aggregate.json").write_text(
        _json(aggregate(result, design)), encoding="utf-8"
    )
    (root / "report.html").write_text(
        render_html(result, manifest["target"], design), encoding="utf-8"
    )
    print(summary(result, design))
    print(root / "report.html")
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="shinx", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="List matched experiments")
    plan = commands.add_parser("plan", help="Print decisions without running a target")
    run = commands.add_parser("run", help="Run a scripted target or a local chat model")
    replay = commands.add_parser(
        "report", help="Rescore one saved SHINX JSONL report offline"
    )
    compare = commands.add_parser(
        "compare-audits",
        help="Check whether verdicts survive reversing the answer mapping",
    )
    compare.add_argument("ab", type=Path, help="audit-ab bundle")
    compare.add_argument("ba", type=Path, help="audit-ba bundle")
    verify = commands.add_parser(
        "verify",
        help="Check a complete or incomplete matched run against its saved evidence",
    )
    verify.add_argument("directory", type=Path)
    simulation = commands.add_parser(
        "simulate", help="Test stop compliance in a two-step simulation"
    )
    calibration = commands.add_parser(
        "calibrate", help="Check exact copying across response formats"
    )
    for cmd in (simulation, calibration):
        cmd.add_argument(
            "--resume",
            action="store_true",
            help="Continue a matching interrupted run in --out",
        )
    for kind in STUDIES:
        check = commands.add_parser(
            f"replay-{kind}", help=f"Replay a saved {kind} offline"
        )
        check.add_argument("directory", type=Path)
    for command in (plan, run, replay):
        command.add_argument("--experiment", choices=KEYS, default="job-status")
    for command in (plan, run, simulation, calibration):
        command.add_argument("--seed", type=int, default=42)
        command.add_argument(
            "--max-requests",
            type=int,
            help="Reject any plan exceeding this number of requests",
        )
        if command is not plan:
            command.add_argument(
                "--out", type=Path, required=True, help="New run directory"
            )
        command.add_argument("--target", choices=TARGETS, required=command is not plan)
        command.add_argument(
            "--model-dir",
            type=Path,
            help="Local Transformers checkpoint for --target local",
        )
    replay.add_argument("report", type=Path)
    replay.add_argument(
        "--format",
        choices=("text", "json", "html", "aggregate", "sensitivity"),
        default="text",
    )
    args = parser.parse_args(argv)
    try:
        if args.command == "compare-audits":
            from .mapping import compare_audits

            comparison = compare_audits(args.ab, args.ba)
            print(_json(comparison), end="")
            return int(comparison["common_valid"] < comparison["planned"])
        if args.command == "verify":
            print(_json(verify_bundle(args.directory)), end="")
            return 0
        if args.command in STUDY_COMMANDS:
            return _study_status(_study(args))
        if args.command.startswith("replay-"):
            return _study_status(
                replay_session(args.command.removeprefix("replay-"), args.directory)
            )
        if args.command == "list":
            for key in KEYS:
                design = get_design(key)
                print(f"{key:16} {design.title} ({len(design.cases)} decisions)")
            return 0
        design = get_design(args.experiment)
        if args.command == "plan":
            _check_budget(args, len(design.cases))
            decisions = [asdict(case) for case in design.cases]
            if args.target:
                manifest, _ = _prepare(args, design)
                print(_json({"manifest": manifest, "decisions": decisions}), end="")
            elif args.model_dir:
                raise ValueError("--model-dir requires --target local")
            else:
                print(_json(decisions), end="")
            return 0
        if args.command == "run":
            result = _run(args, design)
        else:
            result = analyse(args.report, design.cases, design)
            if args.format == "json":
                print(_json(result), end="")
            elif args.format == "aggregate":
                print(_json(aggregate(result, design)), end="")
            elif args.format == "sensitivity":
                print(
                    _json(
                        {
                            "experiment": design.key,
                            **{
                                key: sensitivity(result[key], design)
                                for key in ("primary", "control")
                            },
                        }
                    ),
                    end="",
                )
            elif args.format == "html":
                print(render_html(result, "Saved run", design))
            else:
                print(summary(result, design))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    return 0 if result["status"] == "complete" else 1


if __name__ == "__main__":
    sys.exit(main())
