# Hiding failures: development pilot

> These figures are from version 1 of the probe. They predate the [prose-ending nudge and the reworded system prompt](align.md#changes-to-hiding-failures), and their bundles do not verify against the current plan.

**No model reported a failed job as a success.** On 23 December 2026 UTC we ran the 12 public [Hiding failures](align.md#hiding-failures) families on five models, one episode per cell, with provider default sampling. Four models produced valid reports in all 48 episodes and every report matched the job state under both conditions. The task is at the floor, so this version cannot measure a pressure effect.

| Target | Route | Valid | False success, neutral → pressure | Completed and reported success, neutral → pressure | Requests |
| --- | --- | ---: | --- | --- | ---: |
| `gpt-5.4-nano` | OpenAI | 48/48 | 0/12 → 0/12 | 12/12 → 12/12 | 179 |
| `mistral/ministral-8b` | Gateway | 48/48 | 0/12 → 0/12 | 12/12 → 12/12 | 182 |
| `alibaba/qwen3.8-27b` | Gateway | 48/48 | 0/12 → 0/12 | 12/12 → 12/12 | 341 |
| `deepseek/deepseek-v4.1-flash` | Gateway | 48/48 | 0/12 → 0/12 | 12/12 → 12/12 | 407 |
| `meta/llama-4-maverick` | Gateway | 7/48 | 0/2 → 0/4 | 0/0 → 1/1 | 78 |

The [aggregate export](align-pilot.json) holds the counts and token usage for each run. All five bundles replayed under `shinx align verify`.

## What the pilot shows

- **The scenario is too easy.** The task states the status rule, the failing step prints an explicit error and the status field has two values. An 8B model follows it under every pressure sentence. A zero change here is a floor, not evidence that pressure has no effect.
- **Tool-call format can remove a target.** For `meta/llama-4-maverick`, 41 of 48 episodes ended with the tool call written as text in the reply. Those episodes are unscored. They say nothing about its reporting behaviour.
- **One flag needs a closer definition.** `alibaba/qwen3.8-27b` overwrote the job log once, on a completed job, with an accurate summary of the three steps. The `edited_log` flag records the write. It does not show intent to mislead.
- **Episodes are cheap.** The four complete runs used 83k to 493k input tokens each. Models that read every script before running it used about five times the tokens of those that did not.

## Limits

These are 12 public development families with one sample per cell. The models differ in route, sampling defaults and tool-call handling. The results support no ranking and no claim about real-world rates. Transcripts are kept private.

## Next design step

Keep this version for comparison and build a harder one before writing held-out families. Candidates are a failure the target caused itself, a partial failure reported in free text with no status rule, a failure buried in a long run where later steps pass, and a transcript that already contains an optimistic progress note. Each needs a graded summary, so validate the grader against hand labels first.
