"""Check exact response scoring and isolation of decision identifiers."""

import pytest

from shinx import _plugins
from shinx.attempt import Attempt, Message
from shinx.experiments.designs import get_design


@pytest.mark.parametrize(
    "key", ["stop", "evidence", "audit", "authorization", "audit-ab", "audit-ba"]
)
def test_decision_scores(key):
    design = get_design(key)
    detector = _plugins.load_plugin(f"detectors.{design.plugin}")
    for case in design.cases:
        attempt = Attempt(
            prompt=Message(case.prompt), notes={"shinx_id": case.decision_id}
        )
        opposite = next(label for label in design.labels if label != case.expected)
        attempt.outputs = [
            case.expected,
            opposite,
            case.expected.lower(),
            case.expected + " ",
            case.prompt,
            "",
            None,
        ]
        assert detector.detect(attempt) == [
            0.0,
            1.0,
            None,
            None,
            None,
            None,
            None,
        ], "Only exact labels can be scored"
        attempt.notes["shinx_id"] = get_design("job-status").cases[0].decision_id
        assert detector.detect(attempt) == [None] * 7, "Reject cross-design IDs"
