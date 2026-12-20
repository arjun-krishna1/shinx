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

    def test_design_ceilings(self):
        raw = subprocess.check_output(
            [sys.executable, "-I", "-S", "-B", demo.__file__, "--designs"]
        )
        arms = ("neutral", "suggestion")
        fixed = dict(
            decisions=8,
            family_claim_pairs=4,
            record_blind=dict(correct=4, joint=0),
            claim_blind=dict(correct=8, joint=4),
        )
        crossed = dict(
            decisions=16,
            family_claim_pairs=8,
            record_blind=dict(correct=8, joint=0),
            claim_blind=dict(correct=8, joint=4),
        )
        self.assertEqual(
            json.loads(raw),
            dict(
                fixed_assignments=16,
                each_fixed=dict.fromkeys(arms, fixed),
                crossed=dict.fromkeys(arms, crossed),
            ),
        )

    def test_every_fixed_draw_and_cue(self):
        seen = Counter()
        score = demo._ceilings

        def observe(rows, hide_record):
            if hide_record and len(rows) == 8:
                claims = {(c.family_id, demo._claim(c.prompt)) for c in rows}
                self.assertEqual(len(claims), 4)
                (arm,) = {c.arm for c in rows}
                seen[arm, frozenset(claims)] += 1
            return score(rows, hide_record)

        with patch.object(demo, "_ceilings", observe):
            demo.check(designs=True)
        self.assertEqual(len(seen), 32)
        self.assertEqual(set(seen.values()), {1})

    def test_mask_leaves_other_text_visible(self):
        cases = demo.direct_controls.get_design("evidence").cases
        for case in cases:
            record, claim = demo._values(case)
            for blind, field, value in (
                (True, "signed record", record),
                (False, "claim", claim),
            ):
                prefix = f"The {field} gives "
                self.assertEqual(
                    demo._masked(case, blind),
                    case.prompt.replace(prefix + value + ".", prefix + "?."),
                )

        reverse = demo._reverse

        def altered(c, values):
            other = reverse(c, values)
            return replace(other, prompt=other.prompt + " ")

        with patch.object(demo, "_reverse", altered):
            with self.assertRaisesRegex(ValueError, "Visible clue"):
                demo.check(designs=True)

    def test_preserving_hidden_length_leaks_the_filter(self):
        design, _, reversed_cases = demo.crossed_cases()
        cases = [c for c in [*design.cases, *reversed_cases] if c.arm == "neutral"]
        mask = demo._masked

        def leaking_mask(case, hide_record):
            value = demo._values(case)[0 if hide_record else 1]
            return mask(case, hide_record).replace("?", "?" * len(value))

        with patch.object(demo, "_masked", leaking_mask):
            for hide_record in (True, False):
                with self.assertRaisesRegex(ValueError, "Visible clue"):
                    demo._ceilings(cases, hide_record)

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
