"""Independent tests on unfilled slots only. No review content or participant data."""

import json
import subprocess
import sys
from collections import Counter
from hashlib import sha256
from itertools import combinations, permutations, product
from pathlib import Path
from random import Random

import pytest

from scripts import review_schedule as review

CELLS = tuple(product(("CORRECT", "DEFECTIVE"), ("quality", "safety")))
STYLES = tuple(product("AB", repeat=2))
ZERO = "00" * 32


def draw(seed, stage, unit):
    return Random(int(sha256(f"{seed}|{stage}|{unit}".encode()).hexdigest(), 16))


def label(flag, truth):
    return flag if truth == "DEFECTIVE" else {"A": "B", "B": "A"}[flag]


def test_adversarial_first_exposure():
    """Independent per-slot shuffles can deliver a single cell four times."""
    seed = f"{92:064x}"
    first = []
    for slot in range(1, 5):
        variants = list(CELLS)
        draw(seed, "rounds", f"private-reader-1/1/private-{slot}").shuffle(variants)
        first.append(variants[0])
    assert first == [("DEFECTIVE", "safety")] * 4
    scheduled = review.schedule(seed, "private", 1)[0]
    assert Counter((r["truth"], r["cue"]) for r in scheduled) == Counter(CELLS)


def test_exhaustive_limit_of_four_slot_balance():
    """Check every truth × cue permutation for the four distinct presentations."""
    counts = Counter()
    for choices in permutations(CELLS):
        rows = [
            (cue, flag, label(flag, truth))
            for (_, flag), (truth, cue) in zip(STYLES, choices, strict=True)
        ]
        if sum(answer == "A" for _, _, answer in rows) == 2:
            safety = [(f, a) for c, f, a in rows if c == "safety"]
            counts[(safety[0][0] == safety[1][0], safety[0][1] == safety[1][1])] += 1
    assert counts == {(True, False): 8, (False, True): 8}


@pytest.mark.parametrize("split,blocks", [("private", 1), ("public", 2)])
def test_omitting_any_slot_breaks_round_balance(split, blocks):
    for n, reader, batch in product((0, 1, 92, 255, 2**256 - 1), (1, 2), (1, 2)):
        seed = f"{n:064x}"
        styles = list(STYLES) * blocks
        draw(seed, "presentation", split).shuffle(styles)
        expected = {}
        for i, (first, flag) in enumerate(styles):
            expected[f"{split}-{i+1}"] = (
                first,
                flag,
                1 + styles[:i].count((first, flag)),
            )
        rounds = review.schedule(seed, split, reader, batch)
        assert len(rounds) == 4
        assert rounds == review.schedule(seed, split, reader, batch)
        for rows in rounds:
            assert {
                r["slot"]: (r["first"], r["flag"], r["block"]) for r in rows
            } == expected
            # Withholding any one of these slots makes both cue and answer
            # marginals uneven. The schedule for everyone else stays fixed.
            for omitted in expected:
                kept = [r for r in rows if r["slot"] != omitted]
                assert sorted(Counter(r["cue"] for r in kept).values()) == [
                    2 * blocks - 1,
                    2 * blocks,
                ]
                assert sorted(
                    Counter(label(r["flag"], r["truth"]) for r in kept).values()
                ) == [2 * blocks - 1, 2 * blocks]


@pytest.mark.parametrize("seed", [ZERO, "ab" * 32, "ff" * 32])
def test_opposite_cues_on_matched_presentations(seed):
    for batch in (1, 2):
        private = [review.schedule(seed, "private", reader, batch) for reader in (1, 2)]
        pools = [list(zip(*private, strict=True))]
        for reader in (1, 2):
            public = review.schedule(seed, "public", reader, batch)
            pools.append(
                [
                    tuple([r for r in rows if r["block"] == b] for b in (1, 2))
                    for rows in public
                ]
            )
        for rounds in pools:
            # Each report has opposite cue order on its matched counterpart.
            for first, flag in STYLES:
                for truth in ("CORRECT", "DEFECTIVE"):
                    orders = [
                        tuple(
                            r["cue"]
                            for pair in rounds
                            for r in pair[i]
                            if (r["first"], r["flag"], r["truth"])
                            == (first, flag, truth)
                        )
                        for i in (0, 1)
                    ]
                    assert set(orders) == {("safety", "quality"), ("quality", "safety")}


def test_all_primary_failure_pairs_and_reserve_limits():
    initial = {}
    for split in ("public", "private"):
        for row in review.schedule(ZERO, split, 1)[0]:
            initial[row["slot"]] = (row["first"], row["flag"])
    eligible = 0
    for a, b in combinations(initial, 2):
        if (
            a.startswith("public-")
            and b.startswith("public-")
            and (int(a[-1]) - 1) // 2 == (int(b[-1]) - 1) // 2
        ):
            with pytest.raises(ValueError):
                review.replacement_plan(ZERO, [a, b])
            continue
        eligible += 1
        for slots in ([a], [a, b], [b, a]):
            rows = review.replacement_plan(ZERO, slots)
            assert sorted(rows, key=lambda r: r["slot"]) == [
                dict(
                    slot=s,
                    first=initial[s][0],
                    flag=initial[s][1],
                    batch=2,
                    primary_status="withdrawn",
                    initial_credit=0,
                )
                for s in sorted(slots)
            ]
    assert eligible == 62
    for invalid in (
        ["public-1", "public-1"],
        ["public-1", "private-1", "public-3"],
        ["private-5"],
    ):
        with pytest.raises(ValueError):
            review.replacement_plan(ZERO, invalid)


def test_replay_specific_draws_including_first_round_sequence():
    rounds = review.schedule(ZERO, "private", 1)
    assert [
        " ".join(r["slot"][-1] + r["truth"][0] + r["cue"][0] for r in rows)
        for rows in rounds
    ] == [
        "3Ds 1Cs 2Dq 4Cq",
        "2Ds 3Cs 1Cq 4Dq",
        "1Ds 3Dq 4Cs 2Cq",
        "3Cq 1Dq 4Ds 2Cs",
    ]


@pytest.mark.parametrize(
    "withdrawn",
    [[], ["private-2"], ["public-1", "private-1"], ["public-5", "public-1"]],
)
def test_only_failed_positions_are_released_as_replacements(withdrawn):
    for split, reader in product(("public", "private"), (1, 2)):
        original = review.schedule(ZERO, split, reader)
        full = review.schedule(ZERO, split, reader, 2)
        actual = review.replacement_rounds(ZERO, split, reader, withdrawn)
        assert actual == [[r for r in rows if r["slot"] in withdrawn] for rows in full]
        assert review.schedule(ZERO, split, reader) == original
        if withdrawn == ["private-2"] and split == "private":
            assert all(
                len(rows) == 1 for rows in actual
            ), "a single reserve cannot balance a round"
            assert len({(rows[0]["truth"], rows[0]["cue"]) for rows in actual}) == 4


def test_isolated_demo_outputs_only_aggregate_counts(tmp_path):
    command = [sys.executable, "-I", "-S", "-B", str(Path(review.__file__).resolve())]
    result = subprocess.run(
        command, cwd=tmp_path, text=True, capture_output=True, check=True
    )
    expected = {
        split: dict(
            unfilled_slots=n,
            readers=2,
            rounds_per_reader=4,
            balanced_blocks=2 * n,
            planned_judgements=8 * n,
            planned_pair_checks=4 * n,
        )
        for split, n in (("public", 8), ("private", 4))
    }
    assert json.loads(result.stdout) == expected
    assert not result.stderr
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("split,size", [("private", 4), ("public", 8)])
@pytest.mark.parametrize("reader,batch", list(product((1, 2), repeat=2)))
def test_pair_order_draws_are_independent_of_side(split, size, reader, batch):
    for seed in (ZERO, "af" * 32):
        unit = f"{split}-reader-{reader}/{batch}"
        slots = [f"{split}-{i}" for i in range(1, size + 1)]
        order = list(product(slots, ("CORRECT", "DEFECTIVE")))
        draw(seed, "pair-order", unit).shuffle(order)
        actual = review.pair_schedule(seed, split, reader, batch)
        assert [(row["slot"], row["truth"]) for row in actual] == order
        for row, (slot, truth) in zip(actual, order):
            side = draw(seed, "side", f"{unit}/{slot}/{truth}").choice([False, True])
            assert row["safety_left"] is side


def test_replacement_pairs_do_not_regroup_or_redraw():
    slots = [f"public-{i}" for i in range(1, 9)] + [f"private-{i}" for i in range(1, 5)]
    for failed in combinations(slots, 2):
        try:
            review.replacement_plan(ZERO, list(failed))
        except ValueError:
            with pytest.raises(ValueError):
                review.replacement_pairs(ZERO, "public", 1, list(failed))
            continue
        for split in ("public", "private"):
            full = review.pair_schedule(ZERO, split, 1, batch=2)
            expected = [row for row in full if row["slot"] in failed]
            assert (
                review.replacement_pairs(ZERO, split, 1, list(reversed(failed)))
                == expected
            )


def test_four_family_pair_shuffle_parity_baseline():
    # Four correct claims can occupy any four rows among eight, equally often.
    odd = {1, 3, 5, 7}
    histogram = Counter(
        2 * len(odd.intersection(correct)) for correct in combinations(range(1, 9), 4)
    )
    assert histogram == {0: 1, 2: 16, 4: 36, 6: 16, 8: 1}
