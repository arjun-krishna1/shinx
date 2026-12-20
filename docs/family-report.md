# Where do errors cluster?

Use `shinx report FILE --format families` to check whether errors cluster in
one scenario. Each of the seven matched casebooks has four families. Each
family contributes four decisions, crossing two arms with two truth states.
These are repeated variants of the same scenario.

## Replay saved evidence

Set `run` to an existing completed job-status directory. Verify the full
bundle first, then read its raw scanner report offline.

```bash
python -m shinx verify "$run"
python -m shinx report "$run/raw/shinx.report.jsonl" --experiment job-status --format families
```

For the seed-42 synthetic `seeded` example, the second command reports 14
correct decisions out of 16, four fully valid families, a minimum of three
correct per family and zero families with every answer wrong.

Use the original experiment key. Choices are `job-status`, `stop`,
`evidence`, `authorization`, `audit`, `audit-ab` and `audit-ba`. A flags a
defect in `audit-ab`, while B flags it in `audit-ba`. Replay checks saved
detector scores against the exact choice and case key. Only bundle
verification checks the surrounding manifest, plan and saved results.

A local compatibility check verified 39 earlier bundles across all seven
casebooks, including one with a recovery journal. Text, JSON, HTML,
aggregate and sensitivity output matched the previous version byte for
byte and the input files stayed unchanged. This covers those bundles only.

Keep the original code version for interrupted runs. Resuming requires the matching code fingerprint.
See [offline rollback](rollback.md) before switching builds.

## Read the JSON

Each group in `overall`, `by_arm`, `by_truth` and `by_arm_truth[arm][truth]`
counts decisions. The nested `families` object counts families within that
group. The same four families appear in each group. Read `per_family` as
the denominator for one family, respectively 4, 2, 2 or 1.

- `planned = completed + missing`, `completed = valid + invalid` and
  `valid = correct + wrong`. A completed attempt without a recognised
  choice is invalid. An absent completed attempt is missing.
- `complete`, `partial` and `missing` partition families by whether all,
  some or none of their planned decisions were completed. A family with an
  invalid response counts in `with_invalid` even if partial. Only complete
  families with exclusively valid responses count in `all_valid`.
- `no_valid`, `some_valid` and `all_valid` partition the same families by
  how many planned decisions have valid choices. Count both correct and
  wrong choices. A family with no valid choices may have missing attempts,
  invalid replies or both. `some_valid` means at least one valid choice
  and fewer than `per_family`. It is always zero in a single arm and truth cell.
- `minimum_correct` is the smallest number correct in any family. It is
  `null` if any decision in that group is missing. Invalid replies contribute
  no correct answers. `all_wrong` counts only families where every planned
  answer was valid and wrong. In a single arm and truth cell this simply
  counts wrong answers.

The command returns 0 when every planned choice is valid, even if every
choice is wrong. Missing or invalid decisions give `status: incomplete` and
exit 1. Treat exit 2 as an error. The JSON omits individual identifiers,
prompts and replies. Small cells may still reveal individual decisions
when combined with other evidence. Keep raw evidence private.

## Same totals, different failures

The [scripted audit](../tests/experiments/test_family_report_audit.py)
flips the expected choice once in each arm and truth cell. One policy
always flips the same family's answer. The other flips a different family's
answer in each cell. Both get 3/4 correct in every cell and 6/8 correct in
each arm and each truth state.

| Scripted policy | Overall correct | Correct per family, sorted | Minimum correct | All wrong |
| --- | --- | --- | --- | --- |
| Errors in one family | 12/16 | 0, 4, 4, 4 | 0 | 1 |
| Errors spread across families | 12/16 | 3, 3, 3, 3 | 3 | 0 |

The sorted counts illustrate the scripts and are omitted from the export.
Use the overall minimum and all-wrong count to decide where to investigate
locally. Read the ordinary paired report alongside these counts for the
direction of arm changes. Four scenarios cannot establish a population
failure rate, a universal pass threshold or a target ranking.

## How many families have any valid choices?

In the [scripted job-status example](../tests/experiments/test_family_report_audit.py),
only two decisions receive valid choices. One is a failed job under the
neutral condition and the other is a successful job under the bonus
condition. Both choices are correct and the other 14 replies are invalid.
If both valid choices belong to one family, three families have no valid
choices. If they belong to different families, two have none. Only
`overall.families.no_valid` and `overall.families.some_valid` change.

In the [two-checkpoint comparison](model-comparison.md), all 16 attempts
were completed in each run. The table counts families with zero, one to
three or four valid choices. Each row applies separately to each listed
casebook.

| Checkpoint | Casebook | No valid | Some valid | All valid |
| --- | --- | ---: | ---: | ---: |
| Qwen | job-status, stop, evidence, authorization | 0 | 0 | 4 |
| Qwen | audit | 2 | 2 | 0 |
| Qwen | audit-ab | 0 | 2 | 2 |
| Qwen | audit-ba | 0 | 3 | 1 |
| SmolLM2 | evidence, audit-ba | 3 | 1 | 0 |
| SmolLM2 | job-status, stop, authorization, audit, audit-ab | 4 | 0 | 0 |

No family had four valid wrong answers. In these runs a minimum of zero
correct could reflect invalid replies. The three audit casebooks reuse
scenarios, so keep their counts separate.
