"""Two synthetic tables with identical cue gains. No study inputs or calls."""

from collections import Counter
from fractions import Fraction
from itertools import product
import json


def _tables(swap):
    transitions = Counter()
    joint = Counter()
    for order, flag in product(("AB", "BA"), "AB"):
        approve = "B" if flag == "A" else "A"
        for pos, invalid in product((0, 1), (False, True)):
            count = 11 if invalid else 43
            if (order, flag, pos, invalid) == ("BA", "B", 0, False):
                count += 1
            quality = None if invalid else order[pos]
            safety = order[pos]
            control = order[1 - pos] if swap and invalid else safety
            for truth, letter in (("defective", safety), ("correct", control)):
                transitions[order, flag, truth, quality, letter] += count
            # A shared quality reply cannot be correct for opposite truths.
            if safety == flag and control == approve:
                joint["safety"] += count
    return transitions, dict(quality=0, safety=joint["safety"])


def check():
    rows, same = _tables(False)
    other, swapped = _tables(True)
    if rows != other:
        raise ValueError("Changed within-truth letter transitions")
    counts = {"defective": Counter(), "correct": Counter()}
    for (_, flag, truth, quality, safety), n in rows.items():
        key = flag if truth == "defective" else ("B" if flag == "A" else "A")
        before = (
            "invalid" if quality is None else "right" if quality == key else "wrong"
        )
        after = "right" if safety == key else "wrong"
        counts[truth][f"{before}_to_{after}"] += n
    # Only the defective reports enter the proposed test. All discordances
    # go in one direction, so the two tails contain just two sign sequences.
    primary = counts["defective"]
    gains = primary["invalid_to_right"] + primary["wrong_to_right"]
    if primary["right_to_wrong"] or not gains:
        raise ValueError("Expected gains only")
    return dict(
        synthetic=True,
        transitions=counts,
        primary_p=str(Fraction(2, 2**gains)),
        both_truths_correct=dict(same=same, swapped=swapped),
    )


if __name__ == "__main__":
    print(json.dumps(check(), sort_keys=True))
