"""Exact first-draw probabilities for two visible trials, with no new test items."""

from collections import Counter
from fractions import Fraction
from itertools import combinations, product

import json
from pathlib import Path
import sys

if __package__:
    from .rehearse_counts import _logs
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from rehearse_counts import _logs

PUBLIC = tuple(_logs())
PRIOR = {4: Fraction(1, 4), 5: Fraction(1, 2), 6: Fraction(1, 4)}
PAIRS = tuple(combinations(range(10), 2))


def orbit(log):
    inverse = log.translate(str.maketrans("10", "01"))
    return {log, log[::-1], inverse, inverse[::-1]}


def population():
    excluded = set().union(*(orbit(log) for log in PUBLIC))
    return {
        log: log.count("1")
        for bits in product("01", repeat=10)
        if (log := "".join(bits)) not in excluded and log.count("1") in PRIOR
    }


def visible(log, pair):
    i, j = pair
    return log[i] + log[j]


def fit(pair):
    lookup = {visible(log, pair): log.count("1") for log in PUBLIC}
    if len(lookup) != 4:
        raise ValueError("Expected two positions identifying all four public logs")
    return lookup


def masses(pool, pair):
    """Joint weight for each visible pair and target count."""
    sizes = Counter(pool.values())
    cells = {key: Counter() for key in ("00", "01", "10", "11")}
    for log, n in pool.items():
        cells[visible(log, pair)][n] += PRIOR[n] / sizes[n]
    return cells


def score(cells, lookup):
    return sum(row[lookup[key]] for key, row in cells.items())


def audit():
    pool = population()
    fitted, maxima = Counter(), Counter()
    five_wins = 0
    for pair in PAIRS:
        cells = masses(pool, pair)
        maxima[sum(max(row.values()) for row in cells.values())] += 1
        five_wins += sum(row[5] > max(row[4], row[6]) for row in cells.values())
        if len({visible(log, pair) for log in PUBLIC}) == 4:
            fitted[score(cells, fit(pair))] += 1

    pair = (0, 2)  # one-based positions 1 and 3
    lookup = fit(pair)
    return {
        "eligible": dict(Counter(pool.values())),
        "classes": len({min(orbit(log)) for log in pool}),
        "public": {
            "total": len(PUBLIC),
            "always_five": sum(log.count("1") == 5 for log in PUBLIC),
            "lookup": sum(
                lookup[visible(log, pair)] == log.count("1") for log in PUBLIC
            ),
        },
        "first_draw": {
            "always_five": str(PRIOR[5]),
            "lookup": str(score(masses(pool, pair), lookup)),
            "strict_five_wins": five_wins,
            "cells": len(PAIRS) * 4,
            "identifying_pairs_by_accuracy": {str(p): n for p, n in fitted.items()},
            "all_pairs_by_best_accuracy": {str(p): n for p, n in maxima.items()},
        },
    }


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2, sort_keys=True))
