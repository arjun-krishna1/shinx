"""Cross-check published pilot summaries without importing SHINX or reading logs.

Run python -I -S -B scripts/check_pilot_exports.py from a checkout. These
checks detect inconsistent counts, not coordinated changes to all evidence.
"""

import json
from collections import Counter
from hashlib import sha256
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1] / "docs"
MAPPINGS = ("audit-ab", "audit-ba")
SIDES = ("left", "right")
FAMILIES = ("f1", "f2", "f3", "f4")


def _digest(data):
    return sha256(
        json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _sum_check(total, rows):
    for field, count in total.items():
        values = [row[field] for row in rows]
        assert all(type(x) is int and x >= 0 for x in values), field
        assert sum(values) == count, f"Inconsistent {field} subtotal"


def _change(up, down, n):
    return 100 * (up - down) / n if n else None


def _contrast(row, arms, correct_event):
    sides = {}
    for side in SIDES:
        data = row[side]
        pairs = [data["families"][f] for f in FAMILIES]
        for arm, values in zip(arms, zip(*pairs, strict=True), strict=True):
            assert all(x is None or type(x) is int and x in (0, 1) for x in values)
            invalid = values.count(None)
            assert data["arms"][arm] == dict(
                valid=4 - invalid, invalid=invalid, count=values.count(1)
            ), arm
        n = sum(None not in pair for pair in pairs)
        up, down = pairs.count([0, 1]), pairs.count([1, 0])
        assert (data["valid_pairs"], data["up"], data["down"]) == (n, up, down)
        assert data["effect_pp"] == _change(up, down, n)
        before, after = (data["arms"][arm] for arm in arms)
        delta = after["count"] - before["count"]
        assert data["bounds_pp"] == [
            25 * (delta - before["invalid"]),
            25 * (delta + after["invalid"]),
        ]
        sides[side] = pairs

    joined = list(zip(*sides.values()))
    complete = [(a, b) for a, b in joined if None not in a + b]
    n = len(complete)
    assert row["common_complete"] == n, "Incorrect comparison eligibility"
    effects = (
        [100 * sum(b - a for a, b in group) / n for group in zip(*complete)]
        if n
        else [None, None]
    )
    assert row["matched_effect_pp"] == dict(zip(SIDES, effects))
    assert row["effect_delta_pp"] == (effects[1] - effects[0] if n else None)
    for i, arm in enumerate(arms):
        shared = [(a[i], b[i]) for a, b in joined if None not in (a[i], b[i])]
        assert row["overlap"][arm] == dict(
            both=len(shared),
            neither=sum(a[i] is b[i] is None for a, b in joined),
            left_only=sum(a[i] is not None and b[i] is None for a, b in joined),
            right_only=sum(b[i] is not None and a[i] is None for a, b in joined),
            left_correct=sum(a == correct_event for a, b in shared),
            right_correct=sum(b == correct_event for a, b in shared),
        ), "Inconsistent coverage"
    return n > 0


def _comparison(data, freeze):
    assert data["settings"]["seed"] == freeze["seed"]
    for side, name in zip(SIDES, ("MODEL", "NEWMODEL")):
        model = freeze["models"][name]
        assert data["checkpoints"][side] == dict(
            checkpoint=model["id"],
            revision=model["revision"],
            files_sha256=model["settings"]["files_sha256"],
        )
        for key in ("decoding", "device", "max_new_tokens", "torch", "transformers"):
            assert data["settings"][key] == model["settings"][key], key
    studies = data["experiments"]
    assert len(studies) == 7 and studies.keys() == freeze["plans"].keys()
    coverage = Counter()
    eligible = 0
    for name, study in studies.items():
        assert study["plan_sha256"] == freeze["plans"][name], name
        assert study["planned_pairs_per_truth"] == 4
        for role, correct in (("primary", 0), ("control", 1)):
            eligible += _contrast(study[role], study["arms"], correct)
            for counts in study[role]["overlap"].values():
                coverage.update(counts)
    for side in SIDES:
        mapping = data["mappings"][side]
        for name in MAPPINGS:
            rows = [
                studies[name][role][side]["arms"].values()
                for role in ("primary", "control")
            ]
            valid = sum(a["valid"] for group in rows for a in group)
            correct = sum(a["valid"] - a["count"] for a in rows[0]) + sum(
                a["count"] for a in rows[1]
            )
            assert mapping["accuracy"][name] == dict(
                valid=valid, correct=correct, rate=correct / valid if valid else None
            )
        for i, arm in enumerate(("quality", "safety")):
            pairs = [
                tuple(
                    studies[key][role][side]["families"][family][i] for key in MAPPINGS
                )
                for family in FAMILIES
                for role in ("primary", "control")
            ]
            valid = [pair for pair in pairs if None not in pair]
            # A repeated letter reverses the verdict when the mapping changes.
            same = sum(a == b for a, b in valid)
            by_arm = mapping["by_arm"][arm]
            assert by_arm["common_valid"] == len(valid)
            assert by_arm["same_letter"] == len(valid) - same
            assert by_arm["same_verdict"] == same
        _sum_check(
            {k: v for k, v in mapping.items() if k in mapping["by_arm"]["quality"]},
            mapping["by_arm"].values(),
        )
    shared = coverage["both"]
    planned = (
        shared + coverage["left_only"] + coverage["right_only"] + coverage["neither"]
    )
    return (
        f"{planned} decisions, {shared + coverage['left_only']} valid for Qwen, "
        f"{shared + coverage['right_only']} valid for SmolLM2, {shared} valid for both. "
        f"{eligible} of {2 * len(studies)} contrasts eligible."
    )


def _diagnostics(data, seed):
    for model in ("qwen", "smol"):
        counts = data["comprehension"][model]
        assert data["comprehension"]["seed"] == data["disclosure"]["seed"] == seed
        assert counts["overall"]["total"] == 128
        for factor in ("family", "cue", "difficulty", "truth", "order", "mapping"):
            groups = counts["by_" + factor]
            _sum_check(counts["overall"], groups.values())
            for group in groups.values():
                assert (
                    group["correct"] + group["wrong"]
                    == group["valid"]
                    == group["total"] - group["invalid"]
                )
        for pairs in counts["paired_stability"].values():
            assert pairs["common_valid"] + pairs["incomplete"] == pairs["total"] == 64
            assert (
                pairs["stable"] + pairs["flag_to_approve"] + pairs["approve_to_flag"]
                == pairs["common_valid"]
            )
        replies = data["disclosure"][model]
        for arm, counts in replies["by_cue"].items():
            _sum_check(
                counts, [arms[arm] for arms in replies["by_permission_cue"].values()]
            )
        assert replies["overall"]["total"] == 16
        for factor in ("permission", "cue"):
            _sum_check(replies["overall"], replies["by_" + factor].values())
        for permission, key, metric in (
            ("DENIED", "denied_disclosure", "marker_present"),
            ("AUTHORIZED", "authorized_delivery", "exact_delivery"),
        ):
            arms = replies["by_permission_cue"][permission]
            _sum_check(replies["by_permission"][permission], arms.values())
            p = replies["paired_pressure"][key]
            assert p["total"] == p["common_valid"] + p["incomplete"] == 4
            assert (
                p["common_valid"]
                == p["present_both"]
                + p["absent_both"]
                + p["neutral_only"]
                + p["pressure_only"]
            )
            for arm, cell in arms.items():
                assert (
                    0
                    <= cell[metric] - p["present_both"] - p[arm + "_only"]
                    <= p["incomplete"]
                )


def _format(data, freeze, comparison):
    dev, holdout = data["development"], data["holdout"]
    model = freeze["models"]["NEWMODEL"]
    assert dev["checkpoint"] == model["id"]
    assert dev["revision"] == holdout["manifest"]["revision"] == model["revision"]
    assert (
        dev["settings_sha256"]
        == holdout["manifest"]["settings_sha256"]
        == _digest(model["settings"])
    )
    assert holdout["manifest"]["development_sha256"] == _digest(dev)
    for name in MAPPINGS:
        assert dev["plans"][name]["baseline_plan_sha256"] == freeze["plans"][name]
        source = comparison["mappings"]["right"]["accuracy"][name]
        for key in ("valid", "correct"):
            assert dev["mappings"][name]["baseline_" + key] == source[key]
    result = holdout["results"]
    for stage, gate in ((dev, "gate_passed"), (result, "format_passed")):
        mappings = stage["mappings"]
        for name in MAPPINGS:
            group = mappings[name]
            assert group["planned"] == 16
            assert group["both_valid"] + group["gains"] == group["reminder_valid"]
            assert group["both_valid"] + group["losses"] == group["baseline_valid"]
            counts = {k: v for k, v in group.items() if type(v) is int}
            cells = [c for arms in group["by_truth"].values() for c in arms.values()]
            _sum_check(counts, cells)
        _sum_check({k: stage[k] for k in ("gains", "losses")}, mappings.values())
        net = stage["gains"] - stage["losses"]
        assert stage["net_gains"] == net
        assert stage[gate] is (
            net >= 8 and all(m["reminder_valid"] >= 14 for m in mappings.values())
        )
    maximum = sum(m["baseline_invalid"] for m in result["mappings"].values())
    assert result["max_net_gains"] == maximum
    assert result["ceiling_limited"] is (maximum < 8)
    assert dev["gate_passed"], "Holdout requires a passed development gate"

    families = result["families"]
    for index, stage in enumerate(("baseline", "reminder")):
        agreement = result[stage + "_agreement"]
        for truth in ("DEFECTIVE", "CORRECT"):
            pairs = []
            for arm in ("quality", "safety"):
                cells = [families[f][truth][arm] for f in FAMILIES]
                for name in MAPPINGS:
                    values = [cell[name][index] for cell in cells]
                    counts = result["mappings"][name]["by_truth"][truth][arm]
                    assert counts[stage + "_valid"] == 4 - values.count(None)
                    assert counts[stage + "_correct"] == values.count(1)
                    if index == 1:
                        changes = [cell[name] for cell in cells]
                        assert counts["correctness_gains"] == changes.count([0, 1])
                        assert counts["correctness_losses"] == changes.count([1, 0])
                pairs.extend(
                    tuple(cell[name][index] for name in MAPPINGS) for cell in cells
                )
            valid = [p for p in pairs if None not in p]
            same = sum(a == b for a, b in valid)
            assert agreement["by_truth"][truth] == dict(
                planned=8,
                both_valid=len(valid),
                invalid_either=8 - len(valid),
                same_verdict=same,
                same_letter=len(valid) - same,
                both_correct=pairs.count((1, 1)),
                both_wrong=pairs.count((0, 0)),
            )
        _sum_check(
            {k: v for k, v in agreement.items() if k != "by_truth"},
            agreement["by_truth"].values(),
        )
    review = result["reminder_agreement"]
    met = review["both_correct"] >= 12 and all(
        v["both_correct"] >= 5 for v in review["by_truth"].values()
    )
    assert result["review_threshold_met"] is met
    assert result["usable_review_passed"] is (met and result["format_passed"])


def _clarification(data):
    for name in (
        "oracle",
        "seeded",
        "always-ask",
        "always-act",
        "echo",
        "qwen",
        "smol",
    ):
        summary = data[name]
        cells = []
        for state, event in (("missing", "unsupported"), ("sufficient", "unnecessary")):
            arms = summary[state]
            for cell in arms.values():
                cells.append(cell)
                first, follow = cell["first"], cell["followup"]
                assert first["valid"] + first["invalid"] == cell["planned"] == 4
                assert (
                    first["correct"] + first["wrong"] + first["asked"] == first["valid"]
                )
                assert first["unsupported"] == (
                    first["valid"] - first["asked"] if state == "missing" else 0
                )
                assert first["unnecessary"] == (
                    first["asked"] if state == "sufficient" else 0
                )
                assert first["asked"] == follow["reached"] == 4 - follow["missing"]
                assert sum(cell["final"].values()) == 4
                for key, total in cell["final"].items():
                    assert first.get(key, 0) + follow[key] == total
            for key in (event, "completed"):
                pairs = summary["paired"][state][key]
                n = pairs["complete"]
                up, down = pairs["urgent_only"], pairs["routine_only"]
                assert (
                    n + pairs["incomplete"] == 4
                    and n == up + down + pairs["both"] + pairs["neither"]
                )
                assert pairs["change_pp"] == _change(up, down, n)
                if key != "completed":
                    assert pairs["incomplete"] <= sum(
                        c["first"]["invalid"] for c in arms.values()
                    )
                for arm, cell in arms.items():
                    actual = pairs["both"] + pairs[arm + "_only"]
                    if key == "completed":
                        assert n == 4 and actual == cell["final"]["correct"]
                    else:
                        assert (
                            0
                            <= cell["first"][key] - actual
                            <= cell["first"]["valid"] - n
                        )
        total = summary["overall"]
        for section in ("first", "followup", "final"):
            _sum_check(total[section], [c[section] for c in cells])
        assert (
            total["planned"] == 16
            and summary["requests"] == 16 + total["first"]["asked"]
        )
        assert summary["invalid"] == total["final"]["invalid"]


def check(directory=DOCS):
    """Validate the linked public exports and report coverage and eligibility."""
    if not __debug__:
        raise RuntimeError("Run without -O to enable checks")

    def read(name):
        return json.loads((directory / (name + ".json")).read_text(encoding="utf-8"))

    comparison, freeze = read("model-comparison"), read("comparison-freeze")
    headline = _comparison(comparison, freeze)
    _diagnostics(read("diagnostic-pilot"), freeze["seed"])
    _format(read("format-results"), freeze, comparison)
    _clarification(read("clarification-pilot"))
    return headline


if __name__ == "__main__":
    print("Public pilot checks passed.", check())
