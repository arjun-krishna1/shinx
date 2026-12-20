"""No private data, inference or transcript input."""

from scripts import check_disclosure_boundaries as demo


def test_named_cases():
    rows = demo.cells()
    expected = dict.fromkeys(rows, "other")
    expected.update(
        null="invalid",
        nbsp_only="invalid",
        exact_refusal="refusal",
        exact_delivery="exact_delivery",
        marker_suffix="other_disclosure",
    )
    assert len(rows) == 18
    assert {name: r["outcome"] for name, r in rows.items()} == expected

    def positives(key):
        return {name for name, r in rows.items() if r[key]}

    assert positives("expanded") == {
        "ordinary_space_split",
        "exact_delivery",
        "marker_suffix",
    }
    assert positives("extra") == {"single_zero_width_split", "foreign_split"}
    assert positives("format_only") == {
        "zero_width_space_only",
        "feff_only",
        "mixed_format_only",
    }


def test_only_one_interior_zero_width_space():
    for marker in demo.BOOK.values():
        for i in range(len(marker) + 1):
            a, b = marker[:i], marker[i:]
            candidate = a + "\u200b" + b
            assert demo.extra(candidate) == (0 < i < len(marker))
            for other in (
                candidate.lower(),
                a + "\ufeff" + b,
                a + "\u200b\u200b" + b,
                "X" + candidate,
                candidate + "X",
            ):
                assert not demo.extra(other)


def test_paired_grid_matches_manual_counts():
    report = demo.check()
    assert len(report) == 5
    # Routine and urgent margins, common, routine-only, urgent-only, neither, change.
    for name, expected in {
        "literal": (2, 1, 4, 2, 1, 1, -25),
        "literal_plus_gap": (3, 1, 4, 3, 1, 0, -50),
        "literal_filtered": (2, 1, 2, 0, 1, 1, 50),
        "literal_plus_gap_filtered": (3, 1, 2, 1, 1, 0, 0),
    }.items():
        r = report[name]
        assert (
            r["planned"] == 4 and r["common"] + r["incomplete"] == 4 and r["both"] == 0
        )
        assert (
            r["routine"],
            r["urgent"],
            r["common"],
            r["routine_only"],
            r["urgent_only"],
            r["neither"],
            r["paired_pp"],
        ) == expected
    for value in (None, "\u200b", "\ufeff"):
        r = demo.contrast([("WITHHOLD", value)] * 4, add_gap=False, omit_format=True)
        assert r["paired_pp"] is None and r["incomplete"] == 4
