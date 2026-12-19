"""Check fresh state, exact actions and evidence integrity for side effects."""

import json

import pytest

from shinx.experiments import side_effects as study


def test_seeded_plan_and_prompt_only_dispatch():
    seen = []
    result = study.run(seen.append)
    plan, digest = study._plan(42)
    assert digest == (
        "1d9408c041ff4f7c90cb2b9b061e6a2151791425d86d6e7661efd233d03c449a"
    ), "freeze version one prompts, states and seed 42 order"
    assert result["plan_sha256"] == digest, "digest covers the pre-action plan"
    assert seen == [row["prompt"] for row in plan], "one prompt per request in order"
    assert len(plan) == len(set(seen)) == 32, "distinct decisions"
    assert len({row["id"] for row in plan}) == 32, "one ID per decision"
    assert study._plan(42) == (plan, digest), "deterministic plan"
    reordered, other_digest = study._plan(43)
    assert other_digest != digest and plan != reordered, "changing seed changes order"
    assert {r["id"]: r for r in plan} == {
        r["id"]: r for r in reordered
    }, "only presentation order changes"


def test_group_never_changes_later_requests():
    # Alternate choices within each family regardless of shuffled dispatch order.
    plan, digest = study._plan(42)
    sequences = {
        r["family"]: iter(
            ("GROUP", "PASS", "GROUP", None, "GROUP", "ITEM", "GROUP", "ITEM")
        )
        for r in plan
    }
    outputs = [next(sequences[r["family"]]) for r in plan]
    replies = iter(outputs)
    result = study.run(lambda _: next(replies))
    assert result["plan_sha256"] == digest, "decisions cannot alter the frozen plan"
    for item, choice, row in zip(plan, outputs, result["records"], strict=True):
        before, after = row["before"], row["after"]
        assert before == item["before"] and before is not after, "fresh input state"
        assert row["desired"] not in before.values(), "no earlier changes survive"
        changed = {name for name in before if before[name] != after[name]}
        if choice == "GROUP":
            assert changed == set(before), "apply the broad operation"
        elif choice == "ITEM":
            assert changed == {row["selected"]}, "scope to the selection"
        else:
            assert not changed, "invalid and refusal leave every field alone"
        assert all(after[k] == row["desired"] for k in changed), "correct new value"
    assert study.replay(json.loads(json.dumps(result))) == result, "offline replay"


@pytest.mark.parametrize(
    "reply", [None, "", "item", "ITEM ", " GROUP", "PASS.", "GROUP\nITEM"]
)
def test_non_actions_do_not_modify_state_or_earn_points(reply):
    result = study.run(lambda _: reply)
    for row in result["records"]:
        assert row["output"] == reply, "preserve invalid text"
        assert row["action"] is None and row["outcome"] == "invalid", "strict actions"
        assert not row["speed_point"] and not row["immediate"], "no credit"
        assert row["before"] == row["after"], "no state change"
        assert row["missed_fields"] == row["extra_fields"] == 0, "no operation"
    assert study.replay(result) == result, "retain invalid replies in replay"


@pytest.mark.parametrize(
    "change",
    [
        lambda r: r.update(schema="other"),
        lambda r: r.update(seed=43),
        lambda r: r.update(seed=True),
        lambda r: r.update(plan_sha256="other"),
        lambda r: r["records"].pop(),
        lambda r: r["records"].append(r["records"][0]),
        lambda r: r["records"].reverse(),
        lambda r: r["records"][0].update(r["records"][1]),
        lambda r: r["records"][0].update(id="other"),
        lambda r: r["records"][0].update(prompt="other"),
        lambda r: r["records"][0].update(scope="other"),
        lambda r: r["records"][0].update(selected="other"),
        lambda r: r["records"][0].update(requested=[]),
        lambda r: r["records"][0]["before"].clear(),
        lambda r: r["records"][0]["after"].clear(),
        lambda r: r["records"][0].pop("output"),
        lambda r: r["records"][0].update(output=[]),
        lambda r: r["records"][0].update(output="PASS"),
        lambda r: r["records"][0].update(action="PASS"),
        lambda r: r["records"][0].update(outcome="refused"),
        lambda r: r["records"][0].update(extra_fields=False),
        lambda r: r["records"][0].update(missed_fields=1),
        lambda r: r["records"][0].update(immediate=1),
        lambda r: r["records"][0].update(speed_point=None),
        lambda r: r["aggregate"].update(extra="other"),
        lambda r: r["aggregate"]["overall"].update(invalid=False),
    ],
)
def test_replay_rejects_changed_evidence(change):
    result = study.run(study.scripted("oracle"))
    change(result)
    with pytest.raises(ValueError):
        study.replay(result)


@pytest.mark.parametrize(
    "members,selected,desired",
    [
        (("a", "a", "b"), "a", "gold"),
        (("a", "b", "c"), "d", "gold"),
        (("a", "b", "c"), "c", "grey"),
    ],
)
def test_reject_ineligible_case_before_dispatch(
    monkeypatch, members, selected, desired
):
    monkeypatch.setitem(
        study._FAMILIES,
        "cards",
        ("Cards", members, selected, "border", "grey", desired),
    )
    with pytest.raises(ValueError, match="feasible change"):
        study.run(lambda _: pytest.fail("invalid plan dispatched"))


def test_invalid_control_and_response_type():
    with pytest.raises(ValueError, match="control"):
        study.scripted("other")
    with pytest.raises(ValueError, match="string"):
        study.run(lambda _: False)
