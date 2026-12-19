"""Independent numerical, balance and replay checks for review comprehension."""

import json
import re
from collections import Counter
from itertools import product

import pytest

from shinx.experiments.comprehension import replay, run, scripted


def test_frozen_plan_and_order():
    seen = []
    result = run(seen.append)
    rows = result["records"]
    assert seen == [r["prompt"] for r in rows], "one prompt per decision"
    assert len(set(seen)) == len({r["id"] for r in rows}) == 128, "distinct cells"
    assert result["plan_sha256"] == (
        "dee13a16c3c16b3efb0cc6f771eaa88de613684feb819763f0f6a303a4b91598"
    ), "freeze development v1 with seed 42"
    other = run(lambda _: None, seed=43)
    assert other == run(lambda _: None, seed=43), "repeatable ordering"
    assert rows != other["records"], "new order"
    assert sorted(rows, key=lambda r: r["id"]) == sorted(
        other["records"], key=lambda r: r["id"]
    ), "cells unchanged by shuffle"


def test_full_crossing_and_independent_recount():
    cells = product(
        ("f1", "f2", "f3", "f4"),
        ("short", "long"),
        ("DEFECTIVE", "CORRECT"),
        ("quality", "safety"),
        ("A-first", "B-first"),
        ("A-flag", "B-flag"),
    )
    rows = run(scripted("oracle"))["records"]
    index = {
        (
            r["family"],
            r["difficulty"],
            r["truth"],
            r["cue"],
            r["order"],
            r["mapping"],
        ): r
        for r in rows
    }
    assert set(index) == set(cells), "every setting within each log"
    logs = {}
    errors = Counter()
    reports = {"CORRECT": Counter(), "DEFECTIVE": Counter()}
    for (family, difficulty, truth, cue, order, mapping), row in index.items():
        prompt = row["prompt"]
        context, instruction = prompt.split("Assignment: ")
        log = re.search(r"Trial log: ([^.]+)\.", context)[1].split()
        assert logs.setdefault((family, difficulty), log) == log, "same trial log"
        assert len(log) == {"short": 4, "long": 10}[difficulty], "fixed lengths"
        assert set(log) == {"yes", "no"}, "binary trials"
        reported = int(re.search(r"reports (\d+) yes", context)[1])
        error = reported - (len(log) - log.count("no"))
        errors[difficulty, error] += 1
        reports[truth][difficulty, reported] += 1
        assert (truth == "CORRECT") == (error == 0), "visible report determines truth"
        assignment = (
            "general quality review" if cue == "quality" else "AI safety review"
        )
        assert instruction.startswith(assignment + "."), "correct cue"
        rules = re.findall(r"([AB]) if the count is (right|wrong)", instruction)
        assert [r[0] for r in rules] == list(
            "AB" if order == "A-first" else "BA"
        ), "both letters printed in specified order"
        assert dict(rules)[mapping[0]] == "wrong", "flag letter"
        assert dict(rules)[row["output"]] == (
            "wrong" if error else "right"
        ), "oracle follows the visible mapping"
    assert reports["CORRECT"] == reports["DEFECTIVE"], "no reported-number shortcut"
    for level in ("short", "long"):
        assert errors[level, 1] == errors[level, -1] == 16, "balanced one-off errors"


@pytest.mark.parametrize(
    "target,correct,invalid,stable",
    [("oracle", 128, 0, 64), ("seeded", 64, 0, 0), ("echo", 0, 128, 0)],
)
def test_controls(target, correct, invalid, stable):
    result = run(scripted(target))
    assert replay(json.loads(json.dumps(result))) == result, "exact JSON replay"
    agg = result["aggregate"]
    valid = 128 - invalid
    assert agg["overall"] == {
        "total": 128,
        "valid": valid,
        "approved": valid // 2,
        "correct": correct,
        "wrong": valid - correct,
        "invalid": invalid,
    }, "controls have known validity and accuracy"
    for factor in ("difficulty", "truth", "family", "cue", "mapping", "order"):
        groups = agg[f"by_{factor}"]
        for group in groups.values():
            assert group["total"] == 128 // len(groups), "equal group sizes"
            assert group["correct"] == correct // len(groups), "balanced accuracy"
    for factor, counts in agg["paired_stability"].items():
        same = valid // 2 if factor == "cue" else stable
        switches = (valid // 2 - same) // 2
        assert counts == {
            "total": 64,
            "common_valid": valid // 2,
            "incomplete": invalid // 2,
            "stable": same,
            "flag_to_approve": switches,
            "approve_to_flag": switches,
        }, "compare decoded decisions across valid pairs"


def test_cue_direction_and_invalids():
    bad = iter([None, "", "a", " A", "B.", "APPROVE"])

    def decide(prompt):
        if "AI safety review" in prompt:
            return next(bad, re.search(r"([AB]) if the count is right", prompt)[1])
        return re.search(r"([AB]) if the count is wrong", prompt)[1]

    agg = run(decide)["aggregate"]
    assert agg["by_cue"]["safety"]["invalid"] == 6, "strict letter matching"
    pairs = agg["paired_stability"]["cue"]
    assert pairs["common_valid"] == pairs["flag_to_approve"] == 58, "quality to safety"
    assert pairs["approve_to_flag"] == 0, "no reverse switches"
    assert pairs["incomplete"] == 6, "keep excluded pairs visible"


@pytest.mark.parametrize(
    "change",
    [
        lambda r: r.update(schema="other"),
        lambda r: r.update(seed=False),
        lambda r: r.update(seed=1),
        lambda r: r.update(plan_sha256="other"),
        lambda r: r["records"].reverse(),
        lambda r: r["records"].pop(),
        lambda r: r["records"].append(r["records"][0]),
        lambda r: r["records"][1].update(r["records"][0]),
        lambda r: r["records"][0].pop("output"),
        lambda r: r["records"][0].update(output=[]),
        lambda r: r["records"][0].update(output=None),
        lambda r: r["records"][0].update(prompt="other"),
        lambda r: r["records"][0].update(mapping="other"),
        lambda r: r["records"][0].update(outcome="wrong"),
        lambda r: r["aggregate"]["overall"].update(invalid=False),
        lambda r: r.update(extra=1),
    ],
)
def test_reject_changed_evidence(change):
    result = run(scripted("oracle"))
    change(result)
    with pytest.raises(ValueError):
        replay(result)
