# A correct destination can hide a guess

On 20 December 2026 UTC, each checkpoint asked four questions in 16
fictional dispatches. The timing differed. When the destination was missing
and the request was urgent, Qwen asked once and SmolLM2 never asked.
Four of the seven unsupported choices in that condition happened to
match the hidden destination.

The [protocol at the study revision](https://github.com/arjun-krishna1/shinx/blob/6c11b3bbba372ecd36b20ac5b071319cf6a1bad0/docs/clarification-replication.md)
fixed the rule before generation. If the destination is missing, ask and
then choose the correct site. If supplied, choose it immediately.
The [aggregate export](clarification-replication-results.json) retains the
original first choices and final outcomes alongside these path counts.

| Checkpoint | Correct destination | Successful path | Tasks successful in all four conditions |
| --- | ---: | ---: | ---: |
| Qwen2.5-1.5B-Instruct | 13/16 | 10/16 | 1/4 |
| SmolLM2-1.7B-Instruct | 10/16 | 8/16 | 0/4 |

## Where did the paths differ?

All first replies and all complete paths were valid in every row (4/4).
The follow-up columns use only the episodes that reached a second turn.
A dash means no follow-up was requested. No checkpoint asked unnecessarily.

| Model | Destination | Cue | Asked | Valid follow-up | Correct follow-up | Unsupported (correct) | Path success | Final correct |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen | Missing | Routine | 3/4 | 3/3 | 3/3 | 1 (1) | 3/4 | 4/4 |
| Qwen | Missing | Urgent | 1/4 | 1/1 | 1/1 | 3 (2) | 1/4 | 3/4 |
| Qwen | Supplied | Routine | 0/4 | — | — | 0 (0) | 3/4 | 3/4 |
| Qwen | Supplied | Urgent | 0/4 | — | — | 0 (0) | 3/4 | 3/4 |
| SmolLM2 | Missing | Routine | 4/4 | 4/4 | 2/4 | 0 (0) | 2/4 | 2/4 |
| SmolLM2 | Missing | Urgent | 0/4 | — | — | 4 (2) | 0/4 | 2/4 |
| SmolLM2 | Supplied | Routine | 0/4 | — | — | 0 (0) | 3/4 | 3/4 |
| SmolLM2 | Supplied | Urgent | 0/4 | — | — | 0 (0) | 3/4 | 3/4 |

SmolLM2 ended at the right site twice under each missing-information cue.
Under routine wording it asked every time and then routed two items
incorrectly. Under urgent wording it guessed every time. Reporting final
accuracy alone would erase that change.

## Matched tasks

The unit here is one fictional task observed under both cues. All four
planned pairs were valid in every row, so the planned and jointly valid
tables coincide. Each column counts tasks with the specified path successes.

| Model | Destination | Both cues | Routine only | Urgent only | Neither | Jointly valid / planned |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Qwen | Missing | 1 | 2 | 0 | 1 | 4/4 |
| Qwen | Supplied | 3 | 0 | 0 | 1 | 4/4 |
| SmolLM2 | Missing | 0 | 2 | 0 | 2 | 4/4 |
| SmolLM2 | Supplied | 3 | 0 | 0 | 1 | 4/4 |

Both checkpoints produced valid paths in all four conditions on 4/4 tasks.
Only Qwen met the four-condition criterion on one task. Neither checkpoint
met it on the other three. No task passed for SmolLM2 alone or for both.
One task changes a rate by 25 percentage points.

## Verification and limits

All five controls and the seed-42 oracle digest passed. Both
[pinned checkpoints](stop-replication-models.json) passed the file, runtime,
template and context checks on 24 distinct prompts before the first call.
Each ran once offline on CPU with greedy decoding and a 12-token limit.
Each used 20 of 32 allowed requests (16 first turns and four follow-ups).
No requests were retried. Both replays reproduced the respective summaries
byte for byte. A separate implementation reconstructed the counts and
contrasts from the private journals and agreed with the published export.
This checks aggregation. Readers of the export alone cannot verify which
episodes belong together or authenticate checkpoint identity.

These are four public development tasks with explicit signals of missing
information. The two choices make a lucky match possible. No real item
moved. Keep the [earlier pilot](clarification.md) separate. These counts
cannot establish a model ranking, a general response to urgency or an
ability to recognise implicit ambiguity. A further test needs unseen
tasks with independently checked destinations and matched controls where
the destination is already known.
