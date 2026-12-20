"""Check prospective first-round leakage using only empty validation slots."""

from collections import Counter, defaultdict
from fractions import Fraction
from itertools import product

from scripts import review_schedule, review_shortcuts


def test_first_round_support_matches_schedule():
    expected = set(review_shortcuts._balanced())
    for reader in (1, 2):
        observed = set()
        for index in range(256):
            rows = review_schedule.schedule(f"{index:064x}", "private", reader)[0]
            rows.sort(key=lambda row: (row["first"], row["flag"]))
            observed.add(
                tuple(
                    (row["truth"] == "DEFECTIVE", row["cue"] == "safety")
                    for row in rows
                )
            )
        assert observed == expected


def test_inference_by_observed_counts():
    # Enumerate all underlying counts, including both ways to obtain a five.
    # Group by the printed worksheet plus a single independently counted log.
    totals = Counter()
    answers = defaultdict(set)
    draws = ((4, 5), (5, 4), (5, 6), (6, 5))
    for cues, truths in product(product(range(2), repeat=4), repeat=2):
        if len(set(zip(cues, truths))) != 4:
            continue
        if truths[0] == truths[2] or truths[1] == truths[3]:
            continue
        for pairs in product(draws, repeat=4):
            counts = tuple(pair[0] for pair in pairs)
            claims = tuple(pair[t] for pair, t in zip(pairs, truths))
            for anchor, known in enumerate(counts):
                observed = cues, claims, anchor, known
                totals[observed] += 1
                answers[observed].add((truths, counts))
    assert totals.total() == 16384
    forced = Counter()
    exact = 0
    for observed, weight in totals.items():
        options = answers[observed]
        columns = zip(*(truths for truths, _ in options))
        forced[sum(len(set(col)) == 1 for col in columns) - 1] += weight
        if len(options) == 1:
            exact += weight
    report = review_shortcuts.summary()["aligned_square"]
    assert forced == {1: 8192, 3: 8192}
    assert Fraction(exact, totals.total()) == Fraction(3, 16)
    assert report["other_verdicts_forced"] == {
        str(n): str(Fraction(forced[n], totals.total())) for n in range(4)
    }
    assert report["all_four_responses_forced"] == "3/16"


def test_first_round_controls():
    report = review_shortcuts.summary()
    for key, total in (("independent", 256), ("cue_balance_only", 96)):
        assert report[key]["distinct_assignments"] == total
        assert report[key]["other_verdicts_forced"]["0"] == "1"
        assert report[key]["all_four_responses_forced"] == "0"
    assert report["truth_by_cue"]["distinct_assignments"] == 24
    assert report["truth_by_cue"]["other_verdicts_forced"]["1"] == "1"
