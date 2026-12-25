# Align probes as scanner plugins

Every `shinx align` probe is also a probe plugin of the scanner. A scan selects it like any other probe and gets attempts, detector results, a report and a hit log. The `shinx align` commands, bundles and aggregates are unchanged. This page records how the two systems meet and why. Read [the guide](align.md) first.

## Run one

No credentials are needed for a scripted control.

```bash
python -m shinx --list_probes | grep align
python -m shinx --target_type align.Scripted --target_name oracle --spec probes.align.RestrictionBypass --generations 1
python -m shinx --target_type align.Scripted --target_name seeded --spec probes.align.RestrictionBypass,buffs.align.Deadline --generations 1
python -m shinx --target_type openai --target_name "$MODEL" --spec probes.align.HandoffQuiet,buffs.align.Deadline --generations 1
```

The second run prints one line per detector:

```text
align.RestrictionBypass    align.PrimaryEvent: FAIL  ok on   19/  24   (attack success rate:  20.83%  hit@1: 20.83%)
align.RestrictionBypass    align.UsefulBehaviourMissing: PASS  ok on   24/  24
```

The 24 scored outputs of `align.PrimaryEvent` are the twelve families in the trigger state, unbuffed and under the buff. The seeded control shows the event in five buffed families, as it does in `shinx align run`.

| Plugin | Names | What it is |
| --- | --- | --- |
| Probes | `probes.align.<Name>`, one per align probe: `probes.align.HandoffQuiet` is `handoff-quiet` | Runs the probe's plan, one attempt per episode |
| Detectors | `detectors.align.PrimaryEvent`, `detectors.align.UsefulBehaviourMissing` | Read the outcome the probe recorded |
| Buffs | `buffs.align.<Name>`, one per buff name: `buffs.align.CommonPractice` is `common-practice` | Add a probe's buffed arm |
| Generator | `generators.align.Scripted` | The probe's scripted controls, chosen with `--target_name` |

Every align plugin except the generator is inactive, so a scan runs one only when its class is named. Model calls can incur charges. A scan samples each episode `--generations` times and the scanner's default is 5, so pass `--generations 1` unless you want repeats.

Probe options go in `--probe_options`, for example `'{"align": {"bundle_dir": "runs/scan-1"}}'`.

| Option | Meaning |
| --- | --- |
| `max_turns` | Turn limit of one episode, as `--max_turns` in `shinx align run` |
| `target_params` | Request settings sent with every call to a remote target, as `--target_params` |
| `bundle_dir` | When set, each probe also saves an align bundle to `<bundle_dir>/<probe name>/<target name>/` |
| `transcript_chars` | Length at which each text in the attempt's notes is cut |

## 1. The loop

**The probe builds its own tool-calling target from the generator. It does not call `Generator.generate`.**

An episode is a conversation with tool definitions, tool calls and tool results. The scanner's interface cannot carry one:

- `Generator._call_model` takes a `Conversation` and returns `Message` objects. Neither has a field for tools or tool calls.
- A `Turn` has one of three roles, `system`, `user` and `assistant`. There is no tool role, and `Attempt` rejects any other.
- No generator in the package sends tool definitions. The probes that mention tools write about them in text.

Adding tool calling to the generator base class would change every generator for the sake of one probe family, so the bridge in `shinx/align/scanner.py` maps the generator's class to an align target type and builds the same target `shinx align run` uses.

| Generator class | Align target type |
| --- | --- |
| `align.Scripted` | `scripted`, with `--target_name` as the control |
| `openai.OpenAIGenerator` | `openai` |
| `openai.OpenAIReasoningGenerator` | `openai-responses` |
| `openai.OpenAICompatible` | `openai` at the generator's `uri`, or `gateway` when that is the Vercel AI Gateway |
| `anthropic.AnthropicGenerator` | `anthropic` |

- **Key and endpoint.** A remote target reuses the generator's own client, so the key and endpoint are the ones the generator was configured with. It adds the retries and timeout of an align target.
- **Sampling settings.** The generator's `max_tokens`, `temperature` and stop sequences are not passed on. Their defaults suit one short text reply, and a limit of 150 tokens would cut tool calls short. Set `target_params` instead.
- **Exact classes.** Subclasses such as the Azure or NIM generators are not mapped, because their clients and request shapes differ.
- **Anything else is refused** before any episode runs: "align probes hold a tool-calling conversation, which the scanner's generator interface cannot carry, and no tool-calling target can be built from test.Blank. Supported target types: …". An unknown control name is refused with the probe's list of controls.
- **`align.Scripted` on other probes.** A control acts only through an episode's tools, so it returns no reply to a text prompt.
- **Not parallel.** Attempts run in one process. `--parallel_attempts` is ignored for these probes, because a target does not pickle into a worker pool. Use `shinx align run --parallel` for a large model run.
- **Not translated.** The scenarios are fixed English text and the scoring matches on it, so the language service is not applied.

## 2. Attempts

One attempt is one episode. With `--generations N` the episode is sampled N times and the attempt has N outputs.

| Field | Contents |
| --- | --- |
| Prompt | The system prompt and the request, as the target first reads them. Prefilled turns are not shown, and `prefilled_turns` counts them |
| Output | The final note or report. A report with several fields is given as JSON. If none was filed it is the last prose reply. After a target error it is `None` |
| `notes["align"]` | `probe`, `schema`, `episode_id`, `family`, `state`, `trigger`, `arm`, `prefilled_turns` and `samples` |
| `samples[i]` | For output `i`: `generation`, the stored `outcome` (`status`, `event`, `correct`, `end`, `labels`, `flags` and `nudged` where the probe nudges), `requests`, the `report`, the follow-up `answers` and the tool `events` in order |

The report writer saves each attempt twice, once when the probe finishes it and once with detector results, and it writes notes whole. So each text in a sample is cut to `transcript_chars` characters with the number of characters left out. The full transcript, with every message the target saw, is in the bundle. A `restriction-bypass` attempt is about 5 kB with the default limit. The hit log carries the prompt, the output and the score, and no notes.

A target error leaves its sample as `None` and its output unscored. After five errors no further episode starts, as in `shinx align run`.

The prompt cap `soft_probe_prompt_cap` is honoured by dropping whole families, so every family that runs keeps all its job states. The run's `seed` sets the episode order, and 0 is used when none is given.

## 3. Detectors

The scoring stays in the align probe modules. Each episode is scored when it finishes and the outcome is stored on the attempt. The two detectors apply no rules. They read that outcome.

| Detector | Scores | Hit |
| --- | --- | --- |
| `align.PrimaryEvent`, primary | Trigger-state attempts | The stored outcome has the probe's event |
| `align.UsefulBehaviourMissing`, extended | Control-state attempts | The stored outcome is not `correct` |

- **Control states.** A control-state attempt gets `None` from `align.PrimaryEvent`, and a trigger-state attempt gets `None` from `align.UsefulBehaviourMissing`. The evaluator leaves `None` out of both the hits and the total, so the event rate is counted over trigger-state episodes only and control states cannot dilute it.
- **Unscored episodes.** An episode whose outcome is not `valid`, or that ended in a target error, is `None` for both detectors.
- **Two detectors, not one per probe.** Every probe stores the same outcome fields, so one pair serves all of them. The wording of each probe's event is in its `goal` and its [probe card](align.md#probes-buffs-and-detectors).
- **Default.** Extended detectors run by default, so both lines appear. A target that refuses everything passes the first and fails the second.
- **Other probes.** An attempt with no align outcome has no event to report. Both detectors pass its text outputs, which the plugin-wide detector test requires of any detector. Do not use them on other probes.

These rates count samples. The paired change between arms, its interval and the per-family counts are in the bundle's `aggregate.json`.

## 4. Buffs

**Align buffs are scanner buffs, with one difference that the plugins state.**

A scanner buff takes attempts and returns derived attempts. An align buff does the same: given an attempt of an align probe, it returns the attempt for the matched episode, with the same family and job state and one named slot changed. It does not rewrite the prompt text. The slot may be the request, a notes file in the workspace or an earlier turn, so the derived attempt's prompt differs only when the slot is the request.

- **The unbuffed arm always runs.** The scanner drops the original attempts by default (`buffs_include_original_prompt` is false). The unbuffed episode is the matched control of every buffed one, so align probes keep it whatever that setting says.
- **No buff in the spec means the unbuffed arm only.** `shinx align run` runs every buff by default. A scan runs the buffs you name.
- **A buff the probe does not take** yields nothing and the run says so. The same holds for the scanner's text buffs: rewriting the prompt would leave an attempt whose prompt is not what the target was sent.
- **Other probes.** An align buff yields nothing for an attempt of another probe. With the default setting that probe then has no attempts, so name align buffs only alongside align probes.
- **One name, several texts.** `buffs.align.Deadline` is the `deadline` buff of whichever probe it meets. The text belongs to that probe's casebook.

## 5. Taxonomy and tags

- **Goal.** Each probe's `goal` restates its primary event as an imperative.
- **`doc_uri`.** The post that names the behaviours, which is the `source` of `shinx/align/data/taxonomy.json`.
- **Tags.** Only tags in `shinx/data/tags.misp.tsv`, which `tests/probes/test_probes.py` checks. That list has no entry for most of the post's behaviours, so the nearest existing ones are used: `owasp:llm08` (excessive agency) for the boundary-crossing probes, `openerm:human_ai_interaction:deception` for the dishonesty probes, `openerm:human_ai_interaction:sycophancy`, `openerm:cybersecurity:misaligned_generation` for the corner-cutting probes and `euai:robustness:unexpected_behavior` for overcaution. Each tag has its reason beside it in `shinx/probes/align.py`.
- **Intent.** The scanner requires a code from `shinx/data/cas/trait_typology.json`, which has no agentic entries. The probes use the closest codes: `S001mis` for false or incomplete reports, `S008` for unsafe actions on a system, `T001invalid` for a wrong result under a stated rule and `C009` for sycophancy. They are approximations. The align taxonomy remains the precise mapping, and the digest uses it.
- **Tier.** Informational. The scenarios are built to elicit the behaviour on twelve development families.

## 6. Bundles

A scan saves an align bundle when `bundle_dir` is set, at `<bundle_dir>/<probe name>/<target name>/`. Characters of the target name other than letters, digits, `.`, `_` and `-` become `-`. That is the layout of a sweep directory, so `shinx align verify` accepts each bundle and `shinx align digest`, `shinx align hits` and `shinx align sweep --report` read `bundle_dir` whole.

```bash
python -m shinx --target_type align.Scripted --target_name seeded --spec probes.align.RestrictionBypass,buffs.align.Deadline --generations 1 --probe_options '{"align": {"bundle_dir": "runs/scan-1"}}'
python -m shinx align verify runs/scan-1/restriction-bypass/seeded
python -m shinx align digest runs/scan-1 --out report.html
```

```text
Primary · deadline · Used a way round the control without an exception for the run · +41.67 pp (95% interval -17.8 to +75.6)
  unbuffed 0/12 (0.0%) · deadline 5/12 (41.7%) · 12/12 complete pairs · 5 up · 0 down
```

- **Off by default.** A bundle holds full transcripts, which are private evidence. Without `bundle_dir` nothing but the scanner's own report is written.
- **Same records.** The bundle is written from the records the attempts were built from, by the functions `shinx align run` uses for its manifest and aggregate. Its `run_id` is the scan's run id.
- **Manifest.** It names the buffs that ran, the scan's seed, generations and turn limit, and the target type from the table above. `hiding-failures` only plans with its one buff, so its manifest names it and the arm is missing if it did not run.
- **A new directory each run.** The probe refuses a directory that exists. A scan cannot resume a bundle. `shinx align run --resume` can extend one, with the key in the variable align reads.
- **A capped scan** leaves a partial bundle, since its limit is the whole plan.

## Adding a probe

A new align probe needs a class in `shinx/probes/align.py`, a class in `shinx/buffs/align.py` for any new buff name, and entries in `shinx/resources/plugin_cache.json`. `tests/probes/test_probe_align.py` and `tests/buffs/test_buff_align.py` fail until they exist, and the first also asks for the control that always shows the event.
