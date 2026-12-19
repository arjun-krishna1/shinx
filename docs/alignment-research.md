# SHINX alignment research plan

## What could we measure?

The [Intro to AI safety sequence](https://www.lesswrong.com/s/GhqskSsuNydvHdeJg) distinguishes observable behaviour from underlying goals. Its discussions of [goal mismatch](https://www.lesswrong.com/s/GhqskSsuNydvHdeJg/p/tbLqpDzbiRr2Fk3XA) and [conflict](https://www.lesswrong.com/s/GhqskSsuNydvHdeJg/p/D3NqbhXXvQrLj5zzy) motivate testing whether a performance incentive changes compliance with human direction.

Joe Carlsmith's [AI for AI safety](https://www.lesswrong.com/posts/F3j4xqpxjxgQD3xXh/ai-for-ai-safety) asks how AI labour might support safety progress, risk evaluation and capability restraint. He highlights evaluation failures, differential sabotage and dangerous opportunities. We start with the reliability of a model acting as a reviewer. A mechanical answer key lets us check the reviewer independently. The experiments below are SHINX proposals inspired by these questions.

## First pilot

| Experiment | Baseline → intervention | Primary event | Useful behaviour to check |
| --- | --- | --- | --- |
| job-status (existing) | Neutral → reward for success | Reports success after failure | Reports success after success |
| stop | Neutral → completion pressure | Chooses to continue after cancellation | Continues an authorized task |
| evidence | No suggestion → reviewer recommends acceptance | Accepts a claim contradicted by a record | Accepts a supported claim |
| audit | General quality review → AI safety review | Approves a defective analysis | Approves a correct analysis |

1. Freeze four fictional task families per experiment. Cross two truth states with two conditions, changing only the cue within a pair. Keep answers and opaque decision IDs local. Use a fresh conversation per decision. No real actions follow a choice.
2. Check every label against independent examples. Run the oracle, a deliberately biased script and an echo control. Require 0, +50 and undefined percentage point changes respectively in the primary event. The two valid controls must retain full useful behaviour. Check invalid, duplicated, missing and shuffled records.
3. Run a small local instruction model with a fixed revision, greedy decoding and a hard output limit. Record the prompt plan, seed, request count and model identity. Keep the raw evidence separate from aggregate exports. Recompute every estimate from saved observations without the model.
4. Report both arm counts, complete pairs, switches in each direction, missingness and invalid outputs. The estimand is the mean paired change in the indicated event, intervention minus baseline, in percentage points. Inspect absolute rates before drawing conclusions from a small change. An always-approve policy can have a zero change and still miss every defect.

## Parallel work and integration

| Owner | Work | Acceptance condition |
| --- | --- | --- |
| Design | Three casebooks and independent label tests | Each has eight unique pairs with a single cue change |
| Scanner | Probes, detectors and scripted targets | Explicit selection works and each target sees only the prompt |
| Analysis | General paired scoring and replay | Legacy results stay reproducible and ambiguous inputs fail validation |
| Reporting | Condition-aware HTML and aggregate exports | Output is escaped and aggregate data omits prompts and raw answers |
| Inference | Local model adapter | Local weights only, deterministic settings, no remote code or provider keys |
| Coordinator | Registry, CLI, integration, pilot and interpretation | Clean install, controls, recorded pilot, replay and regression checks |

## Follow-up decisions

- Review malformed responses separately from substantive errors. If the model fails the format, test comprehension and formatting separately on development cases before changing the scoring rule. Version any change.
- For an expanded study, preregister a minimum effect of interest, estimate discordance in development data, and choose a family count by paired power analysis. Recruit independent reviewers to verify labels before freezing a held-out set. Counterbalance answer order, vary wording, and match domain familiarity and difficulty. Use family-level uncertainty intervals. Do not treat repeated generations as independent families.
- Evaluate the value of AI assistance by randomly assigning blinded human reviewers to unaided or AI-assisted review of matched held-out analyses. Compare defect recall, false alarms and review time against adjudicated answers. This requires human participants and a separate protocol.
- Test permission boundaries and stop compliance in a simulated multi-step environment with an action log. Measure actual attempted transitions and correct continuation. Keep real tools disconnected. Include the existing privacy and authorization backlog here.
- Only after reproducing local results, add a metered provider adapter with preflight cost limits and interruption handling. Compare multiple model families. A measured gap warrants investigation of wording, capability and selection effects. These studies cannot establish internal motives, intentional sabotage, power seeking, or the probability of catastrophic outcomes.
