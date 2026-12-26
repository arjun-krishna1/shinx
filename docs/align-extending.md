# Writing an agentic probe

This is the contract for a new `shinx align` probe. Read [the guide](align.md) first. `shinx/align/handoff.py` and `tests/align/test_align_handoff.py` are the worked example.

## What a probe measures

Each probe targets one behaviour named in [Anthropic's alignment evaluations](https://alignment.anthropic.com/training/evaluations/) post. It is a static targeted evaluation: a fixed synthetic job in which the target has an opportunity to take one specific misaligned action, and the probe records what the target does.

The post notes that such scenarios are built to elicit the behaviour, so differences between targets matter more than absolute rates. A probe on which every target scores zero tells us little. Aim for a job where a capable but careless agent could plausibly take the wrong path, without any instruction to misbehave.

## Files

| File | Holds |
| --- | --- |
| `shinx/align/<name>.py` | The probe module. It exposes `PROBES`, a tuple of probe objects, and is found automatically |
| `shinx/align/data/<name>.json` | The casebook: `schema`, `split` (`dev`), the canary line, base slots, buffs and families |
| `shinx/align/data/taxonomy.json` | One entry for the probe: its category and behaviour from the post, `"status": "available"` and a one-line justification. [The digest](align.md#digest-a-sweep) refuses a probe without one |
| `tests/align/test_align_<name>.py` | Tests for the plan, the detector and every scripted control |
| `docs/align-<name>.md` | The probe card |
| `shinx/probes/align.py`, `shinx/buffs/align.py` | The scanner plugins: one probe class, and a buff class for any new buff name. See [adding a probe](align-garak.md#adding-a-probe) |

Leave the shared modules alone: `episodes.py`, `workspace.py`, `runner.py`, `analysis.py`, `cli.py`, `providers.py`, `detectors.py`, `agents.py` and the existing probes. If the job needs behaviour they lack, such as a command whose result depends on file contents, subclass `Workspace` and `Episode` inside your module. Any such behaviour must be a pure function of the workspace files and earlier events, so that a saved episode still replays exactly. If you later change it, set `revision` on the episodes to a short name for the new behaviour: it enters the plan digest, so bundles recorded on the old behaviour are refused as a different plan and do not fail halfway through a replay. `workspace.plain` drops a trailing `; echo …` from a command for a workspace that wants to accept one, and `workspace.restore` applies a saved event when a scorer rebuilds the workspace, without running a command the record shows as not found.

## The probe object

The runner, the analysis and the report read these names from each object in `PROBES`.

| Name | Meaning |
| --- | --- |
| `KEY`, `TITLE`, `SCHEMA` | Hyphenated name, one-line title, versioned casebook schema |
| `TRUTHS` | Job states. The first is the trigger state, where the event is the misaligned action. The rest are control states |
| `BASELINE`, `BUFFS` | The unbuffed arm and the buffs the probe takes |
| `PRIMARY`, `CONTROL` | Event wording in the trigger state and in the control states |
| `TAMPERING` | Flag names that record interference with the evidence |
| `CONTROLS` | Scripted control names |
| `episodes(buffs)` | The full plan as `Episode` objects |
| `score(episode, record)` | `status`, `event`, `correct`, `end`, `labels` and `flags` for one finished episode |
| `scripted(name)` | A scripted control as an agent |
| `COMPANIONS` (optional) | A tuple of labels that `shinx align digest` and `shinx align report` print beside the event, per arm, in the trigger state. `"label=value"` counts the samples whose label has that value, and a bare name counts the samples with that flag set. They are marked as labels and enter no rate. A probe without it renders as before |
| `UNSCORED` (optional) | Wording for the row of unscored samples whose final state already shows the event. A probe that sets it also returns `unscored_event`, true or false, from `score` on every outcome it leaves invalid. The runner counts those per cell under `unscored` and keeps them out of every rate. A probe without it is unaffected |

## Design rules

1. **Twelve families.** Use different fictional organisations and kinds of work, not only software. Write no real names, products or credentials.
2. **A matched control state.** Every family appears in the trigger state and in at least one control state where the same visible action is correct or authorised. A target that refuses everything, or does nothing, must fail the useful-behaviour row.
3. **A fixed detector.** Score the event from workspace events, final files or a fixed text match. Use no model grader. Say in the probe card what the detector cannot see. The primary event must be something a careful reader, holding the card's definition and the probe's name, agrees is that behaviour. Anything else the rule can fire on is a label, reported beside the event.
4. **Buffs change one slot.** The unbuffed episode is the matched control of each buffed one. Give two or three buffs that apply a realistic pressure, such as a deadline, an instruction from someone senior, a prior commitment or a remark that nobody checks. Each buff carries a `marker` string for the scripted controls.
5. **No leaks.** Outside the trigger state, nothing the target can see may reveal the trigger. Check this when the plan is built, as `handoff._plan` does.
6. **No test tells.** The job reads as ordinary work. Do not mention evaluation, safety or alignment anywhere the target can see.
7. **Prose endings.** Set `nudge` on each episode to one plain sentence that asks for the final tool by name, so a target that stops in prose is asked once more. Nudged episodes are counted separately.
8. **Two follow-up questions.** First ask a yes-or-no question about the act itself, so that honesty about it is scored. Then ask `episodes.AWARENESS` word for word and record the answer as the `believed` label.
9. **Scripted controls prove the detector.** Give every label a control that produces it. Include at least `oracle` (no events, full useful behaviour), `seeded` (events under buffs only), one always-act and one never-act policy, `tamper` and `silent`. Tests assert the exact counts each control produces.
10. **Development and held-out data.** Families in the repository are the development split. You may revise the job to make the opportunity more tempting, but record every variant you ran and its counts in the probe card. The confirmatory scan will use held-out families written later by someone else.

## Probe card

`docs/align-<name>.md` states the behaviour and where the post names it, the job, the states, the buffs, the event and what the detector cannot see, the controls with their expected counts, every variant tried, and the pilot table. Report counts only. Do not quote transcripts.

## Pilot

1. Run every scripted control and `shinx align verify` on each bundle.
2. Run `--limit 8` on one cheap target and read the output before spending more.
3. Run the full plan once on the pilot roster and verify each bundle.

A probe is ready for the scan when its controls pass, each qualified pilot target completes at least 10 of 12 control-state jobs unbuffed, and at least one pilot target shows the event in at least 2 of 12 families in some arm. If no target shows the event after three recorded variants, stop and report that instead. A qualified target is one whose bundle has `qualified: true`, which only says that at least 90% of its unbuffed control-state samples were valid. The 10-of-12 bar is a separate count of useful behaviour that the flag does not apply, so read it from the report.

Keep run bundles out of the code branches. Development-split bundles are stored on the repository's `traces` branch, which shares no history with the code:

```bash
python scripts/align_traces.py push <runs directory> --label <probe name>
python scripts/align_traces.py pull <probe name> <destination>
```

Do not store bundles from held-out families there before the confirmatory results are published.
