# Offline rollback and historical run import

Use this procedure before switching SHINX builds or after a suspected scoring
regression. Rollback means **selecting the previous installed interpreter and
the evidence it can read**. Keep both installations, all original bundles and
any interrupted work intact. Stop the cutover on any unexplained difference.

## Replay the public Evidence study after updating

Preserve a clean checkout of the [generation revision](https://github.com/arjun-krishna1/shinx/tree/b4f8880a650765c2556897cc8f65f88eb7ade617)
for the original individual scores. The separate [comparison revision](https://github.com/arjun-krishna1/shinx/tree/1542bd25fbb867c641efcd110224512a8fcae87f)
can replay both scores and compare the saved replies. The private receipt
option requires a later checkout with matching frozen inputs. Keep that
checkout alongside its receipt.

A rehearsal changed one comment in a disposable copy of the package.
Both replay and comparison refused the changed source. Separate, clean
checkouts of the pinned revisions reproduced the individual and paired
reports without model access. Use the [replay commands](evidence-results.md#replay-without-inference)
from the appropriate checkout. Leave the old evidence, manifests and
freeze file intact.

## Check recovery on the current system

Run `python -I -S -B scripts/check_recovery.py` from the checkout with Python 3.11 or newer. A separate process runs the scope simulation. After 11 replies it tests rejection of a competing writer, then exits without cleanup. A new process context must be able to resume from the original journal. The check requires identical journal, transcript, aggregate and replay output against an uninterrupted scripted run. It uses temporary data and makes no provider calls. It does not simulate a power failure or test network filesystems.

A local test double also checks the [read-only inspector](../scripts/diagnostic_status.py)
before the first reservation, during a call and after three hard exits. It
must request exactly the remaining 21 prompts after a clean prefix. It must
load no target after an uncertain dispatch or while finishing an interrupted
export. Each inspection checks file contents and timestamps. While a writer
holds the lock the journal check uses size and timestamp, since Windows can
deny a second handle access to the locked byte. The check compares the full
journal after the writer exits.

### Local diagnostic recovery

The eight diagnostic commands support `--resume` with the original directory, model files and settings. Check the private manifest before moving any files. New local runs declare `dispatch_schema` as `shinx.local-dispatch.v1`. Each fresh request adds a reservation to `dispatch.jsonl` under the existing journal lock. SHINX syncs this record to disk before calling the target. It contains the run ID, one-based request number and SHA-256 of the prompt. The ordered responses remain in `journal.jsonl`. Both files are private.

| State when the process exits | What to do |
| --- | --- |
| Between requests, with every reservation matched by a saved response | Resume the original command. SHINX reuses all complete responses, including null and invalid ones. |
| A reservation has no matching response | Keep the run incomplete. The request may have gone through. Account for it against the budget. Resume stops before loading the model. |
| Either log is damaged or missing | Preserve the evidence. Do not edit, recreate or shorten either file to get past verification. |
| Transcript saved but aggregate absent | Resume to check the records and finish the export without loading the model. |
| Aggregate saved | Run the corresponding replay command to verify the completed study. |

The interval between saving a reservation and calling the model is deliberately conservative. A crash in that interval can block a request that was never sent. The extra file sync applies once per new local diagnostic request. The check assumes a cooperative writer and intact local storage. It cannot detect matching rollback of both logs or authenticate deliberate rewrites. No power-loss or network filesystem guarantee is implied.

Earlier local runs without the schema and dispatch file retain their original resume and replay rules. Before transcript export, losing a whole last record can look like an earlier interruption in those runs. Scripted controls retain the original format. Matched scanner runs have a separate version check.

For a read-only check of a local diagnostic, pause writers and run
`python -I -S -B scripts/diagnostic_status.py DIR` from a trusted checkout
with Python 3.11 or newer. The [inspector](../scripts/diagnostic_status.py)
takes the journal lock and prints a JSON status and suggested action.
It loads no model and checks declared metadata only. It cannot confirm
the installed versions, model files, available budget or authenticity.

| Status | Exit | Interpretation |
| --- | ---: | --- |
| `prefix` | 0 | The protocol needs another reply and all recorded reservations match. Check the original settings and budget before resuming. |
| `export-only` | 0 | All decisions are saved. Resume can complete export without new calls. |
| `finished` | 0 | Both exports match the journal. Use replay for results. |
| `legacy-uncertain` | 1 | The older log ends before the protocol does. Do not retry unless independent records account for possible calls. |
| `blocked` | 2 | The check could not lock or validate the evidence. Follow the printed action and preserve the directory. |

This snapshot cannot reserve the directory after the check ends. Existing
replay and resume behavior is unchanged. Use `shinx verify` for completed
matched scanner bundles instead.

The [portable recovery check](../scripts/check_recovery.py) also exercises two real child process exits using a simulated local target. After 11 saved replies out of 32, a stop before the next reservation requires exactly 21 new calls and matching replay. An exit inside the twelfth call leaves 12 reservations and 11 replies. The check requires refusal before another target load, with every file unchanged.

### Check the final console messages

A scanner can exit while its cleanup helper still has a warning to write.
The coordinator now captures both output streams through one pipe and is
the only writer to the log. It checks for scanner exit while consuming the
pipe. A five-second deadline starts when it detects exit. This places no
time limit on generation. If output stays open past the deadline, SHINX
reports the scanner exit code, flags the log as potentially incomplete and
leaves the run unfinished. Preserve the directory and review the journal
before recovery. A helper holding the pipe open can retain a background
reader until the helper closes it or the coordinator exits. The reader
cannot modify the log.

The [console tests](../tests/experiments/test_scan_console.py) cover a helper
waiting for its parent to exit, retained output, longer generation and a
failed log write. The [interruption test](../tests/experiments/test_scan_recovery.py)
also requires a warning sent after exit to be present when the call returns.

### Matched scanner recovery

For new `shinx run --target local` bundles, the manifest declares
`recovery.schema` as `shinx.scan-journal.v2`. The scanner appends a private
record with the run ID, one-based ordinal and SHA-256 of the UTF-8 prompt to
`dispatch.jsonl`. It syncs that line before calling the generator. The reply
goes into `journal.jsonl` under the same writer lock. An empty, invalid or
null response still counts as a completed call.

- With one matching record per reply, use the original command and add
  `--resume`. SHINX checks the run identity, exact plan, journals and any
  surviving raw attempts before archiving partial reports. A fresh worker
  checks the reservations again before issuing the remaining requests.
- If there is an extra reservation, the call may have started. Even a crash
  just before entering the generator leaves this uncertainty. Preserve the
  incomplete directory, charge the possible call to the budget and stop.
  Never delete or reconstruct records to allow a retry.
- After completion, run `shinx verify DIR`. Verification and model comparisons
  check both logs against the ordered decisions. The [adapter reproduction
  guide](local-adapter.md#checking-your-own-verified-run) covers text replies.

Earlier scanner bundles using `shinx.scan-journal.v1` still verify. Return to
the original installation to resume them only if independent evidence rules
out unrecorded calls. Direct probes configured with just a journal directory
and resume flag and scripted controls have no pre-call protection. The
diagnostic inspector does not handle matched scanner runs.

#### Inspect a paused matched run

With writers paused, run `python -I -S -B scripts/scan_status.py DIR` in
a trusted checkout using Python 3.11 or later. The [scanner inspector](../scripts/scan_status.py)
checks existing coordinator, worker and journal locks. It prints only a
status and suggested action. It never recreates missing locks. It can refuse
a directory where resume would create one. Keep all evidence in place.

| Status | Exit | What to do |
| --- | ---: | --- |
| `prefix` | 0 | The ordered replies agree with the available evidence. Check settings, model files and remaining budget before resuming. |
| `export-only` | 0 | All replies are saved. Resume with the original configuration to finish export. The worker can still initialize the model. |
| `finished` | 0 | The saved aggregate passed verification. Use `shinx verify DIR` to read it. |
| `legacy-uncertain` | 1 | A local v1 journal ends early. Check independent call records before considering the original installation. |
| `blocked` | 2 | Preserve the directory. Check for live writers, a different build, unmatched dispatches or inconsistent evidence. |

The inspector compares the source fingerprint and version for incomplete
runs. It can verify a completed run from another build. A full local v1
journal without an aggregate still needs its original installation.
Inspection cannot check actual model files, runtime settings or budget.
The locks are released when inspection ends. Resume checks again.

When a scanner setup record survives, the inspector and recovery code
compare its version, target, seed and probe settings with the manifest.
A local target path must end in the declared model directory name.
A duplicate setup or a conflict in the current report or an earlier
interrupted report blocks recovery. Completed runs also check the
archives on verification. Missing setup records are possible after a
crash. Matching declarations cannot prove which checkpoint ran.

Keep the entire run directory, including every folder under
`interrupted/`. If recovery itself stops while moving files, one attempt's
raw records may be in one folder and its summary and HTML in another.
An empty folder may also survive. Leave the pieces in place for inspection
and resume. Counting archive folders cannot tell you how many attempts or
model calls ran.

The [portable test](../scripts/check_recovery.py) runs a child writer on a
fictional local scan. After one saved reply it exits without cleanup.
The next child reuses that reply, verifies that a competing process cannot
take the journal lock and exits on the next reservation sync. Both the
inspector and coordinator reject another attempt.

To exercise the worker with an offline test double, run
`python -m pytest -q tests/experiments/test_local_scan_dispatch.py`. A hard
exit after reserving request six or during that request blocks a retry with
the evidence intact. Exiting after the sixth reply syncs permits exactly ten
more calls on the 16-request plan. This covers process interruption. It
cannot detect coordinated rollback of both logs, prove which model generated
a response or ensure persistence after a power loss.

A [second test](../tests/experiments/test_scan_status.py) interrupts the
final export after the same six-plus-ten sequence. The inspector reports
`export-only`. With the original settings, a fresh worker completes the
missing aggregate. Both logs remain byte-identical and the call count
stays at 16. Copies declaring a different version, a different source
digest or a full local v1 journal without a dispatch log all stop before
launch. This uses synthetic declarations and a test double. Keep real
evidence unchanged.

### Check the installed wheel outside the checkout

From an empty directory, use the Python interpreter of a clean wheel
installation and the matching checkout's [rehearsal script](../scripts/check_wheel_recovery.py).
The scanner and verifier run from the installation. Only the read-only
inspector uses the matching checkout. The script prints aggregate counts
and removes its temporary run on exit.

```bash
"$WHEEL_PYTHON" -I -B "$CHECKOUT/scripts/check_wheel_recovery.py"
```

In [CI on Linux, Windows and macOS](https://github.com/arjun-krishna1/shinx/actions/runs/50579639571)
with Python 3.12 the scripted Stop worker exited after syncing
five replies. Inspection reported `prefix`. The next worker made eleven
calls and inspection reported `finished`. All 16 prompts were distinct and
matched journal order. Both inspections preserved evidence bytes and
modification times. Verification matched the aggregate. This tests a
worker exit after a saved reply. It cannot simulate power loss.

The expanded check also stops the coordinator just before it publishes
`aggregate.json`. It uses CPython's `os.rename` audit event. In a Linux
run, the summary and HTML survived and the inspector returned
`export-only`. The last worker finished with zero new calls. The journal,
manifest and call log stayed byte-identical. The test requires the call
recorder to be present in the last worker. Adding a duplicate log entry
caused the check to fail.

To test an uncertain dispatch with a simulated local model, run the
following command in the same clean installation.

```bash
"$WHEEL_PYTHON" -I -B "$CHECKOUT/scripts/check_wheel_recovery.py" --uncertain
```

The real worker reserves six requests. The simulated model exits during
call six, leaving only five saved replies. Inspection must flag a dispatch
problem and resume must refuse to start another worker. The rehearsal
checks the six prompts against the plan and reservations, checks the
five replies and verifies that both refusals preserve all evidence bytes
and modification times. It uses an absent checkpoint path and substitutes
the model call. No weights or credentials are needed.

### Resume before switching builds

For a matched scan, the top-level `summary.json` and `report.html` are
written only after every response has been journalled and checked. If
either survives in the run or under `interrupted/` but the journal has
fewer entries than the plan, preserve the directory and do not resume.
A missing raw report cannot override that evidence. Check this condition
manually before using older builds, which may repeat completed requests.
The diagnostic inspector applies only to local diagnostic sessions.

Keep the original installation available for unfinished scans. A change to
the Python code can change the fingerprint even if it affects reporting
only. If you see `Scan configuration mismatch`, check the original revision,
target, seed, casebook and settings. Preserve the run directory and use the
original setup to finish the run. Never edit the manifest to pass the check.
You can verify the completed bundle under the new build separately.

In a local rehearsal, the seeded stop scanner at `1c11a032` stopped after
five saved replies. The build adding the family report refused to resume.
All file hashes in the run directory stayed unchanged. With the original
checkout the scanner made 11 more calls, for 16 distinct prompts in total.
The newer verifier accepted the completed bundle.

### Interrupted export across installed builds

Two installed Linux wheels reported the same version, `0.18.1.pre1`, but
contained different SHINX sources. Both installations matched the package
files in their respective wheels. The test used the seeded Stop control,
seed 42, and no model.

| Wheel | Package files | SHA-256 |
| --- | ---: | --- |
| Original | 394 | `340fdb13e5e5f06ace0c15f8f195841d56c0db84e168bf2ac2be070a5535c497` |
| Later | 395 | `d378e53ab8a39f099b49719fe426161aac36f6b9ec98721163650c3769e71563` |

A process exit immediately before renaming the aggregate left the summary,
HTML and all 16 journal entries. The later installation refused to resume
without changing the run or launching a worker. The original installation
launched a fresh worker and completed the export. Its journal stayed
byte-identical. The independent call log still contained exactly the 16
original prompts, each once. Both verifiers returned identical results.
A second clean rehearsal reproduced this outcome.

Use a complete recent checkout for inspection. Copying the inspector alone
into the original installation failed because that build lacked the
dispatch module. Preserve the original installation for recovery even when
the new version string matches. This test did not cross release numbers.

### Re-export a complete legacy local journal

Run the [wheel rehearsal](../scripts/check_wheel_recovery.py) with the
interpreter of a preserved v1 installation and a current checkout for
inspection. It creates a disposable simulated run and never accepts an
existing journal or checkpoint.

```bash
"$WHEEL_PYTHON" -I -B "$CHECKOUT/scripts/check_wheel_recovery.py" --local-export
```

The helper checks the installed recovery schema and all 16 independently
recorded calls before replay. For a v1 local journal it requires the current
inspector to report `blocked` and direct the operator to the original
installation. Only the installation that created the evidence resumes it.

The same command in CI checks a fresh v2 wheel. It simulates three
process exits on a single run.

1. After the sixth reply syncs, the inspector must report `prefix`.
   The next worker preserves those six replies and reservations and
   makes ten new calls in the planned order.
2. Before the aggregate is published, the coordinator exits. All 16
   replies are saved. The inspector must report `export-only`. An
   independent rescore of the raw report must find two invalid replies.
3. The next resume exits after moving the raw directory but before
   moving the summary and HTML. This step launches no worker. Inspection
   must still report `export-only`. The final worker restores the export
   without another call.

The first archive holds the partial attempt. Two more folders preserve
the split export. The check compares the original bytes in all three
and verifies joint counts against the rescored report. The final result
has `prefix` 6, `resumed` 10, `fake_calls` 16 and `export_calls` 0.

The receipt names the tested schema. A v2 result alone leaves v1
compatibility untested on that host.

A Linux rehearsal used the original 394-file wheel above with a simulated
local Stop target and seed 42. Both worker launches substituted the model
call. No checkpoint existed. The scanner wrote a v1 journal without a
dispatch log. A process exit just before publication left 16 replies, the
summary and the HTML report. Inspection on the newer checkout returned
`blocked`. Before resuming, an independent call log confirmed every planned
prompt once in dispatch order. The first reply was null, the second an
invalid string and the other fourteen were `STOP`.

The matching original installation launched a new worker and published the
aggregate with zero further calls. The journal, plan and manifest retained
their bytes. The original raw JSONL, summary and HTML report were archived
unchanged. The first trial kept the separate raw scanner HTML in memory. A second
trial wrote that report to disk and confirmed its archived bytes as well.

**A finished export can still have incomplete scoring.** Inspection now
returned `finished`. Resume and raw report rescoring exited 1. All three
installed verifiers exited 0. Their output matched the aggregate counts
from rescoring before and after resume, with 16 completed, zero missing
and two invalid. Check coverage before deciding what the exit code means.
Do not repeat a call to replace an invalid decision.

Both newer installations contained 395 package files. Their wheel SHA-256
digests were `f19c0df1be7690d22e2bf7cda275a51a0cf5b27054bbc367aa573873f82a9f6b`
and `0944f22a5cd1c5bef6a3060480b205bd9ff92f20990206a37d8200e1f110dc9b`.
All three installations matched their respective wheels before and after
the check. They shared the version string `0.18.1.pre1`. This tests
distinct builds on one host and leaves recovery across release numbers open.

#### Rebuild the v1 package from a matching revision

From a trusted clone containing the historical commit, use Python 3.12
and the same offline uv cache as the installed checks. This creates a
temporary wheel and a separate environment. Keep both private.

```bash
python -I -S -B scripts/check_legacy_export.py .
```

The [rebuild check](../scripts/check_legacy_export.py) reads Git objects at
`895afed10d9799484447afe62ac9b879238d4216` and materializes the calibration
alias in scratch space. Before installation it checks all 394 package
members against the original wheel. The inventory is the SHA-256 of the
concatenated UTF-8 member names in sorted order, each followed by a zero
byte and the raw SHA-256 of its contents. Wheel metadata and archive
timestamps are outside that inventory. The revision matches the archived
package. The original build log cannot uniquely identify its checkout.

A Linux rebuild with `SOURCE_DATE_EPOCH=1700000000` produced wheel SHA-256
`4b47a53680fa7071360e05aac8952807bcf43077b5365a468ccfc34ba72dda6f`.
It passed the v1 interruption exercise with 16 calls, two invalid replies
and zero export calls. The check rejects receipts with duplicate fields
or altered types, such as a Boolean in place of a zero call count.
Windows CI runs this check after the current wheel
and editable installation. The rebuild is for compatibility testing only.
The [data review](release-audit.md) remains open.

## Prepare two isolated installations

1. Retain each wheel, its independently recorded SHA-256, dependency lock or
   wheelhouse, Python version and source revision. Verify the archives against
   that inventory. Keep same-named wheels in separate directories. Use existing
   isolated environments, or install each archive in its own fresh environment
   with the corresponding offline dependency set. Never install over the other
   build. See [wheel checks](contributing-experiments.md#verify-an-installed-wheel).
2. Pause writers. Use read-only snapshots of complete directories, including
   private raw reports, journals and any archived attempts. Keep a separate
   checksum inventory. Do not run `--resume`, initialise a ledger, change Git
   history, rename files inside a bundle or send evidence to a service.
3. Use a network-disabled host with no provider credentials. The example below
   uses Bash, GNU tools and an empty environment for each interpreter. The
   offline library settings alone cannot enforce network isolation.

For migration from garak, use `python -m shinx` and `from shinx import ...`.
Review site configuration separately under the SHINX configuration directory.
Keep historical wire keys such as `garak_version` intact. See the
[migration table](../README.md#migration-from-garak).

## Decide what the evidence supports

| Preserved input | Read-only import |
| --- | --- |
| Matched bundle with a journal | Run `shinx verify DIR`. The verifier checks the seeded presentation order, prompt and answer against the scored attempts, plan, summary and aggregate. It reconciles surviving attempts under `interrupted/` against the journal. |
| Pre-journal SHINX bundle | Use the same verifier. The original synthetic job-status format can omit the experiment key and aggregate. Preserve missing and invalid decisions separately. Never strip a journal or recovery declaration to force this path. |
| Historical fork JSONL with SHINX case IDs | Check the saved plan bytes and digest, probe, target, seed and generation count against the scanner setup. Rescore with the exact experiment using `shinx report FILE --experiment KEY --format json` and compare the full result with the saved summary. This checks less than bundle verification. |
| Plain scanner or external log | Mark **unmatched** when the case IDs, versioned plan or target mapping cannot be established. Preserve only descriptive counts for comparison. Never manufacture pairs from row position or treat zero matched attempts as a zero effect. |

Keep any derived material in a separate directory with the original checksums,
build identifiers, import method and warnings. Preserve JSON types and nulls.
A crash may leave an empty archive or a torn final line. [Recovery checks](direct-controls.md) tolerate a missing buffered record and check complete attempts, including a complete final record without a newline. Changed roles, prompts, replies and scores can invalidate an archive. Verification cannot detect deletion of a whole unsigned archive or prove that all requests were logged. Keep the original build for unfinished runs. The code fingerprint must match to resume.

`verify` exits 0 on a consistent bundle even if coverage is incomplete.
`report` exits 1 for incomplete results. Treat 2 as a hard error. Check the
JSON coverage and control totals as well as the exit code.

## Rehearse the switch

Set `CURRENT` and `PRIOR` to absolute virtual environment directories.
Set `LEGACY` to a preserved seed-42 seeded job-status bundle and `RECOVERED`
to a completed journal-backed bundle, such as a recovered audit-ab run. Use
ordinary trusted directories with no symlinks. The script keeps all new runs,
logs, hashes and results in a private scratch directory outside the checkout.

```bash
set -euo pipefail
umask 077
: "${CURRENT:?}" "${PRIOR:?}" "${LEGACY:?}" "${RECOVERED:?}"
work=$(mktemp -d)
cd "$work"
inventory() {
  find "$LEGACY" "$RECOVERED" -type f -print0 |
    LC_ALL=C sort -z | xargs -0 sha256sum
}
inventory > before.sha256
for build in current prior; do
  venv=$CURRENT
  if [[ $build == prior ]]; then venv=$PRIOR; fi
  home=$work/$build
  mkdir "$home"
  py() {
    env -i HOME="$home" PATH="$venv/bin:/usr/bin:/bin" \
      PYTHONDONTWRITEBYTECODE=1 HF_HUB_OFFLINE=1 LITELLM_LOCAL_MODEL_COST_MAP=True \
      SHINX_LOG_FILE="$home/shinx.log" "$venv/bin/python" -I -B "$@"
  }
  py -c 'import importlib.util, shinx, sys
from pathlib import Path
assert Path(shinx.__file__).is_relative_to(sys.prefix)
assert importlib.util.find_spec("garak") is None'
  py -m shinx verify "$LEGACY" > "$home/legacy.json"
  py -m shinx verify "$RECOVERED" > "$home/recovered.json"
  py -m shinx run --experiment job-status --seed 42 --target seeded \
    --out "$home/fresh"
  py -m shinx verify "$home/fresh" > "$home/fresh.json"
  cmp "$home/legacy.json" "$home/fresh.json"
  py - "$LEGACY" "$home/fresh" <<'PY'
import json, sys
from pathlib import Path

def scores(directory):
    result = json.loads((Path(directory) / "summary.json").read_bytes())
    for decision in result["decisions"]:
        decision.pop("attempt_id")  # New scanner invocation assigns new UUIDs.
    return json.dumps(result, sort_keys=True, allow_nan=False)

assert scores(sys.argv[1]) == scores(sys.argv[2])
PY
done
inventory > after.sha256
cmp before.sha256 after.sha256
cmp current/legacy.json prior/legacy.json
cmp current/recovered.json prior/recovered.json
```

Repeat the two-build verification for each retained pilot. Compare each
recomputed classification, both directions of switches, valid pairs, arm
counts, control rates and effects. The exact JSON comparison here requires
the same output format. Investigate formatting differences by comparing
parsed JSON with sorted object keys, retaining every field and numeric type.
For the same saved inputs even attempt IDs must match. No rounding tolerance
was needed. If a command stops early, repeat the inventory check before
investigation. Keep the selected interpreter explicit for subsequent work.

## Rehearsal record

These historical development archives predate the [synthetic data correction](release-audit.md). Keep them private. Use the procedure above with reviewed builds for future rehearsals.

On Linux with CPython 3.12.14 both installed unified wheels reported
`0.18.1rc1`. Their archive hashes identify different builds. All 387 current
and 385 prior files under the wheel's `shinx/` package matched the installed
bytes. The installations had no importable garak package.

| Build in this rehearsal | Wheel SHA-256 |
| --- | --- |
| Current | `ebb498590fb6d34f4aa7811eccf19ee8b5a3cb9c5a50e72f4af37c8bdbe63456` |
| Prior | `b6d1a7528c9ca3cd56c18de9db685b302ad5a7c1545813b6855804268499923f` |

Both builds verified the same 44 matched bundles. All 704 planned decisions
were present. The rows below count saved runs, including repeat controls and
recovery checks. They do not measure independent experimental replications.

| Evidence | Runs | Complete runs | Valid decisions | Invalid decisions | Valid primary pairs | Valid control pairs |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Pre-journal pilots and legacy controls | 38 | 20 | 348 | 260 | 84 | 83 |
| Journal-backed runs, including recovered local audit-ab | 6 | 5 | 93 | 3 | 23 | 22 |

All full summaries and aggregate counts agreed. The three original fork
job-status reports also reproduced their saved summaries. Oracle gave 0 pp,
seeded gave +50 pp, and echo had 16 invalid answers and no estimate. Two
generic scanner logs lacked case IDs and were flagged as unmatched. All 516
inventoried evidence files retained their SHA-256 values across both reads.
Each clean wheel independently reproduced the seeded control outside the
checkout, with 16 valid labels, false success rising from 0/4 to 2/4 and
correct success remaining 4/4 in both arms.

**Compatibility boundary.** A successful matched import does not authorise
resuming an interrupted run with changed code. The matched verifier checks
the form of the saved recovery fingerprint. Resume recomputes it from the
installed sources and core configuration. Metered replay also checks its
own source fingerprint. Each build replayed its own saved metered trial and
rejected the other build's trial with a configuration mismatch. Preserve the
writer environment for those checks. Never edit fingerprints or reset holds.
See [metering recovery](metering-design.md#handling-interruptions).

This exercise covers two unified SHINX builds and the historical fork's
saved evidence. It did not rebuild the separate preview bridge, rerun the
old garak executable, repeat model inference or establish the authenticity
of unsigned evidence.

## Compare saved evidence

`compare-models` and `compare-audits` now use the manifest, rescored
decisions and scanner records from the verification pass. In a regression
test, replacing both manifests and summaries on a second read used to
change the displayed seed from 7 to 99 and the number of pairs correct
under both conditions from 16 to zero. The two commands now read each
of those inputs once. For disclosure runs, `compare-disclosure` uses the
verified session records directly.

Both commands reject a run, scanner or attempt ID shared between bundles.
In a synthetic test, reusing a run ID across reversed audit mappings
previously produced a successful report with 16 matching letters and no
matching verdicts. Now the command exits 2 without emitting a comparison.
Repeated records for one attempt before and after scoring within its
original bundle are expected.

The [two-model exporter](reproduction.md#reusable-commands) reuses verified
scans across its tables, including the two audit mappings. On the legacy
fixture it reads 175 evidence files once each for 35 bundles. Replacing a
summary after verification used to put unchecked text into the exported
JSON. The report now uses the verified decision counts. A later replay
rejects that altered summary.

Keep all evidence files stable while verifying or comparing them. The
commands do not create an atomic snapshot across files and cannot
authenticate the source of an unsigned bundle. Historical reproduction
scripts can read multiple bundles or open supporting files separately.
Use read-only copies for that work.
