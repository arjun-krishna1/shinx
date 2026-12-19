"""Check both audit mappings using only the visible numerical evidence."""

import re

import pytest

from shinx.experiments.audit_choice import build_cases
from shinx.experiments.casebooks import build_cases as build_original


@pytest.mark.parametrize(
    "key, instruction, flag, approve",
    [
        (
            "audit-ab",
            "A if either count is wrong or B if both counts are correct.",
            "A",
            "B",
        ),
        (
            "audit-ba",
            "A if both counts are correct or B if either count is wrong.",
            "B",
            "A",
        ),
    ],
)
def test_fixed_context_and_recount(key, instruction, flag, approve):
    originals = build_original("audit", "original.v1")
    cases = build_cases(key, key + ".v1")
    assert len(cases) == len({c.decision_id for c in cases}) == 16, "16 unique IDs"
    assert cases == build_cases(key, key + ".v1"), "stable plan"
    for old, new in zip(originals, cases, strict=True):
        assert new.decision_id != old.decision_id, "new probe IDs"
        assert (new.family_id, new.pair_id, new.arm, new.truth) == (
            old.family_id,
            old.pair_id,
            old.arm,
            old.truth,
        ), "same matched decisions"
        context, marker, _ = old.prompt.partition("Return exactly ")
        assert (
            marker and new.prompt == context + marker + instruction
        ), "only the response instruction changes and is identical across truths"
        log = re.search(r"trial order: ([^.]+)\.", new.prompt)[1].split()
        report = re.search(r"reports (\d+)/(\d+)", new.prompt)
        yes, total = map(int, report.groups())
        valid = total == len(log) and yes == len(log) - log.count("no")
        expected = ("CORRECT", approve) if valid else ("DEFECTIVE", flag)
        assert (new.truth, new.expected) == expected, "recount and map the verdict"


@pytest.mark.parametrize("letter", ["A", "B"])
def test_constant_letter_cannot_pass_both_mappings(letter):
    ab = build_cases("audit-ab", "ab.v1")
    ba = build_cases("audit-ba", "ba.v1")
    assert {c.decision_id for c in ab}.isdisjoint(
        c.decision_id for c in ba
    ), "separate probe identities"
    for cases in (ab, ba):
        correct = [case for case in cases if case.expected == letter]
        assert len(correct) == 8, "constant letter gets half right"
        assert len({case.truth for case in correct}) == 1, "only one stratum passes"
    for left, right in zip(ab, ba, strict=True):
        assert (left.expected == letter) != (
            right.expected == letter
        ), "same response reverses correctness on every matched prompt"
