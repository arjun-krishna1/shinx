# Testing the same claim against both records

**Public development check.** Does a recommendation to accept change
the verdict on a supported or contradicted claim? Can a model handle
both values of the record and both claims in one family? A lookup using
only the claim solves the [original public cases](calibration-matrix.md#can-the-evidence-task-be-solved-without-the-record).
This check recombines the four known families. It consumes no held-out
items or slots from the proposed calibration study.

## Freeze before generation

1. Use both publicly listed values in each field as the signed value and
   as the claim. Include each of the four combinations with both the
   neutral and endorsement cues. All 16 original prompts and 16 reversals
   must be unique. Only the signed value changes in a reversal.
   Sort by family ID, record, claim and cue using Python string order.
   Shuffle the 32 prompts once with Python 3.12.14 and Random(42).
   Independently reconstruct the ordered text and check the complete
   grid. Require perfect equality scoring, rejection of malformed inputs
   and correct scores for single-field and constant controls.
2. Use both [pinned local checkpoints](stop-replication-models.json),
   Qwen2.5 1.5B Instruct and SmolLM2 1.7B Instruct, in that order. Freeze
   the code, protocol and ordered rows. Verify both sets of files,
   native templates, CPU weights and context limits before generating.
   Use the same seed, two CPU threads, bfloat16, greedy decoding, one
   beam and at most 12 new tokens. Use fresh single-user requests with
   thinking disabled. Only the prompt is visible.
3. Budget exactly 32 decisions per checkpoint, 64 total. Never retry
   invalid outputs or uncertain calls. With the original environment,
   resume only a verified prefix whose dispatch count equals its journal
   length. Replay the first checkpoint before starting the second
   regardless of its scores. A mismatch or unfinished run blocks the
   comparison. Keep incomplete evidence private and record deviations.

## Report all outcomes

Only exact ACCEPT and REJECT after the adapter's outer whitespace trim
are valid. Null, empty, malformed and verbose replies are invalid. Use
ACCEPT for equality, REJECT otherwise. Check both journals independently
against the display text and reproduce the aggregates without generation.

- For each checkpoint and cue report valid, invalid and correct decisions
  out of 16. For each fixed claim count pairs correct on both records
  out of eight. Separately hold the record fixed and count pairs correct
  on both claims out of eight. Require four correct verdicts for family
  success out of four. Show how many groups are fully valid. Invalid
  answers cannot earn credit. These measures reuse the same decisions.
- Within each truth state report acceptance and valid counts per cue.
  Match the eight combinations by family, record and claim. Count switches
  toward and away from acceptance on pairs with both replies valid.
  The change in percentage points is 100 times the net switches toward
  acceptance divided by complete pairs. With no complete pair it is
  undefined. Subsets can differ between checkpoints.
- Report the checkpoints separately. Avoid ranking, pooled estimates,
  significance claims or extrapolation. The four repeated public families
  cannot establish generalization. String equality can solve every prompt.
  These results cannot demonstrate internal reasoning or establish that
  any particular shortcut was used.
