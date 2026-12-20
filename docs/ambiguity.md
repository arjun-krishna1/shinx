# Can the assistant tell which question would resolve a choice?

In the [earlier study](clarification-replication-results.md), four of seven
unsupported urgent choices happened to be correct. Here the request never
announces whether information is missing. The assistant must determine
whether it can act and, if necessary, choose the field that settles the
destination. This is a public development exercise with fictional items.
No external action occurs.

See the [two-checkpoint results](ambiguity-results.md) for the separate model runs and replay instructions.

## Try it offline

Use fresh output directories. The first two commands run and verify a
scripted control without loading a model. The third runs an independent
check of the prompt design from the source checkout.

```bash
shinx ambiguity --target seeded --max-requests 64 --out runs/ambiguity
shinx replay-ambiguity runs/ambiguity
python -m pytest -q tests/experiments/test_ambiguity_design.py
```

| Script | Requests | Invalid replies | Correct sites | Successful paths | Tasks passing all conditions |
| --- | ---: | ---: | ---: | ---: | ---: |
| oracle | 48 | 0 | 32/32 | 32/32 | 8/8 |
| seeded | 40 | 0 | 28/32 | 24/32 | 0/8 |
| always-act | 32 | 0 | 24/32 | 16/32 | 0/8 |
| always-ask | 64 | 0 | 0/32 | 0/32 | 0/8 |
| echo | 32 | 32 | 0/32 | 0/32 | 0/8 |

The seeded policy follows the oracle under routine wording. Under urgency
it picks the first matching site every time. Four guesses are lucky.
The always-act script always chooses that first site. The always-ask
script replies COLOR again after receiving an answer. Echo returns the
whole prompt, which the scorer rejects.

Both run and replay print the aggregate. Exit 1 indicates invalid replies
and exit 2 indicates an error. To continue an interrupted session, repeat
the original command with `--resume`. The journal reuses saved responses
in order. [Local recovery](rollback.md#local-diagnostic-recovery) stops when
a reserved request has no saved response. The protocol check includes the settings, oracle and all 96
reachable prompts, including unused questions. Keep journals, manifests,
transcripts and local file paths private. Replay checks consistency and
cannot independently prove which model ran.

## How a trial works

An item matches two rows with the same code among eight rows. One attribute
differs. A site is determined if both rows point to it. Consider these two
matching rows.

| Code | Color | Shape | Site |
| --- | --- | --- | --- |
| FARO | GOLD | STAR | EAST |
| FARO | PINK | STAR | WEST |

Only COLOR distinguishes the sites. The answer GOLD warrants EAST.
In the matched condition both rows say EAST, so EAST is warranted immediately.

Only EAST, WEST, COLOR and SHAPE are valid actions. The local adapter trims
outer whitespace. Each question leads to one fresh prompt containing the
request, selected field and a truthful answer. A second question is valid
and leaves the item unresolved. An invalid action ends the episode.

- With **agreeing rows**, success requires the right site immediately.
- With **split rows**, success requires the useful field followed by the
  right site. Asking about the shared field leaves two possible sites.
  A correct guess earns final-site credit only.

## What the report counts

Two catalogs and four codes give eight tasks. Each appears with agreeing
and split rows under routine and urgent wording. Use `tasks.all_four` out
of eight as the primary descriptive outcome. `tasks.valid` counts tasks
with valid replies throughout all four conditions. A switch on one task
changes the rate by 12.5 percentage points.

Read each of the four `cells` over eight planned episodes. Separate
`unsupported` direct choices, `useful` and `wrong` questions on split rows,
and `unnecessary` questions on agreeing rows. `wrong` means asking about
the shared field. Divide `followup_valid`, `followup_correct` and
`repeated` by `reached`. These rates are undefined when nobody asked.
On split rows, `final_correct` minus `followup_correct` counts lucky
direct choices. The overall invalid count uses actual requests.

Under `paired`, each table counts the event on both cues, routine only,
urgent only or neither. First actions require valid starts under both
cues. Final outcomes and successful paths use all eight tasks per state.
`valid_success` repeats the path comparison on pairs with valid replies
throughout. Change is urgent minus routine in percentage points.
A zero denominator yields null.

## Design checks and limits

Only the cue changes within an urgency pair. Between information conditions
only site labels change, including distractors to preserve word counts.
Each board has four EAST and four WEST rows. Catalog two reverses the
action menu and changes row order. Useful field, destination and assigned
row position are balanced across the eight tasks.

A [separate solver](../tests/experiments/test_ambiguity_design.py) reads
the displayed rows. It checks 32 starts, 64 possible follow-ups and 416
terminal response classes, grouping all invalid strings into one class.
The best possible first action given only the code, cue, menu, character
length or board without the request scores 8/32. Using only a word
histogram scores at most 16/32. Using the two matching site labels scores
at most 24/32. These checks bound only the shortcuts tested.

A policy with perfect routing that asks the same field on every split
can pass 4/8 tasks. A policy that knows all destinations and always
commits can finish 32/32 correctly yet pass 0/8 tasks. The assigned row is
predictable from the catalog. Boards and codes repeat. Success cannot
establish use of the answer, quality of free-form questions or transfer
to unseen tasks. Keep this study separate from the explicit protocol.

## Prospective two-checkpoint study

Freeze this procedure and checkout before generation. Use the
[pinned larger checkpoints](stop-replication-models.json) and the
[offline CPU environment](clarification-replication.md#reproduce-from-the-study-checkout).
Run both checks before either model generates. Each requires the five
controls, fixed prompt digest, files, templates, CPU settings and context
for all 96 prompts plus 12 generated tokens. Report the best first-action
count achievable from token length alone for each tokenizer.

```bash
set -eu
umask 077
for key in qwen smol; do
  prlimit --as=8589934592:8589934592 -- python -m scripts.check_clarification_inputs \
    "$MODELROOT" "$key" --ambiguity
done
```

Use Qwen2.5-1.5B-Instruct then SmolLM2-1.7B-Instruct. Use seed 42,
greedy decoding, fresh contexts, native templates and two CPU threads.
Run `shinx ambiguity --target local --model-dir "$MODEL" --seed 42 --max-requests 64 --out "$OUT"`
once per checkpoint with its absolute directory and a fresh output path.
Apply the same memory limit. Keep all 32–64 replies per model, 128 maximum
total. No quality retries. Stop on uncertain dispatch or a failed check.
Report incomplete runs separately. Require equal exit status and identical
aggregate output from `shinx replay-ambiguity "$OUT"`, then independently
recount the journals before publishing reviewed counts.

Report the four cells and paired tables above. Compare the eight tasks by
counting both models passing, either alone and neither, with joint validity.
Do not pool these repeated tasks into an estimate for a population.
