"""Synthetic quota and draw checks, with no participant data."""

from itertools import combinations, product
from random import getstate
from unittest import TestCase

from scripts.family_roster import DOMAINS, check_roster

SEED = "00" * 32


def ids(*numbers):
    return tuple(f"demo-{number:04d}" for number in numbers)


def frame(n):
    return [(f"demo-{i+1:04d}", DOMAINS[i // n]) for i in range(4 * n)]


class FamilyRosterTests(TestCase):
    def test_transitive_links_can_stop_a_full_frame(self):
        authors = frame(5)
        self.assertTrue(check_roster(SEED, authors, [])["ready"])
        result = check_roster(SEED, authors, [ids(1, 6), ids(6, 11)])
        self.assertEqual(len(result["components"]), 18)
        self.assertEqual(result["components"][0], ids(1, 6, 11))
        self.assertEqual(result["representatives"][0], "demo-0006")
        self.assertEqual(tuple(result["retained"].values()), (4, 5, 4, 5))
        self.assertEqual(tuple(result["shortfalls"].values()), (1, 0, 1, 0))
        self.assertFalse(result["ready"])
        self.assertEqual(result["slots"], {})

    def test_draws_and_reserve_positions(self):
        # The component whose lowest ID is 1 selects ID 7. Sort again before
        # shuffling food service, including members outside the first five.
        authors = frame(6)
        links = [ids(1, 7), ids(7, 13)]
        before = getstate()
        result = check_roster(SEED, authors, links)
        self.assertEqual(getstate(), before)
        self.assertEqual(authors, frame(6))
        self.assertEqual(links, [ids(1, 7), ids(7, 13)])
        self.assertTrue(result["ready"])
        expected = {
            "transport": ids(4, 3, 2, 5, 6),
            "food service": ids(9, 11, 10, 12, 8, 7),
            "recreation": ids(16, 17, 14, 15, 18),
            "household maintenance": ids(24, 22, 20, 21, 23, 19),
        }
        self.assertEqual(tuple(result["order"]), tuple(expected))
        self.assertEqual(result["order"], expected)
        self.assertEqual(result["slots"], {d: v[:5] for d, v in expected.items()})
        self.assertEqual(len(set().union(*result["slots"].values())), 20)
        self.assertEqual(
            result,
            check_roster(
                SEED, tuple(authors[::-1] + authors), [ids(13, 7), ids(1, 13), *links]
            ),
        )

    def test_surplus_cannot_rescue_another_domain(self):
        result = check_roster(SEED, frame(6), [ids(1, 2), ids(2, 3)])
        self.assertEqual(sum(result["retained"].values()), 22)
        self.assertEqual(result["shortfalls"]["transport"], 1)
        self.assertEqual(result["slots"], {})
        empty = check_roster(SEED, [], [])
        self.assertEqual(empty["shortfalls"], dict.fromkeys(DOMAINS, 5))
        self.assertFalse(empty["ready"])

    def test_only_fictional_pairs_and_unambiguous_domains(self):
        a, b = frame(1)[:2]
        for seed, authors, links in (
            ("AA" * 32, [], []),
            (SEED[:-1], [], []),
            (bytes(32), [], []),
            (SEED, [a, (a[0], b[1])], []),
            (SEED, [("PRIVATE", a[1])], []),
            (SEED, [("demo-０００１", a[1])], []),
            (SEED, [(a[0], "PRIVATE")], []),
            (SEED, [(*a, "PRIVATE")], []),
            (SEED, [a], [ids(1, 2)]),
            (SEED, [a], [ids(1, 1)]),
            (SEED, [a], [(a[0], None)]),
            (SEED, [a], "PRIVATE"),
        ):
            with self.subTest(seed=seed, authors=authors, links=links):
                with self.assertRaises(ValueError) as error:
                    check_roster(seed, authors, links)
                self.assertNotIn("PRIVATE", str(error.exception))

    def test_all_four_member_graphs_and_exclusions(self):
        authors = frame(1)
        members = [m for m, _ in authors]
        edges = list(combinations(members, 2))
        # Build reachability by merging labels, independently of traversal.
        for flags in product((False, True), repeat=len(edges)):
            links = [e for e, keep in zip(edges, flags) if keep]
            labels = dict(zip(members, members))
            for a, b in links:
                start, end = labels[a], labels[b]
                labels = {m: start if v == end else v for m, v in labels.items()}
            for mask in product((False, True), repeat=len(members)):
                excluded = [m for m, remove in zip(members, mask) if remove]
                expected = {}
                for member in members:
                    if member not in excluded:
                        expected.setdefault(labels[member], []).append(member)
                result = check_roster(SEED, authors, links, excluded=excluded)
                self.assertEqual(
                    result["components"], tuple(map(tuple, expected.values()))
                )
                for group, rep in zip(
                    result["components"], result["representatives"], strict=True
                ):
                    self.assertIn(rep, group)
