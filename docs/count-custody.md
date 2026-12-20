# Check retained count receipts across process restarts

Run the [offline rehearsal](../scripts/check_count_custody.py) from a checkout
with Python 3.11 or later. It accepts no input files. It uses the four public
logs and two scripted counters from the [count rehearsal](count-rehearsal.md).
All records are temporary.

```sh
python -I -S -B scripts/check_count_custody.py
python -m pytest -q tests/experiments/test_count_custody.py
```

The coordinator first runs all stages in one process. It repeats the exercise
with a fresh interpreter at each stage. It saves the issue, lock and round-one
receipts in separate create-once files outside the working records, then reads
back the required receipts before starting each next process.

1. Issue the log-only worksheets. Check them against the retained issue receipt
   before computing scripted answers.
2. Save both submissions and lock them without grading. An omission leaves
   the incomplete evidence in the temporary run with no lock or claim release.
3. Recheck the issue and lock before releasing [round one](round-rehearsal.md).
   At release the coordinator saves a separate, create-once `handoff` record
   with schema `shinx.count-handoff.v1`. It records the retained issue and lock
   receipts and the new round-one receipt. No later rounds run.
4. Require the original handoff and match all three receipts before checking
   the released worksheets and scoring the locked count records. Compare
   the result with a direct replay of those same records and with the original
   uninterrupted run. Fresh orders and IDs mean independent runs have different
   receipts.

| Condition | Correct answers | Families with both correct |
| --- | ---: | ---: |
| Uninterrupted | 8/8 | 4/4 |
| Restart between stages | 8/8 | 4/4 |
| One explicit decline | 7/8 | 3/4 |

Reversing one script's submitted rows preserves every answer and score but
fails the lock check. Count receipts bind ordered JSON values. Round receipts
also bind worksheet bytes. The tests substitute a different run's receipt at
each stage and change whitespace in a released worksheet. They also replace
the entire first round together with its matching receipt. The individual
round check still passes in that case, but the original handoff rejects the
substitution. This works for distinct issues, for two submissions to the
same issue (one includes a decline), and for two fresh releases from the
same lock. Only the original handoff identifies the intended release.

**Trust boundary.** Retain the original handoff under independent control
outside the working records. Keep the three original receipts too. Stop if
any record is missing or inconsistent. Older receipts and round files keep
their original formats. A historical run without a handoff can still be
checked in parts, but cannot pass this combined check. Never backfill the
handoff from the files being verified.

The rehearsal uses one local account. Anyone who can replace the handoff
and all matching records together can produce a consistent replay. This
simulation cannot prove custodian independence, release chronology, crash
durability or reader performance. It tests clean process boundaries only.

## Interrupted release

Once a handoff or release receipt exists, the coordinator refuses to
issue fresh worksheets, even if someone moved the earlier rounds aside.
Each retained receipt must end in a complete newline-terminated record.
The tests stop a child process just after saving the handoff, before
creating the release file or after writing an empty, partial or unterminated
receipt. Every case blocked scoring and kept the surviving records unchanged.
Preserve an interrupted directory for investigation. This exercise covers
process exits on a local filesystem. It cannot establish durability after
a power failure or protection against concurrent changes.

## What the public worksheets reveal

A script can score **32/32** in the public rehearsal without any trial entries. On the fixed demonstration schedule both readers see the same first claim for each of four logs. Selecting the first printed option scores 8/8 on initial decisions and 8/24 on repeats. Inferring the total from option layout and then evaluating the claim scores 8/8 and 24/24. The count-only sheet contains no verdict or claim. The shortcut works on the later released material.

Across all 16 independent initial truth assignments for each of two readers, choosing the first option cleared 2/32 initial sheets. The layout shortcut cleared 32/32. Crossing those assignments with all 24 layout permutations reduced that to 64/768 sheets with all four right. These are enumerated synthetic schedules, not observed frequencies from people. Independently locked counts remain necessary. The [four-panel check](reader-layouts.md) now crosses each family with every layout while holding the new truth draws fixed across panels. Its layout shortcut scores 48/128 overall and still solves one whole panel. The public examples remain vulnerable to memorization.
