"""SHINX console entry point for scanner flags and matched experiments."""

import sys

from shinx import cli


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    args = sys.argv[1:]
    if args and args[0] in {"list", "plan", "run", "report"}:
        from shinx.experiments.cli import main as experiment_main

        return experiment_main(args)
    return cli.main(args)


if __name__ == "__main__":
    sys.exit(main())
