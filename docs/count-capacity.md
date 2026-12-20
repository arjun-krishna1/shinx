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

## Does one use per pattern preserve independent sampling?

No. The [pilot](independent-families.md) retires an entire class after each
draw. For a future study, first decide whether the numerical component may
recur within the study. Freeze prior exclusions in either case. Independent
authors alone cannot make draws from a shrinking pool independent.

Consider an alternative that restores the pool after each draw. The numbers
below assume centered pairs and exclude just the four public ten-trial
classes. A repeat means two logs in the same class, including reversals and
complements. Twelve and fourteen are fixed draw counts for illustration,
not forecasts of how many authors will finish. The pilot allows at most
14 submissions across 20 roster positions.

| Trials | Repeat by draw 12 | Repeat by draw 14 | No repeat in 433 draws |
| ---: | ---: | ---: | ---: |
| 10 | 34.09% | 43.83% | 0 |
| 12 | 10.46% | 14.14% | 3.36 × 10⁻⁹⁰ |
| 14 | 2.94% | 4.03% | 3.61 × 10⁻²⁰ |

Each pool gets half the probability. In a pool of T strings a class of size
s has probability s/(2T). The two outer counts have equal weight and equal
numbers of strings. At ten trials, 15 middle classes have two strings each
and 54 have four. The outer numbers are 10 and 98. Giving every class equal
weight would change the rule. For n independent draws, multiply the
coefficient of xⁿ in the product of (1 + p x) over class probabilities p by
n factorial. Each term selects distinct classes and the factorial counts
their possible orders.

**What retirement changes.** For 12 trials, 42 middle classes have two
strings and 210 have four. The smaller classes supply 4.55% of all first
draws. Among successful 433-slot studies with retirement, their expected
share reaches **6.61%**. Larger classes tend to be removed earlier. If
patterns affect accuracy, changing the mixture can change the average
effect. The [independent-pair power calculation](confirmatory-design.md)
cannot establish power for this procedure.

The [sampling check](../scripts/check_count_sampling.py) tracks how many small
classes remain after each middle request, weighting the next class by its
remaining strings. It averages over the binomial number of middle requests
conditional on both pools fitting. Repeat probabilities use exact fractions,
while the retirement calculation uses floating point.

```sh
python -I -S -B scripts/check_count_sampling.py
python -m pytest -q tests/experiments/test_count_sampling.py
```

For the ten-trial target, consider independent draws from a fixed eligible
pool and report within-study repeats. Still require independent sources
and stateless execution. A repeated numerical pattern supplies no evidence
of transfer to a new pattern. If numerical novelty is required, change the
design and validate the sampling model, test and interval before collecting
families. No new logs or assignments were drawn for this calculation.
