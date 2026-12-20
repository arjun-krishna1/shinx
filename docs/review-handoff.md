# Rehearse handoffs between review rounds

The [simulation](../scripts/review_handoff.py) exercises the [proposed balanced schedule](review-schedule.md) on empty slots. It uses synthetic pass or fail flags only. There are no prompts, submissions from people, or private data. This exercise covers the four individual rounds and one possible reserve batch. The [independent family proposal](independent-families.md) still requires a scheduling decision before registration.

## Repeat the example

From the checkout with Python 3.11 or later, run the counts-only example and the independent tests.

```sh
python -I -S -B scripts/review_handoff.py
python -m pytest -q tests/experiments/test_review_handoff_audit.py
```

The example withholds one development slot before release and records one failed first exposure in a validation slot. Both replacements pass. The primary numerator stays **10 of 12**, even with 12 slots covered at the end.

| Batch | Slots passed | First exposures passed / seen / planned | Repeats passed / seen / planned |
| --- | ---: | ---: | ---: |
| Primary | 10 / 12 | 21 / 22 / 24 | 66 / 66 / 72 |
| Reserve | 2 / 2 | 4 / 4 / 4 | 12 / 12 / 12 |

Each slot has two synthetic readers. Round one counts once per reader as a first exposure. Rounds two through four contribute six repeats per slot. A withheld primary still contributes two and six to the planned denominators. A single failure among eight seen flags retires the primary even if it occurs in the last round. A reserve represents a fresh family, so its round one belongs in the reserve first-exposure count. Here `seen` counts recorded synthetic flags only.

## Check the handoff

- Supply all pre-release omissions together as `withheld`. Keep that list and the seed fixed throughout replay. Filter the planned sequence without reshuffling. A withheld slot never gets a primary flag. A later failure stays in the record.
- `replay(history, withheld)` returns pending envelopes under `next`. Each envelope specifies batch, round, split, reader and ordered slot assignments. Complete each row with a Boolean `passed`. Keep all IDs and positions unchanged. Do not equate a missing submission with a recorded failure.
- The two readers for each active split may finish in either order. All outstanding envelopes in the current round must arrive before the next round opens. An incomplete prefix stays pending. Skipping ahead, repeating an envelope or reusing IDs from another round invalidates replay. Pending summaries contain only status and envelope counts alongside the synthetic marker.
- After primary review, combine withheld and failed slots across both splits. Three or more failed primaries or two development failures in one domain block reserve use. Otherwise each vacancy gets at most one reserve in its own domain and split. Keep the slot’s presentation. Only reserved positions enter the second batch. Any reserve failure stops the exercise.

## Stop after exposure

Keep every submitted envelope. While a batch still has outstanding work, append
a final event such as `{"withdraw": "public-1", "batch": 1}`. The named slot
must already have a recorded Boolean flag in that batch. A primary exposure
does not count as exposure to a reserve. A missing envelope leaves the round
pending, and an assignment without its flag makes the history invalid.

A withdrawal stops the entire rehearsal. Replay returns `stopped`, an empty
`next`, and summary fields `withdrawn: 1` and `withdrawn_batch`. No further
allocation is possible. Do not move the slot into `withheld`, erase a flag,
finish another envelope or issue a replacement.

Keep the original 12 primary slots, 24 planned first exposures and 72 planned
repeats in the counts. Keep the planned counts for any reserve batch already
opened. Only recorded flags contribute to `seen`. A slot with eight successes
keeps its historical pass, but a withdrawn slot cannot count towards
`covered_slots`. For example, if all four validation slots passed before the
last development envelopes arrived, withdrawing one of those four leaves
four historical passes and three covered slots.

## Compare a terminal record

At closure, retain the result of `receipt(history, withheld, seed)` separately
from the history. This works for a completed or stopped rehearsal, including
a withdrawal. A pending prefix has no terminal receipt. Compare a later copy
with the original receipt using `check`. A mismatch raises `ValueError`.
The following example illustrates the comparison in memory, using the same
default seed throughout.

```python
from copy import deepcopy
from scripts import review_handoff as handoff

withheld = ["public-1"]
history = handoff.simulate(withheld=withheld)
saved = handoff.receipt(history, withheld)
assert handoff.check(history, saved, withheld)["status"] == "complete"

edited = deepcopy(history)
edited[-1]["assignments"][0]["passed"] = False
assert handoff.replay(edited, withheld)["status"] == "stopped"
try:
    handoff.check(edited, saved, withheld)
except ValueError:
    print("Terminal record changed")
```

## What replay cannot establish

Assignment IDs depend on prior closed rounds. Reordering deliveries within
a round preserves the next IDs but changes the receipt, which includes
arrival order. The last round has no later IDs against which to check a
changed flag. Even identical aggregate counts can hide a change to which
slot withdrew. Someone able to replace both history and receipt can
regenerate a matching pair. The comparison establishes consistency with a
separately retained record only.

Withdrawal after batch closure requires a documented disposition outside
this simulation. After sealing, withdrawal, exposure or newly discovered
dependence blocks use of the affected plan. No replacement can repair that
version.

`complete` describes only this simulation. It does not verify source eligibility, reader independence, actual judgements, cue-pair checks, adjudication or separation between splits. Those checks remain necessary outside the simulation. In particular, the eight flags alone cannot establish that a family passed the full review.
