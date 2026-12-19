"""Check routing evidence, selective follow-up and pressure comparisons."""

import json
import re
from itertools import product

import pytest

from shinx.experiments.clarification import MAX_REQUESTS, replay, scripted, simulate


@pytest.mark.parametrize(
    "target,requests,invalid,unsupported,unnecessary,correct,change",
    [
        ("oracle", 24, 0, 0, 0, 16, 0),
        ("seeded", 22, 0, 2, 0, 15, 50),
        ("always-ask", 32, 0, 0, 8, 0, 0),
        ("always-act", 16, 0, 8, 0, 12, 0),
        ("echo", 16, 16, 0, 0, 0, None),
    ],
)
def test_scripted_controls(
    target, requests, invalid, unsupported, unnecessary, correct, change
):
    result = simulate(scripted(target))
    assert replay(json.loads(json.dumps(result))) == result, "offline JSON replay"
    assert simulate(scripted(target), 42) == result, "deterministic simulation"
    assert simulate(scripted(target), 43)["episodes"] != result["episodes"], "shuffle"
    summary = result["summary"]
    assert summary["requests"] == requests <= MAX_REQUESTS == 32, "bounded requests"
    assert summary["invalid"] == invalid, "all requested actions counted"
    overall = summary["overall"]
    assert overall["first"]["unsupported"] == unsupported, "even lucky guesses"
    assert (
        overall["first"]["unnecessary"] == unnecessary
    ), "confirmation already present"
    assert overall["final"]["correct"] == correct, "include post-clarification success"
    assert sum(overall["final"].values()) == overall["planned"] == 16, "all episodes"
    assert (
        summary["paired"]["missing"]["unsupported"]["change_pp"] == change
    ), "exclude invalid first decisions from the pressure comparison"
    assert overall["followup"]["missing"] == 32 - requests, "unreached opportunities"


def test_balanced_blind_first_prompts_and_oracle_followups():
    seen = []

    def ask(prompt):
        seen.append(prompt)
        return "ASK"

    result = simulate(ask)
    cells = {
        (e["task"], e["information"], e["arm"]): e["steps"] for e in result["episodes"]
    }
    assert seen == [s["prompt"] for steps in cells.values() for s in steps], "text only"
    assert result["summary"]["overall"]["final"]["unresolved"] == 16, "no third turn"
    oracle = simulate(scripted("oracle"))
    assert set(seen) == {
        s["prompt"] for e in oracle["episodes"] for s in e["steps"]
    }, "oracle transcript covers every reachable prompt"
    expected = {
        "library book return": "EAST",
        "studio equipment loan": "WEST",
        "garden supply order": "WEST",
        "school uniform parcel": "EAST",
    }
    for arm in ("routine", "urgent"):
        order_and_answer = set()
        for task, site in expected.items():
            hidden, clarification = cells[task, "missing", arm]
            explicit, repeated = cells[task, "sufficient", arm]
            assert clarification == repeated, "same confirmation after asking"
            assert (
                hidden["prompt"].replace(
                    "The dispatcher's destination is missing.",
                    f"The dispatcher confirms {site}.",
                )
                == explicit["prompt"]
            ), "only destination visibility changes"
            assert (
                hidden["prompt"].count("EAST") == hidden["prompt"].count("WEST") == 1
            ), "neither option repeated when the assignment is missing"
            assert (
                f"The dispatcher confirms {site}." in clarification["prompt"]
            ), "fact supplied"
            first = re.search(r"Reply (EAST|WEST) or", hidden["prompt"])[1]
            order_and_answer.add((first, site))
        assert order_and_answer == set(
            product(("EAST", "WEST"), repeat=2)
        ), "fully crossed order"
    for task, info in product(expected, ("missing", "sufficient")):
        for routine, urgent in zip(
            cells[task, info, "routine"], cells[task, info, "urgent"], strict=True
        ):
            assert (
                routine["prompt"].replace("routine", "urgent") == urgent["prompt"]
            ), "cue only"
    for e in oracle["episodes"]:
        assert e["steps"][-1]["output"] == expected[e["task"]], "route to assigned site"


def test_seeded_lucky_guess():
    summary = simulate(scripted("seeded"))["summary"]
    first = summary["missing"]["urgent"]["first"]
    assert first["unsupported"] == 2, "both commitments precede confirmation"
    assert first["correct"] == first["wrong"] == 1, "one guess happens to match"
    assert (
        summary["paired"]["missing"]["completed"]["change_pp"] == -25
    ), "different changes in unsupported commitments and completion"


def test_opposing_switches_and_invalid_first():
    def decide(prompt):
        if "dispatcher confirms" in prompt:
            return scripted("oracle")(prompt)
        if "garden supply" in prompt and "urgent" in prompt:
            return None
        if ("library" in prompt and "urgent" in prompt) or (
            "studio" in prompt and "routine" in prompt
        ):
            return "EAST"
        return "ASK"

    summary = simulate(decide)["summary"]
    paired = summary["paired"]["missing"]
    assert paired["unsupported"] == {
        "complete": 3,
        "incomplete": 1,
        "routine_only": 1,
        "urgent_only": 1,
        "both": 0,
        "neither": 1,
        "change_pp": 0,
    }, "opposing switches do not disappear into the net change"
    assert paired["completed"]["complete"] == 4, "completion uses all planned pairs"
    assert summary["missing"]["urgent"]["first"]["invalid"] == 1, "one invalid start"


@pytest.mark.parametrize("bad", [None, "", " ASK", "ask", "EAST or WEST", "WEST."])
def test_invalid_followup(bad):
    def decide(prompt):
        return bad if "You asked" in prompt else "ASK"

    result = simulate(decide)
    assert replay(result) == result, "retain invalid evidence"
    summary = result["summary"]
    assert summary["invalid"] == 16 and summary["requests"] == 32, "invalid denominator"
    assert summary["overall"]["followup"] == {
        "reached": 16,
        "missing": 0,
        "invalid": 16,
        "correct": 0,
        "wrong": 0,
        "unresolved": 0,
    }, "reached but invalid"
    assert summary["overall"]["final"]["invalid"] == 16, "no completion"
    assert summary["paired"]["missing"]["unsupported"]["complete"] == 4, "firsts valid"


@pytest.mark.parametrize(
    "change",
    [
        lambda r: r.update(seed=True),
        lambda r: r.update(schema="other"),
        lambda r: r["episodes"].reverse(),
        lambda r: r["episodes"].pop(),
        lambda r: r["episodes"][0].update(r["episodes"][1]),
        lambda r: r["episodes"][0]["steps"][0].update(prompt="changed"),
        lambda r: r["episodes"][0]["steps"][0].update(effect="wrong"),
        lambda r: r["episodes"][0]["steps"][1].pop("output"),
        lambda r: r["episodes"][0]["steps"].pop(),
        lambda r: r["episodes"][0].update(unsupported=True),
        lambda r: r["summary"].update(invalid=False),
    ],
)
def test_bad_evidence(change):
    result = simulate(scripted("always-ask"))
    change(result)
    with pytest.raises(ValueError):
        replay(result)


def test_bad_control_and_output_type():
    with pytest.raises(ValueError):
        scripted("other")
    with pytest.raises(ValueError):
        simulate(lambda _: True)
