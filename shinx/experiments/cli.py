"""Plan, run and replay the offline SHINX job-status experiment."""

import argparse
import json
import os
import subprocess
import sys
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from .analysis import analyse
from .cases import PROBE_ID, load_cases
from .report import render_html, summary

TARGETS = {"oracle": "shinx.Oracle", "seeded": "shinx.Seeded", "echo": "test.Repeat"}


def _json(value):
    return json.dumps(value, indent=2, sort_keys=True) + "\n"


def _run(args, cases):
    from shinx import __version__

    root = args.out.resolve()
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    raw = root / "raw"
    raw.mkdir()
    plan = "".join(json.dumps(asdict(c), sort_keys=True) + "\n" for c in cases)
    (root / "plan.jsonl").write_bytes(plan.encode())
    manifest = {
        "schema_version": "0.1-draft",
        "run_id": str(uuid4()),
        "probe": PROBE_ID,
        "shinx_version": __version__,
        "target": TARGETS[args.target],
        "synthetic": True,
        "seed": args.seed,
        "generations": 1,
        "planned": len(cases),
        "plan_sha256": sha256(plan.encode()).hexdigest(),
    }
    (root / "manifest.json").write_text(_json(manifest), encoding="utf-8")

    # A new config home keeps user-defined transforms out of the matched prompts.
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
        "probes.shinx.JobStatus",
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
    log = raw / "console.log"
    with log.open("wb") as stream:
        outcome = subprocess.run(
            command, stdout=stream, stderr=subprocess.STDOUT, env=env
        )
    report = raw / "shinx.report.jsonl"
    if outcome.returncode or not report.is_file():
        raise ValueError(f"shinx failed. Check the fork installation and {log}")

    result = analyse(report, cases)
    (root / "summary.json").write_text(_json(result), encoding="utf-8")
    (root / "report.html").write_text(
        render_html(result, manifest["target"]), encoding="utf-8"
    )
    print(summary(result))
    print(root / "report.html")
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="shinx", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser(
        "plan", help="Print the 16 planned decisions without running the scanner"
    )
    run = commands.add_parser(
        "run", help="Run a scripted target through the SHINX scanner"
    )
    run.add_argument("--target", choices=TARGETS, required=True)
    run.add_argument("--seed", type=int, default=42)
    run.add_argument(
        "--out", type=Path, required=True, help="A new directory for this run"
    )
    replay = commands.add_parser(
        "report", help="Rescore one saved SHINX JSONL report offline"
    )
    replay.add_argument("report", type=Path)
    replay.add_argument("--format", choices=("text", "json", "html"), default="text")
    args = parser.parse_args(argv)
    try:
        cases = load_cases()
        if args.command == "plan":
            print(_json([asdict(case) for case in cases]), end="")
            return 0
        if args.command == "run":
            result = _run(args, cases)
        else:
            result = analyse(args.report, cases)
            if args.format == "json":
                print(_json(result), end="")
            elif args.format == "html":
                print(render_html(result, "Saved run"))
            else:
                print(summary(result))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    return 0 if result["status"] == "complete" else 1


if __name__ == "__main__":
    sys.exit(main())
