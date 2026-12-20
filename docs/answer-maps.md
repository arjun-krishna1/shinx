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
or STAR then OVAL for shape. Each disjoint split uses both pairs per map.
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

## When is the masked site a fair guess?

With the eligible map and code pairs known, the best rule scores 50% if every
visible context has equally many E and W completions. Otherwise a majority
choice does better on at least one context. If both codes are queried on
every map, flipping any one site must therefore give another equally
weighted map. Repeating these flips reaches all 16 maps.

| Block | Maps | Requests | Site hidden | Requested code hidden |
| --- | ---: | ---: | ---: | ---: |
| Complete | 16 | 64 | 32/64 | 48/64 |
| Sparse | 7 | 16 | 8/16 | 14/16 |

The sparse block queries both values for FARO on `pEE` and for KITE on
`WWp`, with `p` taking all four patterns. Each code keeps balanced pairs.
But hide the requested code instead, leaving the entire map and value
visible. Six maps identify the only eligible code, giving 12 correct
routes. On `WWEE` both codes are eligible and point to opposite sites,
giving two correct routes out of four at best.

These blocks check one masked request at a time. Neither design tests
transfer between disjoint map sets. Repeating a block under fresh names
still repeats its underlying assignments.

## Can a shortcut pass all four requests on one map?

Yes. In the complete block, a rule that cannot see the required site can
get every route right on **eight of 16 maps**. Another can fail on every
map with exactly the same individual accuracy. Read both totals before
interpreting success on a whole task.

The script reports these examples in `complete_controls`. Each row uses
a fixed deterministic rule, sees only the current masked request and
returns E or W. Hiding a request field leaves all four sites visible.
A map passes if all four routes are correct. The last
column counts maps with zero through four hits, in that order.

| Hidden information | Rule | Routes / 64 | Maps / 16 | Hit distribution |
| --- | --- | ---: | ---: | --- |
| Required site | Conflicting guesses | 32 | 0 | 0, 4, 8, 4, 0 |
| Required site | Always E | 32 | 1 | 1, 4, 6, 4, 1 |
| Required site | Make the number of W sites even | 32 | 8 | 8, 0, 0, 0, 8 |
| Requested code | Use FARO for either code | 48 | 4 | 0, 0, 4, 8, 4 |
| Supplied value | Use the first value for either value | 48 | 4 | 0, 0, 4, 8, 4 |
| Both request fields | Most frequent site, E on ties | 44 | 2 | 0, 0, 6, 8, 2 |
| Nothing | Look up the site | 64 | 16 | 0, 0, 0, 0, 16 |

**Why the limits hold.** Each hidden site leaves two possible maps with
opposite correct answers. Every binary rule therefore gets exactly 32
routes right and can complete at most eight maps. Choosing the missing
letter that makes the total W count even passes every even map. For the
conflicting rule, guess the second letter for the first site, the opposite
of the first for the second site and E elsewhere. Getting both of the first
two right would require those letters to agree and disagree.

With the code hidden, both codes must have identical patterns to pass.
With the value hidden, each code must have two identical sites. Each
condition holds on four maps. In either mask, 16 of the 32 indistinguishable
request pairs agree, and the remaining pairs permit only one correct answer
each. With both fields hidden, only the two uniform maps can pass. A majority
vote earns four hits on each of those, three on eight maps and two on six.

These are upper bounds for the specified views of a single request. Seeing
other requests, remembering prior answers or using request order can change
them. A high map count alone cannot demonstrate that a system read the
requested site. The 64 routes also share maps and are dependent.

## Can remembering a prediction change these limits?

Yes. Run `python -I -S -B scripts/check_answer_history.py` to compare
[synthetic sessions](../scripts/check_answer_history.py). Each starts on a
fresh four-site map and asks all four requests once. The rule sees the
current masked request. Only rows marked “graded” receive feedback.
The next request is unknown.

We enumerated 16 maps in all 24 orders. The script reports raw counts over
1,536 routes and 384 sessions. Dividing by 24 gives the averages below.
These orders reuse the same assignments and supply no independent cases.

| Hidden field | Information retained | Routes / 64 | Perfect sessions / 16 |
| --- | --- | ---: | ---: |
| Required site | None, even parity | 32 | 8 |
| Required site | First guess alone | 44 | 2 |
| Required site | First guess and its position | 56 | 8 |
| Required site | First guess graded | 56 | 8 |
| Supplied value | None, always choose first value | 48 | 4 |
| Supplied value | First guess per code | 48 | 9 |
| Supplied value | First guess per code graded | 56 | 9 |

**Missing site.** First guess W when the other three sites contain an odd
number of Ws. That guess encodes their parity. If the rule remembers which
site was blank, it can identify two of those three sites in each later
request. Their values and the stored parity determine the third. The first
guess is right half the time and every later answer is correct. With the
position forgotten, a majority vote over the three possible first positions
gets 44 routes right on average. This is one rule, with no optimality claim.
Grading the first guess reveals the parity of the full map directly.

**Missing value.** First choose the destination for the first value of each
code. On the next request for that code, flip the guess if its sites differ.
Without feedback, exchanging the order of the two requests leaves all visible
inputs unchanged. Each split code still costs one fair guess for a perfect
session. Four maps have no splits, eight have one and four have two, giving
4 + 8/2 + 4/4 = 9 perfect sessions on average. Grading the first guess
lets the rule correct the next route even when the first guess was wrong.

**Order matters.** For the ungraded per-code rule, six orders yield 16
perfect sessions, twelve yield eight and six yield four. In the fixed
code-then-value order used to enumerate isolated controls, this rule solves
all 64 routes. Shuffling alone leaves the benefit of memory intact.
Keep requests isolated when applying the earlier limits.

The installed [answer-use diagnostic](answer-use.md) shuffles 128 separate
requests and uses eight-row tables. Its results are unchanged. These
synthetic sessions measure what simple rules can infer, without evaluating
a model.

## Is equal coverage at each turn enough?

No. The same history script checks three schedules in `value_schedules`.
Every request appears equally often at each turn. The rule knows the
schedule, the table and the codes seen so far in this session. It gets
no supplied values, order ID, feedback or previous sessions. Each map
uses every order once with a fresh start. Under rotation, the visible
codes reveal the order.

| Schedule | Orders per map | Correct routes | Perfect sessions |
| --- | ---: | ---: | ---: |
| Rotation | 4 | 240/256 | 48/64 |
| Linked swaps | 4 | 192/256 | 40/64 |
| Independent swaps | 8 | 384/512 | 72/128 |

Start with FARO first value, FARO second, KITE first, KITE second.
Rotate this sequence by zero through three places. **Seeing the second
code identifies the rotation.** A repeated code means the first request
used its first value. A change means it used its second. Only the first
turn requires a guess, and even that guesses the right site whenever
the two destinations for that code agree.

For the other schedules, finish both requests for one code before
starting the other. Allow either code to start. Reverse both value orders
together for linked swaps, or choose the two reversals independently.
The rule picks the more frequent current value given the observed code
prefix. On ties it assumes first value then second for each code.

With linked swaps, a single guess solves both split codes half the time.
Independent swaps reduce that chance to one quarter. The four maps
with two splits account for the entire difference of one perfect session
per 16 on average. These rules attain the route and session ceilings
under their stated views. For routes, count the most frequent destination
per visible prefix and map. Under rotation, a perfect session requires
a correct first guess. Under either swap design the first code determines
the full code order. The best rule can then choose the most frequent
complete destination sequence given the first code and map.

A [separate check](../tests/experiments/test_answer_history.py) enumerated
all 24 sets of four orders that balance every request at every position.
At each turn it took the better of the two guesses for the number of
sessions that could still finish perfectly, branching only on visible
codes. Of the 24 sets, 16 allowed 40/64 perfect sessions and eight
allowed 48/64. Even the lower ceiling exceeds the full shuffle’s
216/384, equivalent to 36/64. No balanced four-order set matched it.

**For a prospective session check**, give all four combinations of value
orders equal weight within each visible code sequence and map. With
equal positions this requires at least eight orders because either code
must be able to start. Keep selection and session identifiers hidden and
reset between sessions. This reproduces the full shuffle's two ceilings
for this mask only. The orders reuse the same maps. Report isolated
requests separately and do not count repetitions as independent evidence.

## What if the session number or feedback is visible?

In the eight independent orders, a rule that always picks the first site
for a code gets 384 of 512 routes right and solves 32 of 128 sessions.
Remembering a single prediction raises that to **72 perfect sessions at
the same route accuracy**. If both sites agree, pick that site. Otherwise
pick the opposite of the preceding prediction, starting with EAST in
memory. This works because each code occurs twice in succession. With
immediate grading, remember the previous correct site instead. The rule
then gets 448 routes right and still solves 72 sessions.

A separate [enumeration](../tests/experiments/test_answer_history.py)
allows the rule to know the public schedule, current table, code history
and turn number. It never sees the supplied value. Let `j` be the zero-based
position in the exact order used by the script. The two low bits encode
the FARO and KITE reversals. An independently random identifier has no
such meaning.

| Extra information | Best routes without grades / 512 | Best routes with grades / 512 | Perfect sessions / 128 |
| --- | ---: | ---: | ---: |
| None | 384 | 448 | 72 |
| Whether exactly one code is reversed | 384 | 464 | 80 |
| Even or odd position | 448 | 480 | 96 |
| Position modulo four | 512 | 512 | 128 |

For each visible input, count the most common destination. With grading,
include earlier correct destinations since a binary guess and its grade
identify the answer. For a perfect session, count the most common complete
sequence. On a perfect path all grades merely confirm the predictions.

Of 70 ways to label four orders out of eight, 68 increased the perfect
session ceiling. Four did so without improving ungraded route accuracy.
These are possible shortcuts on a public schedule. They do not estimate
how often a model would use them.

Before a session study, record exactly which counters, batch labels,
predictions and grades are visible. Check that all four combinations of
reversals remain equally frequent **within each visible group**. Withhold
grades until the end and reset between sessions. For the isolated task,
reset after each request. Keep the two sets of scores separate.
