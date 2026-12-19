# Comparing scripted controls offline

These development scripts run from the source tree with the Python standard
library. They never load a model or invoke the scanner. Use an existing
journalled scanner bundle for a scripted target.

## One bundle

From the checkout root, set `RUNS` to the directory containing the casebook
directories. For example, to compare a saved seeded stop run, use

```bash
RUNS=/path/to/runs
python -I -S -B scripts/compare_controls.py "$RUNS/stop/seeded"
```

The comparator verifies the saved bundle, then runs the direct control in
memory using the manifest's experiment, target and seed and the bundle's exact
plan bytes. A successful comparison prints JSON with a matched decision count
and one row per input containing experiment, target, seed, matched, valid and
invalid counts. On failure it exits 1 and identifies the input by position.
It withholds partial results. Repeating an experiment, target and seed in a
single invocation fails to prevent double counting.

To inspect the direct runner separately, redirect its **private** output to
a protected location. It contains every prompt, answer, score and decision ID.

```bash
python -I -S -B scripts/direct_controls.py --experiment stop --target seeded \
    --seed 42 --plan "$RUNS/stop/seeded/plan.jsonl" > "${PRIVATE:?set a private directory}/direct.json"
```

Set `PRIVATE` to an existing private directory first and choose an unused
filename. Omit `--plan` to use the registered plan. Supplied plans must match
the canonical JSONL bytes including the final newline. The direct runner
returns 1 for incomplete coverage, including the deliberately invalid echo
control. The comparator returns 0 when the two paths agree on every invalid
response as well as every valid response.

## Full matrix

In Bash, use explicit names to select just the seven casebooks and three
scripted targets.

```bash
python -I -S -B scripts/compare_controls.py \
    "$RUNS"/{job-status,stop,evidence,authorization,audit,audit-ab,audit-ba}/{oracle,seeded,echo}
```

Check for all 21 distinct combinations at seed 42. The comparator checks
the supplied bundles only and takes their identities from the manifests.
The saved seed 42 rehearsal matched 336 of 336 decisions. Oracle and seeded
produced 224 valid responses together. Echo reproduced the user prompt in
all 112 cases, yielding 112 invalid responses with null scores.

## Recovered runs

With the development dependencies installed, run the scripted process-death
test from the checkout root.

```bash
python -m pytest -q tests/experiments/test_compare_controls.py -k recovered_control
```

The test records actual calls to the seeded generator separately from the
scanner report. It terminates the worker immediately after the ninth journal
entry reaches `fsync`, then uses `--resume` in a fresh worker. The test checks
the original journal prefix byte for byte, compares hashes of the archived
raw files and verifies that comparison leaves the evidence unchanged.

| Casebook (seed 42) | Calls before exit | New calls after resume | Archived pre-score attempts observed | Matched decisions |
| --- | ---: | ---: | ---: | ---: |
| job-status | 9 | 7 | 8 | 16 |
| audit-ab | 9 | 7 | 8 | 16 |

Both call logs matched the direct runner's full ordered prompt list. The
ninth response was durable before its attempt could be written to the raw
report. Buffering can reduce the number of surviving records. Each resumed
report contained 16 pre-score and 16 scored snapshots, including replayed
decisions. Each final run scored 14 decisions as correct and the two seeded
errors as incorrect. The comparator checks surviving archived attempts against the
journal and casebook, including recorded roles and scores where available.
Only final decisions contribute to the counts.

This test covers failure **after** a successful journal sync. A crash after
dispatch but before the response becomes durable can lead to another call.
Ordinary saved bundles have no independent dispatch log, so comparison alone
cannot prove how many calls occurred or reconstruct the precise crash point.

## Scope of the comparison

- The scanner verifier checks the canonical plan, recorded attempts, target,
  detector results, journal, summary and aggregate. The comparator checks
  each stored conversation against exactly one user turn and one assistant
  turn. The direct runner receives the prompt string alone. Roles are a
  constraint on the scanner transcript.
- Direct rows go in seeded dispatch order. The comparison uses the journal
  and zero-based attempt sequence numbers for that order. Report lines can
  arrive in a different order. It compares all decision fields by ID,
  excluding scanner-generated attempt UUIDs, then compares the full aggregate.
- Both paths share the casebooks, canonical plan encoder and aggregate
  formatter. The direct control parses the signed job log and uses exact
  prompt lookup for the other answer keys. It computes valid labels,
  scores and paired changes separately. Agreement can expose execution
  differences but cannot establish that the shared keys are correct.
- The comparator requires complete journalled scripted attempts with saved
  conversations. It does not cover legacy bundles without journals,
  model inference, chat templates or partial runs. The direct runner
  regenerates responses each time. The checks establish internal consistency
  only. There is no signature authenticating who produced the saved data.
