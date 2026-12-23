"""SHINX console entry point for scanner flags and matched experiments."""

import sys

from shinx import cli


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    args = sys.argv[1:]
    from shinx.experiments.cli import COMMANDS, main as experiment_main

    if args and args[0] == "align":
        from shinx.align.cli import main as align_main

        return align_main(args[1:])
    if args and args[0] in COMMANDS:

        return experiment_main(args)
    return cli.main(args)


if __name__ == "__main__":
    sys.exit(main())
