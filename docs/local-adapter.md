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
