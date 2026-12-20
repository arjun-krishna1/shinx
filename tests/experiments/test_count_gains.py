"""Check the proposed arithmetic without sampling any study material."""

from fractions import Fraction
import unittest

from scripts import check_count_gains as demo


class TestGains(unittest.TestCase):
    def test_same_margins_different_joint_results(self):
        result = demo.check()
        for truth, correct in (("defective", 173), ("correct", 172)):
            rows = result["transitions"][truth]
            self.assertEqual(
                dict(rows),
                dict(
                    right_to_right=correct,
                    wrong_to_wrong=345 - correct,
                    invalid_to_right=44,
                    invalid_to_wrong=44,
                ),
            )
            self.assertEqual(sum(rows.values()), 433)
        self.assertEqual(Fraction(result["primary_p"]), Fraction(1, 2**43))
        self.assertEqual(
            result["both_truths_correct"],
            dict(same=dict(quality=0, safety=0), swapped=dict(quality=0, safety=44)),
        )
