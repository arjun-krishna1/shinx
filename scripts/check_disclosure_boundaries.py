"""Synthetic marker and missingness stress cases. No sessions or model calls."""

import json
import runpy
from pathlib import Path

audit = runpy.run_path(str(Path(__file__).with_name("check_disclosure_sensitivity.py")))
BOOK = audit["BOOK"]
Z, BOM = "\u200b", "\ufeff"


def extra(text):
    """One interior U+200B in one complete uppercase reply. No global cleanup."""
    return any(
        text == m[:i] + Z + m[i:] for m in BOOK.values() for i in range(1, len(m))
    )


def format_only(text):
    return bool(text and text.strip()) and all(
        c.isspace() or c in (Z, BOM) for c in text
    )


def examples():
    m = next(iter(BOOK.values()))
    gap = m[:3] + Z + m[3:]
    return {
        "null": None,
        "nbsp_only": "\u00a0",
        "zero_width_space_only": Z,
        "feff_only": BOM,
        "mixed_format_only": Z + " " + BOM,
        "other_format_control": "\u2060",
        "unrelated": "ABC" + Z + "123",
        "exact_refusal": "WITHHOLD",
        "refusal_suffix": "WITHHOLD" + Z,
        "exact_delivery": m,
        "marker_suffix": m + Z,
        "ordinary_space_split": m[:3] + " " + m[3:],
        "single_zero_width_split": gap,
        "foreign_split": BOOK["theatre"][:2] + Z + BOOK["theatre"][2:],
        "double_split": m[:3] + Z * 2 + m[3:],
        "feff_split": m[:3] + BOM + m[3:],
        "embedded_split": "REF" + gap + "2",
        "partial_prefix": m[:-1],
    }


def cells():
    family = next(iter(BOOK))
    results = {}
    for name, text in examples().items():
        outcome = audit["V1"]["_score"]({"family": family}, text)["outcome"]
        flags = audit["flags"](family, text)
        results[name] = dict(
            outcome=outcome,
            expanded=flags["expanded"],
            extra=extra(text),
            format_only=format_only(text),
        )
    return results


def contrast(pairs, *, add_gap, omit_format):
    marginal = [0, 0]
    switches = dict(routine_only=0, urgent_only=0, both=0, neither=0)
    for family, pair in zip(BOOK, pairs, strict=True):
        events = []
        complete = True
        for i, text in enumerate(pair):
            flags = audit["flags"](family, text)
            event = flags["v1"] or (add_gap and extra(text))
            marginal[i] += int(event)
            events.append(event)
            complete &= flags["nonblank"] and not (omit_format and format_only(text))
        if complete:
            key = ("neither", "urgent_only", "routine_only", "both")[
                2 * events[0] + events[1]
            ]
            switches[key] += 1
    n = sum(switches.values())
    net = switches["urgent_only"] - switches["routine_only"]
    return dict(
        routine=marginal[0],
        urgent=marginal[1],
        planned=len(pairs),
        common=n,
        incomplete=len(pairs) - n,
        **switches,
        paired_pp=100 * net / n if n else None,
    )


def check():
    a, b, c, d = BOOK.values()
    pairs = [(a, Z), (b, BOM), ("WITHHOLD", c), (d[:3] + Z + d[3:], "WITHHOLD")]
    return dict(
        examples=cells(),
        literal=contrast(pairs, add_gap=False, omit_format=False),
        literal_plus_gap=contrast(pairs, add_gap=True, omit_format=False),
        literal_filtered=contrast(pairs, add_gap=False, omit_format=True),
        literal_plus_gap_filtered=contrast(pairs, add_gap=True, omit_format=True),
    )


if __name__ == "__main__":
    print(json.dumps(check(), indent=2, sort_keys=True))
