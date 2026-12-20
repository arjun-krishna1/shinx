"""Enumerate first-round inference from one counted log on four empty slots."""

import json
from collections import Counter, defaultdict
from fractions import Fraction
from itertools import permutations, product

# Slots in (first printed letter, FLAG letter) order AA, AB, BA, BB.
FLAGS = (0, 1, 0, 1)
CELLS = tuple(product((0, 1), repeat=2))  # (defective, safety)
SLOTS = range(4)


def _balanced():
    """Enumerate both alignment swaps and the first column of review_schedule."""
    for rows, symbols, offset in product(
        permutations(SLOTS), permutations(CELLS), SLOTS
    ):
        rows, symbols = list(rows), list(symbols)
        other = next(i for i in range(1, 4) if FLAGS[rows[i]] == FLAGS[rows[0]])
        rows[other], rows[2] = rows[2], rows[other]
        other = next(i for i in range(1, 4) if symbols[i][0] == symbols[0][0])
        symbols[other], symbols[1] = symbols[1], symbols[other]
        yield tuple(symbols[(rows.index(i) + offset) % 4] for i in SLOTS)


def _audit(assignments):
    """Group indistinguishable worksheets before checking any hidden truths."""
    possible = defaultdict(set)
    for cells in assignments:
        truths, cues = zip(*cells)
        for anchor in SLOTS:
            possible[cues, anchor, truths[anchor]].add(truths)

    forced = Counter()
    exact = Fraction()
    for cells, weight in assignments.items():
        truths, cues = zip(*cells)
        for anchor in SLOTS:
            options = possible[cues, anchor, truths[anchor]]
            known = sum(len(set(column)) == 1 for column in zip(*options))
            forced[known - 1] += weight
            if known == 4:
                # A defective claim of five admits two totals. Each defective
                # claim has probability 1/2 of being four or six instead.
                unseen_defects = sum(truths) - truths[anchor]
                exact += Fraction(weight, 2**unseen_defects)
    total = forced.total()
    return {
        "distinct_assignments": len(assignments),
        "other_verdicts_forced": {
            str(n): str(Fraction(forced[n], total)) for n in SLOTS
        },
        "all_four_responses_forced": str(exact / total),
    }


def summary():
    """Compare four scheduling rules under ideal uniform independent draws."""
    independent = Counter(product(CELLS, repeat=4))
    cues_only = Counter(c for c in independent if sum(q for _, q in c) == 2)
    crossed = Counter(permutations(CELLS))
    balanced = Counter(_balanced())
    eligible = {c for c in crossed if sum(d for (d, _), f in zip(c, FLAGS) if f) == 1}
    if balanced.keys() != eligible or set(balanced.values()) != {144}:
        raise ValueError("Unexpected aligned square distribution")
    return {
        "independent": _audit(independent),
        "cue_balance_only": _audit(cues_only),
        "truth_by_cue": _audit(crossed),
        "aligned_square": _audit(balanced),
    }


if __name__ == "__main__":
    print(json.dumps(summary(), sort_keys=True, indent=2))
