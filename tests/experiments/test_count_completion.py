"""Independent checks on the completion sensitivity for the proposed study."""

from math import comb

import pytest

from scripts.check_count_completion import check


def _conditional_power(n):
    # Condition on discordant pairs and sum exact two-sided rejection tails.
    total = 0
    for d in range(6, n + 1):
        tail = mass = 0
        for k in range(d // 2 + 1):
            ways = comb(d, k)
            tail += ways
            if 40 * tail > 2**d:
                break
            mass += ways * (5**k * 3 ** (d - k) + 3**k * 5 ** (d - k))
        total += comb(n, d) * 12 ** (n - d) * mass
    return total / 20**n


def test_joint_completion_and_rejection():
    result = check()
    assert result["loss"] == 0.0001
    for key, n in [("proposed", 433), ("maximum", 523), ("target", 674)]:
        row = result[key]
        assert row["families"] == n
        loss = row.get("maximum_loss", result["loss"])
        expected = _conditional_power(n) * (1 - loss) ** (4 * n)
        assert row["joint"] == pytest.approx(expected, abs=1e-12)
    target = result["target"]
    assert target["joint"] == 0.90
    count = target["gap_free_requests_for_95pct_bound"]
    assert (
        (1 - target["maximum_loss"]) ** count
        <= 0.05
        < (1 - target["maximum_loss"]) ** (count - 1)
    )
