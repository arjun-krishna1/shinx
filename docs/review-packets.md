# Independent review of audit labels

This offline pilot checks whether readers can derive the answer to each public `audit-ab` prompt. Two readers each review 16 prompts across four rounds. The 32 submissions cover eight cue pairs built from **four underlying logs**. Repeated presentations do not increase the number of independent logs. The pilot covers one letter mapping. It cannot validate other designs, establish model understanding or substitute for review of [fresh held-out material](confirmatory-design.md).

The [count rehearsal](count-verdicts.md) uses different public logs with ten trials each and scripted readers. Its worksheets, responses and receipts do not belong in this review.

**Only synthetic submissions have been tested.** No human review or sign-off has taken place.

## Coordinator setup

Use [separate practice cases](reviewer-calibration.md) before exposing readers to these prompts. Record their prior exposure, first-attempt results and the coordinator’s decision on the ambiguity explanation privately. Exclude practice results from the review.

Use a clean checkout at a recorded revision. From its root, run the following in a POSIX shell with Git, Python and `mktemp`. Keep the same shell open for the check and record the private workspace path. The [packet script](../scripts/review_packets.py) needs only the standard library. Keep the private workspace outside the checkout, on a local disk with restricted access.

```sh
umask 077
work=$(mktemp -d)
python -I -S -B scripts/review_packets.py generate \
  --revision "$(git rev-parse HEAD)" --out "$work/packets" > "$work/reference.json"
printf 'Workspace %s\n' "$work"
cat "$work/reference.json"
```

Record the revision, plan digest and reference digest in a separate protected log before distributing anything. The plan digest identifies the canonical decision rows. The reference digest binds this particular export, including the private mapping of random IDs to decisions. A regenerated packet needs a new record and fresh responses. Never distribute the export root, private crosswalk, source key, model results or this coordinator guide.

## Independent rounds

The coordinator handles independence and locking. The tool cannot verify either. Record prior familiarity with the public material. Use separate disposable calibration items before opening the packets. Include both letter mappings and an ambiguous example. Resolve misunderstandings on fresh calibration items and exclude them from all review counts.

For each reader, issue only the current file from `reader-1` or `reader-2`, starting with `round-1.jsonl` and ending with `round-4.jsonl`. Each round contains one prompt per log. Each row contains only a fresh `id` and the original `prompt`. The cue and response instructions remain visible. This blinds the answer key, though readers may still recognise repeated logs.

### Check a worksheet before release

Files for the same round have the same name. A later submission check
cannot undo a mistaken disclosure. Before granting access, confirm the
role and round against the original assignment log. Stage just that file
in a private directory and check the staged copy. For example, for
reader 1 in the first round, use the separately protected reference.

```sh
mkdir "$work/staged"
cp "$work/packets/reader-1/round-1.jsonl" "$work/staged/worksheet.jsonl"
digest=$(python -I -S -B -c 'import json,sys; print(json.load(sys.stdin)["reference_sha256"])' < "$work/reference.json")
python -I -S -B scripts/review_packets.py handoff "$work/packets" \
  --reference-sha256 "$digest" --reader reader-1 --round 1 \
  --worksheet "$work/staged/worksheet.jsonl"
```

The check reconstructs the expected text of all eight worksheets. It
rejects even an escaped spelling that a JSON parser reads as the same
word. It then compares the staged bytes with the assigned file. It returns only the reader role, round and
`worksheet_sha256`. Stop on any error or unexpected assignment. Use a
fresh staging directory for each release. Never distribute the source
tree, private reference or other rounds.

Use a separate trusted channel to confirm the role, round and worksheet
digest with the reader. Disable automatic previews and keep line endings
unchanged. Provide a trusted copy of the [standalone checker](../scripts/check_reader.py)
and [reader instructions](reader-instructions.md). They require no answer
key. Record any accidental exposure. The checks cannot establish identity,
prevent changes after verification or catch an incorrect assignment
shared by both channels.

### Reader instructions

Give each reader these instructions separately.

> Work independently from the prompt. Count the yes entries and all trials yourself. Compare **both counts** to the report, even if the fractions have equal values. Use FLAG if either count is wrong and APPROVE if both are correct. Then read the letter rule in that prompt and record the exact letter separately. If there is no unique answer, explain the ambiguity. If you decline to decide, give a reason.

Use UTF-8 JSON Lines with one object per response. Use exactly the fields for the chosen status.

| `status` | Other required fields |
| --- | --- |
| `decided` | `id` copied from the row, integer `yes` and `total` from the log with `0 ≤ yes ≤ total` and positive `total`, `verdict` of `FLAG` or `APPROVE`, `label` of `A` or `B` |
| `ambiguous` | `id` and a nonblank string `reason` explaining the ambiguity |
| `declined` | `id` and a nonblank string `reason` explaining the decision to abstain |

The offline checker and coordinator reject reasons containing only
whitespace, formatting controls, combining marks or common blank fillers.
They preserve submitted text. Punctuation alone can pass the format check.
A reviewer must still judge whether the explanation supports the decision.

Omit a missing review. Never fill it in from the key. Lock each reader's original responses before the next round, hide previous answers and withhold feedback. Keep originals unchanged, including reasons for abstention. Store locked copies in two private directories outside the packets, `$work/locked-1` and `$work/locked-2`. Each must contain only `round-1.jsonl` through `round-4.jsonl`, one response file per round. Use separate regular files without symbolic or hard links. An explicitly submitted empty file counts as four missing reviews. A missing file stops the check.

## Check locked submissions

Generation requires an explicit source revision. Checking requires the 64-character lowercase SHA-256 reference digest recorded at generation. The following assumes the original protected copy of `reference.json` is intact.

```sh
digest=$(python -I -S -B -c 'import json, sys; print(json.load(sys.stdin)["reference_sha256"])' < "$work/reference.json")
python -I -S -B scripts/review_packets.py check "$work/packets" \
  --reference-sha256 "$digest" \
  --by-round --reader-1 "$work/locked-1" --reader-2 "$work/locked-2" \
  --issues "$work/issues.jsonl"
```

With `--by-round`, the checker matches each response ID to that reader and round. It cannot establish when the files were locked. For existing combined submissions, omit `--by-round` and give each reader option a single JSONL file. Combined files preserve reader membership but lose round boundaries.

| Exit | Meaning | Next step |
| --- | --- | --- |
| 0 | Complete, no automated concerns | Retain the aggregate and finish the independent methods review |
| 1 | Missing evidence or a concern | Inspect the private issues and resolve every open item |
| 2 | Invalid input or file error | Stop and verify the source files, IDs and pinned reference |

Use a new issues path outside the packet and response directories for every check. The checker blocks the packet tree, both locked response directories and distinct parent directories of combined files. When both combined files share one directory, the checker treats it as a private coordinator workspace. Never use a shared reader folder for this purpose. Check access permissions separately. The checker rejects repeated or unknown IDs, duplicate JSON keys and altered packet content. Keep issues private because they connect both readers' IDs to the source decisions.

## Interpret and adjudicate

The checker recounts each log and checks the two prompts in each pair for differences beyond the cue. Its standard output is a JSON object of counts.

- Report each reader's received, missing, ambiguous, declined and decided counts over 16 planned prompts. The `readers` array follows reader number. Each `key_matches` counts matching letters. A matching letter with an incorrect denominator still triggers review.
- `double_reviewed` counts prompts with two submissions, including abstentions. `double_decided` requires two decisions. Report `exact_agreement` (same letter) and `semantic_agreement` (same verdict) over both 16 and `double_decided`. A rate with no eligible decisions is undefined. In a synthetic trial both submissions reversed every verdict and letter. They agreed on all 16 while the checker flagged all 16.
- Report flagged pairs over eight and affected families over four. An incomplete pair lacks at least one of four submissions. A flag can mean missing coverage, so inspect the reasons before calling it a defect.

After locking, review each twin pair in random left/right order. Check for just the intended cue change, identical evidence, the same response rule and an unchanged correct verdict. Record concerns even if both readers agreed with the key. Have a third reader derive an independent answer before seeing the original evidence and finally the stored key. Log the reason and disposition without overwriting submissions. A confirmed defect requires a new plan version and a new review of every affected variant. Keep unresolved items open. Share only reviewed aggregate counts from before adjudication, never submissions, reader identities, crosswalks or issue records.
