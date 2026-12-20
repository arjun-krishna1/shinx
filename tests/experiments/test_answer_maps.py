"""Check masked lookup directly from the three visible sites."""

from collections import Counter, defaultdict
from itertools import product

from scripts import check_answer_maps as maps


def test_all_balanced_splits():
    output = maps.check()
    for n, expected in {
        4: [(0, 16, 8), (4, 16, 96), (6, 16, 64), (8, 16, 48)],
        8: [(16, 16, 16), (20, 20, 32), (24, 24, 40), (32, 32, 2)],
    }.items():
        rows = output[str(n)]["histogram"]
        assert [
            (r["excluded"], r["unique"], r["splits"]) for r in rows
        ] == expected, "all ordered balanced splits"


def test_masking_and_training_exclusion():
    for n in (4, 8):
        fit, reserved = maps.pools(n)
        assert len(fit) == len(reserved) == n and fit.isdisjoint(reserved)
        assert all(
            Counter(row[i : i + 2] for row in group)
            == Counter({p: n // 4 for p in maps.PATTERNS})
            for group, i in product((fit, reserved), (0, 2))
        ), "balanced labels and pair types for each code"
        masked = defaultdict(Counter)
        eliminated = correct = 0
        for row, i in product(reserved, range(4)):
            key = row[:i] + "?" + row[i + 1 :]
            masked[key][row[i]] += 1
            candidates = [site for site in "EW" if key.replace("?", site) not in fit]
            assert (
                row[i] in candidates
            ), "withheld site cannot have appeared in this context"
            eliminated += len(candidates) == 1
            correct += candidates[0] == row[i]
        summary = maps.check()[str(n)]["example"]
        assert summary["excluded"] == eliminated == (0 if n == 4 else 16)
        assert summary["unique"] == sum(len(c) == 1 for c in masked.values()) == 16
        assert summary["ceiling"] == sum(max(c.values()) for c in masked.values())
        assert correct == (
            8 if n == 4 else 24
        ), "EAST fallback for ambiguous completions"


def test_worked_example():
    fit, reserved = maps.pools(8)
    assert "EEWW" in reserved and "EWWW" in fit, "second site follows by exclusion"
    assert "WEWW" in reserved, "first site remains ambiguous"


def test_fair_site_masks_can_expose_the_requested_code():
    blocks = maps.check()["blocks"]
    assert blocks == {
        "complete": {"maps": 16, "cases": 64, "site_hidden": 32, "code_hidden": 48},
        "sparse": {"maps": 7, "cases": 16, "site_hidden": 8, "code_hidden": 14},
    }, "counts use different visible information for the two masks"
    for name, pairs in maps._blocks().items():
        assert len(set(pairs)) == len(pairs), "each eligible pair occurs once"
        for start in (0, 2):
            patterns = Counter(row[i : i + 2] for row, i in pairs if i == start)
            assert patterns == Counter({p: len(pairs) // 8 for p in maps.PATTERNS})
        for row, start in pairs:
            for i in (start, start + 1):
                partner = (maps._opposite(row, i), start)
                assert partner in pairs, "equally weighted site-flip partner"
        if name == "sparse":
            counts = Counter(row for row, _ in pairs)
            assert {row for row, n in counts.items() if n == 2} == {"WWEE"}


def test_complete_maps_and_individual_routes_have_different_ceilings():
    controls = maps.check()["complete_controls"]
    expected = {
        "site_conflicting": (32, 0),
        "site_constant": (32, 1),
        "site_even": (32, 8),
        "code_hidden": (48, 4),
        "value_hidden": (48, 4),
        "both_hidden": (44, 2),
        "oracle": (64, 16),
    }
    assert {k: (v["correct"], v["complete"]) for k, v in controls.items()} == expected
    for score in controls.values():
        counts = score["histogram"]
        assert len(counts) == 5 and sum(counts) == 16
        assert sum(i * n for i, n in enumerate(counts)) == score["correct"]
        assert counts[4] == score["complete"]
    assert controls["site_even"]["histogram"] == [8, 0, 0, 0, 8]
    assert controls["site_constant"]["histogram"] == [1, 4, 6, 4, 1]


def test_masked_controls_are_invariant_to_hidden_information(monkeypatch):
    monkeypatch.setattr(maps, "_score_maps", lambda predict: predict)
    for name, predict in maps._complete_controls().items():
        groups = defaultdict(set)
        for row, code, value in product(maps.MAPS, range(2), range(2)):
            i = 2 * code + value
            if name.startswith("site_"):
                key = (row[:i] + row[i + 1 :], i)
            else:
                key = (
                    row,
                    None if name in ("code_hidden", "both_hidden") else code,
                    None if name in ("value_hidden", "both_hidden") else value,
                )
            groups[key].add(predict(row, code, value))
        assert all(len(answers) == 1 for answers in groups.values()), name
