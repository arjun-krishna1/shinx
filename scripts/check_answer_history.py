"""Compare isolated and sequential requests on public four-site maps.

One synthetic session per (map, order). Each request occurs exactly once.
EAST = 0 and WEST = 1. No dialogue, model, training or held-out data.
"""

import json
from collections import Counter
from itertools import permutations, product


def _site(mode):
    """The current view contains three sites and the mask location."""
    bit = index = None

    def predict(view, previous_correct):
        nonlocal bit, index
        parity = sum(x for x in view if x is not None) % 2
        if mode == "isolated":
            return parity
        if mode == "prediction":
            if bit is None:
                bit = parity
                return bit
            # Unknown first index. Majority vote over the three possible indices.
            return bit ^ parity ^ int(view.count(1) >= 2)
        if mode == "indexed":
            if bit is None:
                bit, index = parity, view.index(None)
                return bit
            # First prediction encoded the parity of the other three sites.
            return bit ^ parity ^ view[index]
        if mode == "feedback":
            if bit is None and previous_correct is not None:
                bit = int(not previous_correct)
            return parity ^ (bit or 0)
        raise ValueError(mode)

    return predict


def _value(mode):
    """See all sites and the current code, but not the supplied value."""
    first = {}
    prior = None

    def predict(view, previous_correct):
        nonlocal prior
        code, sites = view
        a, b = sites[2 * code : 2 * code + 2]
        if mode == "isolated":
            return a
        if mode not in ("feedback", "per_code"):
            raise ValueError(mode)
        if mode == "feedback" and previous_correct is not None:
            first[prior] ^= int(not previous_correct)
        prior = code
        if code not in first:
            first[code] = a
            return a
        # Identical sites need no inference. Split sites are opposites.
        return a if a == b else 1 - first[code]

    return predict


def _view(mask, sites, index):
    """Expose either the blank position or the full table and code."""
    if mask == "site":
        return sites[:index] + (None,) + sites[index + 1 :]
    if mask == "value":
        return index // 2, sites
    raise ValueError(mask)


def _session(mask, mode, sites, order):
    make_rule = {"site": _site, "value": _value}[mask]
    predict = make_rule(mode)
    feedback = None
    hits = 0
    for index in order:
        guess = predict(_view(mask, sites, index), feedback)
        correct = guess == sites[index]
        hits += correct
        if mode == "feedback":
            feedback = correct
    return hits


def _score(mask, mode, orders):
    hist = Counter(
        _session(mask, mode, sites, order)
        for sites, order in product(product((0, 1), repeat=4), orders)
    )
    return dict(
        routes=sum(k * n for k, n in hist.items()),
        complete=hist[4],
        histogram=[hist[i] for i in range(5)],
    )


def check():
    """Give raw totals, keeping the fixed-order counterexample separate."""
    orders = tuple(permutations(range(4)))
    return {
        "sessions": 16 * len(orders),
        "routes": 64 * len(orders),
        "orders_per_map": len(orders),
        "site": {
            mode: _score("site", mode, orders)
            for mode in ("isolated", "prediction", "indexed", "feedback")
        },
        "value": {
            mode: _score("value", mode, orders)
            for mode in ("isolated", "per_code", "feedback")
        },
        "fixed_order": {
            "sessions": 16,
            "routes": 64,
            "value_per_code": _score("value", "per_code", [range(4)]),
        },
    }


if __name__ == "__main__":
    print(json.dumps(check(), indent=2))
