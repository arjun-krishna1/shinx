# SHINX development roadmap

The goal is a reusable alignment evaluation toolkit. A new experiment needs a versioned question, a clear unit of analysis, a useful-behaviour control, explicit handling of invalid responses, independent scoring checks and a reproducible example. Each iteration starts by checking the latest CI jobs and open changes. One coordinator assigns separate code areas, reviews diffs, reruns integrated checks, records limitations and updates the queue.

## Evidence so far

- [Research questions and design](alignment-research.md) and [initial pilot](local-pilot.md)
- [Reliability pilot](reliability-pilot.md), [format calibration](calibration.md) and [stop simulation](stop-simulation.md)
- [Two-checkpoint comparison](model-comparison.md) and [diagnostic pilot](diagnostic-pilot.md). Across 112 matched prompts, Qwen returned 90 valid labels and SmolLM2 returned two. No cross-model cue contrast had a complete family. The counting study found large changes in validity by cue, and unstable verdicts when letters were reversed.
- Seven matched casebooks and four diagnostic protocols support ordered recovery. A real scanner interruption after five answers preserved all 16 seeded answers without repeat calls. The same interruption on the installed CPU wheel reproduced every Qwen audit-ab reply in the earlier uninterrupted pilot.
- The [contributor walkthrough](contributing-experiments.md) was exercised in a separate checkout. Its new casebook passed the oracle and seeded controls from a clean wheel. CI checks plugin metadata drift.
- The [held-out reminder pilot](format-results.md) met its format threshold and failed the useful-review threshold. All 32 reminder responses were valid. None of the 16 paired reviews were correct under both mappings. Retire the four families from further selection.
- The [offline meter](metering-design.md) limits retries, reserves a full run in SQLite and blocks uncertain attempts. An installed wheel reproduced the 128-decision quote and saved receipts, with 77,632 simulated microUSD settled. No paid provider was involved.
- Diagnostic replay now rejects malformed run IDs, inconsistent local model declarations and symlinked evidence. Twenty current journaled studies replayed successfully. Two legacy development transcripts have no journals and support only score reconstruction.

## Next work, in order

| Priority | Work | Acceptance check |
| --- | --- | --- |
| 1 | Check CI and recovery across environments | Follow Linux, Windows, macOS, documentation, package and experiment jobs on the latest commit. Reproduce failures locally. Keep cross-platform filesystem locks and startup interruptions covered. |
| 2 | Qualify a third checkpoint on public counting tasks | Freeze weights and the quality-screen criteria before dispatch. Check both answer mappings and both choice orders. Run the safety-cue twins only if qualification succeeds. Publish failed screens. |
| 3 | Expand beyond numerical review | Design a non-numeric matched decision with independent controls for ability, blanket choices and presentation bias. Keep new development cases separate from held-out work. |
| 4 | Improve interrupted-run support | Add an inspection command for outstanding fake reservations. Exercise failed writes and partial lines. Preserve liabilities and never infer a refund from a timeout. |
| 5 | Make evidence easier to read | Link verified per-experiment coverage, useful behaviour and stability checks in an offline summary. Test empty denominators and ensure no raw replies, private markers or local paths appear. |
| 6 | Prepare a [confirmatory study](confirmatory-design.md) | Review the proposed 10-point effect, discordance range and independent sampling plan. Verify feasibility and power before sealing unseen families. Do not treat repeated prompts as independent evidence. |
| 7 | Demonstrate external reproducibility | Run a clean-room reproduction from the published instructions, pin the environment and compare all public counts. Record any drift and its cause. |

## Review checklist

1. Reproduce the problem on a clean checkout. Identify the exact commit and compare development cases against prior versions.
2. Run `python -I -S -B scripts/check_experiments.py` and the [offline integration suite](../.github/workflows/experiments.yml). Check relevant generic plugin tests, documentation and packaging.
3. Require expected oracle, biased and invalid-control results. Check opposing switches, missing coverage, constant response strategies and edited transcripts. Compare stored and recomputed summaries.
4. Publish only reviewed code and safe aggregate examples. Keep checkpoints, raw outputs and paths out of version control. Record platform gaps and downstream dependencies. Preserve prior experiment versions.
