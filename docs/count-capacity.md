# Capacity for 433 numerical families

The [ten-trial draft](confirmatory-design.md) cannot reach 433 **if** it adopts the [pilot’s one-use rule](independent-families.md) for reversal and complement classes. The confirmation draft leaves reuse open. Longer logs would change the task and require a new registration, pilot and power assessment. None of these calculations establishes incident independence or recruitment feasibility.

## Centered adjacent pairs

For length 2m, suppose the pairs are (m−1, m) and (m, m+1), with independent fair pair and direction choices across slots. Exclude entire classes after each draw, even for rejected material. Count the four public ten-trial exclusions once. Assume no other exclusions for this table.

| Trials | Middle count and classes | Outer counts and shared classes | Distinct classes left | Chance of failing to fill 433 |
| ---: | ---: | ---: | ---: | ---: |
| 10 | 5 → 71 − 2 = 69 | 4 and 6 → 110 − 2 = 108 | 177 | 100% |
| 12 | 6 → 252 | 5 and 7 → 396 | 648 | 0.0262682% |
| 14 | 7 → 890 | 6 and 8 → 1,519 | 2,409 | 0% |

Each outer class contains both complementary counts. Choosing either consumes one class from that shared pool. For count k outside the middle, class capacity is (C(2m,k) + P(k))/2, where P(k) counts palindromes and is C(m,k/2) for even k and zero otherwise. For the middle use (C(2m,m) + P(m) + 2^m)/4. This averages fixed-point counts for identity, reversal, complement and reversed complement. Complement alone fixes no strings. The four public logs occupy two distinct classes in each pool. Different lengths cannot collide by reversal or complement.

Let X count middle requests among 433 slots. Then X has distribution Binomial(433, 1/2). Given remaining middle and outer capacities M and O, fail if X > M or X < 433 − O. For 12 trials this gives exactly
`(sum_{j=0..36} C(433,j) + sum_{j=253..433} C(433,j)) / 2^433`.
Using a pool's last eligible class is allowed. Stop on the next request for an empty pool. Uniform sampling of eligible strings weights classes unequally but consumes exactly one per draw.

Before registration subtract distinct prior classes by pool, including retired, rejected, practice and pilot patterns. Unknown exclusions prevent a definitive forecast. If 12 prior 12-trial classes were all middle, risk rises to 1.04813%. With 14 such exclusions it rises to 1.71757%. For 14 trials zero risk holds while each pool retains at least 433. If additional submissions consume classes, count those draws too. Never redraw counts, select a different stratum or replace failed cases to force completion.

## Alternative count rule

The proposal specifies only ten trials. Keeping the literal pairs (4,5) and (5,6) at longer lengths would split demand across three pools with probabilities 1/4, 1/2, 1/4. At 12 trials the capacities for 4, 5 and 6 are 255, 396 and 252, giving failure probability 3.65079 × 10⁻⁴⁹ before additional exclusions. At 14 trials they are 511, 1,001 and 1,519, giving zero. This changes the event frequency relative to the centered design.

## Reproduce the calculation

From the checkout run the [calculator](../scripts/count_capacity.py) with
Python 3.11 or newer. It creates no trial strings or family draws.

```sh
python -I -S -B scripts/count_capacity.py
python -m pytest -q tests/experiments/test_count_capacity.py
```

The calculator uses exact integer and fraction arithmetic and prints
probabilities as decimals. The lower of two complementary counts identifies
a shared pool. For a fixed central count of five at length 12, the calculator
counts all ordered sequences of pool requests that fit. Its result agrees
with adding the three binomial tails because no two pools can run out in
the same 433 draws at those capacities.

The [first-draw shortcut check](count-positions.md) concerns log-only
accuracy under the current ten-trial design. Rerun that analysis and
reassess model performance with separate development material before
adopting a different length or count rule.
