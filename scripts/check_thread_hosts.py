"""Compare coordinator tokenizer and optional initialization receipts offline."""

import argparse
import json
from pathlib import Path
import sys

if __package__:
    from .thread_launch_pilot import _AUDIT_TOKEN_COUNT, _limits, _unique
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from thread_launch_pilot import _AUDIT_TOKEN_COUNT, _limits, _unique


def _interop(path, budget, *, initialization=False):
    if path.is_symlink() or path.parent.is_symlink() or not path.is_file():
        raise ValueError("Expected regular receipt file")
    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique)
    expected = dict(coordinator=True, requested=budget, model_decisions=0)
    if initialization:
        expected["backend_loads"] = 1
    else:
        expected.update(input_tokens=_AUDIT_TOKEN_COUNT, dummy_calls=16)
    if (
        type(data) is not dict
        or data.keys() != expected.keys() | {"worker"}
        or any(
            type(data[k]) is not type(v) or data[k] != v for k, v in expected.items()
        )
        or type(data["worker"]) is not dict
        or "interop" not in data["worker"]
    ):
        raise ValueError("Expected matching coordinator evidence")
    return _limits([data["worker"]], budget)["interop"]


def check(a, b, *, with_initialization=False):
    """Use independently collected host directories. Identical contents are possible."""
    # _limits fixes every other field for the budget. Inter-op must agree
    # across stages as well as across hosts and budgets.
    values = set()
    stages = ("tokens", "worker") if with_initialization else ("tokens",)
    for stage in stages:
        for budget in (1, 2):
            paths = [root / f"{stage}-{budget}" / "result" for root in (a, b)]
            if paths[0].samefile(paths[1]):
                raise ValueError("Reused receipt file")
            for path in paths:
                values.add(_interop(path, budget, initialization=stage == "worker"))
    if len(values) != 1:
        raise ValueError("Inter-op limits differ")
    return values.pop()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host_a", type=Path)
    parser.add_argument("host_b", type=Path)
    parser.add_argument(
        "--with-initialization",
        action="store_true",
        help="Also require the four worker-*/result coordinator initialization receipts",
    )
    args = parser.parse_args(argv)
    try:
        limit = check(
            args.host_a, args.host_b, with_initialization=args.with_initialization
        )
    except (ValueError, OSError, RecursionError):
        if args.with_initialization:
            parser.error("Check all eight coordinator receipts and thread limits")
        parser.error(
            "Check all four coordinator tokenizer receipts and inter-op limits"
        )
    if args.with_initialization:
        print(f"Eight coordinator receipts agree on inter-op limit {limit}")
    else:
        print(f"Four tokenizer receipts agree on inter-op limit {limit}")


if __name__ == "__main__":
    main()
