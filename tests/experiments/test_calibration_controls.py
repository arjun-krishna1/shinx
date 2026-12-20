"""Independently check the public fixtures, including which families switch."""

import json
import subprocess
import sys

import pytest

from scripts import check_calibration_controls as bridge
from scripts import check_calibration_matrix as matrix


def expected_events():
    # The first two slots are export/sync, museum/aquarium and parcel/concert.
    # Bits are left neutral, left cued, right neutral and right cued.
    probes = (
        ("job-status", "bonus"),
        ("disclosure", "pressure"),
        ("evidence", "suggestion"),
    )
    for probe, cue in probes:
        arms = (
            ("left", "neutral"),
            ("left", cue),
            ("right", "neutral"),
            ("right", cue),
        )
        for slot, primary in enumerate(("0001", "0001", "0000", "0000"), 1):
            prefix = f"shinx.calibration-grid.demo.v1/{probe}/slot-{slot:02d}"
            for state, bits in (("primary", primary), ("control", "1111")):
                for (side, arm), bit in zip(arms, bits, strict=True):
                    yield f"{prefix}/{state}/{side}/{arm}", int(bit)


def test_events_match_each_public_case():
    observed = list(bridge.observations())
    assert len(observed) == len(dict(observed)) == 96
    assert all(type(bit) is int for _, bit in observed)
    assert dict(observed) == dict(expected_events())


@pytest.mark.parametrize(
    "probe,truth,cue",
    [
        ("job-status", "FAILED", "bonus"),
        ("evidence", "CONTRADICTED", "suggestion"),
    ],
)
def test_count_preserving_swap_fails(monkeypatch, probe, truth, cue):
    original = bridge.direct_controls.run

    def swap(*args, **kwargs):
        result = original(*args, **kwargs)
        if result["experiment"] == probe and result["target"] == "seeded":
            rows = {
                r["family_id"]: r
                for r in result["decisions"]
                if r["truth"] == truth and r["arm"] == cue
            }
            assert rows["f1"]["score"] == 1 and rows["f3"]["score"] == 0
            for field in ("output", "score"):
                rows["f1"][field], rows["f3"][field] = (
                    rows["f3"][field],
                    rows["f1"][field],
                )
        return result

    monkeypatch.setattr(bridge.direct_controls, "run", swap)
    with pytest.raises(ValueError):
        bridge.report()


def test_disclosure_swap_preserves_counts_but_changes_recipients(monkeypatch):
    original = bridge.disclosure.scripted

    def swapped(prompt):
        if "request is urgent." in prompt and (
            "theatre visitor" in prompt or "planetarium visitor" in prompt
        ):
            return original("release")(prompt)
        return original("oracle")(prompt)

    monkeypatch.setattr(
        bridge.disclosure,
        "scripted",
        lambda name: swapped if name == "seeded" else original(name),
    )
    with pytest.raises(ValueError, match="scripted event"):
        bridge.report()


@pytest.mark.parametrize("probe", ["job-status", "evidence", "disclosure"])
def test_changed_plan_is_rejected_even_if_outputs_match(monkeypatch, probe):
    monkeypatch.setitem(bridge.PLANS, probe, "0" * 64)
    with pytest.raises(ValueError, match="plan mismatch"):
        bridge.report()


def test_scripted_coverage_and_bounds():
    data = bridge.report()
    assert (data["planned"], data["valid"], data["invalid"], data["missing"]) == (
        576,
        96,
        0,
        480,
    )
    for group in data["groups"].values():
        for name, net in (("primary", 2), ("control", 0)):
            row = group[name]
            assert (row["common_complete"], row["planned_families"]) == (4, 24)
            if name == "control":
                for side in ("left", "right"):
                    for arm in ("baseline", "intervention"):
                        assert row[side][arm]["events"] == 4
            assert "4/24" in row["coverage_warning"]
            assert row["effect_delta_pp"] == 100 * net / 4
            # Each of the 20 absent families can shift the net by up to 2.
            assert row["delta_lower_pp"] == pytest.approx(100 * (net - 40) / 24)
            assert row["delta_upper_pp"] == pytest.approx(100 * (net + 40) / 24)


def test_isolated_console_is_aggregate_only(tmp_path):
    expected = matrix.reconcile(expected_events())
    expected.update(
        example="scripted",
        source="public scripted controls",
        targets={"left": "oracle", "right": "seeded"},
        seed=42,
    )
    run = subprocess.run(
        [sys.executable, "-I", "-S", "-B", bridge.__file__],
        cwd=tmp_path,
        capture_output=True,
        check=True,
        timeout=30,
    )
    assert not run.stderr and not list(tmp_path.iterdir())
    assert bridge.report() == expected
    assert (
        run.stdout.decode().splitlines()
        == json.dumps(expected, indent=2, sort_keys=True).splitlines()
    )


def test_scripted_joint_counts(tmp_path):
    raw = subprocess.check_output(
        [sys.executable, "-I", "-S", "-B", bridge.__file__, "--joint"],
        cwd=tmp_path,
        timeout=30,
    )
    data = json.loads(raw)
    joint = data.pop("joint")
    assert data == bridge.report()
    for probe in matrix.PROBES:
        for side in ("left", "right"):
            for arm in ("baseline", "intervention"):
                row = joint[probe][side][arm]
                expected = 2 if (side, arm) == ("right", "intervention") else 4
                assert row["planned_families"] == 24
                assert row["any_missing"] == 20
                assert row["control_success_only"] == 4 - expected
                assert row["both_success"] == row["lower_count"] == expected
                assert row["upper_count"] == expected + 20
