# Can a reader infer other answers on first exposure?

**Prospective diagnostic only.** On a complete four-slot validation worksheet
from the [balanced proposal](review-schedule.md), a reader who counts one
log can infer all four verdicts half the time under the draw assumptions below. In **3/16** of trials,
the reader can also deduce every required yes count without inspecting the
other three logs. This happens before any repeat, feedback or handoff.

## Reproduce the comparison

Run `python -I -S -B scripts/review_shortcuts.py` with Python 3.11 or later.
The script uses empty slots and ideal uniform draws. It takes no study data.
A synthetic reader knows the design, sees all printed rules, cues and claims,
and counts one uniformly chosen log correctly. A verdict is forced when it
is identical under every possible assignment consistent with those observations.
This measures what can be deduced without guessing. Actual reader accuracy is unknown.

| First-round rule | Assignments | No other verdict forced | One other forced | All three others forced | All four full responses forced |
| --- | ---: | ---: | ---: | ---: | ---: |
| Independent variant per slot | 256 | 1 | 0 | 0 | 0 |
| Two of each cue, independent truths | 96 | 1 | 0 | 0 | 0 |
| Each truth × cue once | 24 | 0 | 1 | 0 | 0 |
| Aligned square with balanced letters | 16 | 0 | 1/2 | 1/2 | 3/16 |

The script enumerates 24 row orders × 24 symbol orders × 4 possible first
column offsets for the [square](../scripts/review_schedule.py). Each of the
16 assignments occurs 144 times. Ordering by printed presentation makes
worksheet sequence irrelevant. The second validation reader sees inverted
cues, preserving the result. The readers' outcomes need not be independent.

## Why this works

Each pair sharing a cue has opposite truths. Each pair sharing a FLAG
letter also has opposite truths. In eight assignments those pairings
coincide. In the other eight the pairings connect all four slots, so one
known verdict determines the rest. The printed rule supplies each letter.

Under the [adjacent-count proposal](independent-families.md), both truths
give the same distribution of reported counts (4, 5, 6 with probabilities
1/4, 1/2, 1/4). A correct claim gives the exact count. A defective claim
of 4 or 6 implies 5, while a defective claim of 5 leaves two possibilities.
The total is always ten. Assuming independent pair and direction draws
without selection on counts, one or two uncounted defective claims remain
with equal probability. Thus the probability of deducing all four full
responses is `1/2 × (1/2 × 1/2 + 1/2 × 1/4) = 3/16`.

An [independent check](../tests/experiments/test_review_shortcuts.py)
enumerates 16,384 combinations of schedule, adjacent counts, direction and
counted slot. It groups cases by what the reader sees, including the printed
claims. Exactly 3,072 have just one possible complete set of answers. This
calculation assumes the reader uses only the chosen log, the printed claims
and the design constraints. It ignores clues from phrasing and selection.

## Decision before intake

If first exposure should measure independent reconstruction, retain the
original independent shuffles or preregister a cue-only control. For the
latter, shuffle two of each cue, draw each first truth independently and
uniformly, then independently shuffle each slot's remaining three variants.
Record the realised mix. All four first truths can coincide with probability
1/8. Neither control prevents recognition on subsequent rounds.

If exact balance takes priority, describe first-round scores as worksheet
performance. To measure unaided counting separately, collect and lock
log-only counts before showing any claims, mappings or cues, and register
that changed task separately. The [counting rehearsal](count-rehearsal.md) demonstrates the sequence on public logs. Keep the original feasibility denominator.
The calculation covers complete first rounds only. It establishes no
reader behaviour, full-study pass probability or change to a frozen plan.
