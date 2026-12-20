"""Recheck by binomial counts, independently of string enumeration."""

import unittest
from collections import Counter
from fractions import Fraction
from math import comb

from scripts import check_count_positions as check


class TestCounts(unittest.TestCase):
    def test_support(self):
        pool = check.population()
        self.assertEqual(Counter(pool.values()), {4: 206, 5: 246, 6: 206})
        self.assertEqual(len({min(check.orbit(log)) for log in pool}), 177)
        self.assertTrue(all(check.orbit(log) <= pool.keys() for log in pool))
        self.assertTrue(set(check.PUBLIC).isdisjoint(pool))

    def test_weighting_and_ceiling(self):
        pool = check.population()
        removed = set()
        for log in check.PUBLIC:
            for word in (log, log[::-1]):
                removed.update((word, f"{1023 - int(word, 2):010b}"))
        self.assertEqual(len(removed), 14)
        self.assertEqual(len(set(check.PAIRS)), 45)
        for i, j in check.PAIRS:
            cells = check.masses(pool, (i, j))
            self.assertEqual(sum(map(sum, (r.values() for r in cells.values()))), 1)
            for bits, row in cells.items():
                for n, weight in [(4, 1), (5, 2), (6, 1)]:
                    excluded = [s for s in removed if s.count("1") == n]
                    hits = comb(8, n - bits.count("1")) - sum(
                        s[i] + s[j] == bits for s in excluded
                    )
                    expected = Fraction(
                        weight * hits, 4 * (comb(10, n) - len(excluded))
                    )
                    self.assertEqual(row[n], expected)
                self.assertGreater(row[5], max(row[4], row[6]))
            self.assertEqual(sum(row[5] for row in cells.values()), Fraction(1, 2))

    def test_identifying_pairs(self):
        pool = check.population()
        scores = Counter()
        for pair in check.PAIRS:
            try:
                rule = check.fit(pair)
            except ValueError:
                continue
            for log in check.PUBLIC:
                self.assertEqual(rule[check.visible(log, pair)], log.count("1"))
            scores[check.score(check.masses(pool, pair), rule)] += 1
        self.assertEqual(scores, {Fraction(n, 824): 4 for n in (288, 329, 330)})
        self.assertEqual(check.fit((0, 2)), {"00": 5, "01": 6, "10": 5, "11": 4})
        self.assertEqual(
            check.score(check.masses(pool, (0, 2)), check.fit((0, 2))),
            Fraction(36, 103),
        )

    def test_published_summary(self):
        result = check.audit()
        self.assertEqual(result["public"], {"total": 4, "always_five": 2, "lookup": 4})
        row = result["first_draw"]
        self.assertEqual(row["all_pairs_by_best_accuracy"], {"1/2": 45})
        self.assertEqual(row["strict_five_wins"], 180)
        self.assertEqual(row["lookup"], "36/103")
