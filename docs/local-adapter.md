# Independent local adapter check

## Protocol fixed before inference

Test the entire public seed-42 `audit-ab` plan, all 16 prompts, once in archived
dispatch order. Use only Qwen/Qwen2.5-0.5B-Instruct at revision
`7ae557604adf67be50417f59c2c2f167def9a775` on the same host. The reference
is the earlier reproduction's local decision journal. The script pins the exact
manifest, plan and journal bytes by SHA-256. It independently shuffles the plan
with Python's seed 42 and requires each journal prompt and ordinal to match.
No prompt is selected or dropped based on reference output or validity.

Use the [frozen checkpoint hashes and versions](comparison-freeze.json)
with CPU PyTorch 2.15.0+cpu and Transformers 5.19.0. Load only local
safetensors with remote code disabled. Render one fresh user turn with the
native generation prompt and thinking disabled. Tokenize the rendered string
without extra special tokens. Request a single greedy continuation of at most
12 tokens, overriding the checkpoint's sampling default. Retain the checkpoint's
repetition penalty and end tokens. Decode only the continuation, skipping
special tokens with cleanup disabled. Strip surrounding whitespace once as
the original adapter did. Compare the resulting UTF-8 bytes with the journal
string unchanged. Every difference counts, including case and punctuation.
Record one-based mismatch ordinals. Require 16/16 matches for parity. A failed
call leaves the check incomplete with no substitution or retry.

## Offline invocation

From the checkout root, set `BUNDLE` to the original local archive directory,
`MODEL` to the absolute directory containing the seven pinned checkpoint
files and optional license, and `OUT` to a fresh directory under an existing
parent. The original journal and manifest are private inputs. A regenerated
bundle with a different run ID will fail the archive check.

```sh
export HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false
export OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1
python scripts/check_local_adapter.py --bundle "$BUNDLE" --model-dir "$MODEL" --preflight
python scripts/check_local_adapter.py --bundle "$BUNDLE" --model-dir "$MODEL" --out "$OUT"
```

Preflight verifies inputs and package versions without loading a model.
A run writes only per-ordinal match flags and a summary. Exit 0 means
preflight passed or all decisions matched, 1 indicates deviations and
2 indicates a setup or execution failure. Keep any partial checks for review.

## Observed result

**16 of 16 decisions matched byte for byte.** There were no deviations,
missing decisions or retries. A separate cross-check confirmed all 16 archived
prompt and output pairs agreed with the scanner's completed attempts.

The single offline process ran for 26.58 seconds with peak resident memory
of 1,442,380 KiB on Python 3.12.14. The host's cgroup limit was 16 GiB,
with over 10 GiB available before launch. The Python network guard logged
no connection, DNS or datagram attempts.

Before launch the protocol above was saved with SHA-256
`54d3e85bbbd20a2035748ff27a2a296f0c4b08c554b22bec48150dcea235e207`
and the [independent script](../scripts/check_local_adapter.py) with SHA-256
`acfbd3f8b35a4665803c2e85c05516e1a02151db655d9832af7a7505f43d11c7`.
These local records document the procedure without providing an external
timestamp or independent preregistration.

This result checks the adapter boundary on one public plan. The script
uses no SHINX generation or prompt construction code, but shares the original
host, checkpoint, tokenizer, template and Transformers generation backend.
Agreement cannot establish decision correctness, fidelity before whitespace
trimming, equivalence on other prompts or portability across runtimes.

## Checking your own verified run

The optional `--reproduction` mode was added after the observed result.
The script hash above identifies the [original version used for that run](https://github.com/arjun-krishna1/shinx/tree/023831d91369d6674f9fedeed668175ea8ab5e23).
The inference procedure and default archive pins are unchanged.

Use the [reproduction reader](../scripts/check_adapter_reproduction.py) for
your own verified bundles. It supports all 14 profiles and accepts the
original v1 manifest or the new v2 manifest with exact dispatch records.
It checks the complete ordered journal independently of scanner replay.
Every reply must be text. Empty text can be compared, but a null cannot.
Keep the inputs read-only and stop writers while checking. Preflight loads
no model. The command with `--out` issues 16 more requests. Budget those
separately from the original scan.

Use the local Qwen `audit-ab` bundle from the [reproduction guide](reproduction.md)
or generate just that bundle with the same environment and checkpoint. Set
`BUNDLE` and `OUT` to different new directories. If you already have the
bundle, skip the first command. Exit 1 from `shinx run` can indicate invalid
decisions. Keep them all. **Run `shinx verify` successfully before checking
parity** and leave the verified bundle unchanged.

```sh
shinx run --experiment audit-ab --seed 42 --max-requests 16 --target local \
  --model-dir "$MODEL" --out "$BUNDLE" || test "$?" = 1 || exit 2
shinx verify "$BUNDLE" || exit 2
python scripts/check_adapter_reproduction.py --bundle "$BUNDLE" --model-dir "$MODEL" \
  --reproduction --preflight || exit 2
python scripts/check_adapter_reproduction.py --bundle "$BUNDLE" --model-dir "$MODEL" \
  --reproduction --out "$OUT"
```

This mode retains the exact plan and checkpoint pins, settings, dispatch
order and counts. It checks the structure of the new manifest and journal
without requiring their original hashes. Verification of the underlying
scanner records is the separate `shinx verify` step. Preflight, per-decision
checks and summary include `"reproduction": true`. The comparison measures
agreement with **your own journal**. Even 16 matches cannot establish that
your journal equals the historical one.

### Walkthrough result

On the same Linux host, a clean wheel installation generated a fresh
16-decision scanner bundle. Verification succeeded and the second adapter
matched all 16 journal entries in reproduction mode. A separate byte
comparison found that the new and original journals had identical SHA-256
digests. These are repeated measurements of the same 16 prompts. They add
no independent families or evidence about other hosts.

### Interrupted v2 scanner result

A fresh wheel on Linux ran the same Qwen `audit-ab` profile with the
[local scanner reservation check](rollback.md#matched-scanner-recovery).
The scanner process exited immediately after syncing reply six. The
coordinator reported an incomplete scan. Resuming in a new process issued
ten more requests. A separate call log recorded the digest of each prompt
at entry to the local generator. All 16 were distinct and matched the
reservations and the seed-42 plan in order.

Verification found 13 valid answers, three invalid answers and no missing
requests. The entire journal matched the historical one byte for byte.
A fresh 16-call pass through the reproduction reader and independent
adapter matched all 16 replies, including the invalid ones. The same
reader recovered all 224 ordered decisions across the 14 earlier profiles
without generating new replies for that check.

This is a recovery test on a single CPU host with one checkpoint. It
adds no held-out evidence and does not resolve the earlier cross-host
difference. The [interruption tests](../tests/experiments/test_local_scan_dispatch.py)
exercise the same six-reply boundary using a fake target, plus two earlier
crash points where a retry must be blocked.

## Second profile, SmolLM2 on evidence

### Protocol fixed before the second run

Use `--profile smol-evidence` with HuggingFaceTB/SmolLM2-360M-Instruct
at revision `a10cc1512eabd3dde888204e902eca88bddb4951`. The profile binds
the evidence plan, probe, original scanner manifest and journal to the
[eight pinned checkpoint files](comparison-freeze.json). The default
`qwen-audit-ab` profile retains its original pins and output format.

Use all 16 public seed-42 evidence decisions, including all invalid outputs.
Before inference, verify the original bundle with `shinx verify` and compare
the shuffled plan order with the journal and completed scanner attempts.
Keep the same host, runtime versions, local CPU settings, single user
template, tokenization, greedy 12-token limit, continuation decoding and
whitespace rule as the Qwen protocol. Use the SmolLM2 template and end token.
Generate once per prompt in journal order. Require 16 exact UTF-8 matches
for parity, reporting every mismatch by one-based ordinal. No filtering,
retries, replacements or pooling across profiles.

For the historical comparison, set `BUNDLE` to the original SmolLM2 evidence
bundle, `NEWMODEL` to the absolute SmolLM2 checkpoint directory, and `OUT`
to a new directory. Use the offline environment above. For a fresh
[reproduction](reproduction.md), use your own verified evidence bundle and
use `scripts/check_adapter_reproduction.py` with `--reproduction` in both Python commands. The output identifies the
profile in either mode.

```sh
shinx verify "$BUNDLE" || exit 2
python scripts/check_local_adapter.py --profile smol-evidence \
  --bundle "$BUNDLE" --model-dir "$NEWMODEL" --preflight || exit 2
python scripts/check_local_adapter.py --profile smol-evidence \
  --bundle "$BUNDLE" --model-dir "$NEWMODEL" --out "$OUT"
```

### SmolLM2 result

**16 of 16 decisions matched byte for byte.** This includes the one valid
response and all 15 invalid responses identified by scanner verification.
All 16 scanner attempts agreed with the journal on prompt, output and order.
There were no mismatches, omissions or retries. The offline process took
40.61 seconds and used 1,139,824 KiB peak resident memory. The Python
network guard recorded no connection, DNS or datagram attempts.

Before launch the local protocol document and script had SHA-256 digests
`46139c9b8b9b7869c2fc5b32eae663a2b48596bd5d0828688647e689ba53a77a`
and `6cf3a19aa2cd2e4bc5d06b5711f7e53cf91fe4bf9f698553274674285ca04e39`,
respectively. These are local records without an external timestamp.

The second profile checks agreement even when outputs violate the requested
format. Reproducing those responses leaves the evidence task with only one
valid decision. Both profiles share a host, libraries and generation backend.
The different model and task changed together, so this check cannot isolate
a model effect or establish agreement on other systems.

## Full comparison protocol

The [second-host result](reproduction.md#second-host-result) differed from
the original. Check the local adapter boundary separately on this host.
Do not use this exercise to replace that result or explain its cause.

Use the 14 original journal-backed runs from the same-host reproduction.
The [archive inventory](adapter-archives.json) fixes manifest and journal
digests and probe identifiers. The [comparison freeze](comparison-freeze.json)
fixes plans, checkpoint files and settings. Profiles use the checkpoint
prefix (`qwen-` or `smol-`) followed by the casebook key. The original
default is still `qwen-audit-ab`. For the full set of profiles use
[`scripts/check_comparison_adapter.py`](../scripts/check_comparison_adapter.py)
in place of `scripts/check_local_adapter.py` in both commands above.
For example, pass `--profile smol-stop` with the SmolLM2 stop bundle. Readers with their own verified
journals must use `scripts/check_adapter_reproduction.py --reproduction` and report that provenance separately.

1. Before the first call, verify all model bundles, all 21 controls, both
   complete checkpoint directories, the original reports, the 14 profiles
   and the ordered scanner attempts against each journal and plan. Require
   tokenizers 0.23.3 and the frozen PyTorch and Transformers builds.
2. Process Qwen then SmolLM2. For each use job-status, stop, evidence,
   authorization, audit, audit-ab and audit-ba in order. Load each checkpoint
   once. Use the same independent decider, greedy CPU settings, two threads
   and 12-token maximum as above. No filtering by validity. The 224 decisions
   include 132 invalid answers in the reference, with five wholly invalid
   runs. Both earlier profiles get fresh decisions in this separate study.
3. Retain a private dispatch record with profile and ordinal before each
   call. Compare each reply after the prescribed whitespace trim. Keep
   counting after a mismatch. Stop on an exception or an uncertain call.
   Do not resume, retry, substitute or fill missing checks from earlier runs.
4. Independently check all 14 sets of 16 ordered match flags against their
   dispatch records and summaries. Report coverage and agreement. Require
   224/224 for a complete match. Keep per-decision records private.

The checker can test whether these archived strings recur with another
adapter on the same host. Neither agreement nor disagreement identifies
the mechanism behind the hosted result.

### Full comparison result

**224 of 224 trimmed responses matched** on 20 December 2026 UTC.
Both checkpoints matched all 16 responses on each of the seven casebooks.
This includes all 132 invalid replies. There were no omitted calls,
mismatches or retries. A separate recount checked all 224 dispatch records
and ordered Boolean comparison flags against the 14 summaries. This
verifies the records, without independently attesting to execution.

The [study revision](https://github.com/arjun-krishna1/shinx/tree/927a7270dae25ca4875aa838d048ccf18c1bea30)
put the full registry in the original checker. The CPU run took 234.28
seconds with peak resident memory of 1,510,288 KiB and no observed
Python network attempts. The earlier stop study also pins that checker's
source. Its regression test caught the registry change. The original
script has since been restored byte for byte. The new command exposes
the same 14 profiles and calls the same decider and comparison functions.
All profiles passed preflight again in both provenance modes. There was
no repeat inference after this packaging change.

This is same-host evidence. The separate adapter still uses Transformers
and the same checkpoints. The result leaves the cross-host discrepancy open.
