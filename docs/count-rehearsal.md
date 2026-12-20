# Count before showing a claim

This proposed stage checks whether a reader script can submit a count before
seeing the material used in [four-round review](round-rehearsal.md). It reuses
only the four public ten-trial logs. No new incidents, readers or validation
data enter the exercise. The original four-round workflow is unchanged.

From the checkout, run the [demonstration](../scripts/rehearse_counts.py)
and its tests with Python 3.11 or later.

```sh
python -I -S -B scripts/rehearse_counts.py
python -m pytest -q tests/experiments/test_rehearse_counts.py
```

## What to lock

1. `issue()` gives each of two scripts four independently ordered log rows.
   Supply only that script's rows and the instruction to report the number
   of ones and total digits. Each row contains a fresh opaque ID and the
   ten original trials in order, with 1 for yes and 0 for no. Withhold
   event text, family and sibling links, claims, truth, cues, choice rules,
   future order, other answers and feedback. Retain the issue receipt
   separately. The length of the log is observable by design.
2. Require exactly one answer per issued ID. Accept integer `yes` and
   `total` with `0 <= yes <= total`, or explicit `declined: true`. Use
   `lock()` before showing any claims. Missing, duplicate, foreign or
   malformed rows block both scripts. Preserve incomplete attempts as
   pending. Never infer a decline from an omission. At a preregistered
   deadline stop incomplete work and report the missing denominator.
3. Keep the exact ordered worksheets and submissions, with both receipts
   held independently. `release()` checks those commitments before starting
   the existing round one in a fresh directory. Wrong answers and explicit
   declines remain locked and permit release. Release gives no grades.
   Analyse with `score()` after review. The demo holds the objects in
   memory, starts round one in temporary storage and discards it. It has
   no persistent custody, access control or proof of chronology.
4. Report exact yes **and** total over eight planned answers and both
   readers correct over four families. The scripted counter earns 8/8 and
   4/4. A decline earns zero. Trial totals are a format check because all
   logs have length ten. Keep later claim review separate. Round one now
   measures first exposure to the claim after prior exposure to its log.
   The four later renderings add no independent counting observations.

## Two checks against shortcuts

With ten space-separated English entries, byte length is 29 plus the yes
count. Length alone recovers **4/4** counts. Fixed-width digits remove
that cue. They preserve recognition. Of the 45 pairs of trial positions,
**12** distinguish all four logs. Positions one and three alone identify
the log, allowing a memorised lookup to score 4/4 regardless of worksheet
shuffle. Even always returning five of ten earns 2/4 per reader.

On the [first proposed draw](count-positions.md) with only the four public
exclusions and their variants, that same lookup has expected accuracy
36/103. Answering five beats it at 1/2. This is an exact calculation under
the proposed distribution, with no actual validation items.

Use this exercise for software checks only. For a prospective assessment,
register a separate log-only stage on unseen, independently sourced
families. Avoid releasing the count histogram or a fixed family order.
Keep raw answers inaccessible until both readers lock. Do not pool these
results with the original review or infer unaided counting from a public
score.

[Compare locked counts with later verdicts](count-verdicts.md) on one
continuous public rehearsal. The comparison reports both accuracy and
agreement, then varies the order of the first claims.
