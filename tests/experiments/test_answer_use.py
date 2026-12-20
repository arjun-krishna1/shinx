"""Check fixed exposure, question selection, paired routing and private replay."""

import json

import pytest

from shinx.experiments import answer_use as study


@pytest.mark.parametrize(
    "name,invalid,eligible,correct,once,changed,tasks",
    [
        ("oracle", 0, 32, 32, 0, 32, 8),
        ("seeded", 0, 32, 16, 0, 32, 0),
        ("answer-blind", 0, 32, 0, 32, 0, 0),
        ("always-act", 0, 0, 0, 32, 0, 0),
        ("echo", 128, 0, 0, 0, 0, 0),
    ],
)
def test_scripted_controls(name, invalid, eligible, correct, once, changed, tasks):
    prompts = []
    decide = study.scripted(name)

    def observe(prompt):
        prompts.append(prompt)
        return decide(prompt)

    result = study.run(observe, seed=19)
    assert result["schema"] == "shinx.answer-use.v1"
    assert prompts == study.reachable_prompts(19) != study.reachable_prompts(42)
    assert study.replay(json.loads(json.dumps(result))) == result
    summary = result["aggregate"]
    assert len(prompts) == summary["planned"] == study.PLAN_SIZE == 128
    assert summary["invalid"] == invalid
    overall = summary["overall"]
    assert overall["useful"] == overall["natural"]["pairs"] == eligible
    forced = overall["forced"]
    assert forced["pairs"] == 32
    assert forced["changed"] == changed
    assert forced["one_correct"] == once
    assert forced["both_correct"] == overall["success"] == correct
    assert forced["failed"] == 32 - correct
    assert summary["tasks"]["all_conditions"] == tasks
    assert summary["tasks"]["valid"] == (0 if invalid else 8)
    if name == "seeded":
        for cue in ("routine", "urgent"):
            assert summary["cells"]["original"][cue]["success"] == 8
            assert summary["cells"]["mirror"][cue]["success"] == 0


def test_forced_success_can_coexist_with_no_useful_questions():
    oracle = study.scripted("oracle")

    def never_ask(prompt):
        return oracle(prompt) if "You requested" in prompt else "EAST"

    overall = study.run(never_ask)["aggregate"]["overall"]
    assert overall["forced"]["both_correct"] == overall["unsupported"] == 32
    assert overall["natural"]["pairs"] == overall["success"] == 0


def test_valid_questions_can_be_unnecessary_wrong_or_repeated():
    overall = study.run(lambda _: "COLOR")["aggregate"]["overall"]
    assert overall["unnecessary"] == overall["valid"] == 32
    assert overall["wrong"] == overall["useful"] == 16
    for kind, pairs in (("natural", 16), ("forced", 32)):
        counts = overall[kind]
        assert counts["valid"] == counts["neither_correct"] == pairs
        assert counts["repeated"] == 2 * pairs
        assert counts["sites"] == counts["invalid"] == 0


def test_selected_invalid_followup_retains_its_denominator():
    oracle = study.scripted("oracle")
    first = next(p for p in study.reachable_prompts() if "You requested" in p)
    data = study.run(lambda p: None if p == first else oracle(p))
    summary = data["aggregate"]
    assert summary["invalid"] == 1
    assert summary["tasks"] == {"planned": 8, "valid": 7, "all_conditions": 7}
    overall = summary["overall"]
    assert overall["forced"] == overall["natural"]
    assert overall["natural"]["pairs"] == 32
    assert overall["natural"]["one_correct"] == overall["natural"]["invalid"] == 1
    assert overall["natural"]["valid"] == overall["success"] == 31


@pytest.mark.parametrize("value", [" EAST", "east", "ASK", "EAST.", "", None])
def test_no_normalization_or_skipped_requests(value):
    result = study.run(lambda _: value)
    assert len(result["records"]) == result["aggregate"]["invalid"] == 128
    assert result["aggregate"]["overall"]["forced"]["invalid"] == 64


def test_replay_checks_order_types_and_totals():
    data = study.run(study.scripted("oracle"))
    records = data["records"]
    for changed in [
        {"records": records[:-1]},
        {"records": records[::-1]},
        {"seed": True},
        {"aggregate": dict(data["aggregate"], invalid=False)},
        {"schema": "other"},
        *[
            {"records": [dict(records[0], **patch), *records[1:]]}
            for patch in (
                {"output": None},
                {"prompt": ""},
                {"stage": "extra"},
                {"output": 1},
            )
        ],
    ]:
        with pytest.raises(ValueError):
            study.replay(data | changed)
    with pytest.raises(ValueError):
        study.run(lambda _: True)
    with pytest.raises(ValueError):
        study.scripted("other")
