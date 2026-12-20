"""Independently reconstruct the public boards and bound shortcut interpretations."""

from collections import Counter, defaultdict
from copy import deepcopy
from itertools import product
from random import Random

import pytest

from shinx.experiments import ambiguity, answer_use

CODES = ("FARO", "KITE", "LUNA", "MOSS")
SWAP = {"EAST": "WEST", "WEST": "EAST"}
CUES = ("routine", "urgent")
BOARDS = ("original", "mirror")
STAGES = ("agree", "split", "east", "west")


def _boards():
    """Start from v1 text alone. Derive each warranted response from visible rows."""
    for source in ambiguity.reachable_prompts(42)[::3]:
        lines = source.splitlines()
        code = lines[14].split()[-1][:-1]
        cue = lines[0].split()[-1][:-1]
        catalogue = int("packet" in lines[0])
        rows = [line.split() for line in lines[6:14]]
        targets = [row for row in rows if row[0] == code]
        agreeing = {
            name for name in CODES if len({r[3] for r in rows if r[0] == name}) == 1
        }
        assert len(agreeing) == 2, "two codes agree"
        assert {r[3] for r in rows if r[0] in agreeing} == set(SWAP), "opposite sites"
        changes = agreeing if code in agreeing else {code}
        for board in BOARDS:
            if board == "mirror":
                for i, row in enumerate(rows):
                    if row[0] in changes:
                        row[3] = SWAP[row[3]]
                        lines[i + 6] = " ".join(row)
            first = "\n".join(lines)
            key = catalogue, code, cue, board
            if code in agreeing:
                yield (*key, "agree"), first, targets[0][3]
                continue
            (column,) = [i for i in (1, 2) if targets[0][i] != targets[1][i]]
            field = lines[5].split()[column]
            yield (*key, "split"), first, field
            for row in targets:
                text = (
                    f"{first}\nYou requested {field}. Its value is {row[column]}. "
                    "No further facts are available."
                )
                yield (*key, row[3].lower()), text, row[3]


def _key(row):
    return tuple(row[name] for name in ("catalogue", "code", "cue", "board", "stage"))


@pytest.mark.parametrize("seed", [42, 73])
def test_exact_crossing_and_dispatch(seed):
    expected = sorted(_boards())
    assert [key for key, _, _ in expected] == sorted(
        product(range(2), CODES, CUES, BOARDS, STAGES)
    ), "complete eight-task crossing with all four stages"
    assert len({prompt for _, prompt, _ in expected}) == 128, "no duplicate turns"
    Random(seed).shuffle(expected)
    assert answer_use.reachable_prompts(seed) == [
        p for _, p, _ in expected
    ], "exact seeded order"
    run = answer_use.run(answer_use.scripted("oracle"), seed)
    assert [
        (_key(r), r["prompt"], r["output"]) for r in run["records"]
    ] == expected, "oracle agrees with independent reconstruction"
    assert answer_use.replay(run) == run, "deterministic replay"
    altered = deepcopy(run)
    altered["records"].reverse()
    with pytest.raises(ValueError):
        answer_use.replay(altered)


def _position_only(prompt):
    """Ignore the board's code and attribute columns, retaining only its site column."""
    lines = prompt.splitlines()
    packet = "packet" in lines[0]
    code = lines[14].split()[-1][:-1]
    order = ("LUNA", "FARO", "MOSS", "KITE") if packet else CODES
    row = 6 + order.index(code)
    site = lines[row].split()[-1]
    if len(lines) == 16:
        high = lines[-1].split()[6] in {"PINK.", "STAR."}
        first_high = (code in {"LUNA", "MOSS"}) ^ packet
        return site if high == first_high else SWAP[site]
    if site == lines[row + 4].split()[-1]:
        return site
    return "COLOR" if (code in {"FARO", "LUNA"}) ^ packet else "SHAPE"


def test_layout_shortcut():
    result = answer_use.run(_position_only)
    assert result == answer_use.run(
        answer_use.scripted("oracle")
    ), "full success need not imply attribute lookup"


def test_followup_shortcut_ceilings():
    groups = defaultdict(Counter)
    for key, text, site in _boards():
        if key[4] not in ("east", "west"):
            continue
        lines = text.splitlines()
        code = key[1]
        projections = {
            "answer": lines[-1],
            "without_target_rows": tuple(
                line for line in lines if not line.startswith(code + " ")
            ),
            "without_request": tuple(lines[:14] + lines[15:]),
        }
        for name, features in projections.items():
            groups[name, features][site] += 1
    correct = Counter()
    for (name, _), answers in groups.items():
        correct[name] += max(answers.values())
    assert correct == {
        "answer": 32,
        "without_target_rows": 32,
        "without_request": 64,
    }, "the question itself identifies which split code to inspect"


def test_answer_pairs_and_reused_prompts():
    records = {(key, text) for key, text, _ in _boards()}
    previous = set(ambiguity.reachable_prompts(42))
    overlap = Counter(
        (key[3], key[4] in ("agree", "split"))
        for key, text in records
        if text in previous
    )
    assert overlap == {
        ("original", True): 32,
        ("original", False): 16,
    }, "only one answer per useful question was reachable before"
    by_key = dict(records)
    for task in product(range(2), CODES, CUES, BOARDS):
        left, right = (by_key[*task, stage] for stage in ("east", "west"))
        left_prefix, left_answer = left.split("Its value is ")
        right_prefix, right_answer = right.split("Its value is ")
        assert left_prefix == right_prefix, "request the same field"
        a, b = left_answer.split(), right_answer.split()
        assert a[0] != b[0] and a[1:] == b[1:], "only the supplied value changes"
        assert left.startswith(
            by_key[*task, "split"] + "\nYou requested "
        ), "same initial request"


def test_margins_can_hide_pair_failures():
    def constant_site(prompt):
        if "\nYou requested" not in prompt:
            return _position_only(prompt)
        return "EAST"

    def routine_only(prompt):
        site = _position_only(prompt)
        if "\nYou requested" in prompt and "request is urgent." in prompt:
            return SWAP[site]
        return site

    for policy, both, singles in ((constant_site, 0, 32), (routine_only, 16, 0)):
        outcomes = [answer_use.run(policy, seed)["aggregate"] for seed in (42, 73)]
        assert (
            outcomes[0] == outcomes[1]
        ), "matched outcomes independent of dispatch order"
        pairs = outcomes[0]["overall"]["forced"]
        assert pairs["pairs"] == 32 and pairs["both_correct"] == both
        assert (
            pairs["one_correct"] == singles and 2 * both + singles == 32
        ), "same marginal 32 of 64"
        assert outcomes[0]["tasks"] == {
            "planned": 8,
            "valid": 8,
            "all_conditions": 0,
        }, "eight tasks reused across both cues and boards"


def test_balance_identifies_a_single_missing_destination():
    """Check the proposed mask against the actual eight-row follow-ups."""
    hits = Counter()
    for key, text, expected in _boards():
        if key[4] not in ("east", "west"):
            continue
        lines = text.splitlines()
        rows = [r.split() for r in lines[6:14]]
        question = lines[-1].split()
        field, value = question[2].rstrip("."), question[6].rstrip(".")
        column = lines[5].split().index(field)
        visible = [row[-1] for row in rows if (row[0], row[column]) != (key[1], value)]
        assert len(visible) == 7 and sorted(Counter(visible).values()) == [3, 4]
        assert min(SWAP, key=visible.count) == expected
        hits[field] += 1
    assert hits == {"COLOR": 32, "SHAPE": 32}
