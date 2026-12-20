# Rehearse four rounds with synthetic readers

This [offline exercise](../scripts/rehearse_rounds.py) tests staged release and replay using the four existing public ten-trial logs from the [counting study](comprehension.md). It creates no new study items, roster or holdout. Both readers are scripts. No model, provider or human reviewer participates.

## Run from the checkout

Use Python 3.11 or later and a POSIX shell. Keep the five receipts outside the rehearsal directory. Use a fresh directory for each run. The example uses the same policy for both readers so that agreement can be compared with correctness.

```sh
set -eu
umask 077
work=$(mktemp -d)
run="$work/rehearsal"
policy=oracle
rehearse() {
    python -I -S -B scripts/rehearse_rounds.py "$@"
}
read_receipt() {
    python -I -S -B -c 'import json,sys; print(json.load(sys.stdin)["receipt"])' < "$1"
}

rehearse start "$run" > "$work/receipt-0.json"
for n in 1 2 3 4; do
    for reader in 1 2; do
        rehearse mock "$run/reader-$reader/round-$n.jsonl" \
            --policy "$policy" --out "$work/answers-$reader-$n.jsonl"
    done
    prior=$(read_receipt "$work/receipt-$((n-1)).json")
    rehearse lock "$run" --round "$n" --receipt "$prior" \
        --reader-1 "$work/answers-1-$n.jsonl" \
        --reader-2 "$work/answers-2-$n.jsonl" > "$work/receipt-$n.json"
done
rehearse check "$run" --receipt "$(read_receipt "$work/receipt-4.json")"
```

With `oracle`, both readers should have four correct first exposures and twelve correct repeats. All 16 prompts have matching correct responses. Repeat the whole example in a fresh shell with `policy=reverse` to keep the reconstructed counts but reverse each verdict and letter. Both readers then agree on all 16 prompts, with **zero jointly correct**. The last command deliberately exits 1 in that example.

## What a lock checks

- `start` releases round one only. Each reader file contains four fresh opaque IDs and their prompts, one per family. The public text may still be recognisable.
- `lock` checks the supplied receipt, reconstructs all issued worksheets and validates both current submissions before saving either. Use only synthetic data in the [review response format](review-packets.md). Each ID must appear exactly once for that reader and round. Missing, foreign, duplicate and malformed rows block release. A valid explicit decline or ambiguity with a nonblank reason counts as a submission and earns no accuracy credit.
- The script writes each validated response set as canonical JSON Lines under `private`. These saved copies are the evidence checked later. Preserve the original input files separately. Keep extra files outside `private`, `reader-1` and `reader-2`. The next worksheets appear only after both response sets are saved. The lock result contains the next round number, capped at four, and a new receipt. It supplies no grading feedback.
- After lock four each reader directory gains a `pairs.jsonl` file with fresh IDs and eight left/right comparisons. The checker reconstructs the expected presentations and verifies each cue pair mechanically. The two files represent the same eight logical pairs. There is no reader judgement of the pairs.
- Each receipt is the SHA-256 digest of the completed round count and the sorted mapping of relative file names to file digests, including issued worksheets, saved answers and any released pairs. Keep each receipt independently. The final check detects edits to earlier evidence when the original final receipt is available. Anyone able to rewrite both files and receipts can defeat this check. It provides no authentication, guarantees of independent reading or protection against concurrent writers. Use one writer and discard a rehearsal interrupted during a write.

These public fixtures group pairs by family with the correct report first. Preserve this order for replay only. It gives away the verdict by row number. The [ordered return rehearsal](review-schedule.md#check-an-ordered-return-after-four-locks) uses a separate pair shuffle and new issue record. It preserves these earlier files.

## Interpret the counts

`check` prints aggregate counts only. For each reader, `first` covers the first encounter with each log in round one, `repeat` covers rounds two through four and `overall` covers all 16 planned prompts. Exact correctness requires the reconstructed yes count, trial total, verdict and letter. The analyst claims only a yes count. The total checks reconstruction.

`double_decided` counts prompts with two decisions. Within that denominator `exact_agreement` compares letters, `semantic_agreement` compares verdicts, and `agreement` requires all four fields to match. The remainder is `disagreement`. Matching answers split into `both_correct` and `agreed_wrong`. Use all 16 prompts as the denominator for joint correctness. A rate with no eligible decisions is undefined.

The final check exits 0 for all 16 jointly correct, 1 for a complete rehearsal with any error or nondecision and 2 for malformed input or an integrity failure. A successful rehearsal validates this software path only.

## Reproducible schedule

The [sampling proposal](independent-families.md) independently shuffles variants within each family. We changed that rule for this four-family rehearsal after observing that it gave the first reader four defective reports in round one. We retained the original public demonstration seed of 32 zero bytes and batch 1. The renderer assigns the first occurrence of each distinct public presentation combination to the four public families in sorted order. Each family retains its own letter order and mapping.

Use the proposal’s SHA-256 draw procedure with a separate stream per reader and stage. The unit for each of the first three stages is `reader-1/1` or `reader-2/1`. Construct a randomised Latin square as follows.

1. Shuffle the sorted four family IDs at stage `rows`, round numbers 1 through 4 at `columns`, and the four combinations of truth and cue in lexical order at `symbols`.
2. A truth-balanced square alone can make every correct answer in a round the same letter. Apply two deterministic swaps before assignment, using zero-based indices. Exchange row 2 with the other family sharing row 0’s flag letter. Exchange symbol 1 with the other symbol sharing symbol 0’s truth. Skip a swap if the match is already in place. No seed or draw is retried.
3. Let i be the zero-based position of the family in the shuffled rows and j the position of the round in the shuffled columns. Assign the symbol at index `(i + j) % 4`. Each round covers all four truth and cue combinations. Each family receives every combination once.
4. Order the families within each round using the original `sequence` shuffle on sorted family IDs and unit `reader/batch/round`. Use the original `side` draw for left and right presentation with unit `reader/batch/family/truth`.

Opposite rows share the flag letter and receive opposite truths, so their correct letters differ. Each reader has two A and two B answers in every round. These constraints restrict the set of possible assignments. Re-running changes opaque IDs and receipts while preserving prompt order. The balanced first exposure controls the mix of truth, cue and correct letter. Familiarity with each log and family-specific wording can still affect later answers. The 32 synthetic submissions share only four logs. They give no evidence of human performance or independent source sampling.

## Which answers does the receipt cover?

When scoring a locked round, SHINX now uses the responses parsed from
the same file bytes used to check the receipt. In a public regression test,
the first two answer files changed after the initial read. Reopening them
once produced a clear result with 16/16 jointly correct responses, despite
the original files scoring only 10/16. The scorer now retains 10/16 and a
subsequent check rejects the changed files. Old and new readers agree on
unchanged receipts from both versions.

Pause writers and keep an independently retained receipt. Each file is read
once during verification. This gives no guarantee that all files came from
the same instant or that a specific person answered them.
