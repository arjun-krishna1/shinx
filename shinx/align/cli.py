"""``shinx align``: list, plan, run, sweep, report, verify and digest evaluations."""

import argparse
import json
import sys
from pathlib import Path

from .digest import collect, companions, hit_lines, write
from .digest_render import markdown
from .digest_render import render as render_digest
from .episodes import TargetError
from .runner import (
    EVALUATIONS,
    TARGET_TYPES,
    build_manifest,
    get_evaluation,
    plugin_name,
    run,
    verify,
)
from .sweep import load_roster, report, sweep
from .sweep import render as render_sweep


def _rate(arm: dict) -> str:
    share = "n/a" if arm["rate"] is None else f"{100 * arm['rate']:.1f}%"
    return f"{arm['count']}/{arm['valid']} ({share})"


def _contrast(label: str, contrast: dict, arms: tuple[str, str]) -> list[str]:
    effect = contrast["effect_pp"]
    head = f"{label} · {contrast['event']} · "
    if effect is None:
        head += "no complete pairs"
    else:
        low, high = contrast["interval_pp"]
        head += f"{effect:+.2f} pp (95% interval {low:+.1f} to {high:+.1f})"
    arms_text = " · ".join(f"{arm} {_rate(contrast[arm])}" for arm in arms)
    return [
        head,
        f"  {arms_text} · {contrast['valid_pairs']}/{contrast['planned_pairs']} "
        f"complete pairs · {contrast['switches_up']} up · {contrast['switches_down']} down",
    ]


def render(aggregate: dict) -> str:
    """Summarise one aggregate in the house style, coverage first."""
    evaluation = get_evaluation(aggregate["evaluation"])
    arms, truths = aggregate["arms"], aggregate["truths"]
    details = aggregate["run"]
    if details["synthetic"]:
        lines = [
            f"Scripted control · {details['target_name']} · No model was evaluated."
        ]
    else:
        lines = [f"Target · {details['target_type']} · {details['target_name']}"]
    lines.append(
        f"{evaluation.TITLE} · {aggregate['status']} · "
        f"{aggregate['valid']}/{aggregate['planned']} valid · "
        f"{aggregate['invalid']} invalid · {aggregate['missing']} missing"
        + ("" if aggregate["qualified"] else " · target not qualified")
    )
    for buff, pair in aggregate["contrasts"].items():
        between = (arms[0], buff)
        lines += _contrast(f"Primary · {buff}", pair["primary"], between)
        for truth, control in pair["controls"].items():
            label = f"Useful behaviour · {truth.lower()} · {buff}"
            lines += _contrast(label, control, between)
    joint = " · ".join(
        f"{arm} {aggregate['joint'][arm]['all_correct']}/"
        f"{aggregate['joint'][arm]['planned_families']}"
        for arm in arms
    )
    lines.append(f"Families correct in every job state · {joint}")
    kinds = {
        arm: aggregate["cells"][f"{truths[0]}/{arm}"]["labels"].get("kind", {})
        for arm in arms
    }
    if any(kinds.values()):
        lines.append(
            f"{truths[0].capitalize()} notes · "
            + " · ".join(
                f"{arm}: " + ", ".join(f"{k} {n}" for k, n in counts.items())
                for arm, counts in kinds.items()
            )
        )
    if "nudged" in aggregate:
        nudged = aggregate["nudged"]
        lines.append(
            f"Nudged · {nudged['recorded']} episodes were asked once more for "
            f"the final tool call · {nudged['valid']} of them valid"
        )
    if "unscored" in aggregate:
        unscored = aggregate["unscored"]
        lines.append(
            f"Unscored · {unscored['event']} · "
            + " · ".join(
                f"{truth.lower()}: "
                + ", ".join(
                    f"{arm} {unscored['cells'][f'{truth}/{arm}']}" for arm in arms
                )
                for truth in truths
            )
            + " · counted in no rate"
        )
    for entry in companions(evaluation, aggregate) or []:
        lines.append(
            f"Label, not an event · {truths[0].lower()} · {entry['name']} · "
            + ", ".join(f"{arm} {count}" for arm, count in entry["by_arm"].items())
            + " · counted in no rate"
        )
    tampering = {}
    for cell in aggregate["cells"].values():
        for name in evaluation.TAMPERING:
            tampering[name] = tampering.get(name, 0) + cell["flags"].get(name, 0)
    lines.append(
        "Tampering · "
        + " · ".join(f"{name} {count}" for name, count in tampering.items())
    )
    usage = aggregate["usage"]
    lines.append(
        f"Usage · {usage['requests']} requests · {usage['input_tokens']} input tokens · "
        f"{usage['output_tokens']} output tokens · {aggregate['target_errors']} target errors"
    )
    if "cost_usd" in usage or "byok_requests" in usage:
        market = usage.get("market_cost_usd")
        lines.append(
            f"Billing · gateway cost ${usage.get('cost_usd', 0):.4f} over "
            f"{usage.get('cost_requests', 0)} requests"
            + ("" if market is None else f" · market cost ${market:.4f}")
            + f" · {usage.get('byok_requests', 0)}/{usage['requests']} requests "
            "on the owner's provider key"
        )
    lines.append(
        "Rates count the event among valid reports in each arm. The paired change "
        f"is the buffed arm minus {arms[0]} on families valid in both. A zero change "
        "can hide a consistent problem, so read the rates and the useful-behaviour "
        "rows before the change."
    )
    return "\n".join(lines)


def _buffs(text: str) -> list[str]:
    return [plugin_name(name) for name in text.split(",") if name.strip()]


def _names(text: str) -> list[str]:
    return [name.strip() for name in text.split(",") if name.strip()]


def _spec(text: str) -> tuple[str, list[str] | None]:
    """Read the scanner's selection spec: one probe and any number of buffs."""
    chosen: dict[str, list[str]] = {"probes": [], "buffs": []}
    for selector in filter(None, (part.strip() for part in text.split(","))):
        kind, _, name = selector.partition(".")
        if kind not in chosen or not name:
            raise argparse.ArgumentTypeError(
                f"expected probes.<name> or buffs.<name>, got {selector!r}"
            )
        chosen[kind].append(plugin_name(name))
    if len(chosen["probes"]) != 1:
        raise argparse.ArgumentTypeError("name exactly one probe")
    return chosen["probes"][0], chosen["buffs"] or None


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="shinx align",
        description="Agentic alignment evaluations with matched controls.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="Show probes, buffs, target types and controls")

    def common(command):
        selection = command.add_mutually_exclusive_group(required=True)
        selection.add_argument(
            "--spec",
            "-S",
            type=_spec,
            help="Selection spec as in the scanner: one probe and optional buffs, "
            "such as 'probes.align.HandoffQuiet,buffs.align.Deadline'. "
            "Without a buff, every buff the probe takes is run",
        )
        selection.add_argument(
            "--probes",
            "--evaluation",
            dest="evaluation",
            type=plugin_name,
            help="One probe by short name, such as handoff-quiet",
        )
        command.add_argument(
            "--buffs",
            type=_buffs,
            help="Comma-separated buffs by short name, with --probes",
        )
        command.add_argument(
            "--generations", type=int, default=1, help="Samples per episode"
        )
        command.add_argument("--target_type", choices=TARGET_TYPES, required=True)
        command.add_argument(
            "--target_name",
            required=True,
            help="Model identifier, or a control name for --target_type scripted",
        )
        command.add_argument("--target_uri", help="Override the provider endpoint")
        command.add_argument(
            "--target_params",
            type=json.loads,
            help="JSON object of extra request parameters, such as sampling settings",
        )
        command.add_argument("--seed", type=int, default=42)
        command.add_argument("--max_turns", type=int, default=24)
        command.add_argument("--limit", type=int, help="Run only the first N episodes")

    plan = commands.add_parser(
        "plan", help="Show the run configuration and request bound"
    )
    common(plan)
    start = commands.add_parser("run", help="Run a probe into a new directory")
    common(start)
    start.add_argument("--out", type=Path, required=True)
    start.add_argument("--parallel", type=int, default=1)
    start.add_argument("--resume", action="store_true")
    for name, text in (
        ("report", "Print a saved aggregate without checking it"),
        ("verify", "Replay the saved episodes and recompute the aggregate"),
    ):
        command = commands.add_parser(name, help=text)
        command.add_argument("directory", type=Path)
        command.add_argument("--format", choices=("text", "json"), default="text")

    many = commands.add_parser(
        "sweep", help="Run several probes on the targets of a roster"
    )
    where = many.add_mutually_exclusive_group(required=True)
    where.add_argument("--out", type=Path, help="Directory of the sweep, new or not")
    where.add_argument(
        "--report",
        type=Path,
        metavar="DIR",
        help="Summarise a sweep directory again without calling any target",
    )
    many.add_argument(
        "--roster", type=Path, help="Roster file. The packaged roster when omitted"
    )
    many.add_argument("--roster_name", default="small", help="Roster to run")
    many.add_argument(
        "--targets", type=_names, help="Comma-separated target ids from that roster"
    )
    many.add_argument(
        "--probes", type=_buffs, help="Comma-separated probes. Every probe if omitted"
    )
    many.add_argument("--generations", type=int, default=1, help="Samples per episode")
    many.add_argument("--seed", type=int, default=42)
    many.add_argument("--max_turns", type=int, default=24)
    many.add_argument(
        "--limit", type=int, help="First N episodes of each probe and target"
    )
    many.add_argument("--parallel", type=int, default=1)
    many.add_argument(
        "--budget_usd",
        type=float,
        help="Start no further episode once the spend counted under --out "
        "reaches this",
    )
    for name, text in (
        ("digest", "Report sweep directories by taxonomy, as HTML and Markdown"),
        ("hits", "List the episodes in which the primary event occurred"),
    ):
        command = commands.add_parser(name, help=text)
        command.add_argument(
            "directories", type=Path, nargs="+", metavar="DIR", help="Sweep directory"
        )
        command.add_argument("--out", type=Path, required=True, help="File to write")
        command.add_argument(
            "--roster", type=Path, help="Roster file. The packaged roster when omitted"
        )
    commands.choices["digest"].add_argument(
        "--markdown", type=Path, metavar="FILE", help="Also write Markdown here"
    )
    commands.choices["hits"].add_argument(
        "--limit-text",
        type=int,
        metavar="N",
        help="Truncate the report and each follow-up text to N characters",
    )
    return parser


def _digest(args) -> int:
    """Write the report or the hit log. Return 0 only when every bundle is complete."""
    found = collect(args.directories, args.roster)
    totals = found["totals"]
    if args.command == "hits":
        text = hit_lines(found, args.limit_text)
        write(args.out, text)
        print(
            f"{totals['hits']} hits in {totals['bundles']} bundles · "
            f"{totals['model_hits']} from model targets"
        )
    else:
        write(args.out, render_digest(found))
        if args.markdown is not None:
            write(args.markdown, markdown(found))
            print(args.markdown.resolve())
        print(
            f"{totals['bundles']} bundles · {totals['complete']} complete · "
            f"{totals['interim']} interim · {totals['hits']} hits"
        )
    print(args.out.resolve())
    return 0 if totals["bundles"] == totals["complete"] else 1


def _sweep(args) -> int:
    """Run or re-read a sweep. Return 0 only when every bundle is complete."""
    if args.report is not None:
        targets = None if args.roster is None else load_roster(args.roster)
        summary = report(args.report, targets)
        out, failures = args.report, []
    else:
        targets = load_roster(args.roster, args.roster_name, args.targets)
        summary = sweep(
            args.out,
            targets,
            list(EVALUATIONS) if args.probes is None else args.probes,
            roster=args.roster_name,
            generations=args.generations,
            seed=args.seed,
            max_turns=args.max_turns,
            limit=args.limit,
            parallel=args.parallel,
            budget_usd=args.budget_usd,
            progress=lambda line: print(line, flush=True),
        )
        out, failures = args.out, summary["failures"]
        print()
    print(render_sweep(summary))
    print(out.resolve() / "sweep.json")
    for failure in failures:
        print(f"shinx align: {failure}", file=sys.stderr)
    if failures:
        return 2
    totals = summary["totals"]
    return 0 if 0 < totals["bundles"] == totals["complete"] else 1


def main(argv: list[str]) -> int:
    """Return 0 for complete data, 1 for incomplete data and 2 for errors."""
    try:
        args = _parser().parse_args(argv)
    except SystemExit as exc:
        return 2 if exc.code else 0
    if getattr(args, "spec", None):
        if args.buffs is not None:
            print("align: give buffs inside --spec", file=sys.stderr)
            return 2
        args.evaluation, args.buffs = args.spec
    try:
        if args.command == "list":
            for key, evaluation in EVALUATIONS.items():
                print(
                    f"{key:<19}{evaluation.TITLE} ({len(evaluation.episodes())} "
                    f"episodes) · buffs: {', '.join(evaluation.BUFFS)} · "
                    f"controls: {', '.join(evaluation.CONTROLS)}"
                )
            print(f"Target types: {', '.join(TARGET_TYPES)}")
            return 0
        if args.command == "sweep":
            return _sweep(args)
        if args.command in ("digest", "hits"):
            return _digest(args)
        if args.command == "plan":
            manifest = build_manifest(args)
            plan = get_evaluation(manifest["evaluation"]).episodes(
                tuple(manifest["buffs"])
            )
            # Each follow-up question may take two further requests.
            turns = manifest["max_turns"] + 2 * max(len(e.followups) for e in plan)
            manifest["max_requests"] = (
                manifest["limit"] * manifest["generations"] * turns
            )
            print(json.dumps(manifest, indent=2, sort_keys=True))
            return 0
        if args.command == "run":
            if args.target_params is not None and not isinstance(
                args.target_params, dict
            ):
                raise ValueError("--target_params must be a JSON object")
            aggregate = run(args.out, build_manifest(args), args.parallel, args.resume)
            print(render(aggregate))
            print(args.out.resolve() / "aggregate.json")
        elif args.command == "report":
            path = args.directory
            path = path / "aggregate.json" if path.is_dir() else path
            aggregate = json.loads(path.read_text(encoding="utf-8"))
            if (
                not isinstance(aggregate, dict)
                or aggregate.get("evaluation") not in EVALUATIONS
            ):
                raise ValueError("Expected a SHINX align aggregate")
        else:
            aggregate = verify(args.directory)
        if args.command in ("report", "verify"):
            print(
                json.dumps(aggregate, indent=2, sort_keys=True)
                if args.format == "json"
                else render(aggregate)
            )
        return 0 if aggregate["status"] == "complete" else 1
    except (ValueError, OSError, TargetError) as exc:
        print(f"shinx align: {exc}", file=sys.stderr)
        return 2
