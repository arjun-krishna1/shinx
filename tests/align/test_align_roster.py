import json
from importlib.resources import files

import pytest

from shinx.align.runner import TARGET_TYPES
from shinx.align.sweep import ROSTER_SCHEMA, load_roster

ROSTER = json.loads(
    files("shinx.align").joinpath("data", "roster.json").read_text(encoding="utf-8")
)
TARGETS = ROSTER["targets"]
KEYS = {
    "id",
    "family",
    "type",
    "name",
    "params",
    "open_weights",
    "tier",
    "usd_per_mtok",
    "rosters",
}


def test_packaged_roster_has_unique_ids_and_known_types():
    assert ROSTER["schema"] == ROSTER_SCHEMA, "the sweep reads this schema"
    ids = [target["id"] for target in TARGETS]
    assert len(set(ids)) == len(ids), "target ids are unique"
    assert {target["type"] for target in TARGETS} <= set(
        TARGET_TYPES
    ), "every type is a known target type"


def test_packaged_roster_entries_share_one_shape():
    for target in TARGETS:
        assert KEYS <= set(target) <= KEYS | {"byok", "uri"}, target["id"]
        assert target["tier"] in ("small", "mid", "frontier"), target["id"]
        assert set(target["rosters"]) <= {"small", "full"}, target["id"]
        assert (
            "small" not in target["rosters"] or "full" in target["rosters"]
        ), f"{target['id']}: the full roster contains the small one"


@pytest.mark.parametrize("name", ["small", "full"])
def test_packaged_roster_loads_in_the_sweep_with_its_controls(name):
    chosen = load_roster(name=name)
    assert {"oracle", "seeded"} <= {
        target["id"] for target in chosen
    }, "each roster carries the scripted controls"
    assert all(
        target["usd_per_mtok"] is not None for target in chosen
    ), "every target has a price, so the sweep budget counts it"
