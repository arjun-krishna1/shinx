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
