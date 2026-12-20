"""Exhaust the public maps under the distinct history and order assumptions."""

from collections import Counter
from itertools import permutations, product

from scripts import check_answer_history as history, check_answer_maps as maps


def test_order_averages_and_baselines():
    result = history.check()
    assert result["sessions"] == 384 and result["routes"] == 1536
    controls = maps._complete_controls()
    for mask, name in [("site", "site_even"), ("value", "value_hidden")]:
        assert result[mask]["isolated"]["histogram"] == [
            n * 24 for n in controls[name]["histogram"]
        ]
    for mask, rule, routes, complete in [
        ("site", "prediction", 44, 2),
        ("site", "indexed", 56, 8),
        ("site", "feedback", 56, 8),
        ("value", "per_code", 48, 9),
        ("value", "feedback", 56, 9),
    ]:
        score = result[mask][rule]
        assert score["routes"] == 24 * routes
        assert score["complete"] == 24 * complete
        assert sum(score["histogram"]) == 384


def test_fixed_order_exposes_the_hidden_value():
    fixed = history.check()["fixed_order"]
    assert fixed["value_per_code"]["routes"] == fixed["routes"] == 64
    counts = Counter()
    for order in permutations(range(4)):
        score = history._score("value", "per_code", [order])
        counts[score["routes"], score["complete"]] += 1
    assert counts == {(64, 16): 6, (48, 8): 12, (32, 4): 6}


def test_indexed_prediction_recovers_every_later_site():
    for letters, order in product(maps.MAPS, permutations(range(4))):
        sites = tuple("EW".index(s) for s in letters)
        predict = history._site("indexed")
        for turn, i in enumerate(order):
            view = history._view("site", sites, i)
            flipped = sites[:i] + (1 - sites[i],) + sites[i + 1 :]
            assert view == history._view("site", flipped, i)
            guess = predict(view, None)
            if turn:
                assert guess == sites[i]
            else:
                assert (guess == sites[i]) == (letters.count("W") % 2 == 0)


def test_no_feedback_for_history_rules(monkeypatch):
    seen = []

    def record(view, previous_correct):
        assert previous_correct is None
        seen.append(view)
        return 0

    monkeypatch.setattr(history, "_value", lambda mode: record)
    sites = (1, 0, 0, 1)
    history._session("value", "per_code", sites, [1, 3, 2, 0])
    assert seen == [(code, sites) for code in [0, 1, 1, 0]]
