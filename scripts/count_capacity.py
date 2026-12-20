"""Exact pattern-class capacities and failure risks. No strings or draws are generated."""

import json
from collections import Counter
from fractions import Fraction
from math import comb


def capacity(n, k):
    """Classes meeting count k, shared with count n-k, under both symmetries."""
    if type(n) is not int or n < 2 or n % 2 or type(k) is not int or not 0 <= k <= n:
        raise ValueError("Expected a positive even length and a count in range")
    m = n // 2
    fixed_reverse = comb(m, k // 2) if k % 2 == 0 else 0
    if k == m:
        return (comb(n, m) + fixed_reverse + 2**m) // 4
    return (comb(n, k) + fixed_reverse) // 2


def risk(n, slots=433, *, center=None, excluded=None):
    """Return remaining classes keyed by lower count and exact failure probability.

    center is the common count in the two adjacent pairs. Each of the four
    pair/direction draws is equally likely. Supply *unique* excluded class
    totals per pool, using the lower of two complementary counts as its key.
    """
    if type(n) is not int or n < 2 or n % 2:
        raise ValueError("Expected a positive even length")
    if type(slots) is not int or slots < 0:
        raise ValueError("Expected a nonnegative integer number of slots")
    if center is None:
        center = n // 2
    if type(center) is not int or not 1 <= center < n:
        raise ValueError("Adjacent pairs must be in range")
    weights = Counter(min(k, n - k) for k in (center - 1, center, center, center + 1))
    remaining = {k: capacity(n, k) for k in weights}
    if excluded is not None and not isinstance(excluded, dict):
        raise ValueError("Expected a mapping of excluded class counts")
    for k, used in (excluded or {}).items():
        if (
            type(k) is not int
            or k not in remaining
            or type(used) is not int
            or not 0 <= used <= remaining[k]
        ):
            raise ValueError("Invalid pool or exclusion count")
        remaining[k] -= used

    # ways[j] counts ordered assignments of j slots across pools already seen.
    # Interleave r occurrences of the next pool, respecting its capacity.
    ways = [1]
    for k, weight in weights.items():
        updated = [0] * (min(slots, len(ways) - 1 + remaining[k]) + 1)
        for j, count in enumerate(ways):
            factor = 1
            for r in range(min(remaining[k], slots - j) + 1):
                updated[j + r] += count * factor
                factor = factor * (j + r + 1) * weight // (r + 1)
        ways = updated
    success = ways[slots] if len(ways) > slots else 0
    return remaining, 1 - Fraction(success, 4**slots)


def scenarios():
    """Compare a fixed count of five with recentering on half the log length."""
    results = []
    for n in (10, 12, 14):
        for middle in sorted({5, n // 2}):
            exclusions = {4: 2, 5: 2} if n == 10 else {}
            limits, failure = risk(n, center=middle, excluded=exclusions)
            results.append(
                {
                    "trials": n,
                    "central_count": middle,
                    "available_by_lower_count": limits,
                    "families": 433,
                    "shortage_probability": float(failure),
                }
            )
    return results


if __name__ == "__main__":
    print(json.dumps(scenarios(), indent=2, sort_keys=True))
