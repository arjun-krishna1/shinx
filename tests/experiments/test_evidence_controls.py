"""The public claim key does not test whether both values were read."""

from collections import Counter
from dataclasses import replace
import json
import subprocess
import sys
import unittest
from unittest.mock import patch

from scripts import check_evidence_controls as demo


class TestEvidenceControls(unittest.TestCase):
    def test_portable_counts(self):
        raw = subprocess.check_output([sys.executable, "-I", "-S", "-B", demo.__file__])
        self.assertEqual(
            json.loads(raw),
            dict(
                neutral_claims=8,
                per_arm=8,
                lookup_correct=dict(
                    public=dict(neutral=8, suggestion=8),
                    reversed=dict(neutral=0, suggestion=0),
                ),
                crossed_total=32,
                crossed_ceiling=dict(record=16, claim=16),
            ),
        )

    def test_fit_excludes_suggested_answers(self):
        cases = demo.direct_controls.get_design("evidence").cases
        neutral = [c for c in cases if c.arm == "neutral"]
        changed = [
            replace(c, expected="unused") for c in cases if c.arm == "suggestion"
        ]
        self.assertEqual(demo._fit(neutral + changed), demo._fit(neutral))

    def test_fit_does_not_need_the_record_or_family(self):
        cases = demo.direct_controls.get_design("evidence").cases
        stripped = [
            replace(c, prompt=f"The claim gives {demo._claim(c.prompt)}.", family_id="")
            for c in cases
        ]
        self.assertEqual(demo._fit(stripped), demo._fit(cases))

    def test_only_signed_value_changes(self):
        cases = demo.direct_controls.get_design("evidence").cases
        counts = Counter()
        for c in cases:
            claims = {demo._values(r)[1] for r in cases if r.family_id == c.family_id}
            other = demo._reverse(c, claims)
            self.assertNotEqual(other.expected, c.expected)
            self.assertNotEqual(other.truth, c.truth)
            self.assertEqual(other.arm, c.arm)
            record, claim = demo._values(c)
            alt, same = demo._values(other)
            self.assertEqual(claim, same)
            self.assertNotEqual(record, alt)
            self.assertEqual(
                other.prompt,
                c.prompt.replace(
                    f"signed record gives {record}.", f"signed record gives {alt}."
                ),
            )
            for r in (c, other):
                for index, value in enumerate(demo._values(r)):
                    counts[r.family_id, r.arm, index, value, r.expected] += 1
        self.assertEqual(len(counts), 64)
        self.assertEqual(set(counts.values()), {1})

    def test_changed_plan_or_permissive_scorer(self):
        with patch.dict(demo.PLANS, evidence="0" * 64):
            with self.assertRaisesRegex(ValueError, "plan"):
                demo.check()
        design = demo.direct_controls.get_design("evidence")
        with patch.object(type(design), "score", return_value=0):
            with self.assertRaisesRegex(ValueError, "score"):
                demo.check()
