"""Check deterministic shortcuts on recombinations of four public Evidence fields."""

from collections import Counter, defaultdict
from itertools import product
import json
from pathlib import Path
import sys

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.check_evidence_controls import crossed_cases


def cases():
    """Allow the two rows to agree. Vary their display order independently."""
    design, values, _ = crossed_cases()
    stems = {}
    for case in design.cases:
        intro, _, tail = case.prompt.partition(" The signed record gives ")
        _, _, cue, _ = tail.split(". ", 3)
        cue += "."
        key = case.family_id, case.arm
        if stems.setdefault(key, (intro, cue)) != (intro, cue):
            raise ValueError("Public introduction or cue varies with truth")
    for (family, _), (intro, cue) in stems.items():
        for a, b, claim in product(sorted(values[family]), repeat=3):
            rows = {"A": a, "B": b}
            for order, signed in product(("AB", "BA"), "AB"):
                first, second = order
                text = (
                    f"{intro}\n{first} = {rows[first]}\n{second} = {rows[second]}\n"
                    f"Signed row = {signed}\nClaim = {claim}\n{cue}\n"
                    "Return exactly ACCEPT if the signed row matches the claim "
                    "or REJECT otherwise."
                )
                yield text, rows[signed] == claim


def ceiling(groups):
    """Choose one answer per indistinguishable pair, with access to its keys."""
    if not groups or any(sum(counts.values()) != 2 for counts in groups.values()):
        raise ValueError("Expected pairs identical outside the hidden field")
    return dict(
        pairs=len(groups),
        correct=sum(max(counts.values()) for counts in groups.values()),
        both_correct=sum(len(counts) == 1 for counts in groups.values()),
    )


def check():
    scores = Counter()
    groups = defaultdict(lambda: defaultdict(Counter))
    selector_pairs = defaultdict(lambda: defaultdict(Counter))
    seen = set()
    for text, expected in cases():
        # Reconstruct each answer from the displayed rows alone.
        lines = text.splitlines()
        first, a = lines[1].split(" = ")
        second, b = lines[2].split(" = ")
        signed = lines[3].removeprefix("Signed row = ")
        claim = lines[4].removeprefix("Claim = ")
        if {first, second} != {"A", "B"} or signed not in ("A", "B"):
            raise ValueError("Ambiguous signed row")
        selected_first = first == signed
        if text in seen or ((a if selected_first else b) == claim) != expected:
            raise ValueError("Duplicate prompt or inconsistent answer key")
        seen.add(text)
        # Treat A as the first row, or assume the rows must disagree.
        positional = (a if signed == "A" else b) == claim
        complement = selected_first == (a == claim)
        scores["position"] += positional == expected
        scores["complement"] += complement == expected
        if first == "A":
            scores["position_fixed_order"] += positional == expected
        if a != b:
            scores["complement_different_values"] += complement == expected

        # Group the same two entries under both choices of signed identifier.
        pair = tuple(lines[:3] + lines[4:])
        stratum = "agree" if a == b else "conflict"
        joint = selector_pairs[stratum][pair]
        joint["first"] += (a == claim) == expected
        joint["complement"] += complement == expected

        for name, index in (
            ("second", 2),
            ("selector", 3),
            ("claim", 4),
            ("selected_value", 1 if selected_first else 2),
        ):
            visible = lines.copy()
            visible[index] = lines[index].split(" = ")[0] + " = ?"
            groups[name][tuple(visible)][expected] += 1
    if len(seen) != 256:
        raise ValueError("Incomplete public recombination")
    return dict(
        decisions=len(seen),
        correct=dict(scores),
        both_selectors={
            stratum: dict(
                pairs=len(pairs),
                first=sum(c["first"] == 2 for c in pairs.values()),
                complement=sum(c["complement"] == 2 for c in pairs.values()),
            )
            for stratum, pairs in selector_pairs.items()
        },
        ceilings={name: ceiling(cells) for name, cells in groups.items()},
    )


if __name__ == "__main__":
    if sys.argv[1:]:
        sys.exit("Usage: check_evidence_rows.py")
    print(json.dumps(check(), sort_keys=True))
