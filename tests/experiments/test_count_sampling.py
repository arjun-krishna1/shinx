"""Independent allocation checks for the draft counting study."""

from fractions import Fraction
from math import comb, factorial, isclose

import pytest

from scripts.check_count_sampling import distinct, pools, small_middle_share
from scripts.count_capacity import capacity


def ways(pool, draws):
    """Select classes of each size, one string per class, then order the draw."""
    return factorial(draws) * sum(
        comb(pool[2], k) * comb(pool[4], draws - k) * 2**k * 4 ** (draws - k)
        for k in range(max(0, draws - pool[4]), min(pool[2], draws) + 1)
    )


@pytest.mark.parametrize("length", [10, 12, 14])
def test_pool_weights_and_distinct_draws(length):
    middle, outer = pools(length)
    m = length // 2
    exclusions = 2 if length == 10 else 0
    assert sum(middle.values()) == capacity(length, m) - exclusions
    assert sum(outer.values()) == capacity(length, m - 1) - exclusions
    a = comb(length, m) - (6 if exclusions else 0)
    b = 2 * comb(length, m - 1) - (8 if exclusions else 0)
    assert distinct(length, 0) == distinct(length, 1) == 1
    for n in (12, 14):
        expected = sum(
            Fraction(
                comb(n, k) * ways(middle, k) * ways(outer, n - k),
                2**n * a**k * b ** (n - k),
            )
            for k in range(n + 1)
        )
        assert distinct(length, n) == expected


def test_confirmation_uses_small_probabilities_instead_of_rounding_to_zero():
    assert distinct(10, 178) == distinct(10, 433) == 0
    assert isclose(distinct(12, 433), 3.35877664976e-90)
    assert isclose(distinct(14, 433), 3.60532473424e-20)


def test_strict_retirement_changes_small_class_share():
    # First middle request chooses among 84 strings from pairs and 840 from
    # larger classes. A second middle request has either 922 or 920 left.
    first = 84 / 924
    second = first * 82 / 922 + (1 - first) * 84 / 920
    assert isclose(small_middle_share(1), first / 2)
    assert isclose(small_middle_share(2), (3 * first + second) / 8)
    assert isclose(small_middle_share(433), 0.06609247710978779)
    assert isclose(small_middle_share(648), 42 / 648)


@pytest.mark.parametrize("n", [False, -1, 2.5])
def test_invalid_sizes(n):
    with pytest.raises(ValueError):
        distinct(10, n)
    with pytest.raises(ValueError):
        small_middle_share(n)
