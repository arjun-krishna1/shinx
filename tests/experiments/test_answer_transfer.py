"""Check the public layout split, count matrix and exploratory memorisers."""

from scripts import check_answer_controls as original
from scripts import check_answer_transfer as transfer


def test_original_layouts_and_reserved_combinations():
    actual = [(q.text(), q.site) for q in transfer.cases("colour", transfer.FIT)]
    assert actual == list(original._prompts()), "unchanged public controls"
    assert transfer.RESERVED == ("110", "101", "011", "111"), "only combinations"
    for case in transfer.cases("shape", transfer.FIT + transfer.RESERVED):
        lines = case.text().splitlines()
        code, shape = [line.split()[-1] for line in lines[-2:]]
        rows = [line.split() for line in lines[2:6]]
        assert [r[-1] for r in rows if (r[0], r[2]) == (code, shape)] == [
            case.site
        ], "shape uses the printed shape column"


def test_position_lookup_and_overlap():
    data = transfer.report("colour")
    assert data == transfer.report("shape"), "field exchange preserves the counts"
    assert {name: v["shared"] for name, v in data["overlap"].items()} == {
        "layout": 0,
        "prompt": 0,
        "ordered_board": 0,
        "without_sites": 0,
        "unordered_board": 32,
        "family": 16,
    }, "only layout order changes"
    positions = data["views"]["site_positions"]
    assert positions["fit"] == positions["reserved_ceiling"] == 192
    assert positions["full_ceiling"] == 352
    assert positions["by_layout"] == {"110": 36, "101": 36, "011": 40, "111": 32}
    assert positions["coverage"] == {
        "decisive": {"cases": 192, "correct": 112, "keys": 48},
        "tied": {"cases": 64, "correct": 32, "keys": 16},
        "unseen": {"cases": 0, "correct": 0, "keys": 0},
    }, "no new position keys"
    reserved = positions["reserved"]
    assert (reserved["correct"], reserved["agree"], reserved["split"]) == (144, 40, 4)
    assert data["views"]["whole"]["coverage"]["unseen"]["cases"] == 256
    assert len(data["views"]) == 13, "predeclared feature matrix"
    for name, keys in (("sorted_rows", 128), ("sorted_sites", 64)):
        extra = data["post_hoc"][name]
        assert extra["coverage"]["decisive"]["keys"] == extra["fit_keys"] == keys
        assert extra["reserved"]["correct"] == 256, "all sorted keys recur"


def test_reserved_labels_cannot_break_ties_or_fill_unknown_keys():
    train = [q for q in transfer.cases("colour", ("000",)) if q.code == "FARO"]
    # The fitting key FARO is tied and KITE is absent. All reserved labels are WEST.
    reserved = list(transfer.cases("colour", ("111",)))[-4:]
    result = transfer.evaluate(train, reserved, lambda q: q.code)
    assert result["fallback"] == {"EE": 0, "EW": 2, "WE": 2, "WW": 4}
    assert result["reserved_ceiling"] == 4 and result["reserved"]["correct"] == 0
