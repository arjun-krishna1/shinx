"""Exact rejection rates when some sources repeat their entire paired outcome."""

from fractions import Fraction
from functools import cache
from itertools import accumulate
import json
from math import comb


@cache
def _critical(discordant):
    """Largest two-sided rejection count for the smaller cell at alpha .05."""
    tail = 0
    for k in range(discordant + 1):
        tail += comb(discordant, k)
        if 40 * tail > 1 << discordant:
            return k - 1


def _weights(n, gain):
    """Integer multinomial weights by discordances, then gains, over 20**n."""
    signs = [1]
    for d in range(n + 1):
        base = comb(n, d) * 12 ** (n - d)
        yield [base * value for value in signs]
        signs = [gain * a + (8 - gain) * b for a, b in zip([0] + signs, signs + [0])]


def rejection(n, doubles, *, improved=False):
    """Assume 40% discordance and a zero or ten-point improvement per source.

    Of n apparent families, 2*doubles come from sources yielding two
    identical outcomes each. The test mistakenly counts all n independently.
    """
    if (
        type(n) is not int
        or type(doubles) is not int
        or n < 1
        or not 0 <= 2 * doubles <= n
        or type(improved) is not bool
    ):
        raise ValueError(
            "Expected a positive count, feasible doubles and a Boolean scenario"
        )
    gain = 5 if improved else 4
    singles = n - 2 * doubles
    cumulative = [list(accumulate(row, initial=0)) for row in _weights(singles, gain)]
    total = 0
    for d, row in enumerate(_weights(doubles, gain)):
        for k, prefix in enumerate(cumulative):
            c = _critical(2 * d + k)
            if c < 0:
                continue
            for i, mass in enumerate(row):
                # The doubled sources already contribute 2i gains and 2(d-i) losses.
                # Sum the two disjoint tails over gains among the k remaining signs.
                lower = min(k + 1, max(0, c - 2 * i + 1))
                upper = min(k + 1, max(0, k + 2 * (d - i) - c))
                total += mass * (prefix[lower] + prefix[-1] - prefix[upper])
    return Fraction(total, 20 ** (singles + doubles))


def check():
    n = 433
    rows = []
    for doubled in (0, 17, 18, 50, 216):
        sources = n - doubled
        rows.append(
            dict(
                doubled=doubled,
                sources=sources,
                naive_false_positive=float(rejection(n, doubled)),
                independent_false_positive=float(rejection(sources, 0)),
                independent_power=float(rejection(sources, 0, improved=True)),
            )
        )
    return dict(apparent_families=n, discordance=0.40, rows=rows)


if __name__ == "__main__":
    print(json.dumps(check(), indent=2))
