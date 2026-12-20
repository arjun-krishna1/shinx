"""Cross-domain dependence can defeat a feasible allocation of 20 positions."""

from collections import Counter
from itertools import combinations, product

import pytest

from scripts.family_roster import check_roster
from scripts.review_schedule import replacement_plan

DOMAINS = ("transport", "food service", "recreation", "household maintenance")
IDS = tuple(f"demo-{i:04d}" for i in range(25))
PEOPLE = dict(zip(IDS, (0, 0, 1, 1, 2, 2, 3, 3, 0) + tuple(range(4)) * 4, strict=True))
AUTHORS = [(k, DOMAINS[d]) for k, d in PEOPLE.items()]
LINKS = [(IDS[i], IDS[j]) for i, j in [(0, 2), (2, 1), (3, 4), (5, 6), (7, 8)]]
GROUPS = (IDS[:3], IDS[3:5], IDS[5:7], IDS[7:9]) + tuple((k,) for k in IDS[9:])
SEED = "0" * 63 + "1"


def test_feasible_allocation_cannot_override_draw():
    assert tuple(Counter(PEOPLE.values()).values()) == (7, 6, 6, 6)
    ways = list(product(*GROUPS))
    assert len(ways) == 24
    assert sum(len({PEOPLE[k] for k in row[:4]}) == 4 for row in ways) == 3
    stop = check_roster("0" * 64, AUTHORS, LINKS)
    assert stop["components"] == GROUPS
    assert stop["representatives"] == (IDS[0], IDS[3], IDS[6], IDS[7], *IDS[9:])
    assert stop["retained"] == dict(zip(DOMAINS, (5, 5, 4, 6)))
    assert stop["shortfalls"] == dict(zip(DOMAINS, (0, 0, 1, 0)))
    assert stop["ready"] is False and stop["slots"] == {}


def test_representative_draw_and_split_positions():
    result = check_roster(SEED, AUTHORS, LINKS)
    assert result["ready"] is True
    assert result["representatives"] == (IDS[2], IDS[4], IDS[6], IDS[8], *IDS[9:])
    expected = [
        (13, 9, 21, 8, 17),
        (10, 2, 22, 18, 14),
        (11, 4, 19, 15, 23),
        (24, 20, 6, 16, 12),
    ]
    assert (
        result["order"]
        == result["slots"]
        == {d: tuple(IDS[k] for k in row) for d, row in zip(DOMAINS, expected)}
    )
    repeated = AUTHORS[::-1] + [AUTHORS[2]] * 3
    assert (
        check_roster(SEED, repeated, [(b, a) for a, b in LINKS[::-1]] + LINKS) == result
    )


def test_reserves_match_the_slot_schedule():
    # Independent positional crosswalk. The schedule alone has no author IDs.
    slots = check_roster(SEED, AUTHORS, LINKS)["slots"]
    primaries, reserve = {}, {}
    for i, domain in enumerate(DOMAINS):
        a, b, c, public_reserve, private_reserve = slots[domain]
        names = [f"public-{2*i+1}", f"public-{2*i+2}", f"private-{i+1}"]
        primaries.update(zip(names, (a, b, c)))
        reserve.update(zip(names, (public_reserve, public_reserve, private_reserve)))
    assert len(set(primaries.values()) | set(reserve.values())) == 20
    accepted = 0
    for n in range(13):
        for failure in combinations(primaries, n):
            invited = [reserve[k] for k in failure]
            if n > 2 or len(set(invited)) < n:
                with pytest.raises(ValueError):
                    replacement_plan(SEED, list(failure))
                continue
            plan = replacement_plan(SEED, list(reversed(failure)))
            assert [r["slot"] for r in plan] == list(failure)
            assert all(r["initial_credit"] == 0 for r in plan)
            accepted += 1
    assert accepted == 1 + 12 + 62


def test_projection_through_an_ineligible_collaborator():
    # A linked to excluded B linked to C. After screening, A and C still
    # share a component. Dropping B before the traversal loses this link.
    eligible = [(IDS[k], DOMAINS[k // 5]) for k in range(20)]
    full = check_roster(
        SEED,
        eligible + [(IDS[20], DOMAINS[1])],
        [(IDS[0], IDS[20]), (IDS[20], IDS[1])],
    )
    assert full["components"][0] == (IDS[0], IDS[1], IDS[20])
    naive = check_roster(SEED, eligible, [])
    joined = check_roster(SEED, eligible, [(IDS[0], IDS[1])])
    assert naive["ready"] is True and len(naive["components"]) == 20
    assert joined["ready"] is False and len(joined["components"]) == 19
    assert joined["shortfalls"]["transport"] == 1

    projected = check_roster(
        SEED,
        eligible + [(IDS[20], DOMAINS[1])],
        [(IDS[0], IDS[20]), (IDS[20], IDS[1])],
        excluded=[IDS[20]],
    )
    assert projected == joined


def test_exclude_before_drawing_and_sort_by_lowest_eligible_id():
    # Removing the old first component member changes the draw unit and
    # order. The component itself must survive until after traversal.
    seed = "0" * 64
    remaining = AUTHORS[1:-1]
    links = [(IDS[0], IDS[4]), (IDS[0], IDS[6])]
    result = check_roster(seed, AUTHORS, links, excluded=[IDS[0], IDS[-1]])
    assert result == check_roster(seed, remaining, [(IDS[4], IDS[6])])
    assert check_roster(seed, AUTHORS, LINKS, excluded=IDS)["components"] == ()


@pytest.mark.parametrize("excluded", [None, "demo-0001", ["demo-0099"], [False], [[]]])
def test_invalid_exclusions(excluded):
    with pytest.raises(ValueError, match="excluded IDs"):
        check_roster(SEED, AUTHORS, LINKS, excluded=excluded)
