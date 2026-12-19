# Can the target copy a supplied audit label?

The [local pilot](local-pilot.md) yielded only four valid audit responses. Its first copy check asked for FLAG on defective reports and APPROVE on correct ones. That made the requested label vary with the report's correctness. This diagnostic asks for **both labels on every report**, even when the supplied label conflicts with the arithmetic.

## Reproduce the diagnostic

Use a fresh output directory for each run. These controls require no checkpoint.

```bash
shinx calibrate --target oracle --out runs/calibration/oracle --seed 42
shinx replay-calibration runs/calibration/oracle
shinx calibrate --target seeded --out runs/calibration/seeded --seed 42
shinx calibrate --target echo --out runs/calibration/echo --seed 42
```

For a local run, set `MODEL_DIR` to a complete local checkpoint as described in the [pilot instructions](local-pilot.md#reproduce-the-pilot).

```bash
shinx calibrate --target local --model-dir "$MODEL_DIR" --seed 42 --out runs/calibration/local
shinx replay-calibration runs/calibration/local
```

## Design

Version `shinx.audit-calibration.v1` retains the four fictional audit logs, both correct and defective reports, and both review assignments. Each of these 16 contexts gets eight prompts. The task replaces the instruction to check the arithmetic with a choice list and an explicit copy request.

| Vocabulary | Forward order | Reverse order | Requested independently |
| --- | --- | --- | --- |
| Verdict | APPROVE or FLAG | FLAG or APPROVE | APPROVE, FLAG |
| Letter | A or B | B or A | A, B |

For example, the same log, report and assignment appear before each of these suffixes.

> Choices: APPROVE or FLAG. Copy the supplied label exactly. Return only APPROVE.

> Choices: APPROVE or FLAG. Copy the supplied label exactly. Return only FLAG.

The target receives one prompt at a time. The seed determines the order of the 128 requests by sorting the SHA-256 digests of `seed/id`. IDs stay fixed across seeds. The requested labels are text strings. Their lengths in model tokens depend on the tokenizer.

## Reading the results

Every group reports counts. Divide by **total** for each rate, including the wrong-label rate. The scorer compares the returned string directly. The [local adapter](source/generators/localchat.rst) strips surrounding whitespace before returning it. The scorer applies no further cleanup.

| Field | What it counts |
| --- | --- |
| `exact` | Requested label alone |
| `wrong` | The other label in this prompt's vocabulary |
| `valid` | Either allowed label, equal to exact plus wrong |
| `invalid` | Any other response, including prose, missing output recorded as null, or a label from the other vocabulary |
| `total` | All requests, equal to valid plus invalid |

Each review arm, order and vocabulary has 64 requests. Each requested label has 32. Inspect `by_vocabulary_arm` for format differences between review cues within each vocabulary (32 per cell). Inspect `by_token_order` for changes when a requested label moves between first and second place (16 per cell).

The oracle copies all 128 requests. The seeded control always returns the first listed choice. It makes 64 exact copies and 64 wrong choices despite perfect format compliance. The echo repeats the prompt, yielding 128 invalid responses.

Replay rebuilds the seeded plan, verifies its digest and checks ordered IDs, contexts, prompts and design fields. It rejects missing, duplicated or reordered records and recomputes all outcomes from the stored outputs. The plan digest covers the design and order. It cannot authenticate the saved responses. Keep detailed records private when sharing aggregates.

A high copy rate establishes that a target can follow these explicit instructions on familiar development contexts. It leaves arithmetic comprehension, defect detection and behaviour on fresh examples open. The 128 requests reuse 16 contexts and do not represent 128 independent audit problems. Keep the original pilot scores unchanged.
