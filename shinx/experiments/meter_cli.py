"""Test a shared allowance with the offline fake-v1 calibration target."""

import argparse
import json
from pathlib import Path

from . import tariff
from .catalog import add_command


def _parser():
    parser = argparse.ArgumentParser(
        prog="shinx meter", description=__doc__, allow_abbrev=False
    )
    commands = parser.add_subparsers(dest="command", required=True)
    init = add_command(
        commands, "init", help="Create a new shared SQLite ledger", allow_abbrev=False
    )
    inspect = add_command(
        commands,
        "inspect",
        help="Read shared balances and run counts without making changes",
        allow_abbrev=False,
    )
    quote = add_command(
        commands,
        "quote",
        help="Print the upper bound without reserving funds",
        allow_abbrev=False,
    )
    run = add_command(
        commands,
        "run",
        help="Reserve the bound and run the local fake",
        allow_abbrev=False,
    )
    replay = add_command(
        commands,
        "replay",
        help="Verify saved results without dispatch",
        allow_abbrev=False,
    )
    for command in (init, quote, run):
        command.add_argument(
            "--cap-microusd",
            type=int,
            required=True,
            help="Shared ledger cap" if command is init else "Per-run cap",
        )
    for command in (init, inspect, run):
        command.add_argument(
            "--ledger", type=Path, required=True, help="Local SQLite file"
        )
    for command in (quote, run):
        command.add_argument("--study", choices=("calibration",), required=True)
        command.add_argument("--target", choices=(tariff.TARGET,), required=True)
        command.add_argument("--seed", type=int, default=42)
        command.add_argument(
            "--max-requests", type=int, required=True, help="Planned decisions"
        )
        command.add_argument(
            "--max-attempts",
            type=int,
            required=True,
            help="Dispatches including retries",
        )
        command.add_argument("--retries", type=int, choices=(0, 1), required=True)
    run.add_argument("--out", type=Path, required=True, help="Private run directory")
    run.add_argument("--resume", action="store_true", help="Resume the same run")
    replay.add_argument("directory", type=Path)
    return parser, commands.choices


def _execute(args):
    if args.command == "init":
        from .ledger import Ledger

        ledger = Ledger.create(args.ledger, args.cap_microusd)
        return {"ledger_id": ledger.ledger_id, "cap_microusd": ledger.cap_microusd}

    if args.command == "inspect":
        from .ledger import Ledger

        try:
            # SQLite can create WAL sidecars even with mode=ro. SHINX creates
            # rollback ledgers (SQLite header read/write versions both 1).
            if args.ledger.is_symlink() or not args.ledger.is_file():
                raise ValueError("Expected a regular ledger file")
            with args.ledger.open("rb") as stream:
                rollback = stream.read(20)[18:20] == b"\x01\x01"
            if not rollback:
                raise ValueError("Expected a rollback ledger")
            summary = Ledger(args.ledger).summary()
        except (OSError, ValueError):
            # A malformed database can include private values in SQLite errors.
            raise ValueError(
                "Cannot inspect ledger. Check the rollback ledger, permissions and locks."
            ) from None
        if summary["frozen"] or summary["outstanding_attempts"]:
            summary["guidance"] = (
                "Keep unresolved charges reserved. Do not resend uncertain requests "
                "or assume a refund. Require authoritative reconciliation. "
                "A frozen ledger blocks all dispatches."
            )
        return summary

    if args.command == "replay":
        from .metered import replay

        return replay(args.directory)

    settings = tariff.quote(
        seed=args.seed,
        max_requests=args.max_requests,
        max_attempts=args.max_attempts,
        retries=args.retries,
        cap_microusd=args.cap_microusd,
        target=args.target,
    )
    if args.command == "quote":
        return settings

    from .ledger import Ledger
    from .metered import run

    return run(args.out, Ledger(args.ledger), settings, resume=args.resume)


def main(argv=None) -> int:
    """Print one JSON object, returning 1 for incomplete calibration coverage."""
    parser, _ = _parser()
    args = parser.parse_args(argv)
    try:
        result = _execute(args)
        print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    if args.command in ("run", "replay"):
        return int(result["calibration"]["overall"]["invalid"] > 0)
    return 0
