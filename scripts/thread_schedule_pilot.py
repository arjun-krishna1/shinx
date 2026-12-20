"""Rehearse slot binding with eight dummy scanner launches on one machine."""

import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

if __package__:
    from . import thread_binding as binding
    from . import thread_launch_pilot as pilot
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import thread_binding as binding
    import thread_launch_pilot as pilot


def _launch(wheel, slot):
    host, block = slot
    args = argparse.Namespace(wheel=wheel, host=host, block=block, initialize_only=None)
    _, private = pilot._exercise(args)
    return private


def _spawn(wheel, slot):
    # A new coordinator interpreter and a new scanner process for every slot.
    with ProcessPoolExecutor(max_workers=1, mp_context=get_context("spawn")) as pool:
        return pool.submit(_launch, wheel, slot).result()


def rehearse(wheel):
    records, receipts = {}, {}
    plan = None
    for host, budgets in binding.SCHEDULE.items():
        for block in range(1, len(budgets) + 1):
            slot = host, block
            current, records[slot], receipts[slot] = _spawn(wheel, slot)
            if plan is not None and current != plan:
                raise ValueError("Audit plan changed between slots")
            plan = current
    result = binding.compare(plan, records, receipts)
    if not result["stable"] or any(
        change["same_valid"] != 16
        for contrast in ("one_vs_two", "b_vs_a")
        for repeats in result[contrast].values()
        for change in repeats.values()
    ):
        raise ValueError("Unexpected dummy comparison")
    return dict(
        dummy_blocks=len(records), dummy_calls=16 * len(records), model_decisions=0
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    args = parser.parse_args()
    pilot._guard()
    try:
        summary = rehearse(args.wheel.resolve())
    except Exception:
        raise SystemExit("Cannot confirm all dummy blocks") from None
    pilot._guard()
    print(json.dumps(summary))
