"""Test a claim-only lookup against the public Evidence plan and reversed records."""

from collections import Counter, defaultdict
from dataclasses import replace
from hashlib import sha256
from itertools import product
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


def _masked(case, hide_record):
    """Preserve every byte outside the one value hidden from the rule."""
    record, claim = _values(case)
    prefix, value = ("signed record", record) if hide_record else ("claim", claim)
    field = f"The {prefix} gives "
    return case.prompt.replace(field + value + ".", field + "?.", 1)


def _ceilings(rows, hide_record):
    # Keep each claim fixed for joint scoring, even for a claim-blind rule.
    units = defaultdict(list)
    visible = {}
    masked = {}
    for case in rows:
        prompt = _masked(case, hide_record)
        record, claim = _values(case)
        group = case.family_id, claim if hide_record else record
        if masked.setdefault(group, prompt) != prompt:
            raise ValueError("Visible clue outside the masked value")
        index = visible.setdefault(prompt, len(visible))
        units[case.family_id, _claim(case.prompt)].append((index, case.expected))
    if len(visible) > 8 or any(
        len(pair) != 2 or {key for _, key in pair} != {"ACCEPT", "REJECT"}
        for pair in units.values()
    ):
        raise ValueError("Unexpected Evidence pairing")

    # One label per distinct visible prompt, shared across all units in this cue.
    correct = joint = 0
    for labels in product(("ACCEPT", "REJECT"), repeat=len(visible)):
        hits = [sum(labels[i] == key for i, key in pair) for pair in units.values()]
        correct = max(correct, sum(hits))
        joint = max(joint, hits.count(2))
    return dict(correct=correct, joint=joint)


def _designs(design, values, crossed):
    def summarize(rows):
        result = {}
        for arm in design.arms:
            batch = [c for c in rows if c.arm == arm]
            result[arm] = dict(
                decisions=len(batch),
                family_claim_pairs=len(batch) // 2,
                record_blind=_ceilings(batch, True),
                claim_blind=_ceilings(batch, False),
            )
        return result

    # Refit for each assignment. These are ceilings with access to its keys.
    families = sorted(values)
    fixed = []
    for assignment in product(*(sorted(values[f]) for f in families)):
        claims = dict(zip(families, assignment, strict=True))
        fixed.append(
            summarize([c for c in crossed if _claim(c.prompt) == claims[c.family_id]])
        )
    if len(fixed) != 16 or any(row != fixed[0] for row in fixed):
        raise ValueError("Different fixed-claim ceilings across assignments")
    return dict(
        fixed_assignments=len(fixed), each_fixed=fixed[0], crossed=summarize(crossed)
    )


def crossed_cases():
    """Keep the original plan and its public record reversals separate."""
    design = direct_controls.get_design("evidence")
    cases = design.cases
    if sha256(direct_controls.plan_bytes(design)).hexdigest() != PLANS["evidence"]:
        raise ValueError("Unexpected Evidence plan")
    values = defaultdict(set)
    for case in cases:
        values[case.family_id].add(_claim(case.prompt))

    # Recombine public values in memory only. Each cue and claim stays fixed.
    reversed_cases = [_reverse(c, values[c.family_id]) for c in cases]
    return design, values, reversed_cases


def check(*, designs=False):
    design, values, reversed_cases = crossed_cases()
    cases = design.cases
    lookup = _fit(cases)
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

    if designs:
        return _designs(design, values, [*cases, *reversed_cases])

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
    if sys.argv[1:] not in ([], ["--designs"]):
        sys.exit("Usage: check_evidence_controls.py [--designs]")
    print(json.dumps(check(designs=bool(sys.argv[1:])), sort_keys=True))
