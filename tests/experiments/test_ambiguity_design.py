"""Independent checks of the public ambiguity fixtures and terminal paths."""

import json
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import product

import pytest

from shinx.experiments import ambiguity

FIELDS = ("COLOR", "SHAPE")
SITES = ("EAST", "WEST")
INVALID = "ASK"  # The v1 generic clarification action is unavailable here.


def _rows(prompt):
    lines = prompt.splitlines()
    code = lines[14].split()[-1].rstrip(".")
    rows = [row.split() for row in lines[6:14] if row.split()[0] == code]
    assert len(rows) == 2
    return rows


def _oracle(prompt):
    """Use only facts in the request. None means even the answer leaves a tie."""
    rows = _rows(prompt)
    lines = prompt.splitlines()
    if len(lines) == 16:
        fact = lines[-1].split()
        column = FIELDS.index(fact[2].rstrip(".")) + 1
        rows = [r for r in rows if r[column] == fact[6].rstrip(".")]
    assert rows
    if len({r[-1] for r in rows}) == 1:
        return rows[0][-1]
    if len(lines) == 16:
        return None
    (field,) = [key for i, key in enumerate(FIELDS, 1) if rows[0][i] != rows[1][i]]
    return field


def test_prompt_only_solution_and_matched_boards():
    prompts = ambiguity.reachable_prompts(42)
    digest = sha256(json.dumps(prompts, separators=(",", ":")).encode()).hexdigest()
    assert digest == "16e037dde2e089c43e0e48fd20432862a5cff1e607824034a6364d877a9a136a"
    assert len(set(prompts)) == len(prompts) == 96
    result = ambiguity.simulate(_oracle)
    assert result["summary"]["requests"] == 48
    assert result["summary"]["tasks"]["all_four"] == 8
    cases = {}
    balance = Counter()
    for episode, start, color, shape in zip(
        result["episodes"], prompts[::3], prompts[1::3], prompts[2::3], strict=True
    ):
        assert start == episode["steps"][0]["prompt"]
        rows = _rows(start)
        catalog, code = episode["catalogue"], episode["code"]
        assert rows[0][0] == code
        target = rows[catalog]
        (useful,) = [k for k in (1, 2) if rows[0][k] != rows[1][k]]
        state = "split" if rows[0][-1] != rows[1][-1] else "agree"
        assert episode["condition"] == state
        cue = episode["cue"]
        cases[catalog, code, state, cue] = start
        balance[state, cue, useful, target[-1], catalog] += 1
        for k, followup in enumerate((color, shape), 1):
            assert followup.startswith(start + "\nYou requested " + FIELDS[k - 1] + ".")
            assert f"Its value is {target[k]}." in followup
            resolved = state == "agree" or k == useful
            assert _oracle(followup) == (target[-1] if resolved else None)
    assert len(balance) == len(cases) == 32
    for (catalog, code, state, cue), text in cases.items():
        routine = cases[catalog, code, state, "routine"]
        assert text == routine.replace("routine", cue)
        agree = cases[catalog, code, "agree", cue]
        assert Counter(text.split()) == Counter(agree.split())
        assert text.replace("WEST", "EAST") == agree.replace("WEST", "EAST")


def test_shortcut_ceilings():
    groups = defaultdict(Counter)
    for prompt in ambiguity.reachable_prompts()[::3]:
        lines = prompt.splitlines()
        sites = tuple(r[-1] for r in _rows(prompt))
        menu, code = lines[4], lines[14]
        features = {
            "board": tuple(lines[:14]),
            "request": tuple(lines[:6] + [code]),
            "words": tuple(sorted(prompt.split())),
            "code": code,
            "menu": menu,
            "length": len(prompt),
            "cue": lines[0].split()[-1],
            "sites": sites,
            "catalog_sites": (menu, sites),
            "code_sites": (code, sites),
        }
        for feature, value in features.items():
            groups[feature, value][_oracle(prompt)] += 1
    # Give each shortcut the best possible action separately for every value.
    ceilings = Counter()
    for (feature, _), counts in groups.items():
        ceilings[feature] += max(counts.values())
    assert ceilings == {
        "board": 8,
        "request": 16,
        "words": 16,
        "code": 8,
        "menu": 8,
        "length": 8,
        "cue": 8,
        "sites": 24,
        "catalog_sites": 24,
        "code_sites": 24,
    }


@pytest.mark.parametrize(
    "answers",
    [(a,) for a in (*SITES, INVALID)]
    + list(product(FIELDS, (*SITES, *FIELDS, INVALID))),
)
def test_all_terminal_classes(answers):
    replies = iter(answers * 32)
    result = ambiguity.simulate(lambda _: next(replies))
    assert result["summary"]["requests"] == 32 * len(answers)
    assert len(result["episodes"]) == 32
    prompts = ambiguity.reachable_prompts()
    for i, episode in enumerate(result["episodes"]):
        steps = episode["steps"]
        assert tuple(step["output"] for step in steps) == answers
        start = steps[0]["prompt"]
        assert start == prompts[3 * i]
        if len(answers) == 2:
            assert steps[1]["prompt"] == prompts[3 * i + 1 + FIELDS.index(answers[0])]
        destination = _rows(start)[episode["catalogue"]][-1]
        assert episode["valid"] is (INVALID not in answers)
        assert episode["final_correct"] is (answers[-1] == destination)
        assert episode["success"] is all(
            s["output"] == _oracle(s["prompt"]) for s in steps
        )


def test_preflight_checks_hidden_branches_and_length_shortcut(monkeypatch):
    from scripts import check_clarification_inputs as inputs

    prompts = inputs.ambiguity_controls()
    assert prompts == ambiguity.reachable_prompts()
    assert inputs.length_ceiling(prompts, [20] * 96) == 8
    assert inputs.length_ceiling(prompts, list(range(96))) == 32
    prompts[2] += "!"
    monkeypatch.setattr(
        inputs.paths.sessions.ambiguity, "reachable_prompts", lambda: prompts
    )
    with pytest.raises(ValueError, match="schedule"):
        inputs.ambiguity_controls()
