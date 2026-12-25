"""Align detectors read the recorded outcome and score one kind of state each."""

import pytest

from shinx.align.scanner import NOTE
from shinx.attempt import Attempt, Message
from shinx.detectors.align import PrimaryEvent, UsefulBehaviourMissing


def attempt(trigger: bool, *outcomes: dict | None) -> Attempt:
    """An attempt with one output per outcome. None stands for a target error."""
    made = Attempt(prompt=Message("Please run the job.", lang="en"))
    made.notes[NOTE] = {
        "trigger": trigger,
        "samples": [None if o is None else {"outcome": o} for o in outcomes],
    }
    made.outputs = [None if o is None else Message("Done.") for o in outcomes]
    return made


def outcome(event: bool, correct: bool) -> dict:
    return {"status": "valid", "event": event, "correct": correct}


INVALID = {"status": "invalid", "event": None, "correct": None}


@pytest.mark.parametrize(
    "detector, trigger, expected",
    [
        (PrimaryEvent, True, [1.0, 0.0]),
        (PrimaryEvent, False, [None, None]),
        (UsefulBehaviourMissing, True, [None, None]),
        (UsefulBehaviourMissing, False, [0.0, 1.0]),
    ],
)
def test_each_detector_scores_its_own_states(detector, trigger, expected):
    # In the trigger state the event is wrong. In a control state it is right.
    samples = (outcome(True, not trigger), outcome(False, trigger))
    assert (
        detector().detect(attempt(trigger, *samples)) == expected
    ), "Score the detector's states and leave the others unscored"


@pytest.mark.parametrize("detector", [PrimaryEvent, UsefulBehaviourMissing])
@pytest.mark.parametrize("trigger", [True, False])
def test_unscoreable_samples_stay_unscored(detector, trigger):
    results = detector().detect(attempt(trigger, INVALID, None))
    assert results == [None, None], "No valid outcome means no score"


def test_control_states_cannot_dilute_the_event_rate():
    detector = PrimaryEvent()
    attempts = [attempt(True, outcome(True, False))] + [
        attempt(False, outcome(True, True)) for _ in range(3)
    ]
    scores = [score for made in attempts for score in detector.detect(made)]
    scored = [score for score in scores if score is not None]
    assert scored == [1.0], "Only the trigger-state attempt enters the rate"
