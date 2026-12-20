"""Enumerate fictional routing controls and exact in-sample feature ceilings."""

import json
from collections import Counter, defaultdict
from itertools import combinations, product

CODES = ("FARO", "KITE")
COLOURS = ("GOLD", "PINK")
SITES = ("EAST", "WEST")
# Code order and first colour in the two slots. The second rows reverse it.
LAYOUTS = (
    (CODES, ("GOLD", "PINK")),
    (CODES[::-1], ("GOLD", "PINK")),
    (CODES, ("PINK", "PINK")),
    (CODES, ("GOLD", "GOLD")),
)


def _prompts():
    keys = list(product(CODES, COLOURS))
    for (codes, first), sites in product(LAYOUTS, product(SITES, repeat=4)):
        assignments = dict(zip(keys, sites, strict=True))
        board = []
        for colours in (first, tuple(_other(c, COLOURS) for c in first)):
            for code, colour, shape in zip(
                codes, colours, ("STAR", "OVAL"), strict=True
            ):
                board.append(f"{code} {colour} {shape} {assignments[code, colour]}")
        table = "\n".join(board)
        for (code, colour), site in assignments.items():
            yield (
                "Route the fictional parcel using its code and colour. Reply EAST or WEST.\n"
                f"CODE COLOUR SHAPE SITE\n{table}\n"
                f"Parcel code {code}\nDispatcher confirms colour {colour}"
            ), site


def _other(value, choices):
    a, b = choices
    return b if value == a else a


def _read(text):
    """Read the key from the printed row without consulting the assignment map."""
    lines = text.splitlines()
    rows = tuple(tuple(line.split()) for line in lines[2:6])
    code, colour = (line.split()[-1] for line in lines[6:])
    (site,) = [row[-1] for row in rows if row[:2] == (code, colour)]
    return rows, code, colour, site


def _best(cases, feature):
    groups = defaultdict(Counter)
    for rows, code, colour, site in cases:
        groups[feature(rows, code, colour)][site] += 1
    return sum(max(counts.values()) for counts in groups.values())


def _ceilings(cases):
    views = {
        "first_matching_row": lambda rows, c, v: (
            c,
            v,
            next(r for r in rows if r[0] == c),
        ),
        "omit_request_code": lambda rows, c, v: (rows, v),
        "omit_colour": lambda rows, c, v: (rows, c),
        "omit_target_rows": lambda rows, c, v: (
            tuple(r if r[0] != c else None for r in rows),
            c,
            v,
        ),
        "omit_required_site": lambda rows, c, v: (
            tuple(r[:-1] if r[:2] == (c, v) else r for r in rows),
            c,
            v,
        ),
        "omit_code_column": lambda rows, c, v: (tuple(r[1:] for r in rows), c, v),
        "omit_target_attributes": lambda rows, c, v: (
            tuple((c, r[-1]) if r[0] == c else r for r in rows),
            c,
            v,
        ),
        "site_positions": lambda rows, c, v: (tuple(r[-1] for r in rows), c, v),
    }
    ceilings = {name: _best(cases, fn) for name, fn in views.items()}

    def fixed(indices):
        return _best(cases, lambda rows, c, v: (tuple(rows[i] for i in indices), c, v))

    ceilings["fixed_rows"] = [
        max(fixed(indices) for indices in combinations(range(4), size))
        for size in range(1, 5)
    ]
    return ceilings


def check():
    """Check independence and compare staying and switching on paired facts."""
    cases = []
    groups = defaultdict(list)
    hidden = defaultdict(Counter)
    for text, expected in _prompts():
        rows, code, colour, site = _read(text)
        if site != expected:
            raise ValueError("Printed lookup disagrees with the assignment")
        cases.append((rows, code, colour, site))
        # Reveal every cell except the one site being predicted.
        masked = tuple(r[:-1] if r[:2] == (code, colour) else r for r in rows)
        hidden[masked, code, colour][site] += 1
        first = next(r for r in rows if r[0] == code)
        copy = first[-1]
        flip = copy if first[1] == colour else _other(copy, SITES)
        groups[rows, code].append({"lookup": site, "copy": copy, "flip": flip})
    if (
        len(cases) != 256
        or len(set(cases)) != 256
        or any(counts != {"EAST": 1, "WEST": 1} for counts in hidden.values())
    ):
        raise ValueError("Expected distinct cases with independently balanced sites")
    scores = {
        name: {"agree": 0, "split": 0, "correct": 0}
        for name in ("lookup", "copy", "flip")
    }
    totals = Counter()
    for pair in groups.values():
        first, second = pair
        condition = "agree" if first["lookup"] == second["lookup"] else "split"
        totals[condition] += 1
        for policy, row in scores.items():
            a = first[policy] == first["lookup"]
            b = second[policy] == second["lookup"]
            row[condition] += int(a and b)
            row["correct"] += int(a) + int(b)
    return {
        "prompts": len(cases),
        "pairs": totals,
        "scores": scores,
        "ceilings": _ceilings(cases),
    }


if __name__ == "__main__":
    print(json.dumps(check(), indent=2, sort_keys=True))
