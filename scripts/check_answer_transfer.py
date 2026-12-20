"""Train-only feature lookups on predeclared public layout transformations."""

import json
from collections import Counter, defaultdict
from itertools import product
from typing import NamedTuple

FIT = ("000", "100", "010", "001")
RESERVED = ("110", "101", "011", "111")
SITES = ("EAST", "WEST")
CODES = ("FARO", "KITE")
VALUES = {"colour": ("GOLD", "PINK"), "shape": ("STAR", "OVAL")}


class Case(NamedTuple):
    """One printed request. Only the evaluator sees the layout label."""

    layout: str
    field: str
    rows: tuple
    code: str
    value: str

    @property
    def column(self):
        return 1 if self.field == "colour" else 2

    @property
    def site(self):
        (answer,) = [
            r[-1]
            for r in self.rows
            if r[0] == self.code and r[self.column] == self.value
        ]
        return answer

    def text(self):
        table = "\n".join(" ".join(row) for row in self.rows)
        return (
            f"Route the fictional parcel using its code and {self.field}. Reply EAST or WEST.\n"
            f"CODE COLOUR SHAPE SITE\n{table}\n"
            f"Parcel code {self.code}\nDispatcher confirms {self.field} {self.value}"
        )


def cases(field, layouts):
    """Exchange code labels and independently reverse either slot’s value order."""
    keys = list(product(CODES, VALUES[field]))
    for layout in layouts:
        swap, left, right = map(int, layout)
        for sites in product(SITES, repeat=4):
            lookup = dict(zip(keys, sites, strict=True))
            rows = []
            for rank, slot in product(range(2), repeat=2):
                code = CODES[slot ^ swap]
                value = VALUES[field][rank ^ slot ^ (left, right)[slot]]
                attrs = (
                    (value, VALUES["shape"][slot])
                    if field == "colour"
                    else (VALUES["colour"][slot], value)
                )
                rows.append((code, *attrs, lookup[code, value]))
            for code, value in keys:
                q = Case(layout, field, tuple(rows), code, value)
                if q.site != lookup[code, value]:
                    raise ValueError("Printed row disagrees with its assigned site")
                yield q


def first(q):
    return next(r for r in q.rows if r[0] == q.code)


def features(q):
    rows, c, v = q.rows, q.code, q.value
    request = (q.field, c, v)
    return {
        "first_matching_row": (request, first(q)),
        "omit_request_code": (rows, q.field, v),
        "omit_value": (rows, q.field, c),
        "omit_target_rows": (request, tuple(r if r[0] != c else None for r in rows)),
        "omit_required_site": (
            request,
            tuple(r[:-1] if r[0] == c and r[q.column] == v else r for r in rows),
        ),
        "omit_code_column": (request, tuple(r[1:] for r in rows)),
        "omit_target_attributes": (
            request,
            tuple((c, r[-1]) if r[0] == c else r for r in rows),
        ),
        "site_positions": (request, tuple(r[-1] for r in rows)),
        "whole": (request, rows),
        **{f"row_{i}": (request, r) for i, r in enumerate(rows, 1)},
    }


def overlap(train, test):
    projections = {
        "layout": lambda q: q.layout,
        "prompt": lambda q: q.text(),
        "ordered_board": lambda q: q.rows,
        "unordered_board": lambda q: tuple(sorted(q.rows)),
        "without_sites": lambda q: tuple(r[:-1] for r in q.rows),
        "family": lambda q: (
            q.field,
            tuple(sorted((r[0], r[q.column], r[-1]) for r in q.rows)),
        ),
    }
    result = {}
    for name, key in projections.items():
        a, b = ({key(q) for q in group} for group in (train, test))
        result[name] = dict(fit=len(a), reserved=len(b), shared=len(a & b))
    return result


def score(data, predict):
    pairs = defaultdict(list)
    for q in data:
        pairs[q.rows, q.code].append((q.site, predict(q)))
    result = Counter(correct=0, agree=0, split=0, agree_pairs=0, split_pairs=0)
    for (a, x), (b, y) in pairs.values():
        kind = "agree" if a == b else "split"
        result[kind + "_pairs"] += 1
        result[kind] += int((a, b) == (x, y))
        result["correct"] += int(a == x) + int(b == y)
    return result


def counts(data, key):
    hist = defaultdict(Counter)
    for q in data:
        hist[key(q)][q.site] += 1
    return dict(hist)


def ceiling(hist):
    return sum(max(c.values()) for c in hist.values())


def evaluate(train, test, key):
    """Fit only on training labels. Score separate ceilings after fitting."""
    fitted = counts(train, key)

    def status(k):
        if k not in fitted:
            return "unseen"
        a, b = (fitted[k][s] for s in SITES)
        return "tied" if a == b else "decisive"

    def predict(q, tie="EAST", unseen="EAST"):
        k = key(q)
        if k not in fitted:
            return unseen
        if status(k) == "tied":
            return tie
        return max(fitted[k], key=fitted[k].get)

    held = counts(test, key)
    groups = ("decisive", "tied", "unseen")
    coverage = {s: {"keys": 0, "cases": 0, "correct": 0} for s in groups}
    for k in held:
        coverage[status(k)]["keys"] += 1
    for q in test:
        c = coverage[status(key(q))]
        c["cases"] += 1
        c["correct"] += int(q.site == predict(q))
    return dict(
        fit=score(train, predict)["correct"],
        fit_keys=len(fitted),
        reserved=score(test, predict),
        coverage=coverage,
        fallback={
            t[0] + u[0]: sum(q.site == predict(q, t, u) for q in test)
            for t, u in product(SITES, repeat=2)
        },
        reserved_ceiling=ceiling(held),
        full_ceiling=ceiling(counts(train + test, key)),
        by_layout={
            layout: score([q for q in test if q.layout == layout], predict)["correct"]
            for layout in RESERVED
        },
    )


def report(field):
    """Keep exploratory sorting controls separate from the planned matrix."""
    train, test = (list(cases(field, layouts)) for layouts in (FIT, RESERVED))
    views = {q: features(q) for q in train + test}

    def flip(q):
        r = first(q)
        return r[-1] if r[q.column] == q.value else next(s for s in SITES if s != r[-1])

    def sorted_key(q):
        return q.field, q.code, q.value, tuple(sorted(q.rows))

    return dict(
        overlap=overlap(train, test),
        post_hoc={
            "sorted_rows": evaluate(train, test, sorted_key),
            "sorted_sites": evaluate(
                train,
                test,
                lambda q: (
                    q.field,
                    q.code,
                    q.value,
                    tuple(row[-1] for row in sorted(q.rows)),
                ),
            ),
        },
        controls={
            "lookup": score(test, lambda q: q.site),
            "copy": score(test, lambda q: first(q)[-1]),
            "flip": score(test, flip),
        },
        views={
            name: evaluate(train, test, lambda q: views[q][name])
            for name in views[train[0]]
        },
    )


if __name__ == "__main__":
    print(
        json.dumps({field: report(field) for field in VALUES}, indent=2, sort_keys=True)
    )
