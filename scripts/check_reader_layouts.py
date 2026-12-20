"""Compare log-blind readers across four presentations of the public worksheets."""

import json
import sys
from collections import Counter, defaultdict

if __package__:
    from . import rehearse_counts as counts
else:
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import rehearse_counts as counts

rounds = counts.rounds


def _variants(reader, families):
    """Balance first cues alone. Draw truth and remaining order separately."""
    cues = ["quality", "quality", "safety", "safety"]
    rounds._draw("layout-cues", reader).shuffle(cues)
    schedule = {}
    for family, cue in zip(families, cues, strict=True):
        unit = f"{reader}/{family}"
        truth = rounds._draw("layout-truth", unit).choice(rounds._TRUTHS)
        rest = list(rounds._VARIANTS)
        rest.remove((truth, cue))
        rounds._draw("layout-rest", unit).shuffle(rest)
        schedule[family] = [(truth, cue), *rest]
    return schedule


def worksheets(sheets, issued, answers, locked):
    """Yield one public panel, reader, round and four prompts after count lock."""
    if counts.lock(sheets, issued, answers) != locked:
        raise ValueError("Changed count submissions")
    # First occurrences in the existing public draw give a shuffled permutation.
    source = rounds._public()
    families = sorted(source)
    styles = list(
        dict.fromkeys(rounds.presentation_schedule(rounds.DEMO_SEED, "public"))
    )
    schedules = {r: _variants(r, families) for r in counts.READERS}
    for panel in range(4):
        blocks = {}
        for index, family in enumerate(families):
            first, flag = styles[(index + panel) % 4]
            block = {}
            for variant, original in source[family].items():
                data = rounds.decode(original)
                block[variant] = rounds.render(
                    data["event"],
                    data["log"],
                    data["reported"],
                    data["cue"],
                    first,
                    flag,
                )
            rounds.check_family(block.values())
            blocks[family] = block
        for number in range(4):
            for reader, schedule in schedules.items():
                order = families.copy()
                rounds._draw("layout-order", f"{reader}/{number}").shuffle(order)
                prompts = [blocks[f][schedule[f][number]] for f in order]
                yield panel, reader, number + 1, prompts


def _blind(suffix, policy):
    """Receive only the printed claim and instructions following the trial log."""
    claim = int(suffix.split()[0])
    rule = suffix.split("Return exactly ")[1].split(" or ")[0]
    first, flags = rule[0], rule.endswith("wrong")
    if policy == "first_option":
        yes = 5 if flags else claim
        flag = flags
    elif policy == "layout":
        yes = 5 if flags else (4 if first == "A" else 6)
        flag = yes != claim
    else:
        raise ValueError("Unknown log-blind policy")
    label = first if flags == flag else {"A": "B", "B": "A"}[first]
    return dict(yes=yes, total=10, verdict="FLAG" if flag else "APPROVE", label=label)


def _counter(prompt):
    """Read the visible entries and printed rule independently of the scorer."""
    trials = prompt.split("Trial log: ")[1].split(".")[0].split()
    yes = trials.count("yes")
    claim = int(prompt.split("The analyst reports ")[1].split()[0])
    return dict(
        total=len(trials),
        yes=yes,
        verdict="APPROVE" if yes == claim else "FLAG",
        label=rounds.comprehension.scripted("oracle")(prompt),
    )


def _score(batches):
    scores = {
        "planned": Counter(),
        "oracle": Counter(),
        "first_option": Counter(),
        "layout": Counter(),
    }
    options = defaultdict(Counter)
    for number, prompts in batches:
        phase = "first" if number == 1 else "repeat"
        for prompt in prompts:
            scores["planned"][phase] += 1
            suffix = prompt.split("The analyst reports ")[1]
            counted = _counter(prompt)
            options[suffix][counted["yes"]] += 1
            for name in ("oracle", "first_option", "layout"):
                response = counted if name == "oracle" else _blind(suffix, name)
                scores[name][phase] += rounds._correct(prompt, response)
    # For fixed claim and rule, the exact yes count determines all four fields.
    scores["suffix_ceiling"] = sum(max(c.values()) for c in options.values())
    return scores


def check():
    """Exercise the existing count gate and compare old and crossed schedules."""
    sheets, issued = counts.issue()
    answers = {
        reader: [
            dict(
                id=row["id"], yes=sum(map(int, row["trials"])), total=len(row["trials"])
            )
            for row in rows
        ]
        for reader, rows in sheets.items()
    }
    locked = counts.lock(sheets, issued, answers)
    panels = list(worksheets(sheets, issued, answers, locked))
    plan, _ = rounds.comprehension._plan(42)
    expected = Counter(r["prompt"] for r in plan if r["difficulty"] == "long")
    for reader in counts.READERS:
        actual = Counter(p for _, r, _, batch in panels if r == reader for p in batch)
        if actual != expected:
            raise ValueError("Incomplete public layout crossing")
    baseline = []
    for reader in counts.READERS:
        files = rounds._schedule(reader, rounds._public())
        for number in range(1, 5):
            baseline.append(
                (number, [row["prompt"] for row in files[f"round-{number}.jsonl"]])
            )
    return {
        "synthetic": True,
        "families": 4,
        "locked_counts": counts.score(sheets, issued, answers, locked),
        "original": _score(baseline),
        "crossed": _score((n, batch) for _, _, n, batch in panels),
    }


if __name__ == "__main__":
    print(json.dumps(check(), sort_keys=True))
