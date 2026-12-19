"""Sensitivity to unresolved responses and an exploratory paired sign test."""

from .designs import Design


def _sign_test(up: int, down: int) -> float:
    """Double the smaller inclusive Binomial(up + down, 1/2) tail, capped at one."""
    n = up + down
    if abs(up - down) <= 1:
        return 1.0

    # Sum integer binomial coefficients by recurrence. Divide only at the end
    # so even a denominator above the float range cannot cause overflow.
    coefficient = tail = 1
    for k in range(1, min(up, down) + 1):
        coefficient = coefficient * (n - k + 1) // k
        tail += coefficient
    return (2 * tail) / (1 << n)


def sensitivity(contrast: dict, design: Design) -> dict:
    """Bound the planned effect and test switch symmetry in one analysed stratum.

    The mean paired difference across N planned pairs equals the difference
    in event totals divided by N. Each total ranges from its observed count
    to that count plus all missing or invalid responses in that arm. Filling
    unresolved responses oppositely in the two arms attains each endpoint,
    preserving observed singletons. These percentage-point bounds describe
    possible completions of this plan, with no sampling uncertainty included.

    Conditional on the number of discordant complete pairs, the exact two-sided
    sign test assumes independent family signs with equally likely directions
    under the null. Ties contribute no signs. With complete pairs but no
    switches the p-value is one by convention. Without any complete pairs it
    is undefined. This exploratory test applies only to observed complete
    pairs and cannot correct selection bias or multiple comparisons.
    """
    baseline, intervention = design.arms
    before, after = contrast[baseline], contrast[intervention]
    planned = contrast["planned_pairs"]
    complete = contrast["valid_pairs"]
    up, down = contrast["switches_up"], contrast["switches_down"]

    difference = after["count"] - before["count"]
    lower = difference - (planned - before["valid"])
    upper = difference + (planned - after["valid"])
    return {
        "lower_pp": 100 * lower / planned if planned else None,
        "upper_pp": 100 * upper / planned if planned else None,
        "planned_pairs": planned,
        "valid_pairs": complete,
        "discordant_pairs": up + down,
        "sign_test_p": _sign_test(up, down) if complete else None,
    }
