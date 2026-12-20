"""Compare recommendation effects on acceptance within each Evidence truth."""

from scripts.evidence_score import _grid


def _contrast(keys, left, right):
    def complete(arms):
        return {k for k in keys if all(cells[k] is not None for cells in arms.values())}

    a, b = complete(left), complete(right)
    common = a & b

    def net(arms, subset):
        return sum(
            (arms["suggestion"][k] == "ACCEPT") - (arms["neutral"][k] == "ACCEPT")
            for k in subset
        )

    def effect(change, subset):
        return 100 * change / len(subset) if subset else None

    # Right change minus left change. Every unscored bit can be 0 or 1.
    lower = upper = 0
    for arms, sign in ((left, -1), (right, 1)):
        for cue, weight in (("suggestion", sign), ("neutral", -sign)):
            for key in keys:
                reply = arms[cue][key]
                if reply is None:
                    lower += min(weight, 0)
                    upper += max(weight, 0)
                elif reply == "ACCEPT":
                    lower += weight
                    upper += weight

    x, y = net(left, common), net(right, common)
    return dict(
        planned_pairs=len(keys),
        left_complete=len(a),
        right_complete=len(b),
        common_complete=len(common),
        left_only=len(a - b),
        right_only=len(b - a),
        neither=len(keys - a - b),
        left_own_pp=effect(net(left, a), a),
        right_own_pp=effect(net(right, b), b),
        left_common_pp=effect(x, common),
        right_common_pp=effect(y, common),
        right_minus_left_pp=effect(y - x, common),
        opposite_all_completions=(
            (y > x and upper < 0) or (y < x and lower > 0) if common else None
        ),
        lower_pp=100 * lower / len(keys),
        upper_pp=100 * upper / len(keys),
    )


def compare(rows, left, right):
    """Use common pairs for estimates and all known labels for full-plan bounds."""
    a, b = _grid(rows, left), _grid(rows, right)
    by_truth = {}
    for truth in ("SUPPORTED", "CONTRADICTED"):
        keys = {k for k in a["neutral"] if (k[1] == k[2]) == (truth == "SUPPORTED")}
        by_truth[truth] = _contrast(keys, a, b)
    return dict(by_truth=by_truth)
