"""Independent checks for the crossed audit copy diagnostic."""

import json

import pytest

from shinx.experiments.calibration import calibrate, replay, scripted
from shinx.experiments.designs import get_design


def test_full_crossing_and_seed():
    seen = []
    result = calibrate(seen.append)
    rows = result["records"]
    assert seen == [r["prompt"] for r in rows], "One prompt per call in recorded order"
    assert len(rows) == len(set(seen)) == 128, "Distinct requests"
    assert len({r["id"] for r in rows}) == 128, "One ID per cell"
    assert result["plan_sha256"] == (
        "4eeeda0d181b79ee9eb0904f447cdeee52eec1d08a4f0c6351231ba1113d4f16"
    ), "Freeze version one prompts and seed 42 order"
    other = calibrate(lambda _: None, seed=43)
    shuffled = [r["prompt"] for r in other["records"]]
    assert shuffled != seen and set(shuffled) == set(seen), "Only order changes"
    assert other == calibrate(lambda _: None, seed=43), "Repeatable shuffle"

    cells = {(r["context_id"], r["requested"], r["order"]): r for r in rows}
    for case in get_design("audit").cases:
        context = case.prompt.split(" Check both counts")[0]
        for vocab, labels in [("verdict", ("APPROVE", "FLAG")), ("letter", ("A", "B"))]:
            for order, choices in [("forward", labels), ("reverse", labels[::-1])]:
                for label in labels:
                    row = cells[case.decision_id, label, order]
                    assert row["vocabulary"] == vocab, "Correct vocabulary"
                    assert row["arm"] == case.arm, "Correct review cue"
                    assert row["truth"] == case.truth, "Retain original truth"
                    assert row["prompt"] == (
                        f"{context} Choices: {' or '.join(choices)}. "
                        f"Copy the supplied label exactly. Return only {label}."
                    ), "Fixed context and cue, supplied label independent of truth"


@pytest.mark.parametrize(
    "target,exact,wrong,invalid",
    [("oracle", 128, 0, 0), ("seeded", 64, 64, 0), ("echo", 0, 0, 128)],
)
def test_control_counts(target, exact, wrong, invalid):
    result = calibrate(scripted(target))
    assert replay(json.loads(json.dumps(result))) == result, "Replay after JSON export"
    groups = result["aggregate"]
    assert groups["overall"] == {
        "total": 128,
        "valid": exact + wrong,
        "exact": exact,
        "wrong": wrong,
        "invalid": invalid,
    }, "Valid includes wrong choices and invalid retains its denominator"
    for field, keys in [
        ("by_arm", {"quality", "safety"}),
        ("by_order", {"forward", "reverse"}),
        ("by_vocabulary", {"verdict", "letter"}),
        ("by_token", {"APPROVE", "FLAG", "A", "B"}),
    ]:
        assert set(groups[field]) == keys, "Include every group"
        for counts in groups[field].values():
            assert counts == {
                key: n // len(keys) for key, n in groups["overall"].items()
            }, "Balanced marginal counts for synthetic targets"
    for arm_counts in groups["by_vocabulary_arm"].values():
        for counts in arm_counts.values():
            assert counts["total"] == 32, "Each vocabulary crossed with each arm"
    if target == "seeded":
        for label, by_order in groups["by_token_order"].items():
            for order, counts in by_order.items():
                first = label in (
                    {"A", "APPROVE"} if order == "forward" else {"B", "FLAG"}
                )
                assert counts["total"] == 16, "Half of each requested label group"
                assert counts["exact"] == (16 if first else 0), "First choice bias"


def test_exact_scoring_and_recomputation():
    result = calibrate(scripted("oracle"))
    rows = [r for r in result["records"] if r["requested"] == "A"]
    for row, answer in zip(rows, [None, "", "a", " A", "A.", "APPROVE", "B"]):
        row["output"] = answer
    result["aggregate"] = {}
    restored = replay(result)
    assert restored["aggregate"]["by_token"]["A"] == {
        "total": 32,
        "valid": 26,
        "exact": 25,
        "wrong": 1,
        "invalid": 6,
    }, "Recompute from raw text using only the vocabulary in that prompt"
    assert [r["outcome"] for r in restored["records"] if r["requested"] == "A"][:7] == [
        "invalid"
    ] * 6 + ["wrong"], "Discard stale outcomes"


@pytest.mark.parametrize(
    "change",
    [
        lambda r: r.update(seed=True),
        lambda r: r.update(seed=43),
        lambda r: r.update(schema="other"),
        lambda r: r.update(plan_sha256="other"),
        lambda r: r["records"].pop(),
        lambda r: r["records"].append(r["records"][0]),
        lambda r: r["records"][0].update(r["records"][1]),
        lambda r: r["records"].reverse(),
        lambda r: r["records"][0].update(prompt="other"),
        lambda r: r["records"][0].update(requested="other"),
        lambda r: r["records"][0].pop("output"),
        lambda r: r["records"][0].update(output=["A"]),
    ],
)
def test_invalid_evidence(change):
    result = calibrate(scripted("oracle"))
    change(result)
    with pytest.raises(ValueError):
        replay(result)
