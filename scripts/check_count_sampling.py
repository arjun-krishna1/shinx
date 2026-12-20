"""Sensitivity of numerical review designs to reuse of a pattern class."""

import json
from fractions import Fraction
from math import comb, factorial, fsum, lcm


def pools(trials):
    """Count classes by size, excluding just the four public ten-trial classes."""
    if type(trials) is not int or trials not in (10, 12, 14):
        raise ValueError("Use a centered 10, 12 or 14 trial design")
    m = trials // 2

    def pal(k):
        return comb(m, k // 2) if k % 2 == 0 else 0

    small = (2**m + pal(m)) // 2
    middle = {2: small, 4: (comb(trials, m) - 2 * small) // 4}
    outer = {2: pal(m - 1), 4: (comb(trials, m - 1) - pal(m - 1)) // 2}
    if trials == 10:
        # Public logs remove six middle and eight outer strings.
        middle[2] -= 1
        middle[4] -= 1
        outer[4] -= 2
    return middle, outer


def distinct(trials, draws):
    """Probability of no within-study reuse under independent replacement."""
    if type(draws) is not int or draws < 0:
        raise ValueError("Expected a nonnegative number of draws")
    groups = pools(trials)
    if draws > sum(sum(p.values()) for p in groups):
        return Fraction(0)
    totals = [sum(size * n for size, n in p.items()) for p in groups]
    # All strings in one pool are equally likely. Scale both to integer weights.
    scale = 2 * lcm(*totals)
    coefficients = [1] + [0] * draws
    seen = 0
    for pool, total in zip(groups, totals, strict=True):
        for size, count in pool.items():
            weight = size * scale // (2 * total)
            for _ in range(count):
                seen += 1
                for i in range(min(seen, draws), 0, -1):
                    coefficients[i] += coefficients[i - 1] * weight
    return Fraction(factorial(draws) * coefficients[draws], scale**draws)


def small_middle_share(draws):
    """Expected fraction in size-two middle classes under strict 12-trial retirement.

    Condition on both pools fitting. Use floating point for this sensitivity
    calculation only. Each middle request picks a remaining string uniformly.
    """
    middle, outer = pools(12)
    if type(draws) is not int or not 1 <= draws <= sum(middle.values()) + sum(
        outer.values()
    ):
        raise ValueError("Expected a feasible positive draw count")
    probabilities = {0: 1.0}
    expected = []
    normalizer = 0
    for used in range(min(draws, sum(middle.values())) + 1):
        if draws - used <= sum(outer.values()):
            ways = comb(draws, used)
            expected.append(ways * fsum(k * p for k, p in probabilities.items()))
            normalizer += ways
        if used == draws or used == sum(middle.values()):
            break
        updated = {}
        for k, p in probabilities.items():
            small = 2 * (middle[2] - k)
            large = 4 * (middle[4] - used + k)
            for new, weight in ((k + 1, small), (k, large)):
                if weight:
                    updated[new] = updated.get(new, 0) + p * weight / (small + large)
        probabilities = updated
    return fsum(expected) / (normalizer * draws)


if __name__ == "__main__":
    print(
        json.dumps(
            {
                "independent_no_repeat": {
                    length: {n: float(distinct(length, n)) for n in (12, 14, 433)}
                    for length in (10, 12, 14)
                },
                "strict_small_middle_share_12_trials": {
                    n: small_middle_share(n) for n in (1, 433)
                },
            },
            indent=2,
        )
    )
