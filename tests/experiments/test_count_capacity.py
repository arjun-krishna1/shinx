from fractions import Fraction
from math import comb
import unittest
from scripts.count_capacity import capacity, risk, scenarios


class CapacityChecks(unittest.TestCase):
    def test_counts(self):
        for n, low, middle in [(10, 110, 71), (12, 396, 252), (14, 1519, 890)]:
            self.assertEqual(
                [capacity(n, k) for k in range(n // 2 - 1, n // 2 + 2)],
                [low, middle, low],
            )
        self.assertEqual(risk(10, excluded={4: 2, 5: 2}), ({4: 108, 5: 69}, 1))
        self.assertEqual(risk(14)[1], 0)

    def test_binomial_tails(self):
        for excluded in (0, 7, 12, 14):
            tails = sum(
                comb(433, k) for k in range(434) if k > 252 - excluded or k < 37
            )
            self.assertEqual(
                risk(12, excluded={6: excluded})[1], Fraction(tails, 2**433)
            )

    def test_fixed_counts_disjoint_tails(self):
        pools, p = risk(12, center=5)
        self.assertEqual(pools, {4: 255, 5: 396, 6: 252})
        tail = sum(
            comb(433, k) * w**k * (4 - w) ** (433 - k)
            for cap, w in [(255, 1), (396, 2), (252, 1)]
            for k in range(cap + 1, 434)
        )
        self.assertEqual(p, Fraction(tail, 4**433))
        self.assertEqual(risk(14, center=5), ({4: 511, 5: 1001, 6: 1519}, 0))

    def test_stop_only_on_excess(self):
        self.assertEqual(risk(12, 0, excluded={6: 252})[1], 0)
        self.assertEqual(risk(12, 1, excluded={6: 252})[1], Fraction(1, 2))
        self.assertEqual(risk(12, 1, excluded={6: 251})[1], 0)
        self.assertEqual(risk(12, 2, excluded={6: 251})[1], Fraction(1, 4))
        self.assertEqual(risk(12, 3, excluded={5: 395, 6: 251})[1], 1)

    def test_invalid_exclusions(self):
        for bad in ({4: 1}, {5: -1}, {6: 253}, {6: True}):
            with self.assertRaises(ValueError):
                risk(12, excluded=bad)

    def test_report_and_public_exclusions(self):
        from scripts.check_count_positions import PUBLIC, orbit

        classes = {min(orbit(log)) for log in PUBLIC}
        self.assertEqual(
            sorted(min(log.count("1"), log.count("0")) for log in classes), [4, 4, 5, 5]
        )
        rows = scenarios()
        self.assertEqual([row["trials"] for row in rows], [10, 12, 12, 14, 14])
        self.assertEqual(rows[0]["available_by_lower_count"], {4: 108, 5: 69})
        self.assertAlmostEqual(
            rows[2]["shortage_probability"], 0.0002626820747086812, places=15
        )
        for n in (None, False, 0, 11, 12.0):
            with self.assertRaises(ValueError):
                risk(n)
