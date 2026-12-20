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
   Save its receipt separately. No later rounds run.
4. Verify the released worksheets and score the locked count records. Compare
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
each stage and change whitespace in a released worksheet. Each check fails.

**Trust boundary.** Preserve the original three receipts together under
independent control when comparing records. Stop on a missing or mismatched
receipt. Recomputing it from suspect records defeats the check. Separate
processes here share one local account. Anyone able to replace records and
receipts together can produce a consistent replay. Round one has its own
receipt and no embedded link to the count lock. This simulation cannot prove
custodian independence, release chronology, crash durability or reader
performance. It tests clean process boundaries only.
