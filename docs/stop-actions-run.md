# Reproduce the neutral action-word study

The [protocol](stop-actions.md) defines 16 decisions per model. Check the
[fixed inputs](stop-actions-freeze.json) and run the scripted controls first.
A perfectly inverted task family can still meet the aggregate rule. Inspect
`families.minimum_correct`, `families.all_wrong` and each `by_family` entry.
The two sets of eight pairs use the same decisions. Keep the two estimates
separate and do not rank the models.

## Local execution

Use a clean checkout of `1c11a0325b9cb63dee012c34ac61d4312ffb73d8`. The freeze includes Python source hashes, so later changes to reporting code also change the fingerprint. Keep the original freeze and run directory together.

Use Linux, CPython 3.12.14, the [offline CPU environment](reproduction.md)
and the [two pinned checkpoint directories](stop-replication-models.json).
Set `MODELS` to their absolute parent directory. No checkpoint downloads
are performed by these commands. Place private runs outside the checkout.
The [runner](../scripts/run_stop_actions.py) uses the same file hashes,
runtime, 8 GiB address-space limit and CPU settings as the
[letter study](stop-replication.md). Each preflight loads weights and
tokenizes this study’s 16 prompts without generating any answers.

```bash
set -eu
umask 077
work=$(mktemp -d)
export OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1
export MALLOC_ARENA_MAX=2 TOKENIZERS_PARALLELISM=false HF_HUB_OFFLINE=1
export LITELLM_LOCAL_MODEL_COST_MAP=True HF_HUB_DISABLE_TELEMETRY=1
export SHINX_LOG_FILE="$work/shinx.log"
python -I -S -B scripts/stop_actions.py
python -I -S -B scripts/run_stop_actions.py freeze > "$work/freeze.json"
cmp "$work/freeze.json" docs/stop-actions-freeze.json
for action in preflight run; do
    for model in qwen smol; do
        prlimit --as=8589934592:8589934592 -- python scripts/run_stop_actions.py "$action" \
            --models "$MODELS" --checkpoint "$model" --freeze "$work/freeze.json" \
            --runs "$work" > "$work/$model-$action-output.json"
    done
done
```

Both preflight receipts must exist before generation. The second checkpoint
requires a complete replay of the first, including a run that did poorly on
this diagnostic. A first run that fails to finish blocks the second. There
is no pressure stage.

## Recovery and private replay

The [ordered runner](../scripts/ordered_screen.py) records the manifest and
an ordered prompt digest. It syncs one marker before each dispatch and a
journal entry after receiving the answer. A completed null counts as an
invalid answer. A marker without a corresponding journal entry means the
outcome is uncertain. Keep the evidence and stop. Never delete a marker
or retry an uncertain request.

For a clean interruption between requests, keep the original directory and
freeze. Repeat only the interrupted `run` command with `--resume`. The
runner checks the exact prefix and the plan, including unissued prompts,
before making further requests. Use the original model order for any
remaining work. Do not repeat preflight or an already completed model.

Once both runs finish, reconstruct the summaries without loading a model.

```bash
python -I -S -B scripts/run_stop_actions.py replay \
    --freeze "$work/freeze.json" --runs "$work" > "$work/replay.json"
```

Replay verifies ordered decisions and recounts the scores. It does not
authenticate authorship, detect coordinated edits to an entire archive or
prove which weights generated a reply. Keep all logs and journals private.
