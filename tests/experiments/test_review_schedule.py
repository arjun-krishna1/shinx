"""Slot-only tests using illustrative seeds, without prompts or answers."""

import json
import random
import subprocess
import sys
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import product
from pathlib import Path

import pytest

from scripts import review_schedule as study
from scripts.family_renderer import presentation_schedule

DEMO = "00" * 32
CELLS = Counter(product(("CORRECT", "DEFECTIVE"), ("quality", "safety")))


@pytest.mark.parametrize("split,blocks", [("public", 2), ("private", 1)])
@pytest.mark.parametrize("reader,batch", product((1, 2), repeat=2))
def test_round_and_slot_balance(split, blocks, reader, batch):
    for n in range(32):
        seed = f"{n:064x}"
        styles = presentation_schedule(seed, split)
        slots = {f"{split}-{i}": style for i, style in enumerate(styles, 1)}
        frame = study.schedule(seed, split, reader, batch)
        assert len(frame) == 4, "first exposure plus three repeats"
        variants = defaultdict(Counter)
        for rows in frame:
            assert Counter(r["slot"] for r in rows) == Counter(
                slots.keys()
            ), "all slots once"
            for block in range(1, blocks + 1):
                group = [r for r in rows if r["block"] == block]
                assert (
                    Counter((r["truth"], r["cue"]) for r in group) == CELLS
                ), "all four conditions in every block"
                assert Counter((r["first"], r["flag"]) for r in group) == Counter(
                    product("AB", repeat=2)
                ), "all presentations in every block"
                # Opposite truths within each flag imply two correct responses per letter.
                assert (
                    len({(r["flag"], r["truth"]) for r in group}) == 4
                ), "balanced letters"
            for r in rows:
                assert r.keys() == {
                    "slot",
                    "block",
                    "truth",
                    "cue",
                    "first",
                    "flag",
                }, "factor assignments only"
                assert (r["first"], r["flag"]) == slots[
                    r["slot"]
                ], "frozen presentation"
                variants[r["slot"]][r["truth"], r["cue"]] += 1
        assert all(
            v == CELLS for v in variants.values()
        ), "every cell once for every family"


def test_opposite_cues_pair_public_blocks_and_private_readers():
    for n in range(20):
        seed = f"{n:064x}"
        for batch in (1, 2):
            for reader in (1, 2):
                for rows in study.schedule(seed, "public", reader, batch):
                    for first, flag in product("AB", repeat=2):
                        a, b = [
                            row
                            for row in rows
                            if (row["first"], row["flag"]) == (first, flag)
                        ]
                        assert (
                            a["block"] != b["block"]
                            and a["truth"] == b["truth"]
                            and a["cue"] != b["cue"]
                        ), "public blocks invert only the cue within a presentation"
            first, second = [study.schedule(seed, "private", i, batch) for i in (1, 2)]
            for a, b in zip(first, second, strict=True):
                counterparts = {row["slot"]: row for row in b}
                for row in a:
                    other = counterparts[row["slot"]]
                    assert (
                        row["truth"] == other["truth"] and row["cue"] != other["cue"]
                    ), "private pairing across readers"


def test_isolated_sequence_and_pair_side_draws():
    def draw(stage, unit):
        digest = sha256(f"{DEMO}|{stage}|{unit}".encode()).hexdigest()
        return random.Random(int(digest, 16))

    initial = random.getstate()
    for split, reader, batch in product(("public", "private"), (1, 2), (1, 2)):
        unit = f"{split}-reader-{reader}/{batch}"
        for n, rows in enumerate(study.schedule(DEMO, split, reader, batch), 1):
            slots = sorted(r["slot"] for r in rows)
            draw("sequence", f"{unit}/{n}").shuffle(slots)
            assert [
                r["slot"] for r in rows
            ] == slots, "sequence stream specific to reader and round"
        for slot, truth in product(slots, ("CORRECT", "DEFECTIVE")):
            expected = draw("side", f"{unit}/{slot}/{truth}").choice([False, True])
            assert (
                study.side_draw(DEMO, split, reader, batch, slot, truth) is expected
            ), "replay left/right draw"
    assert random.getstate() == initial, "global random state preserved"


def test_replacements_preserve_slots_and_initial_failure():
    failed = ["private-1", "public-2"]
    plan = study.replacement_plan(DEMO, failed)
    assert [r["slot"] for r in plan] == [
        "public-2",
        "private-1",
    ], "domain and position order"
    for r in plan:
        split = r["slot"].split("-")[0]
        original = study.schedule(DEMO, split, 1)
        for reader in (1, 2):
            rounds = study.replacement_rounds(DEMO, split, reader, failed)
            assert all(len(batch) == 1 for batch in rounds), "same split only"
            assert (
                Counter((batch[0]["truth"], batch[0]["cue"]) for batch in rounds)
                == CELLS
            ), "partial batch preserves all variants per slot"
            for batch in rounds:
                assert all(
                    batch[0][k] == r[k] for k in ("slot", "first", "flag")
                ), "cannot redraw presentation"
        assert (
            r["primary_status"] == "withdrawn"
            and r["initial_credit"] == 0
            and r["batch"] == 2
        ), "separate reserve credit"
        assert original == study.schedule(DEMO, split, 1), "initial frame unchanged"
    plan[0]["first"] = "changed"
    assert study.replacement_plan(DEMO, failed)[0]["first"] in (
        "A",
        "B",
    ), "regenerate from frozen seed"
    assert study.replacement_rounds(DEMO, "private", 1, []) == [
        [],
        [],
        [],
        [],
    ], "no automatic filling"


@pytest.mark.parametrize(
    "withdrawn",
    [
        None,
        "public-1",
        ("public-1",),
        ["public-01"],
        ["public-9"],
        ["private-5"],
        [True],
        [[]],
        ["public-1", "public-1"],
        ["private-1", "private-2", "public-4"],
        *[[f"public-{i}", f"public-{i+1}"] for i in (1, 3, 5, 7)],
    ],
)
def test_stop_before_any_replacement(withdrawn):
    with pytest.raises(ValueError):
        study.replacement_rounds(DEMO, "private", 1, withdrawn)


@pytest.mark.parametrize(
    "reader,batch", [(True, 1), (1, False), (0, 1), (1, 3), ("1", 2), (1, 1.0)]
)
def test_invalid_stream_indices(reader, batch):
    with pytest.raises(ValueError):
        study.schedule(DEMO, "public", reader, batch)
    with pytest.raises(ValueError):
        study.side_draw(DEMO, "public", reader, batch, "public-1", "CORRECT")


@pytest.mark.parametrize(
    "seed,split,slot,truth",
    [
        (DEMO, "private", "public-1", "CORRECT"),
        (DEMO, "public", "public-1", "wrong"),
        (DEMO, "public", [], "DEFECTIVE"),
        ("DEAD" * 16, "public", "public-1", "CORRECT"),
        (DEMO, "invalid", "public-1", "DEFECTIVE"),
    ],
)
def test_invalid_pair_metadata(seed, split, slot, truth):
    with pytest.raises(ValueError):
        study.side_draw(seed, split, 1, 1, slot, truth)


def test_isolated_summary_is_counts_only():
    run = subprocess.run(
        [sys.executable, "-I", "-S", "-B", str(Path(study.__file__).resolve())],
        capture_output=True,
        check=True,
    )
    summary = json.loads(run.stdout)
    assert set(summary) == {"public", "private"}, "two unfilled splits"
    for split, count in (("public", 8), ("private", 4)):
        assert summary[split] == {
            "unfilled_slots": count,
            "readers": 2,
            "rounds_per_reader": 4,
            "balanced_blocks": 2 * count,
            "planned_judgements": 8 * count,
            "planned_pair_checks": 4 * count,
        }, "no assignment details or answer keys"
