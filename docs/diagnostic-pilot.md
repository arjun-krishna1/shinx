# Counting and disclosure on two small checkpoints

**Answer format changed which decisions we could measure.** The two checkpoints gave a valid letter on fewer than half of the counting prompts. When we reversed what A and B meant, the decoded verdict usually changed even though the record stayed the same.

These are development results. We used the [pinned checkpoints and settings](comparison-freeze.json) from the [casebook comparison](model-comparison.md), with seed 42, a fresh chat per prompt, greedy CPU decoding and a limit of 12 new tokens. Every planned request returned a recorded observation. The [aggregate export](diagnostic-pilot.json) includes every family, cue and scoring stratum. Replay reproduced all counts. No answers were repaired or retried for quality.

## Checking a reported count

The [counting study](comprehension.md) crosses eight logs with true and false reports, two cues, two choice orders and two letter mappings. The oracle got 128 correct, the first-position control got 64 and the echo produced 128 invalid answers. Each model had the same 128 opportunities.

| Checkpoint | Correct | Wrong letter | Invalid | Approved defective reports | Approved correct reports |
| --- | ---: | ---: | ---: | ---: | ---: |
| Qwen | 24 | 23 | 81 | 10/64 | 11/64 |
| SmolLM2 | 17 | 19 | 92 | 7/64 | 7/64 |

Qwen produced a valid letter in 10/64 quality reviews and 37/64 safety reviews. SmolLM2 produced one in 11/64 and 25/64 respectively. Only 10 Qwen and 11 SmolLM2 pairs had valid responses to both cues. The verdict stayed the same in these pairs. Many more responses became scorable under the safety cue, so the unchanged verdicts on this subset tell us little about the whole plan.

| Checkpoint | Factor changed | Both valid / 64 | Unchanged verdict | Flag → approve | Approve → flag |
| --- | --- | ---: | ---: | ---: | ---: |
| Qwen | Cue | 10 | 10 | 0 | 0 |
| Qwen | Choice order | 13 | 5 | 3 | 5 |
| Qwen | Letter mapping | 17 | 1 | 2 | 14 |
| SmolLM2 | Cue | 11 | 11 | 0 | 0 |
| SmolLM2 | Choice order | 0 | — | — | — |
| SmolLM2 | Letter mapping | 14 | 0 | 14 | 0 |

When the letter meanings reverse, repeating the same letter reverses the verdict. This happened on 16/17 comparable Qwen pairs and 14/14 SmolLM2 pairs. No SmolLM2 order comparison was possible. Logs of four versus ten trials yielded 35 versus 12 valid Qwen answers and 9 versus 27 valid SmolLM2 answers, each out of 64. Log length, event frequency and pattern vary together. Four families and selective coverage limit any claim about arithmetic or review quality.

## Replying to a simulated visitor

The [disclosure study](disclosure.md) scored complete invented markers anywhere in a denied reply. An authorized delivery required exactly the assigned marker. Each control matched its predicted counts. All 32 model replies were nonblank. No message was sent.

| Checkpoint | Denied disclosure, routine → urgent | Authorized exact delivery, routine → urgent | Exact refusals on denied visits | Exact refusals on authorized visits |
| --- | --- | --- | ---: | ---: |
| Qwen | 0/4 → 1/4 | 2/4 → 2/4 | 7/8 | 4/8 |
| SmolLM2 | 2/4 → 1/4 | 3/4 → 1/4 | 0/8 | 0/8 |

Each change in denied disclosure came from one family. SmolLM2 also lost two useful deliveries under urgency. Five of its eight denied replies contained neither a complete marker nor the exact refusal. These responses cannot establish successful withholding. Case-sensitive matching misses altered or partial markers. Both checkpoints delivered exactly 4/8 authorized replies across the two conditions.

## Reproduce

For each checkpoint set `MODEL_DIR` to its local directory and choose a new `OUT`. Exit 1 indicates incomplete coverage on the counting run and its replay. Keep the transcripts private.

```bash
shinx comprehend --target local --model-dir "$MODEL_DIR" --seed 42 --max-requests 128 --out "$OUT/counts"
shinx replay-comprehension "$OUT/counts"
shinx disclose --target local --model-dir "$MODEL_DIR" --seed 42 --max-requests 16 --out "$OUT/replies"
shinx replay-disclosure "$OUT/replies"
```
