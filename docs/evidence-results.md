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
