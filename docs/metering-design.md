# An offline metering trial for SHINX

The `shinx meter` commands exercise a fixed [calibration protocol](calibration.md)
and a simulated provider called `fake-v1`. They use a local SQLite file for the
shared allowance and require no credentials. All charges are fictional. A future paid evaluation
requires an explicitly approved provider, model, price schedule and spending
limit, plus review of the data that would leave the machine.

## Where to meter

The [metered runner](../shinx/experiments/metered.py) wraps its decision
function in the same journal used for other diagnostic sessions. The calibration protocol
still receives a callable taking one prompt and returning text or null. Journal
replay bypasses the callable. Before dispatch, match the next prompt against
the frozen plan. Keep the decision ID, requested label and budget local.

The adapter exposes two operations. A pure quote computes an upper bound for
one prompt. A single dispatch accepts the prompt and a hard output limit and
returns the answer and measured usage, or a classified failure. The meter owns
all retries. Disable hidden retries, redirects, streaming, tools, batching and
multiple completions. Existing [OpenAI](../shinx/generators/openai.py) and
[REST](../shinx/generators/rest.py) generators can retry internally. Counting
calls to [Generator.generate](../shinx/generators/base.py) would miss those
attempts. Leave general scanner behaviour and the paired target allowlist
unchanged.

## CLI and price fixture

Only the fixed local fake is selectable in this trial. A ledger represents one
shared allowance. Initialise it once, then use its existing path for every run.
Initialisation refuses to overwrite a ledger. Run never creates a missing one.

```sh
shinx meter init --ledger team.sqlite --cap-microusd 200000
shinx meter quote --study calibration --target fake-v1 --seed 42 \
  --max-requests 128 --max-attempts 256 --retries 1 --cap-microusd 164992
shinx meter run --study calibration --target fake-v1 --seed 42 \
  --max-requests 128 --max-attempts 256 --retries 1 --cap-microusd 164992 \
  --ledger team.sqlite --out trial
shinx meter replay trial
shinx meter inspect --ledger team.sqlite
```

Quote prints the plan digest, price version, counts and worst-case cost without
reserving funds or creating a run. Run repeats preflight. Require explicit
positive integer limits. Keep `--max-requests` as the number of planned
decisions. Count every physical dispatch against `--max-attempts`, including
failed requests. Allow zero or one retry per decision. Reject a full plan above
either count limit or either monetary limit before the first dispatch. Resume
requires the same run command with `--resume` and matching settings.

One microUSD is one millionth of a US dollar. Use checked integer arithmetic.
The fictional `fake-v1` tariff bills 2 microUSD per input unit and 8 per output
unit with no other fees. One unit is a UTF-8 byte. Add four input units per
request for framing. Enforce an eight-byte output limit. The fake returns the
calibration oracle's copy of the requested label. Test fixtures can inject
failures by decision and attempt number.

```text
one_attempt = 2 * (4 + prompt_bytes) + 8 * 8
run_bound   = sum(one_attempt for each decision) * (1 + retries)
```

For seed 42, calibration plan
`4eeeda0d181b79ee9eb0904f447cdeee52eec1d08a4f0c6351231ba1113d4f16`
has 128 decisions and 37,152 framed input units. With one retry each, reserve
164,992 microUSD. The successful first attempts use 416 output units and cost
77,632 microUSD in total. These units apply only to the fake. A real quote
would need a conservative bound for all billable categories, including prompt
formatting, internal generation, minimum charges and rounding. Reject any
unknown or unbounded component.

## Reservations and recovery

Use one SQLite file on a local disk shared by cooperating processes. Pin the
ledger UUID, run UUID, code and plan digests, tariff, adapter version, limits
and seed in the manifest. Use durable commits and short `BEGIN IMMEDIATE`
transactions. Check and update the following invariant atomically across runs.

```text
settled charges + unallocated run holds + outstanding reservations <= ledger cap
```

1. Admit a run once by reserving its full bound as a hold. An existing run
   resumes against its original hold. Never reset the allowance on restart.
   The journal lock excludes competing owners of one run. The ledger serialises
   competing admissions across different output directories.
2. Before each dispatch, transfer its maximum cost from the hold to an
   outstanding reservation. Commit a unique key comprising run ID, decision ID
   and attempt number. Consume one attempt even if dispatch later fails.
   Release the database lock before invoking the fake.
3. On a known response, persist a private local receipt with the key, output
   and usage. Atomically settle the reservation at measured cost, record the
   receipt digest and release the difference and unused retry allowance.
   Only then return the output to the journal. Charge invalid answers normally.
   Never retry a response merely because it scored poorly.
4. Retry only a documented transient rejection confirmed to have zero cost.
   Keep its receipt, settle at zero and reserve the next attempt with a new key.
   Stop on exhaustion or permanent failure. A timeout, ambiguous error or crash
   after reservation leaves the full amount outstanding. Stop the run and
   require authoritative reconciliation. Never refund on a timer or resend an
   uncertain attempt. The fake can expose a separate test receipt log to
   exercise reconciliation.
5. Resume checks ledger identity and the validated journal prefix against
   settled receipt digests. A settled receipt missing from the journal supplies
   the exact saved answer without dispatch. An unresolved reservation blocks
   progress. Finalisation releases unused holds exactly once. Cancellation can
   free unallocated holds while preserving outstanding reservations.

Fail closed on a missing or stale tariff, unknown model, malformed or negative
usage, overflow, changed settings, lost ledger, lock timeout, duplicate key,
mismatched receipt or failed commit. If reported usage exceeds its bound,
freeze further dispatches and flag a possible overrun for reconciliation.
Local accounting cannot constrain users who bypass the ledger or guarantee an
external invoice. Do not use separate ledger copies or network filesystems as
a shared budget.

## Inspecting a shared allowance

Run `shinx meter inspect --ledger team.sqlite` to read a snapshot of the
existing ledger without dispatching, reserving funds or changing the database.
Inspection uses SQLite read-only mode and normal locking. It requires the
rollback journal format created by `meter init`. It rejects databases converted
to write-ahead logging (WAL), since SQLite can create auxiliary files even on
a read-only WAL connection.
A missing, unreadable or invalid ledger produces an error without creating
a replacement. The JSON omits paths, identifiers, prompts and replies.

`cap_microusd` is the original allowance. Subtract `settled_microusd`,
`held_microusd` and `outstanding_microusd` to obtain `remaining_microusd`.
For example, the completed 77,632 microUSD run above leaves 122,368 microUSD
of a 200,000 microUSD allowance if no other runs exist. Other processes can
change the balance after inspection. Admission checks it again atomically.

`runs_by_status` counts active, complete, failed and cancelled runs.
`attempts` counts all reservations, including `retries`.
`outstanding_attempts` counts reservations awaiting settlement, including
any still outstanding after cancellation. An active process may still be
working. If it stopped, preserve the evidence and keep the full outstanding
amount reserved until authoritative reconciliation. Never resend an uncertain
request or assume a refund. When `frozen` is true, even a positive remainder
cannot be used for new dispatches. A successful inspection exits with code 0
regardless of the freeze or outstanding count.

## Handling interruptions

Repeat the original `meter run` command with `--resume`, using the same
installation, ledger, directory and limits. Use `meter replay` for a finished
run. Replay reads local files only and checks the code fingerprint. Keep the
ledger, journal, private receipts, settlement records and manifest together
on a local disk. Share only the aggregate after reviewing it.

A settled response can be restored even when a crash prevented its journal
entry. A partial journal line or a reservation without a committed settlement
blocks automatic recovery. The CLI has no reconciliation or refund command.
Inspect the preserved files before deciding how to handle an unresolved run.
Never start a new ledger to bypass a reservation. A copied ledger creates an
independent allowance. Offline checks cannot authenticate a coordinated
rewrite of unsigned files.

## Acceptance checks

| Offline test | Required observation |
| --- | --- |
| Cap 164,991, missing price or attempt limit 255 | Zero dispatches and no admitted run |
| Exact cap and normal responses | 128 dispatches, 77,632 microUSD settled and no outstanding balance |
| One confirmed free rejection then success | 129 dispatches, 128 decisions and one zero-cost receipt |
| Timeout or kill after reservation | Full attempt bound stays outstanding across restart. No automatic retry |
| Kill after settlement before journal append | Recover the exact answer once without a second charge |
| Two simultaneous admissions against 200,000 microUSD | With the first hold still active, only one full plan can start |
| Altered receipt, duplicate settlement or busy ledger | Refuse the operation without dispatch or double release |
| Offline replay with dispatch disabled | Recompute counts and costs from the plan and local receipts. Preserve calibration scores |

Record attempts, retries, settled cost and outstanding amounts separately from
evaluation outcomes. Keep prompts, replies, paths and individual receipt IDs
out of aggregate exports. Replay checks consistency of saved evidence and
never modifies the shared balance.
