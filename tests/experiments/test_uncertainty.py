"""Check planned-pair identification bounds and conditional sign probabilities."""

from itertools import product

import pytest

from shinx.experiments.designs import get_design
from shinx.experiments.uncertainty import sensitivity


def _contrast(pairs, design):
    complete = [(a, b) for a, b in pairs if a is not None and b is not None]
    contrast = {
        "planned_pairs": len(pairs),
        "valid_pairs": len(complete),
        "switches_up": complete.count((0, 1)),
        "switches_down": complete.count((1, 0)),
    }
    for index, arm in enumerate(design.arms):
        values = [p[index] for p in pairs if p[index] is not None]
        contrast[arm] = {"count": sum(values), "valid": len(values)}
    return contrast


@pytest.mark.parametrize("key", ["job-status", "audit"])
def test_every_completion(key):
    design = get_design(key)
    # Exhaust every pattern of observed and unresolved responses for three pairs.
    for observed in product((None, 0, 1), repeat=6):
        pairs = list(zip(observed[::2], observed[1::2]))
        result = sensitivity(_contrast(pairs, design), design)
        choices = [(0, 1) if x is None else (x,) for x in observed]
        effects = [
            100 * sum(b - a for a, b in zip(row[::2], row[1::2])) / 3
            for row in product(*choices)
        ]
        assert result["lower_pp"] == min(effects), f"sharp lower bound for {pairs}"
        assert result["upper_pp"] == max(effects), f"sharp upper bound for {pairs}"


@pytest.mark.parametrize(
    "up, down, expected",
    [(0, 0, 1), (4, 0, 0.125), (1, 7, 18 / 256), (3, 2, 1), (2, 2, 1)],
)
def test_sign_test(up, down, expected):
    design = get_design("stop")
    pairs = [(0, 1)] * up + [(1, 0)] * down + [(0, 0), (1, 1), (None, 1)]
    for rows in (pairs, [(b, a) for a, b in pairs]):
        result = sensitivity(_contrast(rows, design), design)
        assert result["planned_pairs"] == len(rows), "include incomplete pairs in plan"
        assert result["valid_pairs"] == up + down + 2, "retain ties in coverage"
        assert result["discordant_pairs"] == up + down, "test only discordant pairs"
        assert result["sign_test_p"] == expected, "two-sided and direction invariant"


def test_no_complete_pairs():
    design = get_design("evidence")
    result = sensitivity(_contrast([(0, None), (None, 1)], design), design)
    assert result["sign_test_p"] is None, "no sign test without complete pairs"
    assert (result["lower_pp"], result["upper_pp"]) == (0, 100), "keep singletons"
    empty = sensitivity(_contrast([], design), design)
    assert empty["lower_pp"] is empty["upper_pp"] is None, "no planned denominator"


def test_large_sign_test():
    design = get_design()
    pairs = [(0, 1)] * 1025 + [(1, 0)] * 1023
    result = sensitivity(_contrast(pairs, design), design)
    assert 0.98 < result["sign_test_p"] < 0.99, "avoid float overflow at 2048 signs"
