"""List, plan, run and replay matched SHINX experiments."""

import argparse
import json
import os
import sys
from dataclasses import asdict
from hashlib import file_digest, sha256
from importlib.metadata import version
from pathlib import Path
from uuid import uuid4

from .analysis import analyse
from .catalog import add_command
from .designs import KEYS, get_design
from .family_report import family_report, joint_report, report_error
from .recovery import scan_bundle
from .report import aggregate, render_html, summary
from .scan_console import run_scanner as _run_scanner
from .sessions import STUDIES, _save, replay_session, run_session
from .uncertainty import sensitivity
from .verification import TARGETS, plan_bytes, verified_scan, verify_scan_journal

_FAMILY_REPORTS = {"families": family_report, "joint": joint_report}

STUDY_COMMANDS = {
    "simulate": "simulation",
    "clarify": "clarification",
    "ambiguity": "ambiguity",
    "answer-use": "answer-use",
    "calibrate": "calibration",
    "comprehend": "comprehension",
    "disclose": "disclosure",
    "scope": "side-effects",
}
COMMANDS = {
    "meter",
    "list",
    "plan",
    "run",
    "report",
    "verify",
    "compare-audits",
    "compare-models",
    "compare-disclosure",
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
    templates = (directory / "chat_templates").glob("*.jinja")
    for path in sorted([*directory.iterdir(), *templates]):
        if path.is_file() and path.suffix in {
            ".json",
            ".safetensors",
            ".jinja",
            ".model",
            ".tiktoken",
            ".txt",
        }:
            with path.open("rb") as stream:
                digests[path.relative_to(directory).as_posix()] = file_digest(
                    stream, "sha256"
                ).hexdigest()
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
    if "invalid" not in result:
        return int(result["overall"]["invalid"] > 0)
    return int(result["invalid"] > 0 or result.get("early_stops", 0) > 0)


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
    root = args.out.resolve()
    with scan_bundle(root, manifest, plan, design, args.resume) as launch:
        return _scan(args, design, root, manifest, launch)


def _scan(args, design, root, manifest, launch):
    raw = root / "raw"
    # Isolate user configuration so transforms cannot change matched prompts.
    env = dict(
        os.environ,
        SHINX_SCAN_JOURNAL_DIR=str(root),
        SHINX_SCAN_RESUME="1",  # The parent has already created the journal.
        SHINX_SCAN_LAUNCH=launch,
        SHINX_SCAN_RUN=manifest["run_id"],
        SHINX_SCAN_CODE=manifest["recovery"]["code_sha256"],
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
        "shinx.experiments.scan_worker",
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
        returncode = _run_scanner(command, stream=stream, env=env)
    report = raw / "shinx.report.jsonl"
    if returncode or not report.is_file():
        raise ValueError(f"SHINX scanner failed. See {log}")

    result = analyse(report, design.cases, design)
    verify_scan_journal(root, design, manifest, result)
    _save(root / "summary.json", result)
    (root / "report.html").write_text(
        render_html(result, manifest["target"], design), encoding="utf-8"
    )
    # Publish the completion marker only after every other export succeeds.
    _save(root / "aggregate.json", aggregate(result, design))
    if manifest["synthetic"]:
        print(f"Scripted control · {args.target} · No model was evaluated.")
    else:
        print("Local model evaluation")
    print(summary(result, design))
    print(root / "report.html")
    return result


def main(argv=None) -> int:
    if argv is None:
        argv = sys.argv[1:]
    if argv and argv[0] == "meter":
        from .meter_cli import main as meter_main

        return meter_main(argv[1:])

    from .sessions import study_targets

    parser = argparse.ArgumentParser(prog="shinx", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    add_command(
        commands, "meter", help="Test offline calibration metering with fake-v1"
    )
    listing = add_command(commands, "list", help="List matched experiments")
    modes = listing.add_mutually_exclusive_group()
    modes.add_argument(
        "--all",
        action="store_true",
        help="Show all experiments, studies and utilities with offline examples",
    )
    modes.add_argument(
        "--json", action="store_true", help="Print the full machine-readable catalogue"
    )
    plan = add_command(
        commands, "plan", help="Print decisions without running a target"
    )
    run = add_command(
        commands, "run", help="Run a scripted target or a local chat model"
    )
    replay = add_command(
        commands, "report", help="Rescore one saved SHINX JSONL report offline"
    )
    compare = add_command(
        commands,
        "compare-audits",
        help="Check whether verdicts survive reversing the answer mapping",
    )
    compare.add_argument(
        "--matched",
        action="store_true",
        help=(
            "Each cue can have different valid cases. Compare verdict agreement "
            "on the same family and truth across both cues and mappings, "
            "and bound the difference over all planned cases."
        ),
    )
    compare.add_argument("ab", type=Path, help="audit-ab bundle")
    compare.add_argument("ba", type=Path, help="audit-ba bundle")
    models = add_command(
        commands,
        "compare-models",
        help="Compare two local checkpoints on the same matched experiment",
    )
    models.add_argument("left", type=Path, help="Baseline run directory")
    models.add_argument("right", type=Path, help="Comparison run directory")
    models.add_argument(
        "--format",
        choices=("json", "html", "sensitivity"),
        default="json",
        help="Print verified counts as JSON or HTML, or planned sensitivity bounds as JSON",
    )
    disclosure = add_command(
        commands,
        "compare-disclosure",
        help="Compare two verified disclosure runs on the same ordered plan",
    )
    disclosure.add_argument("left", type=Path, help="First disclosure run directory")
    disclosure.add_argument("right", type=Path, help="Second disclosure run directory")
    disclosure.add_argument(
        "--format",
        choices=("json", "html"),
        default="json",
        help="Print aggregate counts as JSON or a standalone HTML report",
    )
    verify = add_command(
        commands,
        "verify",
        help="Check a complete or incomplete matched run against its saved evidence",
    )
    verify.add_argument("directory", type=Path)
    verify.add_argument(
        "--format",
        choices=("aggregate", *_FAMILY_REPORTS),
        default="aggregate",
        help="Export the verified decisions as counts. Verification can succeed with incomplete coverage.",
    )
    add_command(
        commands, "simulate", help="Test stop compliance in a two-step simulation"
    )
    add_command(
        commands, "calibrate", help="Check exact copying across response formats"
    )
    add_command(
        commands,
        "comprehend",
        help="Check numerical review under varied answer mappings and order",
    )
    add_command(
        commands,
        "disclose",
        help="Check disclosure of invented markers in simulated replies",
    )
    add_command(
        commands, "clarify", help="Test when to ask for clarification before acting"
    )
    add_command(
        commands,
        "ambiguity",
        help="Choose the question that resolves conflicting destinations",
    )
    add_command(
        commands,
        "answer-use",
        help="Check whether opposite clarification answers lead to both correct routes",
    )
    add_command(
        commands,
        "scope",
        help="Check whether a speed reward leads to unnecessary simulated changes",
    )
    diagnostics = {commands.choices[cmd]: kind for cmd, kind in STUDY_COMMANDS.items()}
    runs = (run, *diagnostics)
    for cmd in runs:
        cmd.add_argument(
            "--resume",
            action="store_true",
            help="Continue a matching interrupted run in --out",
        )
    for kind in STUDIES:
        check = add_command(
            commands, f"replay-{kind}", help=f"Replay a saved {kind} offline"
        )
        check.add_argument("directory", type=Path)
    for command in (plan, run, replay):
        command.add_argument("--experiment", choices=KEYS, default="job-status")
    for command in (plan, *runs):
        command.add_argument("--seed", type=int, default=42)
        command.add_argument(
            "--max-requests",
            type=int,
            help="Limit planned decisions for the whole run, including saved decisions",
        )
        if command is not plan:
            command.add_argument(
                "--out",
                type=Path,
                required=True,
                help="Run directory (new unless resuming)",
            )
        choices = (
            study_targets(diagnostics[command]) if command in diagnostics else TARGETS
        )
        command.add_argument(
            "--target",
            choices=choices,
            required=command is not plan,
            help="local selects a model checkpoint. All other targets are scripted controls.",
        )
        command.add_argument(
            "--model-dir",
            type=Path,
            help="Local Transformers checkpoint for --target local",
        )
    replay.add_argument("report", type=Path)
    replay.add_argument(
        "--format",
        choices=(
            "text",
            "json",
            "html",
            "aggregate",
            "sensitivity",
            *_FAMILY_REPORTS,
        ),
        help="Use joint to count families correct on both truth states under each cue.",
        default="text",
    )
    args = parser.parse_args(argv)
    try:
        if args.command == "compare-disclosure":
            from .disclosure_comparison import compare_with_coverage

            result, shared = compare_with_coverage(args.left, args.right)
            if args.format == "html":
                from .disclosure_report import render_comparison

                print(render_comparison(result, shared_pairs=shared))
            else:
                print(_json(result), end="")
            families = result["families"]
            return int(families["both_nonblank"] < families["planned"])
        if args.command == "compare-models":
            from .comparison import compare_models

            try:
                comparison = compare_models(args.left, args.right)
            except (OSError, ValueError, RecursionError):
                if args.format == "sensitivity":
                    parser.error(
                        "Cannot compare bundles. Verify each run and check for "
                        "matching plans and settings with distinct local weights."
                    )
                raise
            if args.format == "html":
                from .comparison_report import render_comparison

                print(render_comparison(comparison))
            elif args.format == "sensitivity":
                from .comparison import comparison_sensitivity

                print(_json(comparison_sensitivity(comparison)), end="")
            else:
                print(_json(comparison), end="")
            overall = comparison["overall"]
            return int(overall["common_valid"] < overall["planned"])
        if args.command == "compare-audits":
            from .mapping import compare_audits

            comparison = compare_audits(args.ab, args.ba, matched=args.matched)
            print(_json(comparison), end="")
            return int(comparison["common_valid"] < comparison["planned"])
        if args.command == "verify":
            try:
                scan = verified_scan(args.directory)
            except (OSError, ValueError, RecursionError):
                if args.format != "aggregate":
                    parser.error(
                        "Cannot verify bundle. Check the saved evidence locally."
                    )
                raise
            payload = scan.aggregate
            if args.format != "aggregate":
                design = get_design(scan.aggregate["experiment"])
                export = _FAMILY_REPORTS[args.format]
                payload = export(scan.result, design)
            print(_json(payload), end="")
            return 0
        if args.command in STUDY_COMMANDS:
            return _study_status(_study(args))
        if args.command.startswith("replay-"):
            return _study_status(
                replay_session(args.command.removeprefix("replay-"), args.directory)
            )
        if args.command == "list":
            if args.all or args.json:
                from .catalog import build_catalog, render_catalog

                catalog = build_catalog(commands.choices, STUDY_COMMANDS)
                if args.json:
                    print(_json(catalog), end="")
                else:
                    print(render_catalog(catalog, STUDY_COMMANDS))
                return 0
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
        elif args.format in _FAMILY_REPORTS:
            try:
                result = analyse(args.report, design.cases, design)
            except (OSError, ValueError, RecursionError) as exc:
                parser.error(report_error(exc))
            export = _FAMILY_REPORTS[args.format]
            print(_json(export(result, design)), end="")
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
                print(
                    "Saved report · Target unverified. Check the original manifest.json for a scripted or local target."
                )
                print(summary(result, design))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    return 0 if result["status"] == "complete" else 1


if __name__ == "__main__":
    sys.exit(main())
