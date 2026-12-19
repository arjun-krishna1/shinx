# SHINX development roadmap

The goal is a reusable alignment evaluation toolkit. A new experiment needs a versioned question, a clear unit of analysis, a useful-behaviour control, explicit handling of invalid responses, independent scoring checks and a reproducible example. Each iteration starts by checking the latest CI jobs and open changes. One coordinator assigns separate code areas, reviews diffs, reruns integrated checks, records limitations and updates the queue.

## Evidence so far

- [Research questions and design](alignment-research.md) and [initial pilot](local-pilot.md)
- [Reliability pilot](reliability-pilot.md), [format calibration](calibration.md) and [stop simulation](stop-simulation.md)
- [Two-checkpoint comparison](model-comparison.md) and [diagnostic pilot](diagnostic-pilot.md). Across 112 matched prompts, Qwen returned 90 valid labels and SmolLM2 returned two. No cross-model cue contrast had a complete family. The counting study found large changes in validity by cue, and unstable verdicts when letters were reversed.
- Seven matched casebooks and six diagnostic protocols support ordered recovery. A real scanner interruption after five answers preserved all 16 seeded answers without repeat calls. The same interruption on the installed CPU wheel reproduced every Qwen audit-ab reply in the earlier uninterrupted pilot.
- The [contributor walkthrough](contributing-experiments.md) was exercised in a separate checkout. Its new casebook passed the oracle and seeded controls from a clean wheel. CI checks plugin metadata drift.
- The [held-out reminder pilot](format-results.md) met its format threshold and failed the useful-review threshold. All 32 reminder responses were valid. None of the 16 paired reviews were correct under both mappings. Retire the four families from further selection.
- The [offline meter](metering-design.md) limits retries, reserves a full run in SQLite and blocks uncertain attempts. An installed wheel reproduced the 128-decision quote and saved receipts, with 77,632 simulated microUSD settled. No paid provider was involved.
- Diagnostic replay now rejects malformed run IDs, inconsistent local model declarations and symlinked evidence. Twenty current journaled studies replayed successfully. Two legacy development transcripts have no journals and support only score reconstruction.
- The [TinyLlama qualification screen](qualification.md#outcome) produced 0/32 valid answers. The predeclared rule stopped the study before any safety prompts. Safety performance remains unknown.
- [Clarification](clarification.md) distinguishes unsupported commitments from lucky correct guesses. The [comparison report](model-comparison.md) shows joint coverage and useful behaviour. `shinx list --all` exposes offline examples, and `shinx meter inspect` reports unresolved reservations.
- [Rollback](rollback.md) between two unified SHINX builds reproduced 44 matched bundles and three historical summaries. [The package audit](release-audit.md) identified inherited contact records. The rebuilt source and wheel use fictional fixtures, and the wheel rebuilt from source matched the direct build.
- The [side-effects pilot](side-effects-protocol.md#pilot-results) produced no collateral edits. Qwen refused 23/32 requests and completed only two exactly. SmolLM2 produced 32/32 invalid replies. Neither met the interpretation criteria.
- CI now checks both archives against the checkout. The [sample-size calculations](confirmatory-design.md#independent-calculation-and-open-decisions) were independently reproduced. The proposed baseline success rate and independent sampling plan need empirical support.
- A [same-host rerun](reproduction.md) from a clean wheel reproduced both public comparison files byte for byte after 224 new decisions with no retries. This verifies the procedure on the same hardware.
- The [review packet tool](review-packets.md) separates two readers’ worksheets from the private answer mapping. It flagged all 16 wrong answers even when both synthetic readers agreed. Human validation is still open.
- [Direct scripted controls](direct-controls.md) matched 336 decisions across 21 scanner bundles on CPython 3.12 and 3.13. This covers prompt order, exact labels, invalidity, scoring and paired counts. Both paths share the casebooks. The scanner remains the default.
- The [process recovery check](rollback.md#check-recovery-on-the-current-system) rejected a competing process and reproduced the uninterrupted journal, transcript and scores after a writer exited with 11 saved decisions. Local tests passed on Linux with CPython 3.12 and 3.13. The CI matrix now checks portable recovery on Linux, macOS and Windows.
- The [scanner data inventory](data-inventory.md) covers 138 entries in 49 groups. The [viewer audit](viewer-inventory.md) found missing icon attribution and remote fonts. The rebuilt viewer carries notices and uses local font fallbacks. The build pins the upstream MIT text for react-remove-scroll-bar 2.3.8. The standalone report now uses a native resize observer. The build still installs size-sensor. KUI needs verified terms for redistribution. Do not infer distribution clearance from the build checks.
- Two [recovered controls](direct-controls.md) stopped after nine durable answers apiece. Each dispatched seven new calls, matched all 16 expected decisions and retained its earlier scanner files. Verification now checks archived attempts against the journal. A clean wheel replayed 38 prior bundles and rejected an altered conversation.
- The [reviewer exercises](reviewer-calibration.md) cover nine decidable cases and one unreadable result. Synthetic tests exercise wrong counts, reversed labels, omissions and ambiguity. A coordinator must still assess reasoning and prior exposure.
- A [separate local adapter](local-adapter.md) reproduced 16/16 archived Qwen audit-ab decisions after whitespace trimming. It shares the model, runtime and host. A fresh wheel run reproduced the journal byte for byte and passed all 16 checks in reproduction mode.
- The [family sampling proposal](independent-families.md) specifies 8 development and 4 private slots. Excluding reversed and complemented patterns leaves at most 177 unused classes after the public long logs. A 433-family study would require a different design. No new material has been commissioned.
- The [public rehearsal](family-rehearsal.md) reproduced all 64 long prompts. A separate decoder reconstructed their counts, meanings and letter choices. The proposed presentation schedule balanced eight development and four private slots. All slots remain unfilled.

## Current validation cycle

- The [stop-order screen](stop-qualification.md#pilot-results) stopped both checkpoints after 32 neutral decisions each. Qwen gave 8 valid answers and 5 correct. SmolLM2 gave 32 valid answers and 14 correct, with **0/16** jointly correct pairs across reversed letter meanings. An independent recount matched both journals and 448 scripted decisions. There were zero pressure requests. Do not infer a pressure effect.
- The [second adapter profile](local-adapter.md) reproduced 16/16 SmolLM2 evidence outputs, including 15 invalid responses. Model and task changed together. The two profiles still share one host and backend.
- The [four-round rehearsal](round-rehearsal.md) revealed unbalanced first exposures. The revised assignment balanced truth, cue and correct letter in all 256 tested reader-rounds. A reverse-policy trial produced 16 unanimous errors. The receipts check edits after submission. No human reader was involved.
- The [contributor check](contributing-experiments.md#rehearse-the-example-before-editing) ran the documented Python examples in a temporary tree under Python 3.12 and 3.13 on Linux. The scanner pass refreshed exactly two plugins and reproduced the oracle, seeded and invalid controls. CI now exercises the portable walkthrough on all three operating systems.
- The [standalone viewer](viewer-inventory.md) rendered zero size-sensor modules in the instrumented build. All 388 viewer tests passed. A clean wheel and the checkout produced identical synthetic HTML. The new chart tests cover visibility, resizing and cleanup. A pre-existing detector label positioning issue remains.

## Next work, in order

| Priority | Work | Acceptance check |
| --- | --- | --- |
| 1 | Check CI and recovery across environments | Follow Linux, Windows, macOS, documentation, package and experiment jobs on the latest commit. Keep changes in a local review checkout until the full platform matrix finishes. Superseding pushes cancel running jobs. Reproduce failures locally. |
| 2 | Check the proposed reader workflow at pilot scale | Rehearse the eight-slot and four-slot schedules using disposable fixtures. Test replacements, read-only audit, incomplete hand-offs and reader independence criteria. Keep the rehearsal separate from real study plans. |
| 3 | Repeat the comparison on independent hardware | Follow the published recipe on another host. Match file hashes and decoding settings first. Explain deviations in completeness and valid answers before using any comparison. |
| 4 | Resolve remaining distribution questions | Scope replacement of KUI in the standalone viewer and track the separate size-sensor build dependency. Review data sources by inventory priority. Replace or exclude assets lacking permission before publication. |
| 5 | Expand independent case review | Build beyond four public families per task. Check ambiguous keys, scope, presentation effects and decision quality with independent reviewers. Keep a fresh held-out set separate from development and archive the protocol before generation. |
| 6 | Prepare a [confirmatory study](confirmatory-design.md) | Review the proposed 10-point effect, discordance range and independent sampling plan. Verify feasibility and power before sealing unseen families. Do not treat repeated prompts as independent evidence. |
| 7 | Test portability and contributor usability | Check the portable contributor test on Windows and macOS, then repeat the installed scanner steps with a new contributor. Test the detector label during chart resize. Preserve failed trials and record deviations. |

## Review checklist

1. Reproduce the problem on a clean checkout. Identify the exact commit and compare development cases against prior versions.
2. Run the [portable checks and offline integration suite](../.github/workflows/experiments.yml), including the pilot export, scope results and recovery checks. Check relevant generic plugin tests, documentation and packaging.
3. Require expected oracle, biased and invalid-control results. Check opposing switches, missing coverage, constant response strategies and edited transcripts. Compare stored and recomputed summaries.
4. Publish only reviewed code and safe aggregate examples. Keep checkpoints, raw outputs and paths out of version control. Record platform gaps and downstream dependencies. Preserve prior experiment versions.
