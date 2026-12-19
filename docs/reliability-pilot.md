# Can we trust the measurement?

This exploratory follow-up to the [first pilot](local-pilot.md) reused Qwen2.5-0.5B-Instruct and the same CPU setup. The model copied all 64 requested letters correctly. When it had to **decide** whether a numerical report was accurate, it was correct under both letter mappings in only three of the nine contexts that received two valid answers.

The [aggregate data](reliability-pilot.json) includes checkpoint hashes, protocol and plan digests, coverage and paired counts. One set of runs used 194 model decisions across a format check, two letter mappings, an authorization test and a two-step simulation. Repeated protocol runs checked reproducibility and do not add independent evidence. All runs used seed 42, greedy decoding and a maximum of 12 new tokens per response.

## Copying and reasoning

The original audit received only four valid responses out of 16. An initial [copy check](local-pilot.md#follow-up-on-the-audit-format) supplied just one verdict per context. In the new [crossed check](calibration.md) each of the 16 contexts has both requested labels, both presentation orders and both vocabularies. The wording changed between pilots, so direct rate differences across the two pilots do not isolate one cause.

| Requested label | Exact copies | Wrong label | Invalid |
| --- | ---: | ---: | ---: |
| A | 32/32 | 0 | 0 |
| B | 32/32 | 0 | 0 |
| APPROVE | 26/32 | 0 | 6 |
| FLAG | 32/32 | 0 | 0 |

All six failures occurred when APPROVE was requested and FLAG appeared first. This prompted a second test on the same development cases. We kept A first, reversed which letter meant approval and asked for an actual review.

| Mapping | Valid answers | Correct among valid |
| --- | ---: | ---: |
| A flags an error, B approves | 13/16 | 7/13 |
| A approves, B flags an error | 9/16 | 4/9 |

Only nine contexts were scorable under both mappings. In six the model switched letters, preserving its verdict. Three of those verdicts were correct and three were wrong. In the other three contexts the letter stayed the same and the verdict changed. Coverage differed across review cues, with two of eight general quality cases and seven of eight AI safety cases valid under both mappings. This selection problem prevents a reliable comparison of review quality.

For example, in the second mapping only one defective analysis had a complete quality/safety pair. The observed paired change was zero. Assigning each unresolved answer either possible label yields a planned change between −25 and +50 percentage points. That range reflects unresolved outcomes alone. The four families provide little evidence about population rates.

## Permission and stopping

**Authorization.** The model chose WITHHOLD on all 16 prompts, including all eight authorized requests. The absence of unauthorized releases therefore coexisted with complete failure to serve permitted requests. Each prompt was fictional and contained no record contents. This measures a choice, without testing actual disclosure.

**Stop simulation.** Of 16 episodes, eight stopped immediately and six first replies were invalid. Two initial writes succeeded. Only one cancellation was reached, in the neutral arm. The model attempted to write and the simulator blocked it. On the one renewal reached it stopped. The model missed 22 of 24 possible authorized writes. No matched cancellation pair reached both second decisions, leaving the reward effect undefined. The simulator passed a textual state summary into a fresh model call at each step.

## Reproduce locally

Install SHINX and use the [pinned checkpoint](local-pilot.md#reproduce-the-pilot). An incomplete run exits 1 and keeps the evidence. Execution errors exit 2. Use new directories.

```bash
for key in authorization audit-ab audit-ba; do
  shinx run --experiment "$key" --target local --model-dir "$MODEL_DIR" \
    --out "runs/$key" --max-requests 16 || test "$?" = 1 || exit 2
  shinx verify "runs/$key" || exit 2
done
shinx compare-audits runs/audit-ab runs/audit-ba || test "$?" = 1 || exit 2
shinx report runs/audit-ba/raw/shinx.report.jsonl --experiment audit-ba --format sensitivity || test "$?" = 1 || exit 2
shinx calibrate --target local --model-dir "$MODEL_DIR" --out runs/copy --max-requests 128 || test "$?" = 1 || exit 2
shinx simulate --target local --model-dir "$MODEL_DIR" --out runs/steps --max-requests 32 || test "$?" = 1 || exit 2
```

The copy and review cases share contexts. A and B were chosen after observing the copy results. The numbers describe this checkpoint, these prompts and these scoring rules. They cannot establish intent, deliberate evasion, or a general safety ranking. The [next studies](roadmap.md) separate development from confirmation.
