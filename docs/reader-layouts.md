# Can the printed options reveal the count?

In the original [public rehearsal](round-rehearsal.md), a script can get
**32/32 complete responses correct without reading the trials**. Guess five
yes entries when the first option means FLAG. Otherwise guess four for
A-first or six for B-first. Compare that guess with the printed claim and
apply the printed letter rule. This coincidence holds for all four public
logs in their fixed layouts. Both readers also receive the same first claim
on each log, though their worksheet orders differ.

Run the separate [layout diagnostic](../scripts/check_reader_layouts.py)
with Python 3.11 or later. It uses only synthetic readers and existing
public prompts and prints counts only.

```sh
python -I -S -B scripts/check_reader_layouts.py
python -m pytest -q tests/experiments/test_reader_layouts.py
```

## Hold the questions fixed and rotate the options

First, two counting scripts submit eight log-only answers through the
[count lock](count-rehearsal.md). The worksheet generator checks those
commitments before yielding a prompt. The two shortcut scripts never see
the counts, IDs, events or logs. They receive only the printed claim and
following instructions. The first-option script selects the first letter,
interprets that option and guesses five for FLAG or the stated count for
APPROVE. Both shortcuts assume ten trials.

Use the four public families and the existing shuffled order of the four
presentations (first letter × FLAG letter). For each reader role, shuffle
two of each first cue. Draw the first truth separately per role and family.
Shuffle the three remaining variants within each family. Use the public
demonstration seed and the original draw procedure with distinct stages.

Make four alternative panels by cyclically shifting the presentations among
families. Each family keeps one presentation within a panel. Hold every
role's family order, truth and cue fixed across panels. The existing renderer
and decoder check cue twins and claims. Each role must see all 64 public
long-log prompts exactly once across the four panels.

| Exact responses | Original first / 8 | Original repeats / 24 | Four panels first / 32 | Four panels repeats / 96 |
| --- | ---: | ---: | ---: | ---: |
| Count the log | 8 | 24 | 32 | 96 |
| First option | 8 | 8 | 10 | 38 |
| Guess from layout | 8 | 24 | 12 | 36 |

Exact responses require count, total, verdict and letter. The first option
gets 16/32 first letters right across the four panels, but only 10/32 full
answers. For each distinct combination of claim, cue and rule, correct and
defective reports occur equally often across the **complete crossing**.
Even a fixed lookup choosing the most frequent correct response for each
such combination can achieve only 64/128 overall (`suffix_ceiling`).

One panel still permits the perfect layout shortcut. The ceiling excludes
access to panel identity, position, event text, previous items and the
public key. It need not hold within a panel or round. “First” denotes the
first claim per family within a simulated schedule. The panels reuse four
logs, with no new independent families or human evidence. This in-memory
diagnostic leaves the original worksheet, custody and replay commands
unchanged. A future human study needs unseen material and a prospectively
registered draw and exposure policy.
