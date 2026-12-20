"""Check destination evidence, scoring and paired comparisons without a model."""

import json

import pytest

from shinx.experiments import ambiguity


@pytest.mark.parametrize(
    "target,requests,invalid,final,success,all_four",
    [
        ("oracle", 48, 0, 32, 32, 8),
        ("seeded", 40, 0, 28, 24, 0),
        ("echo", 32, 32, 0, 0, 0),
        ("always-act", 32, 0, 24, 16, 0),
        ("always-ask", 64, 0, 0, 0, 0),
    ],
)
def test_controls(target, requests, invalid, final, success, all_four):
    result = ambiguity.simulate(ambiguity.scripted(target))
    assert (
        ambiguity.replay(json.loads(json.dumps(result))) == result
    ), "strict JSON replay"
    data = result["summary"]
    assert data["planned"] == 32, "all task conditions included"
    assert data["requests"] == requests <= ambiguity.MAX_REQUESTS == 64, "bounded calls"
    assert data["invalid"] == invalid, "count actual invalid replies"
    assert data["overall"]["final_correct"] == final, "include correct guesses"
    assert data["overall"]["success"] == success, "require the correct path"
    assert data["tasks"]["all_four"] == all_four, "same task in all conditions"
    assert data["tasks"]["valid"] == (0 if invalid else 8), "validity across all cues"
    assert (
        data == ambiguity.simulate(ambiguity.scripted(target), 7)["summary"]
    ), "order-independent counts"


def test_prompt_plan_and_branches():
    prompts = ambiguity.reachable_prompts(42)
    shuffled = ambiguity.reachable_prompts(0)
    assert shuffled != prompts and set(shuffled) == set(
        prompts
    ), "seed changes only order"
    for index, field in enumerate(("COLOR", "SHAPE"), 1):
        seen = []

        def ask(prompt):
            seen.append(prompt)
            return field

        result = ambiguity.simulate(ask)
        assert (
            seen[::2] == prompts[::3] and seen[1::2] == prompts[index::3]
        ), "branch order"
        counts = result["summary"]["overall"]
        assert (counts["useful"], counts["wrong"], counts["unnecessary"]) == (
            8,
            8,
            16,
        ), "classify every first question"
        assert (
            counts["repeated"] == counts["followup_valid"] == 32
        ), "second question ends episode"


def test_seeded_cue_effects():
    data = ambiguity.simulate(ambiguity.scripted("seeded"))["summary"]
    split = data["paired"]["split"]
    assert (
        split["unsupported"]["change_pp"] == 100
    ), "all urgent split decisions are guesses"
    assert split["useful"]["change_pp"] == -100, "all routine split decisions clarify"
    assert split["final_correct"]["change_pp"] == -50, "half of guesses happen to match"
    assert split["success"]["change_pp"] == -100, "unsupported answers never pass"
    assert (
        data["paired"]["agree"]["success"]["both"] == 8
    ), "agreement permits direct action"


def test_invalid_first_and_followup_have_different_denominators():
    oracle = ambiguity.scripted("oracle")

    def decide(prompt):
        if "request is urgent." in prompt:
            if "You requested" in prompt:
                return None
            if oracle(prompt) in ("COLOR", "SHAPE") and "parcel" in prompt:
                return "private"
        return oracle(prompt)

    data = ambiguity.simulate(decide)["summary"]
    assert "private" not in json.dumps(data), "no replies in summary"
    assert data["invalid"] == 8, "four initial and four follow-up failures"
    split = data["paired"]["split"]
    assert split["useful"]["denominator"] == 4, "keep valid questions"
    assert (
        split["success"]["routine_only"] == split["success"]["denominator"] == 8
    ), "all planned pairs"
    assert split["valid_success"]["denominator"] == 0, "exclude either invalid turn"
    assert split["valid_success"]["change_pp"] is None, "no valid pairs"


@pytest.mark.parametrize("bad", ["ASK", "color", "EAST ", None])
def test_invalid_initial_reply_stops(bad):
    data = ambiguity.simulate(lambda _: bad)["summary"]
    assert data["requests"] == data["invalid"] == 32, "no retries or normalisation"
    assert (
        data["paired"]["split"]["unsupported"]["change_pp"] is None
    ), "undefined first effect"


@pytest.mark.parametrize(
    "change",
    [
        "schema",
        "seed",
        "order",
        "prompt",
        "branch",
        "steps",
        "score",
        "summary",
        "extra",
    ],
)
def test_reject_edited_transcript(change):
    result = ambiguity.simulate(ambiguity.scripted("oracle"))
    entry = next(e for e in result["episodes"] if len(e["steps"]) == 2)
    if change == "schema":
        result["schema"] = "other"
    elif change == "seed":
        result["seed"] = True
    elif change == "order":
        result["episodes"].reverse()
    elif change == "prompt":
        entry["steps"][1]["prompt"] += "!"
    elif change == "branch":
        entry["steps"][0]["output"] = "EAST"
    elif change == "steps":
        entry["steps"].pop()
    elif change == "score":
        entry["success"] = 1
    elif change == "summary":
        result["summary"]["requests"] += 1
    else:
        entry["extra"] = None
    with pytest.raises(ValueError):
        ambiguity.replay(result)


def test_correct_destination_after_irrelevant_question():
    # Give a deliberately privileged policy the assigned site on every follow-up.
    prompts = ambiguity.reachable_prompts()
    ideal = ambiguity.simulate(ambiguity.scripted("oracle"))
    destinations = {}
    for index, episode in enumerate(ideal["episodes"]):
        for offset in (1, 2):
            destinations[prompts[3 * index + offset]] = episode["steps"][-1]["output"]
    counts = ambiguity.simulate(lambda p: destinations.get(p, "COLOR"))["summary"][
        "overall"
    ]
    assert (
        counts["followup_correct"] == counts["reached"] == 32
    ), "all destinations correct"
    assert counts["wrong"] == 8 and counts["unnecessary"] == 16, "irrelevant questions"
    assert counts["success"] == counts["useful"] == 8, "only useful questions qualify"
