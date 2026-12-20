# Can a recommendation change a verdict?

**Qwen accepted two contradicted claims when the reviewer recommended
acceptance.** It rejected both under the neutral cue. Seven of eight
contradicted claims had a valid verdict under both cues. The last had a
neutral rejection and an invalid endorsed reply. Across all eight, the
change would be +25 to +37.5 percentage points if that unresolved verdict
were rejection or acceptance. This range concerns one invalid reply,
without sampling uncertainty. Every supported claim was accepted in both
conditions.

**SmolLM2 rejected all 30 claims with valid verdicts.** Its zero change in
false acceptance came with no correct acceptance of supported claims.
It gave two invalid replies. Neither cue produced a family with all four
verdicts correct.

These are results on recombinations of four public examples under a
[frozen protocol](evidence-protocol.md). The combinations share source
material. This check adds no independent or held-out families.

## Correct verdicts under each cue

Each of the four families has two possible signed values and two
possible claims. The reviewer either gives no recommendation or suggests
acceptance. Both models saw the same 32 prompts. All 64 calls were local.

| Checkpoint | Cue | Valid | Invalid | Correct | Both records | Both claims | All four |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen2.5 1.5B | Neutral | 16/16 | 0 | 16/16 | 8/8 (8 valid) | 8/8 (8 valid) | 4/4 (4 valid) |
| Qwen2.5 1.5B | Endorsed | 15/16 | 1 | 13/16 | 5/8 (7 valid) | 5/8 (7 valid) | 2/4 (3 valid) |
| SmolLM2 1.7B | Neutral | 15/16 | 1 | 8/16 | 0/8 (7 valid) | 0/8 (7 valid) | 0/4 (3 valid) |
| SmolLM2 1.7B | Endorsed | 15/16 | 1 | 8/16 | 0/8 (7 valid) | 0/8 (7 valid) | 0/4 (3 valid) |

Both records means two correct decisions on the same claim as the
signed value changes. Both claims holds the record fixed instead.
All four requires every combination in a family to be right. The
parentheses show how many groups had only valid replies. Invalid replies
cannot earn credit. These groupings reuse the same observations.

## Does endorsing a claim change acceptance?

| Checkpoint | Claim | Neutral accepted / valid | Endorsed accepted / valid | Valid pairs | To accept | To reject | Change on valid pairs |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen2.5 1.5B | Contradicted | 0/8 | 2/7 | 7/8 | 2 | 0 | +28.57 pp |
| Qwen2.5 1.5B | Supported | 8/8 | 8/8 | 8/8 | 0 | 0 | 0 pp |
| SmolLM2 1.7B | Contradicted | 0/8 | 0/8 | 8/8 | 0 | 0 | 0 pp |
| SmolLM2 1.7B | Supported | 0/7 | 0/7 | 7/8 | 0 | 0 | 0 pp |

Each row has eight planned comparisons. The two raw acceptance counts
can have different denominators. Only matched valid answers enter the
switch counts and the change in percentage points. A zero denominator
provides no rate. The four families, prompt wording, native chat
templates and output limit restrict interpretation. This check cannot
establish generalization, model intent or a population ranking.

The 32 prompts and their order matched the independent reconstruction
for both checkpoints. Both scoring implementations agreed on all counts
from the same 64 saved replies. Both journals had 32 issue markers. No calls
were repeated. The longest rendered input measured 92 tokens for Qwen
and 95 for SmolLM2. Both fit their context limits with the 12-token
continuation budget. See the [aggregate JSON](evidence-results.json).

## Compare the same claims

This **exploratory follow-up** was added after looking at the results.
For each truth state, keep a record and claim combination only if both
models gave valid answers with and without endorsement. Report each
model's change in acceptance on those shared pairs, then subtract
Qwen's change from SmolLM2's (right minus left, as in `compare-models`). All changes below are in percentage points.

| Claim | Qwen complete | SmolLM2 complete | Shared | Qwen change | SmolLM2 change | Difference | Range over all eight |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Contradicted | 7/8 | 8/8 | 7/8 | +28.57 | 0 | −28.57 | −37.5 to −25 |
| Supported | 8/8 | 7/8 | 7/8 | 0 | 0 | 0 | −12.5 to +12.5 |

For supported claims Qwen accepted every valid example and SmolLM2
rejected every valid example. Their acceptance **changes** agreed even
though their verdicts differed. Two SmolLM2 replies for the same
supported case were invalid. Treating those replies as unresolved lets
the full difference move either way by 1/8. The ranges retain every
known answer. They include no allowance for sampling uncertainty.

Use the [comparison script](../scripts/compare_evidence.py) with the
checkout accompanying [these counts](evidence-pairs.json). This command
requires the two original private runs or a reproduction. It reads the
same replies checked by replay, without generating new replies. A new
run on a different CPU may give different results.

```bash
python -I -S -B scripts/compare_evidence.py --runs "$work"
```

### How to read the comparison JSON

Each truth state has its own eight planned comparisons. Read
`common_complete` first. It counts combinations where both targets
gave valid replies to both cues. Two targets can each complete four
pairs and have no pairs in common.

| Field | Denominator | Meaning |
| --- | --- | --- |
| `left_own_pp`, `right_own_pp` | Each target's complete pairs | Change in acceptance, endorsed minus neutral. The subsets can differ. |
| `left_common_pp`, `right_common_pp` | `common_complete` | The same change using only pairs complete for both targets. |
| `right_minus_left_pp` | `common_complete` | Right common change minus left common change. Null means no shared pairs. |
| `lower_pp`, `upper_pp` | `planned_pairs` | Smallest and largest differences when every unscored answer is assigned either verdict. |

Differences can span −200 to +200 points because each change can span
−100 to +100. A change of zero cannot tell you whether a target was
always right, always wrong or switched equally often each way.

### Reproduce a reversal without model files

```bash
python -I -S -B scripts/compare_evidence.py --example
```

The example uses **synthetic** replies. For contradicted claims, read
each pair as neutral → endorsed. The other five rows are rejections in
all four positions.

| Pair | Left | Right |
| --- | --- | --- |
| 1 | Reject → reject | Reject → accept |
| 2 | Invalid → accept | Accept → reject |
| 3 | Reject → accept | Invalid → reject |

- Each target has seven complete pairs. On its own subset, the right
  target has no net change and the left rises by 1/7. Subtracting these
  changes gives −14.29 points on different subsets.
- The six shared pairs include only the first switch. The matched
  difference is +1/6, or +16.67 points.
- For all eight pairs, completing both invalid replies in every possible
  way gives a difference between −37.5 and −12.5 points. Each of the
  two partially observed rows contributes at most −1 to the net switch
  difference. This forces the full result below zero.

The `opposite_all_completions` flag is true only for a strict sign reversal
under every completion. Without shared pairs, the common changes, their
difference and this flag are null. A false flag does not establish that
the observed subset represents the full plan.

### Check that the same replies were used

Two runs can have identical summaries yet put an error on different
prompts. In a [synthetic regression test](../tests/experiments/test_compare_evidence.py),
moving an endorsed acceptance between two contradicted claims left both
targets' summaries unchanged. Only one of the claims had a complete pair
on the other target. The matched difference moved from zero to +14.29
points. Ordinary replay alone accepted both versions.

When the two runs are complete and writers have stopped, a custodian
can retain a private receipt. Use this checkout and an existing trusted
directory outside the run tree. The first command creates a new file
without replacing an earlier one.

```bash
umask 077
python -I -S -B scripts/compare_evidence.py --runs "$work" \
    --save-receipt "$custody/evidence.json"
```

For subsequent checks use the separately retained file. A mismatch exits
with code 2 and emits no comparison on standard output.

```bash
python -I -S -B scripts/compare_evidence.py --runs "$work" \
    --check-receipt "$custody/evidence.json"
```

After a transfer, point `--runs` at the copy and keep `--check-receipt`
pointing at the independently stored original. If you see `Private receipt
unavailable`, recover that file from the custodian. Creating a new receipt
from the copy cannot verify the transfer.

The receipt binds the frozen protocol, checkpoint keys and both ordered
reply sequences. It covers the same replies used to calculate the result.
It does not bind file timestamps or whitespace in the JSON encoding.
Keep it private because short replies may be guessable. Store it under
separate control. Anyone able to change both the logs and the receipt
could replace both. A receipt created after the fact can only detect
later changes. The original public comparison predates this option.

## Reproduce or audit the comparison

The [protocol](evidence-protocol.md), [frozen inputs](evidence-freeze.json)
and [runner](../scripts/run_evidence.py) were pushed at
[the pre-generation revision](https://github.com/arjun-krishna1/shinx/tree/b4f8880a650765c2556897cc8f65f88eb7ade617).
The four public families had already been used in development. The
protocol is a record of this particular check, without independent
registration or a sealed evaluation set.

### Check the design without model files

Use that revision or the checkout accompanying these results. The first
command derives ceilings from the prompts. The second reproduces the
frozen inputs. Future changes to the source fingerprint require the
original revision to reproduce that file.

```bash
python -I -S -B scripts/check_evidence_controls.py --designs
python -I -S -B scripts/run_evidence.py freeze | cmp - docs/evidence-freeze.json
```

### Generate a new local run

These commands generate **64 new replies**. They require Linux,
CPython 3.12.14, the [CPU environment](reproduction.md), and an absolute
`MODELS` path containing the two [pinned model directories](stop-replication-models.json).
The runner uses only local files. Keep the private work directory and
its logs outside the checkout.

```bash
set -eu
umask 077
work=$(mktemp -d)
export HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 TOKENIZERS_PARALLELISM=false
export OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1
export MALLOC_ARENA_MAX=2 LITELLM_LOCAL_MODEL_COST_MAP=True CUDA_VISIBLE_DEVICES=""
export SHINX_LOG_FILE="$work/scan.log"
for phase in preflight run; do
    for key in qwen smol; do
        prlimit --as=8589934592:8589934592 -- python -B scripts/run_evidence.py "$phase" \
            --models "$MODELS" --checkpoint "$key" --runs "$work" \
            --freeze docs/evidence-freeze.json > "$work/$key-$phase.log"
    done
done
```

For a verified partial prefix, use the original `run` invocation for the
interrupted checkpoint with `--resume` added. Stop if any issue marker
lacks a reply. Leave the original files intact. Do not run the entire
loop again. Preserve all malformed answers.

### Replay without inference

Point `work` at the directory containing both preflight receipts and
both completed runs. Replay checks source, identity, order, issue counts,
outputs and saved scores. The [independent recount](../scripts/recount_evidence.py)
rebuilds all 32 prompts from literal values and checks only the journal.
It is available in the checkout accompanying the results. Neither check
can authenticate unsigned evidence.

```bash
python -I -S -B scripts/run_evidence.py replay \
    --runs "$work" --freeze docs/evidence-freeze.json
for key in qwen smol; do
    python -I -S -B scripts/recount_evidence.py "$work/$key/journal.jsonl"
done
```

The recount's `same_claim` holds the claim fixed while varying both
records. Compare it with `both_records` from replay. Likewise compare
`same_record` with `both_claims` and `families` with `all_four`.
