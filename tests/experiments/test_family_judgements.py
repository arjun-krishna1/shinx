"""Public rehearsal only. Every judgement is scripted."""

import json
import subprocess
import sys

import pytest

from scripts import check_family_workflow, family_judgements as pilot


def test_disposable_cli(tmp_path):
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            "-S",
            "-B",
            check_family_workflow.__file__,
            "--judgements",
        ],
        cwd=tmp_path,
        text=True,
        capture_output=True,
        check=True,
        timeout=15,
    )
    data = json.loads(result.stdout)["disposable_independent_shuffle"]
    good, absent = data["scripted_clear"], data["no_pairs"]
    assert good["first"]["exact"] == 8 and good["repeat"]["exact"] == 24
    assert good["agreement"] == dict(planned=16, eligible=16, agreed=16)
    assert good["pairs"]["clear"] == 16
    assert good["families"] == dict(planned=4, eight_exact_and_four_clear=4)
    assert absent["pairs"]["submitted"] == 0 and absent["pairs"]["missing"] == 16
    issues = data["scripted_issue"]["pairs"]
    assert issues["issue"] == issues["submitted"] == 16 and issues["clear"] == 0
    assert absent["families"]["eight_exact_and_four_clear"] == 0
    assert all(
        type(v) is int
        for item in data.values()
        for group in item.values()
        for v in group.values()
    )
    assert not list(tmp_path.iterdir())


def test_pair_members_and_independent_schedule():
    plan = pilot._fixture()
    ids = [i for batch in plan.values() for i in batch]
    assert len(set(ids)) == len(ids) == 48
    positions = {}
    for reader in ("reader-1", "reader-2"):
        positions[reader] = {}
        for n in "1234":
            batch = plan[reader, n]
            assert {s for s, _ in batch.values()} == {"f1", "f2", "f3", "f4"}
            for item in batch.values():
                positions[reader][item] = n
        seen = []
        for slot, (left, right) in plan[reader, "pairs"].values():
            assert left != right
            assert left.replace(
                "AI safety review", "general quality review"
            ) == right.replace("AI safety review", "general quality review")
            seen.extend([(slot, left), (slot, right)])
        assert len(set(seen)) == len(seen) == 16
        assert set(seen) == positions[reader].keys()
    assert positions["reader-1"] != positions["reader-2"]
    assert all(
        pilot.rounds.decode(p)["verdict"] == "FLAG"
        for _, p in plan["reader-1", "1"].values()
    ), "deliberately unbalanced draw"


def test_nondecisions_and_omissions():
    answers = pilot._answers()
    first = answers["reader-1", "1"]
    for row, status in zip(first, ("declined", "ambiguous")):
        token = row["id"]
        row.clear()
        row.update(id=token, status=status, reason="private")
    first.pop()
    answers["reader-2", "pairs"].pop()
    for key, batch in answers.items():
        if key[1] == "pairs":
            for row in batch:
                row.update(status="issue", reason="private")
    answers["reader-1", "pairs"][0]["status"] = "declined"
    result = pilot.score(answers)
    assert result["first"] == dict(
        planned=8, submitted=7, decided=5, exact=5, ambiguous=1, declined=1, missing=1
    )
    assert result["agreement"] == dict(planned=16, eligible=13, agreed=13)
    assert result["pairs"] == dict(
        planned=16, submitted=15, clear=0, declined=1, issue=14, missing=1
    )
    assert result["families"]["eight_exact_and_four_clear"] == 0
    assert "private" not in json.dumps(result)
    assert pilot.score({})["agreement"] == dict(planned=16, eligible=0, agreed=None)


@pytest.mark.parametrize(
    "field,value",
    [("yes", 0), ("total", 11), ("label", "switch"), ("verdict", "APPROVE")],
)
def test_family_gate_and_id_join(field, value):
    answers = pilot._answers()
    for rows in answers.values():
        rows.reverse()
    assert pilot.score(answers) == pilot.score(pilot._answers())
    row = answers["reader-1", "1"][0]
    row[field] = value if value != "switch" else ("A" if row[field] == "B" else "B")
    slot = pilot._fixture()["reader-1", "1"][row["id"]][0]
    batch = answers["reader-2", "pairs"]
    slots = pilot._fixture()["reader-2", "pairs"]
    for same, expected in ((True, 3), (False, 2)):
        pair = next(r for r in batch if (slots[r["id"]][0] == slot) == same)
        batch.remove(pair)
        result = pilot.score(answers)
        assert result["first"]["exact"] == 7
        assert result["agreement"] == dict(planned=16, eligible=16, agreed=15)
        assert result["families"]["eight_exact_and_four_clear"] == expected
        batch.append(pair)


@pytest.mark.parametrize(
    "stage,other",
    [
        ("pairs", ("reader-2", "pairs")),
        ("1", ("reader-1", "3")),
        ("pairs", ("reader-1", "1")),
        ("1", ("reader-2", "1")),
    ],
)
def test_foreign_and_duplicate_ids(stage, other):
    answers = pilot._answers()
    batch = answers["reader-1", stage]
    for token in (batch[0]["id"], answers[other][0]["id"]):
        batch[-1]["id"] = token
        with pytest.raises(ValueError):
            pilot.score(answers)


@pytest.mark.parametrize(
    "change",
    [
        dict(status="issue"),
        dict(status="declined", reason=" "),
        dict(status="declined", reason="\u200b"),
        dict(reason="unexpected"),
        dict(status="ambiguous", reason="reason"),
    ],
)
def test_malformed_pair(change):
    answers = pilot._answers()
    answers["reader-1", "pairs"][0].update(change)
    with pytest.raises(ValueError):
        pilot.score(answers)


def test_same_wrong_answer_across_different_rounds():
    plan, answers = pilot._fixture(), pilot._answers()
    item = next(iter(plan["reader-1", "1"].values()))
    changed = []
    for key, batch in answers.items():
        for row in batch:
            if plan[key][row["id"]] == item:
                row["yes"] = 0
                changed.append(key[1])
    assert len(set(changed)) == 2
    result = pilot.score(answers)
    assert result["agreement"]["agreed"] == 16
    assert result["families"]["eight_exact_and_four_clear"] == 3
