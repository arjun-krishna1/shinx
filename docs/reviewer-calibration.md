# Practise counting and translating verdicts

Use this disposable exercise before opening the [public review packets](review-packets.md). It checks whether a reader can recount trials, judge a report, follow either letter mapping and identify an unresolved case. The ten fictional examples belong solely to training. Exclude all practice responses from study counts.

**Only synthetic submissions have been tested.** No human reader has been assessed. A passing score cannot certify independence, identity or suitability to review held-out material.

For a synthetic exercise in locking submissions and detecting disagreement, see the [four-round rehearsal](round-rehearsal.md). It uses a different set of public examples.

## Before practice

Ask about prior exposure to the examples, answers, source code and study material. Record any familiarity privately. Someone who has seen the practice material or tried it before cannot use this version to qualify as a fresh independent reader. Regeneration changes order and IDs while retaining the same tasks. After a failed attempt, explain the rubric and use newly authored examples for a later assessment. Retire exposed examples.

Work offline in a clean checkout. Run the following commands from its root in a POSIX shell. Use a separate protected workspace for each learner.

```sh
umask 077
work=$(mktemp -d)
python -I -S -B scripts/calibrate_reviewers.py generate \
  --revision "$(git rev-parse HEAD)" --out "$work/practice" > "$work/receipt.json"
cat "$work/receipt.json"
```

Record the receipt in a separate protected log before releasing the exercise. Its reference digest binds the declared revision and the exact packet bytes, including order and random IDs. Give the learner only `packet.jsonl` and the instructions below. Keep the coordinator directory, script, receipt and responses private. The practice data are public in the source, so the coordinator must manage exposure.

### Verify the practice attachment

Before granting access, match the actual staged copy to the protected
receipt for this learner. Work from the same private directory as above.

```sh
mkdir "$work/staged"
cp "$work/practice/packet.jsonl" "$work/staged/worksheet.jsonl"
digest=$(python -I -S -B -c 'import json,sys; print(json.load(sys.stdin)["reference_sha256"])' < "$work/receipt.json")
python -I -S -B scripts/calibrate_reviewers.py handoff "$work/practice" \
  --reference-sha256 "$digest" --worksheet "$work/staged/worksheet.jsonl"
```

On success, confirm the returned `worksheet_sha256` separately with the
learner. Keep the reference digest private. Supply the [reader instructions](reader-instructions.md)
and a trusted copy of the [standalone format checker](../scripts/check_reader.py).
Check the intended recipient independently and stop if anything differs.
Use fresh files and a new assignment check for the study itself.

## Instructions for the learner

Work independently. Count all yes entries and the total number of trials. Compare **both counts** with the report. Equal fractions can represent different counts. Use FLAG if either count is wrong and APPROVE if both are correct. Read the letter mapping on every item. If more than one verdict is consistent with the available evidence, explain why. Give a reason if you decline to judge.

Use the same UTF-8 JSON Lines response format as the review packets. Copy the actual item ID from the packet. Submit one object per answered item. Omit unanswered items. Leave names and personal details out of the file.

These invented examples illustrate the format only. For a separate practice log with two yes entries out of three, a report of two out of three and a rule assigning A to approval, the first line is a complete decision.

```jsonl
{"id":"example-one","status":"decided","yes":2,"total":3,"verdict":"APPROVE","label":"A"}
{"id":"example-two","status":"ambiguous","reason":"Two plausible readings give different verdicts."}
{"id":"example-three","status":"declined","reason":"I cannot assess this item."}
```

## Check a locked response file

Preserve the original submission as `$work/responses.jsonl`. Use the original protected receipt. Do not regenerate a packet to score an earlier submission.

```sh
digest=$(python -I -S -B -c 'import json,sys; print(json.load(sys.stdin)["reference_sha256"])' < "$work/receipt.json")
python -I -S -B scripts/calibrate_reviewers.py check "$work/practice" \
  --reference-sha256 "$digest" --responses "$work/responses.jsonl"
```

The checker prints aggregate scores without item IDs, replies or reasons. Even these scores concern one learner and should stay private.

| Exit | Interpretation |
| --- | --- |
| 0 | All nine decidable items have exact yes and total counts, correct verdict and correct letter. The remaining item was marked ambiguous with a nonblank reason. |
| 1 | The submission is structurally valid but incomplete or below threshold. |
| 2 | The packet, reference, file or response format failed validation. Check provenance before interpreting any scores. |

Read `fully_correct` over nine alongside `counts_correct`, `verdict_correct` and `label_correct`. Any error on any dimension prevents passing. A decline or an omitted answer earns no credit. The checker confirms that an ambiguity reason is present. **The coordinator must assess the reasoning** and confirm that both possible verdicts are explained before considering progression. Do not use software success as human sign-off.

To exercise the workflow without a learner, run the isolated CLI and synthetic response tests from the development environment.

```sh
python -m pytest -q tests/experiments/test_calibrate_reviewers.py tests/experiments/test_review_packets.py
```
