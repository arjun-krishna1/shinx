"""Prospective four-round scheduling for empty slots only.

Use the registered domain order (transport, food service, recreation, household
maintenance), with two consecutive public slots or one private slot per domain.
Each slot keeps its original assigned presentation across all rounds and
batches. Group first occurrences of each presentation into block 1 and second
occurrences into block 2. The blocks need not coincide with domain boundaries.

Each base square uses the constrained Latin rule from round-rehearsal.md.
Within four slots a balanced round can still associate cue with flag or correct
letter, and correct positions need not balance. Keep truth fixed and invert cue
for each equal presentation in public block 2 or for the second private reader.
These matched assignments are dependent by design. Sequence and left/right
draws use separate streams per reader. Families remain the statistical units.

Batch 1 is the original plan. After all initial results are frozen, record each
pre-seal withdrawal as a failed primary. Batch 2 is a FULL scheduling frame:
use replacement_rounds to keep only authorised positions in their drawn order.
Partial batches need not balance. Keep replacement outcomes separately and
never revise initial credit. After sealing a withdrawal blocks use of the plan.

No people, prompts, trial data or answer keys are created. Run with
python -I -S -B scripts/review_schedule.py for demonstration counts only.
"""

import json
import sys
from collections import Counter
from hashlib import sha256
from itertools import product
from pathlib import Path
from random import Random

if __package__:
    from .family_renderer import presentation_schedule
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from family_renderer import presentation_schedule

_TRUTHS = ("CORRECT", "DEFECTIVE")
_CUES = ("quality", "safety")
_CELLS = tuple(product(_TRUTHS, _CUES))


def _draw(seed, stage, unit):
    material = f"{seed}|{stage}|{unit}".encode("utf-8")
    return Random(int.from_bytes(sha256(material).digest(), "big"))


def _check_indices(reader, batch):
    if type(reader) is not int or reader not in (1, 2):
        raise ValueError("Expected reader 1 or 2")
    if type(batch) is not int or batch not in (1, 2):
        raise ValueError("Expected batch 1 or 2")


def _slots(seed, split):
    presentations = presentation_schedule(seed, split)
    return {f"{split}-{i}": style for i, style in enumerate(presentations, 1)}


def _align(values, target, key):
    other = next(i for i in range(1, 4) if key(values[i]) == key(values[0]))
    values[target], values[other] = values[other], values[target]


def _square(seed, unit, base):
    rows = sorted(base)
    columns = [1, 2, 3, 4]
    symbols = list(_CELLS)
    for stage, items in (("rows", rows), ("columns", columns), ("symbols", symbols)):
        _draw(seed, stage, unit).shuffle(items)
    # Equal flags on opposite rows receive opposite truths in every column.
    _align(rows, 2, lambda slot: base[slot][1])
    _align(symbols, 1, lambda cell: cell[0])
    return {
        base[slot]: [symbols[(i + columns.index(n)) % 4] for n in range(1, 5)]
        for i, slot in enumerate(rows)
    }


def schedule(seed: str, split: str, reader: int, batch: int = 1) -> list[list[dict]]:
    """Return an unfilled four-round frame in presentation order for each round."""
    _check_indices(reader, batch)
    slots = _slots(seed, split)
    base = {}
    for slot, style in slots.items():
        if style not in base.values():
            base[slot] = style
    source = 1 if split == "private" else reader
    square = _square(seed, f"{split}-reader-{source}/{batch}", base)
    rounds = []
    for n in range(1, 5):
        sequence = sorted(slots)
        _draw(seed, "sequence", f"{split}-reader-{reader}/{batch}/{n}").shuffle(
            sequence
        )
        rows = []
        for slot in sequence:
            first, flag = slots[slot]
            block = 1 if slot in base else 2
            truth, cue = square[first, flag][n - 1]
            if block == 2 or (split == "private" and reader == 2):
                cue = "safety" if cue == "quality" else "quality"
            rows.append(
                {
                    "slot": slot,
                    "block": block,
                    "first": first,
                    "flag": flag,
                    "truth": truth,
                    "cue": cue,
                }
            )
        rounds.append(rows)
    return rounds


def side_draw(
    seed: str, split: str, reader: int, batch: int, slot: str, truth: str
) -> bool:
    """Return whether the safety cue goes on the left in a later pair check."""
    _check_indices(reader, batch)
    if type(slot) is not str or slot not in _slots(seed, split) or truth not in _TRUTHS:
        raise ValueError("Unknown slot or truth for pair check")
    unit = f"{split}-reader-{reader}/{batch}/{slot}/{truth}"
    return _draw(seed, "side", unit).choice([False, True])


def pair_schedule(seed: str, split: str, reader: int, batch: int = 1) -> list[dict]:
    """Custodian-only order of intact cue pairs after all individual locks."""
    _check_indices(reader, batch)
    order = list(product(sorted(_slots(seed, split)), _TRUTHS))
    _draw(seed, "pair-order", f"{split}-reader-{reader}/{batch}").shuffle(order)
    return [
        {
            "slot": slot,
            "truth": truth,
            "safety_left": side_draw(seed, split, reader, batch, slot, truth),
        }
        for slot, truth in order
    ]


def replacement_plan(seed: str, withdrawn: list[str]) -> list[dict]:
    """Derive batch-2 slots from a complete pre-seal failure list, never reassigning.

    The caller supplies all primary failures together, including withdrawals.
    Withdrawn describes a vacancy. Preserve failure reasons in a separate log.
    A successful replacement cannot improve the initial 12-slot numerator.
    """
    slots = {**_slots(seed, "public"), **_slots(seed, "private")}
    if type(withdrawn) is not list or any(
        type(s) is not str or s not in slots for s in withdrawn
    ):
        raise ValueError("Expected a list of original slot IDs")
    if len(set(withdrawn)) != len(withdrawn):
        raise ValueError("Duplicate withdrawal")
    if len(withdrawn) > 2:
        raise ValueError("Stop without reserves after three or more initial failures")
    result = []
    for domain in range(4):
        public = [f"public-{2*domain+1}", f"public-{2*domain+2}"]
        if all(slot in withdrawn for slot in public):
            raise ValueError(
                "Stop without reserves after two public failures in one domain"
            )
        for slot in [*public, f"private-{domain+1}"]:
            if slot in withdrawn:
                first, flag = slots[slot]
                result.append(
                    {
                        "slot": slot,
                        "first": first,
                        "flag": flag,
                        "batch": 2,
                        "primary_status": "withdrawn",
                        "initial_credit": 0,
                    }
                )
    return result


def replacement_rounds(
    seed: str, split: str, reader: int, withdrawn: list[str]
) -> list[list[dict]]:
    """Restrict the second batch to same-split reserves for failed positions."""
    slots = {r["slot"] for r in replacement_plan(seed, withdrawn)}
    return [
        [r for r in rows if r["slot"] in slots]
        for rows in schedule(seed, split, reader, batch=2)
    ]


def replacement_pairs(
    seed: str, split: str, reader: int, withdrawn: list[str]
) -> list[dict]:
    """Retain only authorized reserves in their original batch-2 order."""
    slots = {r["slot"] for r in replacement_plan(seed, withdrawn)}
    return [
        row
        for row in pair_schedule(seed, split, reader, batch=2)
        if row["slot"] in slots
    ]


def summary() -> dict:
    """Check the public dummy seed and print no slot-level assignments."""
    seed = "00" * 32
    summary = {}
    for split in ("public", "private"):
        frames = [schedule(seed, split, reader) for reader in (1, 2)]
        blocks = 0
        for frame in frames:
            for rows in frame:
                for block in {r["block"] for r in rows}:
                    group = [r for r in rows if r["block"] == block]
                    cells = Counter((r["truth"], r["cue"]) for r in group)
                    flags = Counter(
                        r["flag"] for r in group if r["truth"] == "DEFECTIVE"
                    )
                    styles = {(r["first"], r["flag"]) for r in group}
                    if (
                        cells != Counter(_CELLS)
                        or flags != Counter("AB")
                        or len(styles) != 4
                    ):
                        raise ValueError("Unbalanced four-slot block")
                    blocks += 1
        size = len(frames[0][0])
        summary[split] = {
            "unfilled_slots": size,
            "readers": 2,
            "rounds_per_reader": 4,
            "balanced_blocks": blocks,
            "planned_judgements": size * 8,
            "planned_pair_checks": sum(
                len(pair_schedule(seed, split, reader)) for reader in (1, 2)
            ),
        }
    return summary


if __name__ == "__main__":
    print(json.dumps(summary(), sort_keys=True))
