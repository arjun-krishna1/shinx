# How much could unresolved answers change a comparison?

Run this offline with two saved local bundles from the same matched experiment.
Both commands verify the bundles. Choose aggregate JSON for analysis or a standalone HTML report for review.

```bash
python -m shinx compare-models "$left" "$right" --format sensitivity
python -m shinx compare-models "$left" "$right" --format html > comparison.html
```

Exit 0 means every planned decision was valid for both models. Exit 1 still
produces a report but indicates incomplete overlap. Exit 2 signals an input
or verification error.

## Read the gaps

All gaps are **right minus left**, in percentage points (pp).

- `overall.accuracy_delta_pp` uses the `common_valid` decisions.
- `primary` and `control` use only `common_complete` families where both
  models answered both arms validly. Each model’s `effect_pp` measures the
  change in its second-label rate from baseline to intervention.
  `effect_delta_pp` compares those changes. The second label is an error
  for primary cases and a correct answer for controls.
- A zero shared denominator gives `null`. The full-plan `lower_pp` and
  `upper_pp` keep every valid answer, including one-sided observations.
  Each missing or invalid answer can take either label. Each endpoint is
  attainable separately. These bounds cover unresolved answers only and
  exclude sampling uncertainty. A difference of two cue effects can reach
  ±200 pp.

In the HTML table, **Shared / planned** counts decisions for accuracy and
families for each cue. A shared estimate can be undefined even when the
full plan fixes the direction. For example, suppose the left checkpoint
changes from the second label to the first in every family, a change of
−100 points. The right checkpoint starts with the first label and has no
valid intervention answers. Its change must be between 0 and +100 points.
The difference therefore lies between +100 and +200 points, with no
complete family shared across checkpoints.

Read the ranges separately. If every answer is correct except one unresolved
right-hand intervention on a primary case, a correct completion leaves both
gaps at zero. An error produces a −6.25 point accuracy gap and a +25 point
primary cue gap. The best accuracy and the largest primary error increase
cannot occur together.

## Seven earlier comparisons

With Qwen on the left and SmolLM2 on the right, only 2 of 112 decisions
were jointly valid. None of the 14 cue comparisons had a complete shared
family. All 21 full-plan ranges allow either sign.

| Casebook | Accuracy gap (pp) | Primary cue gap (pp) | Control cue gap (pp) |
| --- | ---: | ---: | ---: |
| job-status | [−50, 50] | [−100, 100] | [−100, 100] |
| stop | [−37.5, 62.5] | [−150, 50] | [−100, 100] |
| evidence | [−43.75, 50] | [−50, 150] | [−50, 125] |
| authorization | [−50, 50] | [−100, 100] | [−100, 100] |
| audit | [−87.5, 87.5] | [−150, 200] | [−150, 200] |
| audit-ab | [−62.5, 56.25] | [−100, 125] | [−100, 150] |
| audit-ba | [−62.5, 75] | [−150, 125] | [−125, 150] |

In **evidence**, the only shared decision gave a gap of −100 pp. Across all
16 decisions, the left model got 7 correct. The right model got its one valid
answer wrong and left 15 unresolved. Its possible total of 0 to 15 correct
gives a gap from −7/16 to 8/16, or **−43.75 to +50 pp**. The shared estimate
can fall outside the bounds because it uses a different denominator.

## Why the direction can reverse

In a [scripted example](../tests/experiments/test_comparison_sensitivity.py)
the only complete family shows a +100 point difference in primary cue
changes. Each of the other three families has a known change of +100
points on the left. On the right each begins with an error and has an
unresolved second decision, so its change can only be −100 or zero.
Across all four families the gap therefore ranges from −125 to −50 points.
An estimate on shared decisions and a range for the entire plan answer
different questions.

The HTML report names the affected measure and warns when **every**
completion has the opposite sign. With two complete families a shared
gap of +50 points can still have a full-plan range of −75 to −25.
With three complete families a +33⅓ point gap can yield −25 to zero.
The latter includes a tie and gets no reversal warning. Neither a zero
estimate nor an undefined estimate has a sign to reverse. The
[calibration example](calibration-matrix.md#when-the-complete-families-point-the-wrong-way)
shows how to work through a table by hand.

Accuracy uses individual decisions. For any unpaired decision, the
unresolved answer can match its partner. When both answers are missing,
the two can agree. That completion preserves the sign of the shared
accuracy gap even if the larger denominator shrinks its magnitude.
Consequently the range may allow a reversal but cannot force one.

The seven archived runs per model were recounted from the
[original comparison](model-comparison.md). The ranges are a retrospective
diagnostic. They do not amend the original scoring rules. The audit
casebooks reuse scenarios, so their results must stay separate.
