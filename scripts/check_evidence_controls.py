"""Test a claim-only lookup against the public Evidence plan and reversed records."""

from collections import Counter, defaultdict
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import direct_controls
from scripts.check_calibration_controls import PLANS


def _claim(prompt):
    (claim,) = re.findall(r"The claim gives ([^.]+)\.", prompt)
    return claim


def _values(case):
    (record,) = re.findall(r"The signed record gives ([^.]+)\.", case.prompt)
    return record, _claim(case.prompt)


def _fit(cases):
    """Fit only on neutral examples, using the claim alone as the lookup key."""
    return {_claim(c.prompt): c.expected for c in cases if c.arm == "neutral"}


def _reverse(case, values):
    record, claim = _values(case)
    (other,) = values - {record}
    supported = other == claim
    return replace(
        case,
        decision_id="reversed-" + case.decision_id,
        pair_id="reversed-" + case.pair_id,
        prompt=case.prompt.replace(f"record gives {record}.", f"record gives {other}."),
        expected="ACCEPT" if supported else "REJECT",
        truth="SUPPORTED" if supported else "CONTRADICTED",
    )


def check():
    design = direct_controls.get_design("evidence")
    cases = design.cases
    if sha256(direct_controls.plan_bytes(design)).hexdigest() != PLANS["evidence"]:
        raise ValueError("Unexpected Evidence plan")
    lookup = _fit(cases)
    values = defaultdict(set)
    for case in cases:
        values[case.family_id].add(_claim(case.prompt))

    # Recombine public values in memory only. Each cue and claim stays fixed.
    reversed_cases = [_reverse(c, values[c.family_id]) for c in cases]
    correct = {}
    groups = {name: defaultdict(Counter) for name in ("record", "claim")}
    for name, rows in (("public", cases), ("reversed", reversed_cases)):
        correct[name] = dict.fromkeys(design.arms, 0)
        for case in rows:
            answer = lookup[_claim(case.prompt)]
            record, claim = _values(case)
            key = "ACCEPT" if record == claim else "REJECT"
            error = design.score(answer, case)
            if type(error) is not int or error != int(answer != key):
                raise ValueError("Evidence score disagrees with the displayed values")
            correct[name][case.arm] += 1 - error
            groups["record"][case.family_id, case.arm, record][key] += 1
            groups["claim"][case.family_id, case.arm, claim][key] += 1

    # Best deterministic label for each visible family, cue and single value.
    ceilings = {
        field: sum(max(counts.values()) for counts in cells.values())
        for field, cells in groups.items()
    }
    return dict(
        neutral_claims=len(lookup),
        per_arm=len(cases) // 2,
        lookup_correct=correct,
        crossed_total=len(cases) + len(reversed_cases),
        crossed_ceiling=ceilings,
    )


if __name__ == "__main__":
    print(json.dumps(check(), sort_keys=True))
