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
python scripts/check_local_adapter.py --bundle "$BUNDLE" --model-dir "$MODEL" \
  --reproduction --preflight || exit 2
python scripts/check_local_adapter.py --bundle "$BUNDLE" --model-dir "$MODEL" \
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
