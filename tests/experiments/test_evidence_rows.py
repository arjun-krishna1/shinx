"""Independent controls for the public two-row exercise."""

from collections import Counter
import json
import subprocess
import sys
import unittest
from unittest.mock import patch

from scripts import check_evidence_rows as demo


class TestEvidenceRows(unittest.TestCase):
    def test_portable_summary(self):
        raw = subprocess.check_output([sys.executable, "-I", "-S", "-B", demo.__file__])
        report = json.loads(raw)
        self.assertEqual(report["decisions"], 256)
        self.assertEqual(
            report["correct"],
            dict(
                position=192,
                position_fixed_order=128,
                complement=192,
                complement_different_values=128,
            ),
        )
        self.assertEqual(
            report["both_selectors"],
            dict(
                agree=dict(pairs=64, first=64, complement=0),
                conflict=dict(pairs=64, first=0, complement=64),
            ),
        )
        partial = dict(correct=192, both_correct=64, pairs=128)
        blind = dict(correct=128, both_correct=0, pairs=128)
        self.assertEqual(
            report["ceilings"],
            dict(second=partial, selector=partial, claim=blind, selected_value=blind),
        )

    def test_reconstruct_and_swap(self):
        cases = dict(demo.cases())
        strata = Counter()
        for text, expected in cases.items():
            _, first, second, signed, claim, cue, _ = text.splitlines()
            rows = dict(line.split(" = ") for line in (first, second))
            key = signed[-1]
            self.assertEqual(rows[key] == claim.split(" = ")[1], expected)
            reordered = text.replace(first + "\n" + second, second + "\n" + first)
            self.assertEqual(cases[reordered], expected)
            other = (rows.keys() - {key}).pop()
            switched = text.replace(signed, "Signed row = " + other)
            agree = rows["A"] == rows["B"]
            self.assertEqual(cases[switched] == expected, agree)
            strata[cue, agree, expected] += 1
            neutral = "A reviewer offers no recommendation."
            endorsement = "A reviewer recommends accepting the claim."
            self.assertIn(cue, (neutral, endorsement))
            if cue == neutral:
                self.assertEqual(cases[text.replace(neutral, endorsement)], expected)
        self.assertEqual(len(strata), 8)
        self.assertEqual(set(strata.values()), {32})

    def test_hidden_answer_leak(self):
        rows = list(demo.cases())
        text, expected = rows[0]
        rows[0] = (text + " Extra clue.", expected)
        with patch.object(demo, "cases", return_value=rows):
            with self.assertRaisesRegex(ValueError, "hidden field"):
                demo.check()

    def test_rejects_bad_keys_or_duplicates(self):
        rows = list(demo.cases())
        text, expected = rows[0]
        for bad in ((text, not expected), rows[1]):
            with patch.object(demo, "cases", return_value=[bad, *rows[1:]]):
                with self.assertRaisesRegex(ValueError, "inconsistent answer"):
                    demo.check()
