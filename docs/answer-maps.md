# Can a missing destination be inferred from the split?

**Yes.** The [layout check](answer-transfer.md) repeats the same assignment
maps across the split. Separating maps prevents that exact memorisation.
It also creates a new shortcut. Knowing which maps are allowed can identify
a destination even when its printed site is hidden.

Run the [standalone enumeration](../scripts/check_answer_maps.py) with
`python -I -S -B scripts/check_answer_maps.py`. This is a combinatorial check
on public synthetic assignments. It evaluates no targets.

## What the shortcut knows

Write one map as four letters, E for EAST and W for WEST. Read the two
values for FARO, then the two for KITE. Use GOLD then PINK for colour,
or STAR then OVAL for shape. Each map contributes both complete pairs.
Count one mask per site, keeping the code, requested value and other three
sites visible. Reordering rows changes none of these counts.

- **Exclusion** requires knowing the fitting maps and that this request
  comes from a disjoint reserved set. Reject a completion seen in fitting.
- **Reserved membership** additionally uses the exact reserved set or a
  rule that reconstructs it. Reject unused maps too. A unique completion
  earns one correct prediction. Two equally weighted completions yield
  half credit on average.

## Smallest balanced comparisons

Each code must have equally many EE, EW, WW and WE patterns on each side.
This balances agreeing and split pairs, both values and both sites. With
equal disjoint sides and only 16 maps, the possible sizes are four or eight.
The script checks all ordered splits meeting these conditions.

| Maps per side | Splits | Best example forced by exclusion | Forced by membership | Membership ceiling |
| --- | ---: | ---: | ---: | ---: |
| 4 | 216 | 0/16 | 16/16 | 16/16 |
| 8 | 90 | 16/32 | 16/32 | 24/32 |

Arrange patterns in a cycle EE, EW, WW, WE. With four maps, fit identical
patterns for the two codes and reserve opposite patterns, leaving eight
maps unused. Exclusion alone forces no answers. The reserved pattern of
one code fully specifies the other. Every balanced four-map split has
this problem because each pattern occurs exactly once per code.

**Prefer eight maps per side for this check.** Fit maps where KITE has
FARO’s pattern or the next pattern in the cycle. Reserve the remainder.
There are no unused maps. This attains the lowest membership ceiling among
the 90 balanced splits, shared by 16 of them. Half the answers remain
deducible, so report the ceiling alongside any scores.

For example, consider the reserved map `EEWW`. Hide FARO’s second site
to get `E?WW`. The alternative `EWWW` is in fitting because WW follows EW.
Disjointness forces E. Hide the first site instead to get `?EWW`.
Both `EEWW` and `WEWW` are reserved. The visible evidence leaves a tie.

These ceilings assume the stated membership information. They do not
show that a particular predictor exploited it, or that rearranging the
same four labels creates independent tasks.
