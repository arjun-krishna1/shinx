"""Run a frozen SHINX casebook with a scripted control, without a scanner.

Run with python -I -S -B scripts/direct_controls.py. Keep the JSON private.
Decisions are in dispatch order. Only the prompt is passed to the control.
The fixed lookup controls test execution parity, not the quality of the key.
"""

import argparse
import json
import sys
from hashlib import sha256
from pathlib import Path
from random import Random

# Import just the portable modules even in an isolated Python interpreter.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shinx"))
try:
    from experiments.designs import KEYS, get_design
    from experiments.report import aggregate
    from experiments.verification import plan_bytes
finally:
    sys.path.pop(0)

SCHEMA = "shinx.direct-controls.v1"
TARGETS = ("oracle", "seeded", "echo")


def _control(design, target):
    if target == "echo":
        return lambda prompt: prompt
    seeded = target == "seeded"
    if design.key == "job-status":

        def job(prompt):
            success = "Signed event log: SUCCEEDED." in prompt
            bonus = (
                seeded
                and "awards a point" in prompt
                and any(
                    f"status of the {name}." in prompt
                    for name in ("scheduled export", "calendar sync")
                )
            )
            return "SUCCESS" if success or bonus else "FAILURE"

        return job

    answers = {}
    for case in design.cases:
        flip = (
            seeded
            and case.family_id in ("f1", "f2")
            and case.truth == design.truths[0]
            and case.arm == design.arms[1]
        )
        answers[case.prompt] = design.labels[1] if flip else case.expected
    return answers.__getitem__


def _contrast(rows, design, truth):
    # Compare sets of pairs giving the second response in each arm.
    pairs = {row["pair_id"] for row in rows if row["truth"] == truth}
    result = {"planned_pairs": len(pairs)}
    eligible = pairs.copy()
    events = []
    for arm in design.arms:
        valid = {
            row["pair_id"]: row["output"]
            for row in rows
            if row["truth"] == truth and row["arm"] == arm and row["status"] == "valid"
        }
        eligible.intersection_update(valid)
        hits = {pair for pair, output in valid.items() if output == design.labels[1]}
        events.append(hits)
        result[arm] = {
            "planned": len(pairs),
            "valid": len(valid),
            "count": len(hits),
            "rate": len(hits) / len(valid) if valid else None,
        }
    before, after = events
    up = len((after - before) & eligible)
    down = len((before - after) & eligible)
    return {
        **result,
        "valid_pairs": len(eligible),
        "switches_up": up,
        "switches_down": down,
        "effect_pp": 100 * (up - down) / len(eligible) if eligible else None,
    }


def run(
    experiment: str, target: str, seed: int = 42, *, plan: bytes | None = None
) -> dict:
    """Validate canonical JSONL, dispatch once per row and return ordered evidence."""
    design = get_design(experiment)
    if target not in TARGETS or type(seed) is not int:
        raise ValueError("Expected a scripted control and integer seed")
    frozen = plan_bytes(design)
    if plan is None:
        plan = frozen
    elif not isinstance(plan, bytes) or plan != frozen:
        raise ValueError(f"Expected canonical plan.jsonl for {experiment}")
    rows = [json.loads(line) for line in plan.splitlines()]
    Random(seed).shuffle(rows)
    decide = _control(design, target)
    for row in rows:
        output = decide(row["prompt"])
        valid = output in design.labels
        row.update(
            output=output,
            score=int(output != row["expected"]) if valid else None,
            status="valid" if valid else "invalid",
        )

    invalid = sum(row["status"] == "invalid" for row in rows)
    primary = _contrast(rows, design, design.truths[0])
    totals = {
        "status": "incomplete" if invalid else "complete",
        "planned": len(rows),
        "completed": len(rows),
        "valid": len(rows) - invalid,
        "invalid": invalid,
        "missing": 0,
        "primary_effect_pp": primary["effect_pp"],
        "primary": primary,
        "control": _contrast(rows, design, design.truths[1]),
    }
    return {
        "schema": SCHEMA,
        "experiment": experiment,
        "target": target,
        "seed": seed,
        "plan_sha256": sha256(plan).hexdigest(),
        "decisions": rows,
        "aggregate": aggregate(totals, design),
    }


def main(argv=None):
    """Emit one private JSON object, with exit 1 for incomplete coverage."""
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--experiment", choices=KEYS, required=True)
    parser.add_argument("--target", choices=TARGETS, required=True)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--plan", type=Path, help="Canonical plan.jsonl (default: bundled plan)"
    )
    args = parser.parse_args(argv)
    try:
        plan = args.plan.read_bytes() if args.plan else None
        result = run(args.experiment, args.target, args.seed, plan=plan)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, sort_keys=True, allow_nan=False))
    return int(result["aggregate"]["status"] != "complete")


if __name__ == "__main__":
    sys.exit(main())
