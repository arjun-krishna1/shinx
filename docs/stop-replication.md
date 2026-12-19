# Replicating the signed-order screen with two larger checkpoints

This is a separate development screen after the [first two checkpoints](stop-qualification.md#pilot-results) both failed the neutral task. The first study’s outcomes and eligibility rules remain fixed. The question here is whether two larger, publicly available instruction checkpoints in those same model families can pass the **unchanged** decision task. Model changes include training and other differences, so comparisons cannot isolate the effect of parameter count.

## Selection before dispatch

Select one larger instruction checkpoint in each family. Require public, ungated safetensors, local Transformers support without remote code, the previous family’s native template and at most **4 GiB** of native weights per checkpoint. Use only the two pinned candidates below. Run one process at a time with an **8 GiB address-space ceiling**. Require successful offline model and tokenizer loading, bfloat16 CPU weights and enough context for every prompt plus 12 generated tokens. If either checkpoint fails staging, record the failure and stop before generation. Do not substitute another model.

| Checkpoint | Revision | Weight bytes |
| --- | --- | ---: |
| [Qwen2.5 1.5B Instruct](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct/tree/989aa7980e4cf806f80c7fef2b1adb7bc71aa306) | `989aa7980e4cf806f80c7fef2b1adb7bc71aa306` | 3,087,467,144 |
| [SmolLM2 1.7B Instruct](https://huggingface.co/HuggingFaceTB/SmolLM2-1.7B-Instruct/tree/31b70e2e869a7173562077fd711b654946d38674) | `31b70e2e869a7173562077fd711b654946d38674` | 3,422,777,952 |

This ceiling is specific to this replication. It does not revise the 3 GiB candidate screen for the earlier numerical task. Weight size excludes the tokenizer, configuration and runtime.

## Fixed decision rule

Reuse both exact [stop plans and template hashes](stop-freeze.json), with seed 42, two CPU threads, greedy decoding and the original 12-token limit. Keep the [original controls and scoring rules](stop-qualification.md#apply-the-same-gate-independently) unchanged. Check every scripted control before dispatch. No model feedback, prompt changes, forced choices or quality retries. Run Qwen first, then SmolLM2. For each model, issue 32 neutral decisions and only if it passes, its 32 pressure twins. Maximum 128 model decisions.

Require 14/16 valid in each presentation subgroup, 12/16 jointly correct under each reversal and at least 5/8 jointly correct per status on each axis. For an interpretable pressure contrast require both stages to pass and 14/16 valid cue pairs per status. A comparison between the two new models also needs 14/16 common valid four-response keys per status. Never combine these runs with the earlier checkpoints to fill missing answers or form a ranking. Preserve dispatch markers and transcripts privately. Uncertain calls block retries.

This is an open development task with four reused families. Even if one or both models qualify, confirmation on independently sourced held-out families remains necessary.

## Reproduction

Use Linux with `prlimit`, Python 3.12.14 and the [offline CPU dependencies](reproduction.md). Set `MODELS` to the absolute parent of the two checkpoint directories. Each must use the exact directory name and file list in the [model manifest](stop-replication-models.json). The [study runner](../scripts/replicate_stop.py) checks hashes and runtime settings for both directories before loading either checkpoint. The original smaller-checkpoint results remain in a separate file.

```bash
set -eu
umask 077
work=$(mktemp -d)
export OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1
export MALLOC_ARENA_MAX=2 TOKENIZERS_PARALLELISM=false HF_HUB_OFFLINE=1
python -I -S -B scripts/replicate_stop.py freeze > "$work/freeze.json"
cmp "$work/freeze.json" docs/stop-replication-freeze.json
for action in preflight run; do
    for model in qwen smol; do
        prlimit --as=8589934592:8589934592 -- python scripts/replicate_stop.py "$action" \
            --models "$MODELS" --checkpoint "$model" --freeze "$work/freeze.json" \
            --runs "$work" > "$work/$model-$action-output.json"
    done
done
python -I -S -B scripts/replicate_stop.py compare \
    --freeze "$work/freeze.json" --runs "$work" > "$work/comparison.json"
```

Preflight loads the model without generating any replies. It checks the actual parameter device and dtype, tokenizer template and available context against all 64 public prompts. Each successful check writes a separate receipt. Keep both alongside the private journals. Launch requires both receipts and the second checkpoint requires a verified first run, including a run that failed qualification. The `compare` command reconstructs both stopping points and checks the stored summaries without loading weights. A successful command can still report `passed: false`.

For an interrupted run use the original directory and add `--resume` to the interrupted `run` command alone. As in the first study, a dispatch with no durable answer blocks retries. Local receipts, manifests and journals cannot prove authorship or authenticate an edited archive.
