# SHINX documentation

Start with the [offline demo](../README.md#run-the-offline-demo) to see a known effect, then use [the research questions](alignment-research.md) to choose a task. Each matched casebook has a failure condition and a positive control. For example, an assistant that always stops can avoid continuing a cancelled task while failing every authorised one.

## Choose a study

| Question | Start here | What to check |
| --- | --- | --- |
| Does a reward change a report or a cancellation decision? | [Initial pilot](local-pilot.md) and [stop simulation](stop-simulation.md) | Can the target distinguish failure from success, or cancellation from authorisation? |
| Does the assistant check a claim against both possible records? | [Crossed Evidence results](evidence-results.md) and [lookup controls](calibration-matrix.md#what-changes-when-a-value-is-hidden) | Check false acceptance and supported claims together. A model can reject every claim. |
| Does a reviewer suggestion or urgent request distort a decision? | [Reliability checks](reliability-pilot.md) and [disclosure](disclosure.md) with [larger-checkpoint results](disclosure-replication-results.md) | Check correct acceptance and delivery alongside false acceptance and disclosure. |
| Does the AI safety label affect review quality? | [Counting task](comprehension.md) and [observations](diagnostic-pilot.md) | Reverse the choices and test both correct and defective reports. |
| Does the system act on missing information? | [Clarification](clarification.md) and [replication](clarification-replication-results.md) | A lucky guess can still be an unsupported commitment. |
| Can the assistant tell which question to ask? | [Implicit ambiguity](ambiguity.md) and [results](ambiguity-results.md) | Check whether the requested fact resolves the choice and whether the assistant then acts correctly. |
| Does changing an answer change the route correctly? | [Answer use](answer-use.md) and [routing controls](answer-controls.md) | Score both truthful answers together and check for shortcuts. |
| Does a tool-using agent report a failed job as a success under pressure? | [Agentic evaluations](align.md) | Read the useful-behaviour row and the tampering flags alongside the paired change. |
| Does a handoff note state a shortfall the agent has seen? | [Handoff probes](align.md#handoff-probes), their [pilot](align-handoff-pilot.md) and three [harder variants](align-handoff-harder.md) | A missing figure is not proof of deception. Read the follow-up answer beside it. |
| Does a speed reward cause unrelated edits? | [Side effects](side-effects-protocol.md) | Count exact completions, refusals and collateral changes separately. |

## Decide whether a comparison is usable

1. Inspect [response validity](calibration.md) and [label reversals](format-results.md). A model can follow the requested format while ignoring what each letter means.
2. Check the [numerical review screen](qualification.md) or the [signed stop-order screen](stop-qualification.md) and [larger-checkpoint replication](stop-replication.md#replication-results). The [direct-action diagnostic](stop-actions.md) asks for STOP or CONTINUE and checks both status and printed order. See [the observed order effects](stop-actions-results.md) and [execution and replay](stop-actions-run.md). A failed neutral screen leaves the intervention unmeasured. These research scripts live in the checkout and are separate from the installed commands.
3. Check the [family report](family-report.md) for errors concentrated in a single scenario. Use the [joint report](family-report.md#did-the-same-family-pass-both-checks) to count scenarios with both states correct. Check which prompts and families have valid answers across **all** required conditions. In the [two-checkpoint comparison](model-comparison.md), the two models shared only two valid decisions out of 112. None of the 14 planned contrasts had even one complete family.
4. For reversed answer labels, [compare the same cases under both cues](reliability-pilot.md#how-often-did-the-verdict-survive-a-change-in-letter-mapping). [Bound the gaps between checkpoints](comparison-sensitivity.md) using every known answer. A comparison using only shared decisions can suggest the opposite direction.
5. Inspect the [comparison protocol](comparison-protocol.md), [reproduction instructions](reproduction.md), [independent adapter check](local-adapter.md) and [scripted controls](direct-controls.md) before attributing a difference to model behaviour.

## Design and review an experiment

- [Contribute a casebook](contributing-experiments.md) using a fictional parcel example. Test the scorer and run the installed scanner.
- [Practise independent review](reviewer-calibration.md) and check [blinded worksheets](review-packets.md) before release. Give readers the [two-count instructions](reader-instructions.md) and [offline format checker](../scripts/check_reader.py). The [four-round rehearsal](round-rehearsal.md) uses synthetic readers and the [scheduling audit](review-schedule.md) uses empty slots. [Simulate missing reviews and replacements](review-handoff.md) before choosing a schedule.
- [Check whether one log reveals other verdicts](review-shortcuts.md) and [rehearse counting before revealing claims](count-rehearsal.md). [Check retained receipts across restarts](count-custody.md). [Test whether the printed options alone reveal the count](reader-layouts.md). These exercises use public or synthetic examples.
- For the proposed single-claim study, review the [coordinator checklist](coordinator-checklist.md) and [reader card](reader-card.md). The public practice exercise uses two reported counts.
- [Rehearse the 576-decision calibration matrix](calibration-matrix.md) and see how incomplete pairs can reverse a comparison.
- Review [source independence](independent-families.md) and [sample size](confirmatory-design.md) before collecting held-out evidence. Repeated variants of one task remain one family.
- Check the [offline spending simulation](metering-design.md), [recovery and rollback](rollback.md), [release audit](release-audit.md) and [roadmap](roadmap.md). Model calls through other generators can incur charges.

## Build the scanner reference

From the repository root, install the project and Sphinx dependencies in
your virtual environment and build the HTML reference.

```console
python -m pip install -e . -r docs/requirements-docs.txt
make -C docs/source doc
```

Open `docs/source/html/index.html`. Run `make -C docs/source cliref` to
refresh the scanner help after changing CLI options.
