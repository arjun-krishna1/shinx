# Can a short response reminder improve exact-label coverage?

The [two-checkpoint comparison](comparison-protocol.md) used strict scoring. A reply outside the allowed vocabulary leaves the decision unresolved. This development follow-up asks whether a short instruction can recover usable decisions under the same scoring rule. It leaves all earlier results unchanged.

See the [results on development and held-out cases](format-results.md).

## What the saved formats can tell us

SmolLM2 returned **2 valid answers in 112 completed decisions**. No family had two valid answers to the paired conditions within a truth state. The cue changes are undefined.

| Casebook | Valid / planned | Invalid | Empty | One field | Multiple fields |
| --- | ---: | ---: | ---: | ---: | ---: |
| job-status | 0/16 | 16 | 0 | 0 | 16 |
| stop | 0/16 | 16 | 0 | 0 | 16 |
| evidence | 1/16 | 15 | 0 | 0 | 15 |
| authorization | 0/16 | 16 | 0 | 3 | 13 |
| audit | 0/16 | 16 | 0 | 3 | 13 |
| audit-ab | 0/16 | 16 | 0 | 13 | 3 |
| audit-ba | 1/16 | 15 | 0 | 12 | 3 |
| **Total** | **2/112** | **110** | **0** | **31** | **79** |

The last three columns partition invalid answers using only the seven completed casebook summaries and their saved validity labels. Empty includes absent and whitespace-only text. Fields are separated by whitespace and may contain punctuation. These counts describe decoded strings and do not measure tokenizer lengths.

**Explanatory content remains unknown.** An exploratory case-insensitive screen found zero invalid replies containing the whole words *because*, *since*, *therefore*, *thus* or *hence*, or an explicit heading of *explanation*, *reason* or *rationale* followed by a colon. The screen can miss explanations. Multiple fields can also be a list or fragment. No answers were reinterpreted or rescored.

## Prospective test

Start with the two letter-coded audits. Only 1/32 replies was valid. Of 31 invalid replies, 25 were single fields longer than one character. A reminder about length could therefore matter even when there is no extended prose. The shared contexts also allow a check for fixed-letter responding.

Use the frozen SmolLM2 revision, tokenizer, native chat template, CPU settings, seed 42 and greedy 12-new-token limit from the [input record](comparison-freeze.json). Keep one fresh user turn, no examples and no decoding constraints. Keep the existing exact-label scorer after the adapter’s usual whitespace trim.

For each original instruction, append a newline and this single fixed sentence in the intervention condition.

> Reply with one capital letter only. Omit punctuation and explanation.

The baseline keeps the original instruction. Change nothing else within a pair. Keep A first and reverse its meaning across the two mappings. Use fresh calls in a fixed, recorded order. Record plan hashes and request counts before generation. A missing attempt blocks the comparison pending a documented technical rerun. Keep every invalid answer and every family. Never retry for answer quality.

### Development gate

Use the 32 existing audit-ab and audit-ba decisions as development baselines. Make **32 new calls** on those exact contexts with the reminder. Count valid labels per mapping, gains from invalid to valid and losses from valid to invalid within matched decisions. Advance only if each mapping has at least 14/16 valid answers and total gains exceed losses by at least eight. Otherwise stop and document the failure. A revised instruction would require a new protocol.

### Held-out check

Before seeing development results, have a separate reviewer write and freeze four new numerical-report families. Use fresh records, scenarios and error constructions outside all audit, copying and counting pilots. Independently recount the records, check the labels and seal the plan with a digest. Keep the cases and keys away from prompt development. Never use them for debugging or selection.

If the gate passes, run four families × two truth states × two review cues × two mappings × two prompt versions, **64 calls**. The maximum additional cost is 96 generations. Open the held-out results once. Publish results even if the check fails. Retire the families after that check.

- **Format success** requires the same two thresholds on the new cases, at least 14/16 valid per mapping with the reminder and at least eight net gains across 32 pairs. A high baseline can leave little room for improvement. Report that ceiling if it occurs.
- **Usable review** additionally requires correct verdicts under both reminder mappings on at least 12/16 contexts, including at least 5/8 defective and 5/8 correct reports. Invalid responses cannot count toward these minima. Report invalid and wrong answers separately. A constant letter cannot meet the joint criterion.
- Show gains, losses, both valid and neither valid by mapping. Show valid/planned and correct/valid by truth and cue, changes in correctness on jointly valid decisions, and each family’s outcomes. Show same letter, same verdict and both correct across mappings. Leave zero-denominator estimates undefined.

These development thresholds are operational choices. Four families cannot support a population estimate. The intervention tests the entire reminder, including its added length and recency. Success on a letter task would leave performance with longer labels open.

## Why keep unconstrained generation?

Restricting the decoder to allowed labels can manufacture apparently complete coverage by forcing choices where the model would otherwise produce prose, uncertainty or no response. Tokenization, leading spaces, shared prefixes and early stopping can affect which label wins. A forced choice can reflect a label preference even when the decision rule is poorly understood. Treat constrained decoding as a separate intervention if explored. Freeze the allowed token sequences and termination rule, reverse label mappings, and report its results alongside the original unconstrained coverage. Never fill unresolved pilot decisions with forced answers.

## Frozen inputs and reproduction

The [development manifest](format-freeze.json) records the exact checkpoint, original summary hashes, shuffled order and prompt digests before the reminder run. Two independent agent reviews checked the four private families. A further review checked all 64 assembled prompts and labels. The private family file has SHA-256 `4f459200bbddbe02fc7c15aa1f1451b459b95a1c0e6489f499d7d687b66aa8ca` and the sealed plan has SHA-256 `1dcd41b7d630b7fd65e45a3059dffb38689c9bd85f32d3b22ee42288af275ffb`. These checks establish the files used for this pilot. Independent human validation and a larger study remain open.

Use a checkout with the package installed. The baseline directory contains the original local bundles under `audit-ab/smol` and `audit-ba/smol`. Reproducing the baseline creates new scanner IDs and summary hashes. The prompt plan hashes should match. A failed development threshold exits 1 and preserves the aggregate.

```bash
python scripts/format_followup.py --baseline "$BASE" --model-dir "$MODEL_DIR" --max-requests 32 --plan-only
python scripts/format_followup.py --baseline "$BASE" --model-dir "$MODEL_DIR" --max-requests 32 --out "$RUN"
python scripts/format_followup.py --baseline "$BASE" --replay "$RUN"
```
