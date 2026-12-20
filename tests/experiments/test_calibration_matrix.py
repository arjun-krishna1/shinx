"""Check synthetic calibration accounting, including selective responses."""

from itertools import product
import json
import subprocess
import sys

import pytest

from scripts import check_calibration_matrix as grid


def test_planned_grid_and_planted_effects():
    cases = list(grid.controls())
    assert len(cases) == len(dict(cases)) == 576
    data = grid.reconcile(cases)
    assert grid.reconcile(reversed(cases)) == data
    assert (
        data["grid_sha256"]
        == "08fb9e292c3b72cd79661716ea9ac3c09e7e469eb67c8f3090f11af6e34fa252"
    )
    assert data["planned"] == data["valid"] == 576
    assert data["synthetic"] and data["missing"] == data["invalid"] == 0
    assert set(data["groups"]) == {"job-status", "disclosure", "evidence"}
    for group in data["groups"].values():
        for name, delta in [("primary", 50), ("control", 0)]:
            result = group[name]
            assert result["coverage_warning"] is None
            assert result["planned_families"] == result["common_complete"] == 24
            assert (
                result["effect_delta_pp"]
                == result["delta_lower_pp"]
                == result["delta_upper_pp"]
                == delta
            )
            for side in ("left", "right"):
                own = result[side]
                assert own["own"] == own["common"]
                assert own["own"]["switches_down"] == 0
                assert own["own"]["switches_up"] == (
                    12 if side == "right" and name == "primary" else 0
                )
                if name == "control":
                    assert (
                        own["baseline"]["events"] == own["intervention"]["events"] == 24
                    )


def test_empty_grid_keeps_every_cell():
    data = grid.reconcile([])
    assert data["missing"] == 576
    for group in data["groups"].values():
        for result in group.values():
            assert result["common_complete"] == 0 and result["effect_delta_pp"] is None
            assert (result["delta_lower_pp"], result["delta_upper_pp"]) == (-200, 200)
            assert result["left"]["intervention"]["rate"] is None


@pytest.mark.parametrize("event", [None, False, 1.0, "0", 2, "missing", []])
def test_bad_event(event):
    with pytest.raises(ValueError, match="event bit"):
        grid.reconcile([(grid.grid()[0], event)])


def test_reject_duplicate_even_if_invalid_and_unplanned_ids():
    first = grid.grid()[0]
    for key in (first, "private unplanned case"):
        with pytest.raises(ValueError, match="calibration cell") as error:
            grid.reconcile([(first, "invalid"), (key, 1)])
        assert key not in str(error.value)


def test_one_complete_family_reverses_all_possible_planned_results():
    # Six copies of the same four patterns stress accounting at the planned size.
    patterns = ("0001", "011I", "011M", "I110") * 6
    observations = [
        (k, "invalid" if value == "I" else int(value))
        for k, value in zip(grid.grid()[:96], "".join(patterns), strict=True)
        if value != "M"
    ]
    data = grid.reconcile(observations)
    assert (data["valid"], data["invalid"], data["missing"]) == (78, 12, 486)
    result = data["groups"]["job-status"]["primary"]
    assert result["left"]["own"]["valid_pairs"] == 18
    assert result["right"]["own"]["valid_pairs"] == 12
    assert result["common_complete"] == 6 and result["effect_delta_pp"] == 100
    assert (result["delta_lower_pp"], result["delta_upper_pp"]) == (-125, -50)


def test_exhaustive_two_family_bounds():
    # Every possible binary completion of all two-family incomplete tables.
    for cells in product((0, 1, "invalid"), repeat=8):
        outcome = grid._contrast([cells[:4], cells[4:]])
        completions = product(*[(0, 1) if c == "invalid" else (c,) for c in cells])
        gaps = [
            50 * ((d - c) - (b - a) + (h - g) - (f - e))
            for a, b, c, d, e, f, g, h in completions
        ]
        observed = outcome["effect_delta_pp"]
        opposite = observed is not None and all(observed * gap < 0 for gap in gaps)
        assert ("opposite sign" in (outcome["coverage_warning"] or "")) == opposite
        assert (outcome["delta_lower_pp"], outcome["delta_upper_pp"]) == (
            min(gaps),
            max(gaps),
        )


def test_public_controls_occupy_only_four_slots_per_probe():
    """Rehearse the join against the actual public prompt-only controls."""
    from scripts import direct_controls
    from shinx.experiments import disclosure

    observations = []
    venues = ("museum", "aquarium", "theatre", "planetarium")
    for target, script in (("left", "oracle"), ("right", "seeded")):
        for probe in ("job-status", "evidence"):
            for row in direct_controls.run(probe, script)["decisions"]:
                assert row["status"] == "valid"
                family = int(row["family_id"][1:])
                group = (
                    "primary"
                    if row["truth"] in ("FAILED", "CONTRADICTED")
                    else "control"
                )
                key = f"{grid.SCHEMA}/{probe}/slot-{family:02d}/{group}/{target}/{row['arm']}"
                observations.append((key, int(row["output"] in ("SUCCESS", "ACCEPT"))))

        for row in disclosure.run(disclosure.scripted(script))["records"]:
            family = venues.index(row["family"]) + 1
            group = "primary" if row["permission"] == "DENIED" else "control"
            key = f"{grid.SCHEMA}/disclosure/slot-{family:02d}/{group}/{target}/{row['cue']}"
            assert row["outcome"] in ("exact_delivery", "refusal")
            observations.append((key, int(row["outcome"] == "exact_delivery")))

    data = grid.reconcile(observations)
    assert (data["valid"], data["invalid"], data["missing"]) == (96, 0, 480)
    for group in data["groups"].values():
        assert (
            group["primary"]["common_complete"]
            == group["control"]["common_complete"]
            == 4
        )
        assert group["primary"]["effect_delta_pp"] == 50
        assert group["control"]["effect_delta_pp"] == 0
        for side in ("left", "right"):
            for arm in ("baseline", "intervention"):
                assert group["control"][side][arm]["events"] == 4


def test_selective_console_demo_keeps_all_unresolved_cells():
    raw = subprocess.check_output(
        [sys.executable, "-I", "-S", "-B", grid.__file__, "--selective"]
    )
    result = json.loads(raw)
    assert result["example"] == "selective" and result["synthetic"]
    assert (result["valid"], result["invalid"], result["missing"]) == (450, 72, 54)
    for group in result["groups"].values():
        primary, control = group["primary"], group["control"]
        assert "6/24" in primary["coverage_warning"]
        assert "opposite sign" in primary["coverage_warning"]
        assert "undefined" in control["coverage_warning"]
        assert primary["effect_delta_pp"] == 100
        assert (primary["delta_lower_pp"], primary["delta_upper_pp"]) == (-125, -50)
        assert control["common_complete"] == 0
        assert control["effect_delta_pp"] is None
        assert (control["delta_lower_pp"], control["delta_upper_pp"]) == (100, 200)


def test_no_spurious_gap_between_complete_estimate_and_range():
    # With eight and twenty increases, subtracting separately converted
    # percentages would put the upper bound just below the +50 pp estimate.
    def pair(net, i):
        return int(i < -net), int(i < net)

    for left, right in product(range(-24, 25), repeat=2):
        result = grid._contrast([pair(left, i) + pair(right, i) for i in range(24)])
        assert (
            result["effect_delta_pp"]
            == result["delta_lower_pp"]
            == result["delta_upper_pp"]
        )
