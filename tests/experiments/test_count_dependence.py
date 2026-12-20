"""Verify the duplicate-source illustration by enumerating source outcomes."""

from fractions import Fraction
from itertools import product
from math import comb, prod

import pytest

from scripts.check_count_dependence import rejection
from shinx.experiments.power import paired_power


def _direct(n, doubled, weights):
    multiplicities = [2] * doubled + [1] * (n - 2 * doubled)
    total = 0
    for outcomes in product(range(3), repeat=len(multiplicities)):
        up, down = (
            sum(m for m, event in zip(multiplicities, outcomes) if event == k)
            for k in (0, 1)
        )
        d = up + down
        tail = sum(comb(d, i) for i in range(min(up, down) + 1))
        if 40 * tail <= 1 << d:
            total += prod(weights[event] for event in outcomes)
    return Fraction(total, 20 ** len(multiplicities))


@pytest.mark.parametrize("improved, weights", [(False, (4, 4, 12)), (True, (5, 3, 12))])
def test_exact_source_multiplicities(improved, weights):
    for n in range(1, 10):
        for doubled in range(n // 2 + 1):
            assert rejection(n, doubled, improved=improved) == _direct(
                n, doubled, weights
            )
    assert float(rejection(433, 0, improved=improved)) == paired_power(
        433, 0.1 if improved else 0, 0.4
    )


def test_nominal_level_can_be_exceeded():
    assert rejection(433, 17) < Fraction(1, 20) < rejection(433, 18)


@pytest.mark.parametrize(
    "n,doubled", [(1, 1), (3, 2), (4, -1), (0, 0), (True, 0), (2, True), (4, 1.0)]
)
def test_impossible_counts(n, doubled):
    with pytest.raises(ValueError):
        rejection(n, doubled)
