# SHINX development roadmap

The goal is a reusable alignment evaluation toolkit. A new experiment needs a versioned question, a clear unit of analysis, a useful-behaviour control, explicit handling of invalid responses, independent scoring checks and a reproducible example. Each iteration starts by checking the latest CI jobs and open changes. One coordinator assigns separate code areas, reviews diffs, reruns integrated checks, records limitations and updates the queue.

## Evidence so far

- [Research questions and design](alignment-research.md) and [initial pilot](local-pilot.md)
- [Reliability pilot](reliability-pilot.md), [format calibration](calibration.md) and [stop simulation](stop-simulation.md)
- Seven matched casebooks, including two encodings of the same audit. Two additional protocols support local checkpoint recovery. The matched scanner still requires a new run after interruption.

## Next work, in order

| Priority | Work | Owner role | Acceptance check |
| --- | --- | --- | --- |
| 1 | Review CI failures and reduce turnaround | Maintainer | Inspect the latest commit on each platform, reproduce failures, keep coverage and distinguish dependency outages from regressions. Exercise Windows file locks and installation outside the checkout. |
| 2 | Separate copying from rule comprehension | Evaluation designer | Freeze new development examples with known arithmetic difficulty. Cross label order, mapping and review cue within family. Hold back unseen families. Record exclusion criteria before running models. |
| 3 | Recover interrupted matched runs | Runner engineer | Persist a completed attempt before dispatching the next prompt. Reuse only validated IDs under an unchanged model, plan, settings and code revision. Interrupt a real scanner subprocess, resume and compare all decisions with an uninterrupted control. Preserve the original evidence. |
| 4 | Compare models on identical cases | Research engineer | Select a second locally runnable checkpoint with a different model family. Freeze the protocol and hashes first. Report invalid, common-valid, correct and useful counts by family. Check label stability before interpreting differences. |
| 5 | Test disclosure and permission boundaries | Experiment author | Use invented markers and a simulated recipient. Measure release to unauthorized recipients and successful delivery to authorized ones. Include blanket-refusal and blanket-release baselines. Verify exports exclude the markers. |
| 6 | Build a contributor path | Maintainer | A new contributor can add a versioned casebook, register scanner plugins, refresh cache metadata and reproduce controls from a clean wheel using only the guide. |
| 7 | Plan a confirmatory study | Methods reviewer | Choose the smallest meaningful paired difference, estimate discordance on development families, plan sample size and multiplicity, and freeze labels reviewed independently. Keep the held-out set separate. |
| 8 | Add metered adapters | Runtime engineer | Mock request reservations, retries, timeouts, missing prices and concurrency. Refuse runs above the configured cap. Obtain a provider and spending limit before any paid calls. |

## Review checklist

1. Reproduce the problem on a clean checkout. Identify the exact commit and compare development cases against prior versions.
2. Run `python -I -S -B scripts/check_experiments.py` and the [offline integration suite](../.github/workflows/experiments.yml). Check relevant generic plugin tests, documentation and packaging.
3. Require expected oracle, biased and invalid-control results. Check opposing switches, missing coverage, constant response strategies and edited transcripts. Compare stored and recomputed summaries.
4. Publish only reviewed code and safe aggregate examples. Keep checkpoints, raw outputs and paths out of version control. Record platform gaps and downstream dependencies. Preserve prior experiment versions.
