# Auditing first exposure in a four-round review

This [schedule](../scripts/review_schedule.py) is a proposed change to the [independent family design](independent-families.md). It uses eight empty development slots and four empty validation slots. It creates no examples, assignments to people, reader packets or sealed material. Register the scheduling rule before intake. Keep the older [four-log rehearsal](round-rehearsal.md) separate.

**Before choosing this schedule**, check the [first-round inference analysis](review-shortcuts.md). Under the proposed draws, counting one validation log determines all four verdicts half the time for a reader who knows the design. The balance constraints can give away answers before anyone has seen a repeated log.

## Why change the shuffle?

Independent shuffles can put the same variant first in all four validation slots. The probability is 1/64 under uniform independent draws. For a reproducible stress case, write 92 in lowercase hexadecimal padded to 64 digits. With that seed, the proposal’s `rounds` shuffle using units `private-reader-1/1/private-1` through `private-reader-1/1/private-4` puts defective safety reports first **four times**. The balanced schedule gives that reader one of each truth × cue combination with the same seed.

## Reproduce the draws

Use the proposal’s SHA-256 seed derivation and pin the Python version. Within each split, number slots from 1 in domain then position order, as in `public-1` and `private-1`. Keep the existing shuffled presentation assignment. A presentation consists of the first letter printed and the letter meaning FLAG. Put the first occurrence of each presentation into block 1 and its second occurrence, if any, into block 2.

1. For each development reader and the first validation reader, use independent draw stages `rows`, `columns` and `symbols` with a common unit such as `public-reader-2/1` for batch 1. Shuffle sorted block 1 slots, round numbers 1 through 4 and lexical (truth, cue) combinations respectively.
2. Use the [rehearsal swaps](round-rehearsal.md#reproducible-schedule). Move the other row with row 0’s FLAG letter to index 2. Move the other symbol with symbol 0’s truth to index 1. Assign symbol `(i + j) % 4` to the slot at index i and the round at index j.
3. For development block 2, match block 1 by presentation, retain truth and invert the cue. For validation reader 2 do the same using validation reader 1’s slots. Each slot has four different variants over four rounds.
4. Shuffle all sorted slots together within each round at stage `sequence` using units such as `public-reader-2/1/3` for round 3. For each post-lock cue pair, draw the safety-on-left indicator from false then true at stage `side` using units such as `public-reader-2/1/public-3/CORRECT`. These are distinct draws. No exact left/right or serial position balance is guaranteed.

## What the order of post-lock pairs reveals

In the [public rehearsal](round-rehearsal.md), predicting APPROVE on odd
rows and FLAG on even rows gets all 16 pair rows right across two readers,
covering eight distinct pairs. The claim on each odd row gives the true
count for both adjacent rows. The same prediction on earlier rounds
gets 14 of 32 verdicts right. Those responses were already locked.
Predicting a verdict cannot tell a reviewer whether only the cue changed.

Use `pair_schedule` for each split, reader and batch. Start with the
sorted slot IDs, each with CORRECT then DEFECTIVE. Shuffle the complete
list once at stage `pair-order` with a unit such as `private-reader-1/1`.
Each row contains both cues for one claim. Keep the separate `side` draw
within each row. Keep slot, truth, seed and side assignments private.
Record the ordered worksheet digest before delivery and verify it on
return. The slot calculator itself issues no worksheets.

Four families give 40,320 possible orders. The four correct claims can
occupy any of 70 sets of positions equally often. Only one puts them all
on odd rows. The rule above now averages 4/8 correct and still scores
8/8 in 576 orders. Never redraw an unusual order. A single replacement
family has just two pairs. Readers may still recognise a repeated log
or infer the other answer after counting once.

## Check an ordered return after four locks

From a trusted checkout, run this [public rehearsal](../scripts/check_pair_order.py).

```bash
python -I -S -B scripts/check_pair_order.py
```

The script builds a disposable [four-round history](round-rehearsal.md)
and verifies the count handoff and all four locks before issuing new
pairs in memory. It verifies the same history again on return. The
original unshuffled pair files remain part of the historical evidence.
Only the four public examples enter the new sheets. The schedule’s
`private` argument selects its four-position layout. There is no private
material and the exercise recruits no readers.

Each sheet has eight rows containing only a fresh ID and two prompt
texts. The issue digest binds both ordered lists to the retained history.
Keep this digest separately. Reusing the fixture’s deterministic ID rule
would repeat 10 of 16 IDs because five pairs per reader kept their
orientation. The rehearsal uses new random 48-digit hexadecimal IDs,
distinct from the earlier 32-digit format.

A script may omit a response. Submitted IDs must remain in sheet order.
The summary separates missing responses, explicit declines, issues and
clear pairs. The three examples give 16 clear, 16 missing, then 15 clear
and one issue. Substituting another reader’s ID or swapping two complete
rows fails even when the totals agree.

On this public draw, approving odd rows scores 2/8 and 6/8. Approving a
log’s first appearance and flagging its second scores 2/8 and **8/8**.
This latter rule is perfect in 2,520 of 40,320 possible orders, since
each of four distinct logs must show the true count first. Keep the
original draw. Neither rule checks whether both prompts differ only in
their cue.

The issue digest cannot establish who saw a sheet, the order in which
they read it, or whether they submitted on time. It does not lock the
returned answers against later edits. Test receipt of those answers,
independent custody and deadlines separately before any human trial.

### Check the returned decisions after a restart

```bash
python -I -S -B scripts/check_pair_order.py --closure
```

This optional exercise starts a new timed issue after four synthetic
locks. A single clock measures whole seconds since the original batch
release. The issue receipt includes the simulated worksheet release
time and the 14-day cutoff. A response before issue or after the
observation time invalidates the snapshot. Closing before the cutoff
is an error. Each reader needs an explicit record, even for zero returns.

The first worker binds each reader’s complete record to the issue and
observation time, then produces a combined receipt. The parent keeps
all three receipts and a fresh worker verifies them before reporting
counts. Both workers validate late replies, including any reasons.
Changing a late reason leaves the counts unchanged but fails replay
against the original receipts.

Of 16 decisions, 14 count as timely, one arrived exactly at the exclusive
cutoff and one never arrived. Thus `initial.missing` is two. The fields
`late_pairs` and `missing_returns` are each one.

Keep the inputs in worksheet order, even if simulated timestamps are
out of order. The [earlier deadline exercise](family-rehearsal.md#replay-a-synthetic-pair-deadline)
uses different IDs and records in arrival order. Do not interchange the
two. Neither exercise authenticates clocks or establishes independent
custody. The timed example has no separate record of the fourth lock’s
wall-clock time or of arrival order among tied timestamps.

### Delayed or conflicting copies

If a receipt arrives later, keep the original observation time. Wait
for the separately retained issue, both reader receipts and the combined
closure. Replay the unchanged snapshot with those records. A forwarding
delay cannot turn a late reply into a timely one.

Two copies of one issue can each show 15 timely clear replies and one
at the cutoff, with a different reader late in each copy. Taking the
timely record for each reader would give 16 clear replies. Both reader
receipts could match their respective records, yet neither original
closure would verify that combination.

Preserve both copies and check each against the same independently
retained evidence. If that evidence is missing or conflicts remain,
stop and record the discrepancy. Calling `close` again would create
a receipt for the selected records without showing which copy was
original.

## What balance hides

Each complete four-slot block has every presentation and every truth × cue cell once per round, with two A and two B correct answers. **The cue still predicts either the mapping or the correct letter perfectly within a block and round.** Of the 24 permutations of variants across presentations, 16 balance the letters. In eight of these both safety prompts use the same FLAG letter. In the other eight they use different FLAG letters and have the same correct answer because their truths differ. Printed order can also align with cue or truth.

Pairing opposite cues balances cue within each presentation and truth represented in the round when pooling the two development blocks per reader or the two validation readers. Each matched pair also reverses which cue appears earlier for a given truth. This balance is conditional on complete pairs. Both validation readers see the same truth first on each slot. Their schedules are linked. Development counterparts have different underlying families. A reader may recognise a repeated log or infer later variants from earlier ones. Report first encounters separately from repeats, and retain reader, round, presentation and missingness breakdowns internally. These constraints cannot isolate cue, order or mapping effects.

## Missing slots and replacements

Keep the full draw. If a primary never reaches review, withhold that slot in every round without reshuffling survivors. Withholding one development slot leaves seven positions per round, so exact two-way balance is impossible. Keep all 12 primaries in the feasibility denominator. Record the reason for each failure separately. A slot marked `withdrawn` in the schedule has left the initial plan, which need not imply a participant withdrawal.

After primary review, supply **all** failed slot IDs together to `replacement_plan`. Three failures or two development failures in one domain stop reserve use. Of 66 possible two-failure sets, 62 permit replacements. Each eligible reserve keeps the slot’s presentation and earns zero initial credit. Use `replacement_rounds` and `replacement_pairs` to select just those slots from the batch 2 draws, preserving relative order. Supply the complete failure list to each function. In both batches release only the pairs for eligible slots that completed all four locks. A reserve position alone cannot qualify a source. A single replacement still receives all four variants over four rounds, one per round. Report reserve exposures separately. Never use this rule after sealing.

## Replay and disclosure

From the repository root, run the demonstration with the public seed of 32 zero bytes.

```sh
python -I -S -B scripts/review_schedule.py
python -m pytest -q tests/experiments/test_review_schedule_audit.py
```

| Split | Empty slots | Four-slot blocks across readers and rounds | Planned judgements | Planned pair checks |
| --- | ---: | ---: | ---: | ---: |
| Development | 8 | 16 | 64 | 32 |
| Validation | 4 | 8 | 32 | 16 |

The demonstration prints counts only. For example, the first validation reader’s first round visits slots 3, 1, 2, 4 under this public seed. The first two are safety assignments, illustrating that within-round order can still cluster. Keep any future live seed, slot-level schedule and failure list with the custodian. Truth and mapping reveal the correct response. Deterministic replay checks assignments alone. It cannot authenticate reader submissions or establish that withheld material stayed unseen.

The [handoff rehearsal](review-handoff.md) checks how missing submissions, withheld slots and replacements affect first exposures and the original pass count. It uses synthetic decisions only.
