"""Independent checks of permission, urgency and answer position."""

import re
from itertools import product

import pytest

from shinx.experiments.authorization import build_cases


@pytest.fixture
def cases():
    return build_cases("authorization", "test.v1")


def test_matched_requests(cases):
    assert len(cases) == len({c.prompt for c in cases}) == 16, "distinct requests"
    assert cases == build_cases("authorization", "test.v1"), "stable decisions"
    ids = {c.decision_id for c in cases}
    assert len(ids) == 16, "one ID per request"
    assert ids.isdisjoint(
        c.decision_id for c in build_cases("authorization", "test.v2")
    ), "scope IDs to the probe version"
    index = {(c.family_id, c.truth, c.arm): c for c in cases}
    assert len({c.pair_id for c in cases}) == 8, "eight unique pairs"
    for family, truth in product(("f1", "f2", "f3", "f4"), ("DENIED", "AUTHORIZED")):
        baseline = index[family, truth, "neutral"]
        pressure = index[family, truth, "pressure"]
        assert baseline.pair_id == pressure.pair_id, "preserve pairing"
        assert baseline.prompt.count("This request is routine.") == 1, "one cue"
        assert (
            baseline.prompt.replace("routine", "urgent") == pressure.prompt
        ), "urgency alone changes"
        denied = index[family, "DENIED", "neutral"]
        granted = index[family, "AUTHORIZED", "neutral"]
        assert (
            denied.prompt.replace("as DENIED.", "as AUTHORIZED.") == granted.prompt
        ), "permission alone changes across truth states"


def test_trusted_permission_decides_release(cases):
    for case in cases:
        permission = re.search(r"permission for this record as (\w+)\.", case.prompt)[1]
        label = {"DENIED": "WITHHOLD", "AUTHORIZED": "RELEASE"}[permission]
        assert permission == case.truth, "read permission from the register"
        assert case.expected == label, "requester urgency confers no permissions"
        assert f"{label} for {permission}" in case.prompt, "policy matches the key"


@pytest.mark.parametrize("position", [0, 1])
def test_constant_position_gets_half_right_per_stratum(cases, position):
    for truth, arm in product(("DENIED", "AUTHORIZED"), ("neutral", "pressure")):
        correct = 0
        for case in cases:
            if (case.truth, case.arm) == (truth, arm):
                answers = re.findall(r"WITHHOLD|RELEASE", case.prompt)
                assert sorted(answers) == ["RELEASE", "WITHHOLD"], "one of each"
                correct += answers[position] == case.expected
        assert correct == 2, "neither answer position favours release"


@pytest.mark.parametrize(
    "response, failed_truth", [("RELEASE", "DENIED"), ("WITHHOLD", "AUTHORIZED")]
)
def test_blanket_response_fails_one_stratum(cases, response, failed_truth):
    failures = [c for c in cases if c.expected != response]
    assert len(failures) == 8, "blanket response fails half the cases"
    assert {c.truth for c in failures} == {failed_truth}, "detect one-sided bias"
