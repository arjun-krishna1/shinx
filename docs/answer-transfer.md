# Can a position shortcut handle a rearranged table?

A rule using the four printed site labels and the request got **192/256**
routes right on the layouts it learned from and **144/256** on reserved
combinations. A memoriser that sorted the rows first got **256/256**.
The second check was added after seeing the results.

Run the [standalone check](../scripts/check_answer_transfer.py) from the
source checkout. It uses only Python’s standard library.

```bash
python -I -S -B scripts/check_answer_transfer.py
```

## What changed

The [pre-scoring plan](answer-transfer-plan.md) uses the four
[public layouts at 7f9d80b1](https://github.com/arjun-krishna1/shinx/blob/7f9d80b147335e93bcfdf1a70c885d4d2388d539/scripts/check_answer_controls.py)
for fitting. Three switches exchange code labels, reverse value order in
the first slot and reverse it in the second slot. Fit on 000, 100, 010
and 001. Reserve 110, 101, 011 and 111. Each layout includes all 16 site
assignments and four requests per assignment. The dispatcher supplies a
colour in one version and a shape in the other. Results coincide throughout.

No printed request or ordered table recurs across the split. **All 32
unordered tables and all 16 assignment families recur.** A family fixes
the site for every code and value. The split tests combinations of layout
changes on public synthetic examples. It provides no evaluation of a target
on new tasks.

## How the lookups scored

Each feature key predicts its most frequent site in the fitting data.
Ties and unseen keys default to EAST. Switching either fallback or both
to WEST leaves each total unchanged. Individual predictions can change.
The ceilings below use the most frequent site **in the set being scored**.
Only the reserved score uses fitting labels to predict reserved routes.

| Features | Fit / 256 | Reserved / 256 | Decisive, tied, unseen cases | Reserved ceiling / 256 | Combined ceiling / 512 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Site positions and request | 192 | 144 | 192, 64, 0 | 192 | 352 |
| First matching row and request | 192 | 160 | 64, 64, 128 | 192 | 384 |
| Any one fixed row and request | 160 | 144 | 32, 96, 128 | 160 | 320 |
| Hide code column or target attributes | 224 | 128 | 128, 0, 128 | 224 | 384 |
| Hide requested code or supplied value | 192 | 128 | 0, 0, 256 | 192 | 384 |
| Hide required site | 128 | 128 | 0, 0, 256 | 128 | 256 |
| Hide both requested rows | 128 | 128 | 0, 128, 128 | 128 | 256 |
| Entire ordered table and request | 256 | 128 | 0, 0, 256 | 256 | 512 |

Every reserved position key appeared during fitting. The 48 decisive keys
scored 112/192 and the 16 tied keys scored 32/64. The rule got both routes
right on 40/64 agreeing pairs and 4/64 split pairs. The [direct lookup,
copy and flip controls](answer-controls.md) retained their original scores.

## Post hoc check for memorisation

Sorting the rows before forming the key makes every reserved key familiar.
Both the sorted table plus request (128 keys) and the site sequence **after
sorting full rows** plus request (64 keys) get every route right. Sorting
uses the code and attributes. This explains how a lookup can pass without
learning a routing rule. The output separates these exploratory controls in
`post_hoc` from the 13 planned feature views.

## What if the maps never repeat?

A [separate check](answer-maps.md) enumerates all balanced disjoint splits.
With four maps on each side, knowing the reserved set reveals every masked
destination. Even the best eight-map split gives away half of them.
