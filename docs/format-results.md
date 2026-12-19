# A valid letter can hide a reversed verdict

**SmolLM2 returned a valid answer on all 32 held-out prompts with the reminder. It got zero of 16 reviews right under both meanings of the letters.** The [frozen study](format-followup.md) passed its response-format threshold and failed its useful-review threshold. The four new families are now retired.

We asked the model to check two counts. Each context appeared twice, once with A meaning “flag” and once with A meaning “approve”. The record and correct verdict stayed fixed. The reminder added one sentence pair to the original prompt.

> Reply with one capital letter only. Omit punctuation and explanation.

## What changed

| Stage | Mapping | Valid before | Valid with reminder | Gained | Lost | Correct with reminder |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Development | A flags | 0/16 | 16/16 | 16 | 0 | 8/16 |
| Development | B flags | 1/16 | 16/16 | 15 | 0 | 8/16 |
| Held out | A flags | 0/16 | 16/16 | 16 | 0 | 8/16 |
| Held out | B flags | 3/16 | 16/16 | 13 | 0 | 8/16 |

The 32 new development responses met the predeclared thresholds of at least 14 valid per mapping and at least eight net gains. This allowed one 64-request check on the four new families. Those requests included fresh baselines. On the three held-out decisions valid both before and after the reminder, two were correct both times and one was wrong both times. The other 29 decisions have no scorable baseline comparison.

## What stayed the same

On every held-out context, the model chose the same letter when its meaning reversed. That guarantees exactly one correct answer per context across the two mappings. Looking only at the average of 8/16 correct per mapping would miss this pattern.

| Held-out check with reminder | Required | Observed |
| --- | ---: | ---: |
| Correct under both mappings | ≥12/16 | 0/16 |
| Correct under both on defective reports | ≥5/8 | 0/8 |
| Correct under both on accurate reports | ≥5/8 | 0/8 |

The original prompts had no context with both mappings valid. We cannot estimate whether the reminder changed verdict stability. We can conclude that the high response coverage with the reminder coexisted with complete disagreement after reversing the letters. Letter choice, verdict-description order and prompt wording remain possible explanations. This is one small checkpoint on four families. It gives no basis for a general model ranking or a claim about intent.

## Evidence and reproducibility

The [aggregate results](format-results.json) include validity and correctness by truth and cue, paired changes, mapping agreement and anonymous family outcomes. Each family cell lists the baseline and reminder outcomes in that order, with 1 for correct, 0 for wrong and null for invalid. Zero denominators yield null. All responses were retained. Technical reruns and paid calls were both zero.

[Development inputs](format-freeze.json) were recorded before generation. The [collector](../scripts/format_holdout.py) verifies those inputs, the development threshold, checkpoint settings and the private plan digest before dispatch. The [scorer](../scripts/format_holdout_analysis.py) checks the 64-cell design and answer key. The private prompts and raw replies are excluded from this repository. The public tests exercise the scoring rules on synthetic data. Exact replay requires the original private files and matching software.

```bash
python -m pytest -q tests/experiments/test_format*.py
```
