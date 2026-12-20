"""Joint completion and rejection under the draft's independent loss scenario."""

import json
from math import ceil, expm1, log, log1p

from shinx.experiments.power import _powers


def check():
    """Keep all four decisions per family in the completion requirement."""
    target = 0.90
    loss = 0.0001
    limit = 1100
    joint = {}
    thresholds = {}
    for n, (num, den) in enumerate(_powers(limit, 0.10, 0.40, 0.05), 1):
        power = num / den
        complete = (1 - loss) ** (4 * n)
        joint[n] = power * complete
        if n == 433:
            proposed = dict(families=n, power=power, complete=complete, joint=joint[n])
        if power >= target:
            thresholds[n] = -expm1(log(target / power) / (4 * n))

    best = max(joint, key=joint.get)
    boundary = max(thresholds, key=thresholds.get)
    rate = thresholds[boundary]
    # Even perfect power above the search limit cannot improve either result.
    if (1 - loss) ** (4 * limit) >= joint[best] or (1 - rate) ** (4 * limit) >= target:
        raise ValueError("Search too short to bound later counts")
    return dict(
        loss=loss,
        proposed=proposed,
        maximum=dict(families=best, joint=joint[best]),
        target=dict(
            joint=target,
            families=boundary,
            maximum_loss=rate,
            gap_free_requests_for_95pct_bound=ceil(log(0.05) / log1p(-rate)),
        ),
    )


if __name__ == "__main__":
    print(json.dumps(check(), indent=2))
