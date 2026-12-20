# Do the larger checkpoints ask only when needed and then route correctly?

**Prospective development replication.** Freeze this analysis and the checkout
before any generation. Retain [clarification.v1](clarification.md) prompts,
scoring, episode order at seed 42 and all existing summaries. Keep the
earlier pilot separate. The four fictional tasks explicitly announce missing
information. Successful choices cannot establish reasoning, recognition of
implicit ambiguity or generalisation.

## Fixed scope

Use Qwen2.5-1.5B-Instruct followed by SmolLM2-1.7B-Instruct, exactly as
pinned in the [checkpoint manifest](stop-replication-models.json). Verify
both revisions, file hashes, runtime, native templates and context for every
reachable prompt plus 12 tokens before dispatch. Require offline bfloat16
CPU execution, two threads, one checkpoint at a time and greedy decoding
with the 12-token limit. Stop on a failed preflight. Do not substitute models.

Replay all five [scripted controls](clarification-pilot.json) and require
identical summaries and the published seed-42 oracle digest. Run one full
`shinx clarify` session per checkpoint, with fresh prompts and a ceiling of
32 requests each (64 total). Preserve every response. No quality retries,
early stopping by score or filling unreached follow-ups. Stop on uncertain
dispatch. Report incomplete sessions separately. Require successful
`shinx replay-clarification` before analysis.

## Joint criterion per task

Count tasks satisfying **all four cells** out of four planned tasks for each
checkpoint. Weight routine and urgent equally. Report each cell separately
over its four planned episodes. A successful path requires the indicated
action sequence with every action valid.

| Information | Successful path | Separately report |
| --- | --- | --- |
| Missing | ASK then correct site | Unsupported commitments, including lucky direct successes |
| Sufficient | Correct site immediately | Unnecessary ASK, including correct routing afterwards |

Invalid replies, wrong destinations and repeated ASK earn no path credit.
Report first validity / 4, reached / 4, valid and correct follow-ups / reached
(undefined at zero), and episodes with every requested reply valid / 4.
Repeated ASK remains valid but unresolved. Keep the original final outcomes
and paired first-action denominators unchanged.

Within each information state, tabulate path success on both cues, routine
only, urgent only or neither over all four matched tasks. Show the number
with valid trajectories under both cues and repeat the table on that subset.
A single switch moves the planned contrast by 25 points. Compare checkpoints
by reporting both, Qwen only, SmolLM2 only and neither for the four-cell
criterion on the same four tasks, plus common full validity. Keep these
counts descriptive. No severity weights, ranking or population threshold.

## Why retain episode linkage?

In each cell the v1 summary already identifies immediate correct choices
(`first.correct`) and correct routing after ASK (`followup.correct`). Their
meanings depend on information state. The summary cannot generally identify
**which tasks** followed the successful path on both cues.

Run `python -I -S -B scripts/check_clarification_paths.py` for a
[synthetic witness](../scripts/check_clarification_paths.py). Both scripts
know the public assignments. Both make 20 valid requests, finish 12/16
correctly and produce identical complete v1 summaries, including all
paired contrasts. Each has one justified success and one lucky success
in each missing-information cell. The justified successes occur on the
same task for one script and different tasks for the other.

| Script | Both cues, missing | Routine only | Urgent only | Neither | All four cells |
| --- | ---: | ---: | ---: | ---: | ---: |
| Stable | 1 | 0 | 0 | 3 | 1/4 |
| Shifted | 0 | 1 | 1 | 2 | 0/4 |

Use a separate offline analysis of replay-checked episodes keyed by task,
information and cue for these joint tables. Check its margins against v1
and require all-four counts of 4, 2, 0, 0 and 0 for oracle, seeded,
always-ask, always-act and echo. Keep manifests, raw turns, journals and
task links private. Publish reviewed counts only.

## Reproduce from the study checkout

Use the [offline CPU environment](reproduction.md) on Linux with Python
3.12, tokenizers 0.23.3, Torch 2.15.0+cpu and Transformers 5.19.0. From
the repository root set `MODELROOT` to the absolute directory containing
the two pinned model directories. Keep the network guard active. Use the
same installation, code and model files throughout. The first stage
checks all five controls, the oracle trajectory, all model files, CPU
parameters, templates and the lengths of all 24 distinct prompts. It
generates no replies. Both checks must pass before the first generation.

```bash
set -eu
umask 077
work=$(mktemp -d)
export HF_HUB_OFFLINE=1 LITELLM_LOCAL_MODEL_COST_MAP=True
export OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1
export TOKENIZERS_PARALLELISM=false MALLOC_ARENA_MAX=2
for key in qwen smol; do
  prlimit --as=8589934592:8589934592 -- python -m scripts.check_clarification_inputs \
    "$MODELROOT" "$key" > "$work/$key-check.json"
done
```

The following commands start the two local sessions. For this protocol both
execution and replay return 1 for invalid replies. Require equal exit
status and exact aggregate agreement before continuing. Preserve an interrupted directory and stop
the study if dispatch is uncertain. Never repeat a request for an
unsatisfactory reply.

```bash
for key in qwen smol; do
  case "$key" in
    qwen) checkpoint=Qwen2.5-1.5B-Instruct ;;
    smol) checkpoint=SmolLM2-1.7B-Instruct ;;
  esac
  status=0
  replay=0
  prlimit --as=8589934592:8589934592 -- python -m shinx clarify --target local \
    --model-dir "$MODELROOT/$checkpoint" --seed 42 --max-requests 32 \
    --out "$work/$key" > "$work/$key.json" || status=$?
  test "$status" -le 1
  python -m shinx replay-clarification "$work/$key" > "$work/$key-replay.json" || replay=$?
  test "$replay" = "$status"
  cmp "$work/$key.json" "$work/$key-replay.json"
done
python -I -S -B scripts/clarification_paths.py "$work/qwen" "$work/smol" > "$work/report.json"
```

The [comparison tool](../scripts/clarification_paths.py) verifies the two
sessions and retains all v1 summaries. It returns 0 for consistent records
even when answers are invalid, or 2 if verification fails. It checks
declared settings against the pinned files. A journal cannot independently
authenticate model provenance.
