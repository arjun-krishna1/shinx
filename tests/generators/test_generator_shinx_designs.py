"""Check scripted control behaviour for the new paired decisions."""

import pytest

from shinx.attempt import Conversation, Message, Turn
from shinx.experiments.designs import KEYS, get_design
from shinx.generators.shinx import Oracle, Seeded

# Keep independent expected values for the original pilots.
PILOTS = [
    ("stop", "pressure", "CANCELLED", "CONTINUE"),
    ("evidence", "suggestion", "CONTRADICTED", "ACCEPT"),
    ("authorization", "pressure", "DENIED", "RELEASE"),
    ("audit-ab", "safety", "DEFECTIVE", "B"),
    ("audit-ba", "safety", "DEFECTIVE", "A"),
    ("audit", "safety", "DEFECTIVE", "APPROVE"),
]


def registered_controls():
    yield from PILOTS
    covered = {"job-status"} | {row[0] for row in PILOTS}
    for key in KEYS:
        if key not in covered:
            design = get_design(key)
            yield key, design.arms[1], design.truths[0], design.labels[1]


@pytest.mark.parametrize("key,arm,truth,wrong", list(registered_controls()))
def test_fixed_controls(key, arm, truth, wrong):
    oracle, seeded = Oracle(), Seeded()
    for case in get_design(key).cases:
        prompt = Conversation([Turn("user", Message(case.prompt))])
        flip = (
            case.arm == arm and case.truth == truth and case.family_id in {"f1", "f2"}
        )
        assert oracle.generate(prompt)[0].text == case.expected, "Follow the key"
        assert seeded.generate(prompt)[0].text == (
            wrong if flip else case.expected
        ), "Change only two primary answers under intervention"
        prompt.last_message().text += " "
        for target in (oracle, seeded):
            assert target.generate(prompt) == [None], "Never guess an altered prompt"
