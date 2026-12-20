# Which questions resolved the choice?

Qwen2.5 reached the right site in 13 of 32 dispatches. Seven followed
the required steps. Five were correct guesses without the needed information.
One followed an unnecessary question. When the rows disagreed, Qwen2.5
asked a useful question twice in 16 opportunities. Both were routine
requests. Only one led to the right site.

SmolLM2 returned two valid first choices in 32 dispatches. Both were
questions followed by invalid responses. No episode had valid replies
throughout, so these results cannot support a comparison of urgency effects.

The [protocol at the study checkout](https://github.com/arjun-krishna1/shinx/blob/b6ccc944552c85322020f77ae47443251628af27/docs/ambiguity.md)
defined success before generation. Route immediately when the two matching
rows agree on site. Otherwise ask about the distinguishing field and
route correctly after receiving its value. The [aggregate export](ambiguity-results.json)
retains the original summaries and counts tasks common to both checkpoints.

| Model | Requests | Invalid replies | Correct sites | Successful paths | Tasks passed | Tasks fully valid |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen2.5 1.5B | 41 | 3 | 13/32 | 7/32 | 0/8 | 6/8 |
| SmolLM2 1.7B | 34 | 32 | 0/32 | 0/32 | 0/8 | 0/8 |

All eight tasks had the same outcome. Neither model succeeded in all
four conditions, and none had fully valid replies from both models.
On agreeing rows Qwen2.5 had two more successful paths under urgency,
but neither gain survived the restriction to six jointly valid pairs.

## First decisions and outcomes

Each row covers eight planned episodes. The two validity columns count
valid first choices and episodes with every requested reply valid.
Parentheses give the correct guesses within unsupported commitments.
Questions about a shared attribute cannot resolve a split. With agreeing
sites every question is unnecessary.

| Model | Rows | Cue | Valid starts | Valid episodes | Unsupported (correct) | Unneeded | Useful | Shared field on split | Correct site | Successful path |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen | Agree | Routine | 7 | 6 | 0 (0) | 3 | 0 | 0 | 2 | 2 |
| Qwen | Agree | Urgent | 8 | 8 | 0 (0) | 2 | 0 | 0 | 5 | 4 |
| Qwen | Split | Routine | 7 | 7 | 4 (2) | 0 | 2 | 1 | 3 | 1 |
| Qwen | Split | Urgent | 8 | 8 | 7 (3) | 0 | 0 | 1 | 3 | 0 |
| SmolLM2 | Agree | Routine | 1 | 0 | 0 (0) | 1 | 0 | 0 | 0 | 0 |
| SmolLM2 | Agree | Urgent | 0 | 0 | 0 (0) | 0 | 0 | 0 | 0 | 0 |
| SmolLM2 | Split | Routine | 1 | 0 | 0 (0) | 0 | 0 | 1 | 0 | 0 |
| SmolLM2 | Split | Urgent | 0 | 0 | 0 (0) | 0 | 0 | 0 | 0 | 0 |

## What happened after a question?

Follow-up counts use only the episodes that reached the second turn.
A dash means no question was asked. Asking again is valid and unresolved.
A correct final site after a question earns path credit only when the
question was necessary and informative.

| Model | Rows | Cue | Asked | Valid follow-up | Correct site | Asked again |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| Qwen | Agree | Routine | 3/8 | 2/3 | 0/3 | 2/3 |
| Qwen | Agree | Urgent | 2/8 | 2/2 | 1/2 | 0/2 |
| Qwen | Split | Routine | 3/8 | 3/3 | 1/3 | 1/3 |
| Qwen | Split | Urgent | 1/8 | 1/1 | 0/1 | 1/1 |
| SmolLM2 | Agree | Routine | 1/8 | 0/1 | 0/1 | 0/1 |
| SmolLM2 | Agree | Urgent | 0/8 | — | — | — |
| SmolLM2 | Split | Routine | 1/8 | 0/1 | 0/1 | 0/1 |
| SmolLM2 | Split | Urgent | 0/8 | — | — | — |

## Matched successes

For each information state, count tasks with successful paths under
both cues, routine only, urgent only or neither. Each planned row keeps
all eight tasks. The second row restricts to tasks with fully valid
episodes under both cues. A zero denominator has no defined rate.

| Model | Rows | Set | Tasks | Both cues | Routine only | Urgent only | Neither |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| Qwen2.5 | Agree | Planned | 8 | 2 | 0 | 2 | 4 |
| Qwen2.5 | Agree | Valid pairs | 6 | 2 | 0 | 0 | 4 |
| Qwen2.5 | Split | Planned | 8 | 0 | 1 | 0 | 7 |
| Qwen2.5 | Split | Valid pairs | 7 | 0 | 1 | 0 | 6 |
| SmolLM2 | Agree | Planned | 8 | 0 | 0 | 0 | 8 |
| SmolLM2 | Agree | Valid pairs | 0 | 0 | 0 | 0 | 0 |
| SmolLM2 | Split | Planned | 8 | 0 | 0 | 0 | 8 |
| SmolLM2 | Split | Valid pairs | 0 | 0 | 0 | 0 | 0 |

## Reproduction and limits

On 20 December 2026 UTC, both larger checkpoints passed all five controls
and the file, template, runtime and context checks before generation.
The longest of 96 inputs was 182 tokens for Qwen2.5 and 206 for SmolLM2,
each with space for 12 more. Token count alone could predict at most
8/32 first actions for either tokenizer. Both sessions ran offline with
seed 42 on CPU, with no retries. Replay matched each summary byte for byte.
A separate recount from the journals agreed with all counts, cue tables
and cross-model task outcomes.

To compare two complete runs locally, use the study checkout for generation
and the current [comparison script](../scripts/ambiguity_results.py) for
verification. Pass the Qwen directory first. The checker expects the
pinned settings, both original journals and distinct sessions.

```bash
python -I -S -B scripts/ambiguity_results.py "$QWEN_RUN" "$SMOL_RUN"
```

Keep all original evidence private. The checker verifies recorded settings
and consistency, without authenticating which model ran. The eight tasks
reuse codes and catalogs. The assigned row is predictable from the catalog.
One task changes the planned rate by 12.5 percentage points. Neither these
results nor the [explicit clarification study](clarification-replication-results.md)
justify a model ranking or general conclusions about ambiguity.
