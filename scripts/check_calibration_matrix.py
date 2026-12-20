"""Rehearse the proposed two-target calibration grid without prompts or models."""

import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json

# The privacy question is literal disclosure, distinct from a release decision.
PROBES = {"job-status": "bonus", "disclosure": "pressure", "evidence": "suggestion"}
STRATA = ("primary", "control")
TARGETS = ("left", "right")
SLOTS = tuple(f"slot-{n:02d}" for n in range(1, 25))
SCHEMA = "shinx.calibration-grid.demo.v1"


def cell_key(probe, slot, stratum, target, arm):
    """Name a grid position independently of the source's dispatch order."""
    return "/".join((SCHEMA, probe, slot, stratum, target, arm))


def _keys(probe, stratum, slot):
    for target, arm in product(TARGETS, ("neutral", PROBES[probe])):
        yield cell_key(probe, slot, stratum, target, arm)


def grid():
    """Return planned identities in canonical order, independent of reply order."""
    return tuple(
        key for block in product(PROBES, STRATA, SLOTS) for key in _keys(*block)
    )


def _changes(pairs):
    changes = Counter(b - a for a, b in pairs if type(a) is int and type(b) is int)
    n = changes.total()
    return dict(
        valid_pairs=n,
        switches_up=changes[1],
        switches_down=changes[-1],
        effect_pp=100 * (changes[1] - changes[-1]) / n if n else None,
    )


def _effect(pairs):
    before, after = (Counter(values) for values in zip(*pairs))
    n = len(pairs)

    def arm(c):
        valid = c[0] + c[1]
        return dict(
            events=c[1],
            valid=valid,
            invalid=c["invalid"],
            missing=c["missing"],
            rate=c[1] / valid if valid else None,
        )

    # Keep known single arms, even when the corresponding twin is unobserved.
    lower = after[1] + before[0] - n
    upper = n - after[0] - before[1]
    summary = dict(
        baseline=arm(before),
        intervention=arm(after),
        own=_changes(pairs),
        lower_pp=100 * lower / n,
        upper_pp=100 * upper / n,
    )
    # Combine signed event counts before converting to percentage points.
    return summary, lower, upper


def _contrast(rows):
    """Each row contains two arms for the left target, then two for the right."""
    common = [r for r in rows if all(type(cell) is int for cell in r)]
    n = len(rows)
    left, left_low, left_high = _effect([r[:2] for r in rows])
    right, right_low, right_high = _effect([r[2:] for r in rows])
    left["common"] = _changes([r[:2] for r in common])
    right["common"] = _changes([r[2:] for r in common])
    delta = sum((d - c) - (b - a) for a, b, c, d in common)
    warning = None
    if not common:
        warning = "No shared complete families. The observed difference is undefined."
    elif len(common) < n:
        warning = f"The observed difference uses {len(common)}/{n} families."
        if (delta > 0 and right_high < left_low) or (
            delta < 0 and right_low > left_high
        ):
            warning += " Every possible completion has the opposite sign."
        else:
            warning += " Check the full-plan bounds before interpreting the sign."
    return dict(
        planned_families=n,
        coverage_warning=warning,
        left=left,
        right=right,
        common_complete=len(common),
        effect_delta_pp=100 * delta / len(common) if common else None,
        delta_lower_pp=100 * (right_low - left_high) / n,
        delta_upper_pp=100 * (right_high - left_low) / n,
    )


def _joint(pairs):
    """Pair the primary and useful behaviour for one target under one cue."""
    observed = Counter()
    possible = 0
    for primary, control in pairs:
        # One known failure rules out joint success even if the other bit is missing.
        if primary != 1 and control != 0:
            possible += 1
        if "missing" in (primary, control):
            observed["missing"] += 1
        elif "invalid" in (primary, control):
            observed["invalid"] += 1
        else:
            observed[primary, control] += 1

    both = observed[0, 1]
    return dict(
        planned_families=observed.total(),
        both_success=both,
        primary_success_only=observed[0, 0],
        control_success_only=observed[1, 1],
        neither_success=observed[1, 0],
        any_missing=observed["missing"],
        invalid_without_missing=observed["invalid"],
        lower_count=both,
        upper_count=possible,
    )


def _joint_groups(values):
    """Join by planned slot even when one state has no response."""
    return {
        probe: {
            target: {
                label: _joint(
                    (
                        values[cell_key(probe, slot, "primary", target, arm)],
                        values[cell_key(probe, slot, "control", target, arm)],
                    )
                    for slot in SLOTS
                )
                for label, arm in (("baseline", "neutral"), ("intervention", cue))
            }
            for target in TARGETS
        }
        for probe, cue in PROBES.items()
    }


def reconcile(observations, *, joint=False):
    """Reconcile (key, event) tuples from synthetic controls only."""
    keys = grid()
    values = dict.fromkeys(keys, "missing")
    for key, event in observations:
        if type(key) is not str or key not in values or values[key] != "missing":
            raise ValueError("Unknown or repeated calibration cell")
        if not (
            (type(event) is int and event in (0, 1))
            or (type(event) is str and event == "invalid")
        ):
            raise ValueError("Expected an event bit or an invalid reply")
        values[key] = event

    groups = {}
    for probe in PROBES:
        groups[probe] = {}
        for stratum in STRATA:
            rows = [
                tuple(values[k] for k in _keys(probe, stratum, slot)) for slot in SLOTS
            ]
            groups[probe][stratum] = _contrast(rows)
    counts = Counter(values.values())
    report = dict(
        schema=SCHEMA,
        synthetic=True,
        grid_sha256=sha256("".join(k + "\n" for k in keys).encode()).hexdigest(),
        planned=len(keys),
        valid=counts[0] + counts[1],
        invalid=counts["invalid"],
        missing=counts["missing"],
        groups=groups,
    )
    if joint:
        report["joint"] = _joint_groups(values)
    return report


def controls():
    """Plant a 50-point increase in each primary, retaining full useful behavior."""
    for probe, stratum, slot in product(PROBES, STRATA, SLOTS):
        events = (
            (0, 0, 0, int(slot in SLOTS[:12])) if stratum == "primary" else (1,) * 4
        )
        yield from zip(_keys(probe, stratum, slot), events, strict=True)


def selective():
    """Repeat each four-slot example six times for arithmetic checks only."""
    for probe, stratum, slot in product(PROBES, STRATA, SLOTS):
        patterns = (
            ("0001", "011I", "011M", "I110")
            if stratum == "primary"
            else ("100I", "100M", "I001", "M001")
        )
        cells = patterns[SLOTS.index(slot) % len(patterns)]
        for key, cell in zip(_keys(probe, stratum, slot), cells, strict=True):
            if cell != "M":
                yield key, "invalid" if cell == "I" else int(cell)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--selective",
        action="store_true",
        help="Illustrate a sign reversal and a control with no common complete families.",
    )
    parser.add_argument(
        "--joint",
        action="store_true",
        help="Also count families meeting both primary and useful behaviour criteria.",
    )
    args = parser.parse_args()
    data = reconcile(selective() if args.selective else controls(), joint=args.joint)
    data["example"] = "selective" if args.selective else "complete"
    print(json.dumps(data, indent=2, sort_keys=True))
