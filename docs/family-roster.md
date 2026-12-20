# Rehearse the source quota with fictional IDs

[The roster check](../scripts/family_roster.py) exercises the [proposed source
draw](independent-families.md#freeze-a-source-frame-before-writing) in memory.
Use public dummy seeds and invented IDs only. Run
`python -E -S -B -m unittest discover -s tests/experiments -p test_family_roster.py`
from the checkout. Record the Python version for reproducible draws.

`check_roster(seed_hex, authors, links, *, excluded=())` takes 64 lowercase hexadecimal digits
and two lists or tuples of pairs. Each author tuple holds a synthetic ID
(`demo-` and four ASCII digits) and one exact domain from `DOMAINS`. Repeated
IDs with the same domain count once. Conflicting domains stop the check.
Links are undirected pairs of distinct IDs from the frame. Duplicate or
reversed links have no effect. Resolve duplicate identities before the check.
Pass the full fictional frame and list any ineligible IDs in `excluded`.
The helper finds connected groups before removing ineligible members.
Groups with no eligible member drop out. Each remaining group uses its
lowest **eligible** ID as the source draw unit. Missing links cannot be
inferred. Register how to resolve exclusions and release permissions
before intake. Do not redraw to accommodate a development assignment without consent.

The result pairs sorted `components` with `representatives` by index.
It reports `retained` counts, `shortfalls` and complete shuffled `order`
by domain. Only when all four domains have at least five representatives
is `ready` true. Otherwise `slots` is empty everywhere. Each filled tuple
has two public primaries, one private primary, one public reserve and one
private reserve in that order. Surplus IDs stay unassigned.

## Reproduce a shortage

From the checkout root, run this example in Python 3.12.

```python
from scripts.family_roster import DOMAINS, check_roster

authors = [(f"demo-{i+1:04d}", DOMAINS[i // 5]) for i in range(20)]
links = [("demo-0001", "demo-0006"), ("demo-0006", "demo-0011")]
result = check_roster("00" * 32, authors, links)
print(result["retained"])
assert not result["ready"] and result["slots"] == {}
```

The linked group retains only 0006. Counts fall to 4, 5, 4 and 5.
Do not redraw to fill shortages.
This rehearsal cannot establish independence, freeze a real frame, invite
writers or satisfy the later family review and separation requirements.

## Why the order of screening matters

In a [constructed example](../tests/experiments/test_independent_roster.py),
two eligible applicants are connected through a third who is ineligible.
Dropping that person and both links up front leaves 20 apparently independent
groups. Supplying the links with the exclusion leaves only 19 and prevents
assignment. The result includes only eligible IDs.

Another example has 25 fictional applicants in 20 groups. Four groups span
multiple domains. Only three of 24 possible representative combinations
fill all quotas. The zero seed produces 5, 5, 4 and 6 representatives, so
the procedure stops despite having 20 in total. These examples illustrate
failure modes. They do not estimate recruitment success.
