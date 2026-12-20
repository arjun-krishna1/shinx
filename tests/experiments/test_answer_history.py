"""Exhaust the public maps under the distinct history and order assumptions."""

from collections import Counter
from itertools import combinations, permutations, product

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


def test_balancing_positions_can_still_expose_the_hidden_value():
    schedules = history._schedules()
    expected = {
        "rotation": (64, 240, 48),
        "linked": (64, 192, 40),
        "independent": (128, 384, 72),
    }
    assert schedules.keys() == expected.keys()
    for name, orders in schedules.items():
        assert len(set(orders)) == len(orders)
        assert all(sorted(order) == list(range(4)) for order in orders)
        for column in zip(*orders):
            assert Counter(column) == Counter({i: len(orders) // 4 for i in range(4)})
        # Give the rule the full visible table and the code prefix up to each
        # turn. Rotation needs a correct first guess. For the two other
        # designs, the first code already determines the entire code order.
        turns = {}
        sessions = {}
        for sites, order in product(maps.MAPS, orders):
            codes = tuple(i // 2 for i in order)
            labels = "".join(sites[i] for i in order)
            for k, label in enumerate(labels, 1):
                turns.setdefault((sites, codes[:k]), Counter())[label] += 1
            outcome = labels[0] if name == "rotation" else labels
            sessions.setdefault((sites, codes[0]), Counter())[outcome] += 1
        score = history._schedule_score(orders)
        assert (score["sessions"], score["routes"], score["complete"]) == expected[name]
        assert score["routes"] == sum(max(c.values()) for c in turns.values())
        assert score["complete"] == sum(max(c.values()) for c in sessions.values())


def test_independent_swaps_within_each_visible_order():
    expected = {"rotation": 1, "linked": 2, "independent": 4}
    for name, orders in history._schedules().items():
        orientations = {}
        for order in orders:
            codes = tuple(i // 2 for i in order)
            first = tuple(order.index(i) < order.index(i + 1) for i in (0, 2))
            orientations.setdefault(codes, set()).add(first)
        assert {len(values) for values in orientations.values()} == {expected[name]}


def _best_whole_sessions(events, turn=0):
    # A perfect session must survive the current guess. The next visible
    # code can separate its surviving histories, without answer feedback.
    if turn == 4:
        return len(events)
    total = 0
    for code in {codes[turn] for codes, _ in events}:
        options = []
        for guess in "EW":
            survivors = [
                (codes, labels)
                for codes, labels in events
                if codes[turn] == code and labels[turn] == guess
            ]
            options.append(_best_whole_sessions(survivors, turn + 1))
        total += max(options)
    return total


def test_whole_session_ceiling_for_every_balanced_four_order_schedule():
    def perfect(orders):
        return sum(
            _best_whole_sessions(
                [
                    (tuple(i // 2 for i in order), tuple(sites[i] for i in order))
                    for order in orders
                ]
            )
            for sites in maps.MAPS
        )

    orders = tuple(permutations(range(4)))
    counts = Counter(
        perfect(rows)
        for rows in combinations(orders, 4)
        if all(len(set(column)) == 4 for column in zip(*rows))
    )
    assert counts == {40: 16, 48: 8}
    assert perfect(orders) == 216
    assert perfect(history._schedules()["independent"]) == 72


def test_prediction_memory_with_independent_swaps():
    orders = history._schedules()["independent"]
    isolated = history._score("value", "isolated", orders)
    assert (isolated["routes"], isolated["complete"]) == (384, 32)
    for feedback, expected in ((False, 384), (True, 448)):
        routes = perfect = 0
        for sites, order in product(maps.MAPS, orders):
            previous = "E"
            hits = 0
            for index in order:
                code, table = history._view("value", sites, index)
                a, b = table[2 * code : 2 * code + 2]
                guess = a if a == b else ("W" if previous == "E" else "E")
                correct = guess == sites[index]
                hits += correct
                previous = guess
                if feedback and not correct:
                    previous = "W" if guess == "E" else "E"
            routes += hits
            perfect += hits == 4
        assert (routes, perfect) == (expected, 72)


def _metadata_ceilings(reveal):
    orders = history._schedules()["independent"]
    ungraded, graded, whole = {}, {}, {}
    for sites in maps.MAPS:
        for index, order in enumerate(orders):
            # With adjacent pairs the first code fixes the visible code sequence.
            view = sites, order[0] // 2, reveal(index)
            answers = tuple(sites[i] for i in order)
            whole.setdefault(view, Counter())[answers] += 1
            for turn, answer in enumerate(answers):
                ungraded.setdefault((view, turn), Counter())[answer] += 1
                # A binary guess and its correctness identify that turn's answer.
                graded.setdefault((view, answers[:turn]), Counter())[answer] += 1
    return tuple(
        sum(max(counts.values()) for counts in group.values())
        for group in (ungraded, graded, whole)
    )


def test_metadata_can_reveal_the_order_despite_balanced_positions():
    assert _metadata_ceilings(lambda j: None) == (384, 448, 72)
    assert _metadata_ceilings(lambda j: (j ^ (j >> 1)) % 2) == (384, 464, 80)
    assert _metadata_ceilings(lambda j: j % 2) == (448, 480, 96)
    assert _metadata_ceilings(lambda j: j % 4) == (512, 512, 128)
    bits = Counter(
        _metadata_ceilings(selected.__contains__)
        for selected in combinations(range(8), 4)
    )
    assert bits == {
        (384, 448, 72): 2,
        (384, 464, 80): 4,
        (416, 472, 88): 16,
        (448, 480, 96): 48,
    }
