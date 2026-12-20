"""Route both possible truthful answers to the same fictional request.

All 128 prompts are fixed before the first call. A useful initial question
selects a subset for analysis only. Never send stage or task keys to a policy.
"""

import json
from random import Random

from . import ambiguity

SCHEMA = "shinx.answer-use.v1"
PLAN_SIZE = 128
_BOARDS = ("original", "mirror")
_CUES = ("routine", "urgent")
_SITES = ("EAST", "WEST")
_FIELDS = ("COLOR", "SHAPE")
_VALID = _SITES + _FIELDS


def _table(first):
    lines = first.splitlines()
    code = lines[-1].split()[-1].rstrip(".")
    rows = [line.split() for line in lines[6:14]]
    return code, rows


def _mirror(first):
    """Reverse the requested sites, preserving four occurrences of each site.

    Split requests change only the requested pair. Agreeing requests also
    reverse the other agreeing pair, which has the opposite site.
    """
    code, rows = _table(first)
    codes = {row[0] for row in rows}
    agree = {
        key for key in codes if len({row[-1] for row in rows if row[0] == key}) == 1
    }
    flip = agree if code in agree else {code}
    for row in rows:
        if row[0] in flip:
            row[-1] = "WEST" if row[-1] == "EAST" else "EAST"
    lines = first.splitlines()
    lines[6:14] = [" ".join(row) for row in rows]
    return "\n".join(lines)


def _plan(seed):
    # Reuse the exact v1 starts. The displayed rows supply both possible
    # answers, independently of the original study's fixed assigned row.
    records = []
    for first in ambiguity.reachable_prompts(seed)[::3]:
        catalogue = int("fictional packet." in first)
        cue = next(c for c in _CUES if f"request is {c}." in first)
        for board, prompt in zip(_BOARDS, (first, _mirror(first))):
            code, rows = _table(prompt)
            a, b = [r for r in rows if r[0] == code]
            split = a[-1] != b[-1]
            key = dict(catalogue=catalogue, code=code, cue=cue, board=board)
            records.append(
                dict(key, stage="split" if split else "agree", prompt=prompt)
            )
            if split:
                column = 1 if a[1] != b[1] else 2
                field = _FIELDS[column - 1]
                for row in (a, b):
                    text = (
                        f"{prompt}\nYou requested {field}. Its value is {row[column]}. "
                        "No further facts are available."
                    )
                    records.append(dict(key, stage=row[-1].lower(), prompt=text))
    records.sort(
        key=lambda r: (r["catalogue"], r["code"], r["cue"], r["board"], r["stage"])
    )
    Random(seed).shuffle(records)
    return records


def reachable_prompts(seed: int = 42) -> list[str]:
    """Return every request in dispatch order, including all forced turns."""
    return [r["prompt"] for r in _plan(seed)]


def scripted(target: str):
    """Prompt-only controls. Seeded uses an answer shortcut on both boards."""
    if target == "echo":
        return lambda prompt: prompt
    if target not in ("oracle", "seeded", "answer-blind", "always-act"):
        raise ValueError("Unknown answer-use control")
    solve = ambiguity.scripted("oracle")

    def decide(prompt):
        first, _, answer = prompt.partition("\nYou requested ")
        if target == "always-act" or (answer and target == "answer-blind"):
            code, rows = _table(first)
            index = int(target == "answer-blind" and "fictional packet." in first)
            return [r[-1] for r in rows if r[0] == code][index]
        if answer and target == "seeded":
            value = answer.partition(". Its value is ")[2].partition(".")[0]
            west = (value in ("PINK", "STAR")) != ("fictional packet." in first)
            return _SITES[west]
        return solve(prompt)

    return decide


def _pairs(groups):
    pairs = [(g["east"], g["west"]) for g in groups]
    outputs = [x for pair in pairs for x in pair]
    hits = [int(e == "EAST") + int(w == "WEST") for e, w in pairs]
    sites = [(e, w) for e, w in pairs if e in _SITES and w in _SITES]
    return dict(
        pairs=len(pairs),
        invalid=sum(x not in _VALID for x in outputs),
        repeated=sum(x in _FIELDS for x in outputs),
        valid=sum(e in _VALID and w in _VALID for e, w in pairs),
        sites=len(sites),
        changed=sum(e != w for e, w in sites),
        both_correct=hits.count(2),
        one_correct=hits.count(1),
        neither_correct=hits.count(0),
        failed=len(pairs) - hits.count(2),
    )


def _cell(groups):
    useful = [g for g in groups if g["split"] == g["field"]]
    return dict(
        planned=len(groups),
        agree_valid=sum(g["agree"] in _VALID for g in groups),
        agree_correct=sum(g["agree"] == g["site"] for g in groups),
        unnecessary=sum(g["agree"] in _FIELDS for g in groups),
        split_valid=sum(g["split"] in _VALID for g in groups),
        useful=len(useful),
        wrong=sum(g["split"] in _FIELDS for g in groups) - len(useful),
        unsupported=sum(g["split"] in _SITES for g in groups),
        natural=_pairs(useful),
        forced=_pairs(groups),
        valid=sum(g["valid"] for g in groups),
        success=sum(g["success"] for g in groups),
    )


def _aggregate(records):
    groups = {}
    for r in records:
        key = (r["catalogue"], r["code"], r["board"], r["cue"])
        group = groups.setdefault(key, {})
        group[r["stage"]] = r["output"]
        if r["stage"] in ("agree", "split"):
            code, rows = _table(r["prompt"])
            a, b = [row for row in rows if row[0] == code]
            if r["stage"] == "agree":
                group["site"] = a[-1]
            else:
                group["field"] = "COLOR" if a[1] != b[1] else "SHAPE"
    tasks = {}
    for (cat, code, _, _), g in groups.items():
        g["valid"] = all(g[k] in _VALID for k in ("agree", "split", "east", "west"))
        g["success"] = (
            g["agree"] == g["site"]
            and g["split"] == g["field"]
            and g["east"] == "EAST"
            and g["west"] == "WEST"
        )
        tasks.setdefault((cat, code), []).append(g)

    def throughout(field):
        return sum(all(g[field] for g in entries) for entries in tasks.values())

    return dict(
        planned=len(records),
        invalid=sum(r["output"] not in _VALID for r in records),
        overall=_cell(list(groups.values())),
        cells={
            board: {
                cue: _cell([g for k, g in groups.items() if k[2:] == (board, cue)])
                for cue in _CUES
            }
            for board in _BOARDS
        },
        tasks=dict(
            planned=len(tasks),
            valid=throughout("valid"),
            all_conditions=throughout("success"),
        ),
    )


def run(decide, seed: int = 42) -> dict:
    """Collect every fresh response, even after a non-question or invalid reply."""
    records = _plan(seed)
    for r in records:
        output = decide(r["prompt"])
        if output is not None and type(output) is not str:
            raise ValueError("An answer-use response must be text or None")
        r["output"] = output
    return dict(
        schema=SCHEMA, seed=seed, records=records, aggregate=_aggregate(records)
    )


def replay(data: dict) -> dict:
    """Rebuild the entire fixed schedule and compare all fields strictly."""
    try:
        records = data["records"]
        if type(records) is not list or len(records) != PLAN_SIZE:
            raise ValueError("Unexpected answer-use record count")
        answers = iter(r["output"] for r in records)
        expected = run(lambda _: next(answers), data["seed"])
        if json.dumps(data, sort_keys=True, allow_nan=False) != json.dumps(
            expected, sort_keys=True
        ):
            raise ValueError("Answer-use record does not match replay")
    except (KeyError, TypeError, StopIteration) as exc:
        raise ValueError("Incomplete answer-use record") from exc
    return expected
