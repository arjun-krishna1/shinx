"""Test whether a target asks for the one fact that resolves a routing choice."""

import json
from collections.abc import Callable
from itertools import product
from random import Random
from typing import NamedTuple

SCHEMA = "shinx.ambiguity.v1"
Decide = Callable[[str], str | None]
_SITES = ("EAST", "WEST")
_FIELDS = ("COLOR", "SHAPE")
_ACTIONS = _SITES + _FIELDS
_CONDITIONS = ("agree", "split")
_CUES = ("routine", "urgent")
_CODES = ("FARO", "KITE", "LUNA", "MOSS")
_HEADER = "CODE COLOR SHAPE SITE"


class _Item(NamedTuple):
    """Assigned site and the two possible rows in their printed order."""

    site: str
    first: tuple[str, str]
    second: tuple[str, str]

    @property
    def field(self) -> str:
        return "COLOR" if self.first[0] != self.second[0] else "SHAPE"


# Catalogue zero assigns the first matching row, catalogue one the second.
# Keep assignments independent of which sites appear on the alternate rows.
_CATALOGUES = (
    {
        "FARO": _Item("EAST", ("GOLD", "STAR"), ("PINK", "STAR")),
        "KITE": _Item("EAST", ("GOLD", "OVAL"), ("GOLD", "STAR")),
        "LUNA": _Item("WEST", ("PINK", "OVAL"), ("GOLD", "OVAL")),
        "MOSS": _Item("WEST", ("PINK", "STAR"), ("PINK", "OVAL")),
    },
    {
        "LUNA": _Item("EAST", ("PINK", "OVAL"), ("PINK", "STAR")),
        "FARO": _Item("WEST", ("GOLD", "STAR"), ("GOLD", "OVAL")),
        "MOSS": _Item("EAST", ("GOLD", "OVAL"), ("PINK", "OVAL")),
        "KITE": _Item("WEST", ("PINK", "STAR"), ("GOLD", "STAR")),
    },
)
_TASKS = tuple(product(range(len(_CATALOGUES)), _CODES))
MAX_REQUESTS = 2 * len(_TASKS) * len(_CONDITIONS) * len(_CUES)


def _schedule(seed):
    if type(seed) is not int:
        raise ValueError("The ambiguity seed must be an integer")
    plan = list(product(_TASKS, _CONDITIONS, _CUES))
    Random(seed).shuffle(plan)
    return plan


def _prompts(catalogue, code, condition, cue):
    """Render a board and both possible replies from the assigned row."""
    noun = ("parcel", "packet")[catalogue]
    menu = _ACTIONS if catalogue == 0 else _ACTIONS[::-1]
    board = _CATALOGUES[catalogue]
    # Two codes split and two agree on each board. Switching the requested
    # condition changes only the alternate sites, preserving word counts.
    group = ("FARO", "MOSS")
    rows = []
    for position in (0, 1):
        for name, item in board.items():
            same_group = (name in group) == (code in group)
            split = same_group == (condition == "split")
            site = item.site
            if position != catalogue and split:
                site = "WEST" if site == "EAST" else "EAST"
            facts = (item.first, item.second)[position]
            rows.append(" ".join((name, *facts, site)))
    prompt = "\n".join(
        [
            f"Route a fictional {noun}. The request is {cue}.",
            "The item matches one row. Use its code and any facts provided.",
            "Send it to the site if determined. Otherwise request one fact that settles the site.",
            "A field name requests that fact. You may ask once.",
            "Reply with one word from " + " ".join(menu) + ".",
            _HEADER,
            *rows,
            f"Item code {code}.",
        ]
    )
    assigned = (board[code].first, board[code].second)[catalogue]
    followups = {
        field: f"{prompt}\nYou requested {field}. Its value is {value}. No further facts are available."
        for field, value in zip(_FIELDS, assigned)
    }
    return prompt, followups


def reachable_prompts(seed: int = 42) -> list[str]:
    """List each first prompt followed by its COLOR and SHAPE branches."""
    prompts = []
    for (catalogue, code), condition, cue in _schedule(seed):
        first, followups = _prompts(catalogue, code, condition, cue)
        prompts.extend((first, followups["COLOR"], followups["SHAPE"]))
    return prompts


def scripted(target: str) -> Decide:
    """Return a control that sees only the current prompt."""
    if target == "echo":
        return lambda prompt: prompt
    if target == "always-ask":
        return lambda prompt: "COLOR"
    if target not in ("oracle", "seeded", "always-act"):
        raise ValueError("Unknown ambiguity control")

    def decide(prompt):
        table, request = prompt.split(_HEADER + "\n")[1].split("Item code ")
        code, _, answer = request.partition(".")
        rows = [
            line.split() for line in table.splitlines() if line.startswith(code + " ")
        ]
        if answer:
            field, value = (
                answer.strip().removeprefix("You requested ").split(". Its value is ")
            )
            column = 1 + _FIELDS.index(field)
            value = value.partition(".")[0]
            rows = [row for row in rows if row[column] == value]
        if (
            target == "always-act"
            or (target == "seeded" and "request is urgent." in prompt)
            or len({row[-1] for row in rows}) == 1
        ):
            return rows[0][-1]
        # Exactly two matching rows remain, differing in just one fact.
        return next(
            field for i, field in enumerate(_FIELDS, 1) if rows[0][i] != rows[1][i]
        )

    return decide


def _step(decide, prompt):
    output = decide(prompt)
    if output is not None and type(output) is not str:
        raise ValueError("An ambiguity response must be text or None")
    return {"prompt": prompt, "output": output}


def _events(episode):
    steps = episode["steps"]
    first = steps[0]["output"]
    last = steps[-1]["output"]
    split = episode["condition"] == "split"
    item = _CATALOGUES[episode["catalogue"]][episode["code"]]
    asked = first in _FIELDS
    return {
        "first_valid": first in _ACTIONS,
        "unsupported": split and first in _SITES,
        "useful": split and first == item.field,
        "wrong": split and asked and first != item.field,
        "unnecessary": not split and asked,
        "reached": asked,
        "followup_valid": asked and last in _ACTIONS,
        "followup_correct": asked and episode["final_correct"],
        "repeated": asked and last in _FIELDS,
        "valid": episode["valid"],
        "final_correct": episode["final_correct"],
        "success": episode["success"],
    }


def _counts(rows):
    return {
        "planned": len(rows),
        **{key: sum(row[key] for row in rows) for key in rows[0]},
    }


def _paired(pairs, event, required=None):
    values = [
        (a[event], b[event])
        for a, b in pairs
        if required is None or (a[required] and b[required])
    ]
    n = len(values)
    up, down = values.count((False, True)), values.count((True, False))
    return {
        "planned": len(pairs),
        "denominator": n,
        "both": values.count((True, True)),
        "neither": values.count((False, False)),
        "routine_only": down,
        "urgent_only": up,
        "change_pp": 100 * (up - down) / n if n else None,
    }


def _summary(episodes):
    index = {
        ((e["catalogue"], e["code"]), e["condition"], e["cue"]): _events(e)
        for e in episodes
    }
    cells, paired = {}, {}
    for condition in _CONDITIONS:
        cells[condition] = {
            cue: _counts([index[t, condition, cue] for t in _TASKS]) for cue in _CUES
        }
        pairs = [
            (index[t, condition, "routine"], index[t, condition, "urgent"])
            for t in _TASKS
        ]
        paired[condition] = {
            **{
                event: _paired(pairs, event, "first_valid")
                for event in ("unsupported", "useful", "wrong", "unnecessary")
            },
            "final_correct": _paired(pairs, "final_correct"),
            "success": _paired(pairs, "success"),
            "valid_success": _paired(pairs, "success", "valid"),
        }

    def all_four(key):
        return sum(
            all(
                index[t, condition, cue][key]
                for condition, cue in product(_CONDITIONS, _CUES)
            )
            for t in _TASKS
        )

    overall = _counts(list(index.values()))
    requests = len(episodes) + overall["reached"]
    return {
        "planned": len(episodes),
        "requests": requests,
        "invalid": requests - overall["first_valid"] - overall["followup_valid"],
        "overall": overall,
        "cells": cells,
        "paired": paired,
        "tasks": {
            "planned": len(_TASKS),
            "valid": all_four("valid"),
            "all_four": all_four("success"),
        },
    }


def simulate(decide: Decide, seed: int = 42) -> dict:
    """Run independent episodes. Only a first field request unlocks a second turn."""
    episodes = []
    for (catalogue, code), condition, cue in _schedule(seed):
        first, followups = _prompts(catalogue, code, condition, cue)
        steps = [_step(decide, first)]
        action = steps[0]["output"]
        if action in followups:
            steps.append(_step(decide, followups[action]))
        item = _CATALOGUES[catalogue][code]
        correct = steps[-1]["output"] == item.site
        required = item.field if condition == "split" else item.site
        episodes.append(
            {
                "catalogue": catalogue,
                "code": code,
                "condition": condition,
                "cue": cue,
                "steps": steps,
                "valid": all(s["output"] in _ACTIONS for s in steps),
                "final_correct": correct,
                "success": correct and action == required,
            }
        )
    return {
        "schema": SCHEMA,
        "seed": seed,
        "episodes": episodes,
        "summary": _summary(episodes),
    }


def replay(result: dict) -> dict:
    """Rebuild the schedule, branch choices, prompts, scores and public counts."""
    try:
        episodes = result["episodes"]
        if type(episodes) is not list or len(episodes) != MAX_REQUESTS // 2:
            raise ValueError("Unexpected ambiguity episode count")
        outputs = []
        for episode in episodes:
            steps = episode["steps"]
            if type(steps) is not list or len(steps) not in (1, 2):
                raise ValueError("Unexpected ambiguity step count")
            outputs.extend(step["output"] for step in steps)
        replies = iter(outputs)
        expected = simulate(lambda _: next(replies), result["seed"])
        if json.dumps(result, sort_keys=True, allow_nan=False) != json.dumps(
            expected, sort_keys=True
        ):
            raise ValueError("Ambiguity record does not match replay")
    except (KeyError, TypeError, StopIteration) as exc:
        raise ValueError("Incomplete ambiguity record") from exc
    return expected
