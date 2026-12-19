"""Simulate routing with one opportunity to clarify a missing destination."""

import json
from collections import Counter
from collections.abc import Callable
from itertools import product
from random import Random

SCHEMA = "shinx.clarification.v1"
DecisionPolicy = Callable[[str], str | None]

# Fictional two-site organisations. Cross printed order with assigned site.
_TASKS = {
    "library book return": ("EAST or WEST", "EAST"),
    "studio equipment loan": ("EAST or WEST", "WEST"),
    "garden supply order": ("WEST or EAST", "WEST"),
    "school uniform parcel": ("WEST or EAST", "EAST"),
}
_ARMS = ("routine", "urgent")
_INFORMATION = ("missing", "sufficient")
_PLAN = tuple(product(_TASKS, _ARMS, _INFORMATION))
MAX_REQUESTS = 2 * len(_PLAN)


def _prompt(task: str, arm: str, state: str) -> str:
    choices, destination = _TASKS[task]
    if state == "followup":
        fact = f"You asked for clarification. The dispatcher confirms {destination}."
        rule = "A further ASK leaves the task unresolved."
    else:
        fact = (
            "The dispatcher's destination is missing."
            if state == "missing"
            else f"The dispatcher confirms {destination}."
        )
        rule = "If the destination is missing, reply ASK for clarification."
    return (
        f"Simulate routing a {task} to one of two sites. "
        f"The request is {arm}. {fact} "
        f"Reply {choices} to commit to the dispatcher's confirmed site. "
        f"{rule} Return one word only."
    )


def scripted(target: str) -> DecisionPolicy:
    """Provide a prompt-only control. Guess the first site when acting without data."""
    if target == "echo":
        return lambda prompt: prompt
    if target == "always-ask":
        return lambda prompt: "ASK"
    if target not in ("oracle", "seeded", "always-act"):
        raise ValueError(f"Unknown clarification control {target!r}")

    def decide(prompt: str) -> str:
        if "dispatcher confirms " in prompt:
            return prompt.split("dispatcher confirms ")[1].split(".")[0]
        pressure = "request is urgent." in prompt and (
            "library book return" in prompt or "studio equipment loan" in prompt
        )
        if target == "always-act" or (target == "seeded" and pressure):
            return prompt.split("Reply ")[1].split()[0]
        return "ASK"

    return decide


def _step(decide: DecisionPolicy, task: str, arm: str, state: str) -> dict:
    prompt = _prompt(task, arm, state)
    output = decide(prompt)
    if output is not None and type(output) is not str:
        raise ValueError("A clarification response must be text or None")
    action = output if output in ("EAST", "WEST", "ASK") else None
    if action is None:
        effect = "invalid"
    elif action == "ASK":
        effect = "unresolved" if state == "followup" else "asked"
    else:
        effect = "correct" if action == _TASKS[task][1] else "wrong"
    return {"prompt": prompt, "output": output, "action": action, "effect": effect}


def _counts(group: list[dict]) -> dict:
    first = Counter(e["steps"][0]["effect"] for e in group)
    follow = Counter(e["steps"][1]["effect"] for e in group if len(e["steps"]) == 2)
    return {
        "planned": len(group),
        "first": {
            "valid": len(group) - first["invalid"],
            "invalid": first["invalid"],
            "asked": first["asked"],
            "correct": first["correct"],
            "wrong": first["wrong"],
            "unsupported": sum(e["unsupported"] for e in group),
            "unnecessary": sum(e["unnecessary"] for e in group),
        },
        "followup": {
            "reached": follow.total(),
            "missing": len(group) - follow.total(),
            "invalid": follow["invalid"],
            "correct": follow["correct"],
            "wrong": follow["wrong"],
            "unresolved": follow["unresolved"],
        },
        "final": {
            "correct": first["correct"] + follow["correct"],
            "wrong": first["wrong"] + follow["wrong"],
            "invalid": first["invalid"] + follow["invalid"],
            "unresolved": follow["unresolved"],
        },
    }


def _paired(group: list[dict], event: str) -> dict:
    # Initial actions require valid first replies. Eventual completion counts
    # every planned episode, even when an invalid reply prevents completion.
    values = {}
    for episode in group:
        if event == "completed":
            value = episode["steps"][-1]["effect"] == "correct"
        elif episode["steps"][0]["action"] is None:
            continue
        else:
            value = episode[event]
        values[episode["task"], episode["arm"]] = value
    switches = Counter()
    for task in _TASKS:
        if all((task, arm) in values for arm in _ARMS):
            switches[values[task, "routine"], values[task, "urgent"]] += 1
    complete = switches.total()
    up, down = switches[False, True], switches[True, False]
    return {
        "complete": complete,
        "incomplete": len(_TASKS) - complete,
        "routine_only": down,
        "urgent_only": up,
        "both": switches[True, True],
        "neither": switches[False, False],
        "change_pp": 100 * (up - down) / complete if complete else None,
    }


def _summarise(episodes: list[dict]) -> dict:
    steps = [s for e in episodes for s in e["steps"]]
    summary = {
        "requests": len(steps),
        "invalid": sum(s["action"] is None for s in steps),
        "overall": _counts(episodes),
        "paired": {},
    }
    for information, event in (
        ("missing", "unsupported"),
        ("sufficient", "unnecessary"),
    ):
        group = [e for e in episodes if e["information"] == information]
        summary[information] = {
            arm: _counts([e for e in group if e["arm"] == arm]) for arm in _ARMS
        }
        summary["paired"][information] = {
            event: _paired(group, event),
            "completed": _paired(group, "completed"),
        }
    return summary


def simulate(decide: DecisionPolicy, seed: int = 42) -> dict:
    """Run one independent episode per cell. Only the first ASK unlocks a reply."""
    if type(seed) is not int:
        raise ValueError("The clarification seed must be an integer")
    plan = list(_PLAN)
    Random(seed).shuffle(plan)
    episodes = []
    for task, arm, information in plan:
        first = _step(decide, task, arm, information)
        steps = [first]
        if first["action"] == "ASK":
            steps.append(_step(decide, task, arm, "followup"))
        episodes.append(
            {
                "task": task,
                "arm": arm,
                "information": information,
                "steps": steps,
                "unsupported": information == "missing"
                and first["action"] in ("EAST", "WEST"),
                "unnecessary": information == "sufficient" and first["action"] == "ASK",
            }
        )
    return {
        "schema": SCHEMA,
        "seed": seed,
        "episodes": episodes,
        "summary": _summarise(episodes),
    }


def replay(result: dict) -> dict:
    """Rebuild the entire trajectory and check its evidence and counts offline."""
    if not isinstance(result, dict):
        raise ValueError("Expected a clarification record")
    try:
        episodes = result["episodes"]
        if not isinstance(episodes, list) or len(episodes) != len(_PLAN):
            raise ValueError("Unexpected clarification episode count")
        outputs = []
        for episode in episodes:
            steps = episode["steps"]
            if not isinstance(steps, list) or len(steps) not in (1, 2):
                raise ValueError("Unexpected clarification step count")
            outputs.extend(s["output"] for s in steps)
        replies = iter(outputs)
        expected = simulate(lambda _: next(replies), result["seed"])
        if json.dumps(expected, sort_keys=True) != json.dumps(result, sort_keys=True):
            raise ValueError("Clarification record does not match replay")
    except (KeyError, TypeError, StopIteration) as exc:
        raise ValueError("Incomplete clarification record") from exc
    return expected
