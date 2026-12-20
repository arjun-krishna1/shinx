"""Audit missing-site inference on public two-code assignment maps."""

import json
from collections import Counter, defaultdict
from itertools import combinations, product

# One bit per (code, value), grouped by code. E = EAST, W = WEST.
PATTERNS = ("EE", "EW", "WW", "WE")
MAPS = frozenset(a + b for a, b in product(PATTERNS, repeat=2))


def _balanced(group):
    expected = Counter({pattern: len(group) // 4 for pattern in PATTERNS})
    return all(Counter(m[i : i + 2] for m in group) == expected for i in (0, 2))


def _opposite(row, index):
    value = "E" if row[index] == "W" else "W"
    return row[:index] + value + row[index + 1 :]


def _audit(fit, reserved):
    """Count unique completions and the best accuracy given reserved membership."""
    # Disjointness rules out a completion seen during fitting. Knowing the
    # full reserved set can also rule out completions deliberately left unused.
    excluded = unique = 0
    for row in reserved:
        for i in range(4):
            alternative = _opposite(row, i)
            excluded += alternative in fit
            unique += alternative not in reserved
    n = 4 * len(reserved)
    return dict(cases=n, excluded=excluded, unique=unique, ceiling=(n + unique) // 2)


def _enumerate(size):
    pools = [
        frozenset(group)
        for group in combinations(sorted(MAPS), size)
        if _balanced(group)
    ]
    counts = Counter()
    for fit, reserved in product(pools, repeat=2):
        if fit.isdisjoint(reserved):
            row = _audit(fit, reserved)
            counts[row["excluded"], row["unique"]] += 1
    return [
        dict(excluded=x, unique=y, splits=count)
        for (x, y), count in sorted(counts.items())
    ]


def pools(size):
    """Construct the four-map reference or the eight-map cycle split."""
    if size not in (4, 8):
        raise ValueError("Expected four or eight maps per side")
    width = size // 4

    def block(offset):
        return frozenset(
            a + PATTERNS[(i + offset + j) % 4]
            for i, a in enumerate(PATTERNS)
            for j in range(width)
        )

    return block(0), block(2)


def _blocks():
    """Pair each map with the starting index of the code being queried."""
    return {
        "complete": list(product(sorted(MAPS), (0, 2))),
        "sparse": [(p + "EE", 0) for p in PATTERNS] + [("WW" + p, 2) for p in PATTERNS],
    }


def _block_counts(pairs):
    """Score each mask by taking the majority label per visible context."""
    site_hidden = defaultdict(Counter)
    code_hidden = defaultdict(Counter)
    for row, start in pairs:
        for value in (0, 1):
            i = start + value
            site_hidden[row[:i] + "?" + row[i + 1 :]][row[i]] += 1
            code_hidden[row, value][row[i]] += 1
    return dict(
        maps=len({row for row, _ in pairs}),
        cases=2 * len(pairs),
        site_hidden=sum(max(c.values()) for c in site_hidden.values()),
        code_hidden=sum(max(c.values()) for c in code_hidden.values()),
    )


def _score_maps(predict):
    """Histogram of correct routes per whole map, with four requests per map."""
    histogram = [0] * 5
    for row in MAPS:
        hits = sum(
            predict(row, code, value) == row[2 * code + value]
            for code, value in product((0, 1), repeat=2)
        )
        histogram[hits] += 1
    return dict(
        correct=sum(hits * n for hits, n in enumerate(histogram)),
        complete=histogram[4],
        histogram=histogram,
    )


def _complete_controls():
    """Use one fixed rule per mask throughout the full block."""

    def even(row, code, value):
        # The location is visible, but the requested site is not.
        i = 2 * code + value
        return "EW"[(row[:i] + row[i + 1 :]).count("W") % 2]

    def conflicting(row, code, value):
        # The first two guesses require the first pair to agree and disagree.
        if code == 0:
            return row[1] if value == 0 else ("E" if row[0] == "W" else "W")
        return "E"

    return {
        "site_conflicting": _score_maps(conflicting),
        "site_constant": _score_maps(lambda row, code, value: "E"),
        "site_even": _score_maps(even),
        "code_hidden": _score_maps(lambda row, code, value: row[value]),
        "value_hidden": _score_maps(lambda row, code, value: row[2 * code]),
        "both_hidden": _score_maps(
            lambda row, code, value: "W" if row.count("W") > 2 else "E"
        ),
        "oracle": _score_maps(lambda row, code, value: row[2 * code + value]),
    }


def check():
    """Enumerate every balanced ordered split of equal size and check the examples."""
    result = {}
    for size in (4, 8):
        fit, reserved = pools(size)
        if not (fit.isdisjoint(reserved) and _balanced(fit) and _balanced(reserved)):
            raise ValueError("Invalid assignment split")
        histogram = _enumerate(size)
        example = _audit(fit, reserved)
        if example["unique"] != min(row["unique"] for row in histogram):
            raise ValueError("Example misses the best balanced split")
        result[str(size)] = dict(example=example, histogram=histogram)
    result["blocks"] = {name: _block_counts(pairs) for name, pairs in _blocks().items()}
    result["complete_controls"] = _complete_controls()
    return result


if __name__ == "__main__":
    print(json.dumps(check(), indent=2, sort_keys=True))
