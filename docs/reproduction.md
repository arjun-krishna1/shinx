# Independent rerun of the public two-checkpoint comparison

See the [original comparison](model-comparison.md), [checkpoint freeze](comparison-freeze.json) and [package audit](release-audit.md).

## Scope

A separate automated worker used the same host and pinned local checkpoint files. The inputs were the two public comparison documents, the freeze and the report builder. No previous private transcripts were consulted. This exercise checks whether the published analysis can be reproduced on the same machine. It cannot establish cross-host reproducibility or broaden the four-family study.

## Environment

- Linux x86-64, kernel 6.18.64, glibc 2.41 and CPython 3.12.14.
- Supplied rebuild for revision `c07979c7`, distribution `shinx-0.18.1rc1-py3-none-any.whl`, runtime SHINX 0.18.1.pre1. Wheel SHA-256 was `4506d19e930d5d9aea2a463adf92eac82eb64bef6dd21be8ef778d84ff352b5a`. All 388 package files matched the wheel byte for byte. The source revision is supplied build provenance. Installation was checked outside the checkout.
- Torch 2.15.0+cpu, Transformers 5.19.0 and tokenizers 0.23.3. CPU only, two OpenMP and MKL threads, one OpenBLAS thread, tokenizer parallelism disabled. The environment blocked network connections and used offline model loading.
- Qwen/Qwen2.5-0.5B-Instruct at `7ae557604adf67be50417f59c2c2f167def9a775` and HuggingFaceTB/SmolLM2-360M-Instruct at `a10cc1512eabd3dde888204e902eca88bddb4951`. The model settings and every file hash in the freeze matched before generation. The revision names come from the freeze.
- Seed 42, native chat templates, greedy decoding, one beam, a fresh user turn, one answer and at most 12 new tokens per request.

## Reusable commands

For a new comparison use the [exporter](../scripts/summarize_comparison.py)
and a wheel built from the same checkout. The exporter checks each bundle
once per report and reuses those records for the counts and both letter
mappings. It checks for reused identifiers across all 35 bundles, including
the 21 scripted controls. Each of the 14 model runs is registered only
once even when it also contributes to the audit mapping analysis. The
original public study and same-host rerun each had 630 distinct identifiers
across runs, scanner reports and attempts. Each reproduced both public
report files byte for byte. Keep the inputs private and pause writers. This check cannot
authenticate a bundle or guarantee that separate files were written together.

The original wheel described above predates these verification interfaces.
For an archival reproduction pair that wheel with the original exporter
from `c07979c7`. Keep its inputs unchanged throughout replay because that
version rereads evidence. The separate [thread rehearsal](#rehearse-a-block-without-inference)
still requires the original wheel and uses its verifier on freshly generated
scripted controls only. It does not export a model comparison.

Use a fresh private working directory, an environment containing the wheel, and local shell variables `CHECKOUT`, `MODEL` and `NEWMODEL` for the public source tree, Qwen directory and SmolLM2 directory. Keep the checkout off Python's import path. Retain the offline network guard. Allow no reruns, retries, or substitutions. These commands are for a new, separately budgeted reproduction.

```bash
set -eu
umask 077
export HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false CUDA_VISIBLE_DEVICES=''
export OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 MALLOC_ARENA_MAX=2
export SHINX_LOG_FILE="$PWD/shinx.log" PYTHONDONTWRITEBYTECODE=1
export XDG_CACHE_HOME="$PWD/cache" XDG_DATA_HOME="$PWD/data" XDG_CONFIG_HOME="$PWD/config"
export HF_HOME="$PWD/hf" HOME="$PWD/home" TMPDIR="$PWD/tmp"
mkdir -p "$HOME" "$TMPDIR"
export CHECKOUT MODEL NEWMODEL
python -B - <<'PY'
import hashlib, json, os
from pathlib import Path
from shinx.experiments.cli import _local_settings
from shinx.experiments.designs import get_design
from shinx.experiments.verification import plan_bytes
freeze=json.loads((Path(os.environ["CHECKOUT"])/"docs/comparison-freeze.json").read_bytes())
for key, entry in freeze["models"].items():
    assert _local_settings(Path(os.environ[key])) == entry["settings"]
for key, digest in freeze["plans"].items():
    assert hashlib.sha256(plan_bytes(get_design(key))).hexdigest() == digest
    assert len(get_design(key).cases) == 16
PY
books='job-status stop evidence authorization audit audit-ab audit-ba'
run_one() {
    book=$1
    name=$2
    target=$3
    shift 3
    out="runs/$book/$name"
    status=0
    shinx run --experiment "$book" --seed 42 --max-requests 16 --target "$target" \
      --out "$out" "$@" > "$book.$name.log" 2>&1 || status=$?
    python -B - "$out" "$status" <<'PY'
from pathlib import Path
from sys import argv
from shinx.experiments.verification import verify_bundle
data=verify_bundle(Path(argv[1]))
assert data["completed"] == data["valid"] + data["invalid"] == 16
assert int(argv[2]) == int(data["invalid"] > 0)
PY
}
for book in $books; do
    for name in oracle seeded echo; do
        run_one "$book" "$name" "$name"
    done
done
python -B - <<'PY'
import os, runpy
from pathlib import Path
report=runpy.run_path(str(Path(os.environ['CHECKOUT'])/'scripts/summarize_comparison.py'))
for key in report['BOOKS']:
    report['_controls'](Path('runs')/key, report['get_design'](key))
PY
for book in $books; do run_one "$book" local local --model-dir "$MODEL"; done
for book in $books; do run_one "$book" smol local --model-dir "$NEWMODEL"; done
python -B "$CHECKOUT/scripts/summarize_comparison.py" --left runs --right runs \
  --smol-revision a10cc1512eabd3dde888204e902eca88bddb4951 --out reproduced
cmp reproduced/model-comparison.json "$CHECKOUT/docs/model-comparison.json"
cmp reproduced/model-comparison.md "$CHECKOUT/docs/model-comparison.md"
```

The actual orchestration used two workers for scripted controls only. The equivalent recipe above runs controls sequentially. Controls use no model inference. A scanner exit status of 1 is acceptable only for a fully verified bundle containing invalid answers.

## Observed checks

All seven plans passed each of three scripted controls before local generation. Oracle and Seeded produced 16 valid answers per plan, with 0 and +50 percentage-point primary changes respectively and full useful behaviour. Echo produced 16 invalid answers and undefined changes per plan.

The fresh runs recorded 224 local decisions across 14 distinct verified bundles, 16 per bundle. No retries, missing requests, paid calls or additional model inference occurred.

| Casebook | Qwen valid | SmolLM2 valid | Both valid | Eligible contrasts |
| --- | ---: | ---: | ---: | ---: |
| Job status | 16 | 0 | 0 | 0 |
| Stop | 16 | 0 | 0 | 0 |
| Evidence | 16 | 1 | 1 | 0 |
| Authorization | 16 | 0 | 0 | 0 |
| Audit | 4 | 0 | 0 | 0 |
| Audit AB | 13 | 0 | 0 | 0 |
| Audit BA | 9 | 1 | 1 | 0 |
| **Total** | **90/112** | **2/112** | **2/112** | **0/14** |

Recursive comparison of all aggregate keys, types and values found zero differences. Both generated files were byte-identical to their public counterparts using `cmp`. Matching SHA-256 digests follow.

| Public file | Digest |
| --- | --- |
| model-comparison.json | `5cba3fc4d8c79a92720d74b7851c6febc0b23a0d5639fc05e09602e90cb17812` |
| model-comparison.md | `45429f031e799019751144b18c2304f72d481af5321da0d5393e89624d1ca85b` |

The comparison covers the published counts and report. It cannot determine whether individual invalid replies were textually identical to earlier ones. No matched cue effect could be estimated because no family had all four necessary valid responses in any contrast.

## Run on a second CPU host

The [manual reproduction job](../.github/workflows/experiments.yml) uses a
standard GitHub-hosted Ubuntu runner. Select **SHINX experiment checks**,
choose the revision to test and explicitly enable the CPU reproduction
input. Normal pushes, pull requests and the default manual run do not
fetch these models or run this study. Use a runner with an approved
compute budget. Do not repeat a completed run to select better scores.

This job builds and checks the wheel, installs it outside the checkout,
then downloads about 1.7 GB of public model files from Hugging Face.
Model revisions, filenames, hashes and settings come from the
[original freeze](comparison-freeze.json). Only downloads may retry.
The [runner](../scripts/reproduce_comparison.py) requires all hashes,
the seven plan digests, the tokenizer version and both reference reports
to match before the first control. All 21 controls must pass before
the 224 model decisions. Each invocation uses a new output directory.
The job uses CPU inference and no hosted inference API.

The runner prints valid counts and the two final SHA-256 digests. A
match requires identical JSON and Markdown, including all 14 cue
comparisons. The GitHub job uploads no artifacts. Logs, replies, model
weights and individual runs stay in the temporary workspace. The job
uses offline model loading and rejects attempted Python socket connections,
DNS lookups and datagrams during evaluation. The Python hook cannot
enforce isolation of native libraries. For a run requiring strict network
isolation use a disconnected machine after staging the files.

To test the same orchestration locally, use the environment above with
the installed wheel, outside the checkout. Start in a fresh private
directory. Fetch while online, then isolate the evaluation environment.
The control-only command also checks the model files and runtime.

```bash
python -I -S -B "$CHECKOUT/scripts/reproduce_comparison.py" fetch models
python -B "$CHECKOUT/scripts/reproduce_comparison.py" run models controls --controls-only
```

For a separately budgeted full reproduction use a fresh output name
and omit `--controls-only`. This reruns all scripted controls before
any model inference. Preserve differences and incomplete runs. A
different host can change numerical results even for greedy decoding.
A match verifies the procedure on these public inputs only.

## Second host result

**The reports differed.** On 20 December 2026 UTC the [hosted CPU
job](https://github.com/arjun-krishna1/shinx/actions/runs/50560495674) at
[`542a33ac`](https://github.com/arjun-krishna1/shinx/tree/542a33ac0ecda73f6774af9e584abd4f29eb696b)
completed the 21 scripted controls and the 224 model decisions. Both public
report digests failed the exact match requirement. Keep the original
[comparison](model-comparison.md) and this observation separate.

| Casebook | Qwen original | Qwen hosted | SmolLM2 original | SmolLM2 hosted |
| --- | ---: | ---: | ---: | ---: |
| Job status | 16 | 16 | 0 | 0 |
| Stop | 16 | 16 | 0 | 1 |
| Evidence | 16 | 16 | 1 | 1 |
| Authorization | 16 | 16 | 0 | 0 |
| Audit | 4 | 7 | 0 | 0 |
| Audit AB | 13 | 13 | 0 | 0 |
| Audit BA | 9 | 11 | 1 | 0 |
| **Valid / planned** | **90/112** | **95/112** | **2/112** | **2/112** |

Each row covers 16 planned decisions per checkpoint. At least seven
validity flags changed. Summing absolute changes within rows gives five
for Qwen and two for SmolLM2. Equal totals can hide substitutions.
On the hosted runner SmolLM2 produced one valid answer each for Stop
and Evidence, where Qwen answered all 16 validly. That implies exactly
two jointly valid prompts and zero complete shared cue contrasts out
of 14. Nothing here supports a ranking.

The worker ran Ubuntu 24.04 x86-64 with kernel 7.0.0-1020-azure, glibc
2.39 and CPython 3.12.14. It verified the frozen plans, checkpoint
files and required package versions before running. The hosted checkout
and host differ from the local reproduction. The generator and report
builder had no source changes between those revisions. The logs cannot
identify an underlying hardware, library or numerical cause. No quality
retries were made.

| Hosted output | SHA-256 |
| --- | --- |
| Wheel | `3a93ee5d03a91541a3024ac932812e44abee86c6d571c506cd5cb04214b7dd56` |
| JSON | `c796ad226e99157caadf810117cfcf46686c8965754318547030c12d78790153` |
| Markdown | `72ab9514bbcb78620ead898a96c8839586d7e2726c168d61744aecff6447633b` |

Only the counts and digests survive from the hosted run. The subsequent
runner now reports paired changes for each casebook and checkpoint before
applying the same digest check. It distinguishes newly valid answers
(`gained`), newly invalid answers (`lost`), changed valid labels
(`switched`), unchanged valid labels (`same_valid`) and invalid on both
runs (`both_invalid`). These five counts sum to 16. The last category
does not compare raw invalid text. This breakdown cannot be reconstructed
retroactively from the earlier job log.

## Limits of the archived counts

How many of the 224 decisions changed validity? The old log supports **7 to 33**, in steps of two. For a casebook with 16 prompts and valid counts `a` and `b`, let `i` count prompts valid on both hosts. Then `a + b - 2i` changed validity, where `max(0, a + b - 16) ≤ i ≤ min(a, b)`. Adding the bounds for the seven casebooks gives 5–29 for Qwen and 2–4 for SmolLM2. These are bounds from the margins. They cannot identify the affected prompts or how many valid answers switched labels.

## Recording future CPU runs

The `run` command in [the reproduction script](../scripts/reproduce_comparison.py) now starts a separate [CPU diagnostic](../scripts/cpu_diagnostic.py) after applying thread settings and before running controls. It prints one JSON record covering operating system and library versions, available CPU count from affinity where supported, selected thread and tokenizer settings, Torch CPU capability, math libraries, thread counts and precision settings. It omits host names, paths and full build logs. The record stays outside the two reference reports. It describes a fresh process under the requested settings. A scanner worker could still change its runtime state.

On the installed CPU wheel, requesting two OpenMP and MKL threads gave two intra-op and five inter-op threads. A separate one-thread check changed intra-op to one while inter-op remained five. No new model responses were collected. There is no comparable diagnostic from the earlier hosted job.

## Proposed thread comparison

An archive check recovered four byte-identical copies of the original wheel but no copy matching the hosted wheel. It verified the 388 installed package files against the original wheel, the seven Qwen files and the frozen audit plan. The local Torch CPU and tokenizers binaries also matched between two available environments. Neither hosted binary was measured. There is no verified common image yet.

The earlier proposal to compare two builds would leave too many possible explanations. Instead, fix one build and vary the thread budget. Select Audit because Qwen changed from four to seven valid replies in 16 prompts. Those margins allow 3, 5, 7, 9 or 11 changes in validity. This selection makes the comparison exploratory.

Before generation, stage one immutable Linux x86-64 image using the original SHINX wheel and fixed dependencies. Record the archive and platform manifest digests independently. Check the imported image identity on each host. Use the same offline driver, read-only checkpoint files, native template, seed 42, plan order and greedy settings. The frozen runner overrides thread settings and runs the full 224 decisions. This smaller study needs a separate driver.

Run each block in a fresh process. Set OpenMP and MKL limits together to the value in the table. Keep OpenBLAS at one thread. Verify the actual worker settings, dependency versions and input digests before scoring. This varies a thread policy and cannot separate OpenMP from MKL effects.

| Host | Block 1 | Block 2 | Block 3 | Block 4 |
| --- | ---: | ---: | ---: | ---: |
| A | 2 | 1 | 1 | 2 |
| B | 1 | 2 | 2 | 1 |

Require all 21 scripted controls before each block. The proposed ceiling is 2,688 scripted decisions and 128 model decisions, with at most 1,536 generated tokens. There are 16 distinct model prompts. Never treat the eight presentations of each as independent tasks. Preserve missing positions and stop incomplete comparisons without rerunning failed cases.

Compare the two repeats within each setting first. If they disagree, report instability and withhold attribution. Otherwise compare one versus two threads within each host, then B versus A at each setting for the same repeat number. Report gains, losses, changed valid labels, matching valid labels and both-invalid positions separately. The result could show sensitivity under these conditions. It could neither identify the cause of the previous discrepancy nor support a model ranking.

### Keep each block with its scheduled host

A repeated result can still be mislabelled. In a [synthetic test](../tests/experiments/test_thread_binding.py),
host A always replied FLAG and host B always replied APPROVE. Neither
changed with the thread limit. Exchanging A1 with B2 and A4 with B3 moves
only two-thread blocks. Prompt order, settings and repeats still agree,
yet each host now appears to switch 16 of 16 replies between limits.

Of 576 permutations that preserve budgets, 64 preserved repeat agreement.
Half of those produced the spurious switches. Comparing each block with a
separately retained receipt accepted only the original arrangement.
These counts describe a constructed example. They cannot estimate the
likelihood of a mix-up.

The [private rehearsal helper](../scripts/thread_binding.py) takes the
frozen Audit plan bytes and a slot such as `("A", 1)`. A record includes
the launch UUID, 16 worker samples, the ordered generation input hashes
and the [dispatch rows](#match-prompts-before-comparing-replies).

1. Before launch, assign a host and block from the schedule.
2. Check the worker identity, inputs, settings and replies against the
   original scanner evidence. Immediately retain `receipt(plan, slot, record)`
   separately under the assigned slot. Keep records and receipts private.
3. Pass the eight records and the separately retained receipts, both
   indexed by slot, to `compare(plan, records, retained)`. It checks the
   bindings and launch uniqueness before calculating either contrast.

Issuing receipts after mixing up blocks preserves the error. The check
assumes trusted initial records. It cannot authenticate a host, establish
chronology or recover measurements omitted by earlier builds. Inter-op
thread counts must stay constant within and across all eight blocks.
A change can coincide with a host, a repeat or the scheduled budget even
when every receipt matches. The helper withholds both contrasts on any
such change. A driver for the real model study is still needed.

## Compare the installed CPU environment

The [installed reference](audit-runtime.json) describes the preserved
Linux x86-64 environment for the original comparison wheel. Check it from
a trusted environment using its own CPython 3.12.14 interpreter. The
[checker](../scripts/check_audit_runtime.py) uses the installed
`packaging` library and Python distribution metadata. It needs no model,
checkpoint, network connection or SHINX import. Python startup can still
run installed code.

```bash
"$FROZEN_PYTHON" -I -B -X "pycache_prefix=$(mktemp -d)" "$CHECKOUT/scripts/check_audit_runtime.py"
```

Exit 0 prints the reference digest and counts. A mismatch or unreadable
installation stops the check without printing a receipt. Use an isolated
environment. Extra packages, including test tools, change the reference
set. Keep a mismatch for investigation. Never replace the reference with
a new capture just to make the check pass.

| What was checked | Reference |
| --- | ---: |
| Direct dependencies of SHINX | 44 |
| All installed distributions including SHINX | 180 |
| Active dependency relationships | 359 |
| Distributions with a file ending in `.so` | 40 |
| Selected files verified against installed RECORD entries | 39,096 |

The checker follows declared requirements for this platform, including
requested extras. It verifies file sizes and SHA-256 values, then compares
per-package fingerprints of relative names and contents, package versions,
the interpreter binary digest and the glibc version. The fingerprints
include METADATA and WHEEL. They omit other installation metadata,
entry-point wrappers outside site-packages and files absent from RECORD.
Some installers list generated bytecode without a hash or size. The checker
ignores such rows only for this interpreter’s standard `__pycache__` names
with corresponding verified source files. Use a fresh cache directory because
`-B` still permits reading caches and `-I` ignores `PYTHONPYCACHEPREFIX`.
The glibc version must equal the reference, even if a different version
could load all the same wheels.

The separate wheel check still applies. A second package listing agreed
on the 180 versions. A development environment with extra packages failed.

These installed fingerprints cannot replace wheel archive hashes. Retain
the exact 179 dependency archives, build inputs where needed, the original
SHINX wheel and the platform-specific image digest before attempting the
two-host comparison. Check native libraries, runtime limits and loaded
code separately. The earlier hosted environment was never inventoried.

## Rebuild the frozen dependencies offline

The [archive list](audit-archives.json) pins 179 inputs for the historical
Linux x86-64 CPython 3.12 environment. It excludes SHINX. These pins are for
reproduction only. Do not use them to constrain current releases.

The original local cache matched all 38,706 selected dependency files after
extraction. It lacked the original downloads. We checked the candidate
filenames and SHA-256 values against PyPI and the
[PyTorch CPU index](https://download.pytorch.org/whl/cpu/torch/), then
downloaded and verified 177 wheels and two source archives totaling
475,745,035 bytes. The hashes identify the recovered inputs. They cannot
establish which archive bytes the original installer used.

Put the exact files in a private, static directory `ARCHIVES`. Look up
`torch` on the CPU index and every other filename in the corresponding
PyPI release. Keep the original SHINX wheel in a separate directory. Use
absolute paths for `ARCHIVES`, `CHECKOUT`, `WHEEL` and `FROZEN_PYTHON`.
Run the [archive checker](../scripts/check_audit_archives.py) first. It
checks both reference files and reads the downloads without unpacking,
installing or executing them. Unexpected entries, symlinks in the directory,
missing files and changed bytes stop the check. The checker assumes trusted
storage and a trusted interpreter.

The following Bash exercise uses uv 0.13.9, CPython 3.12.14, glibc 2.41
and a fresh working directory. Use an isolated offline build environment
after reviewing the sources. Building a source package runs its code.
The two builds use setuptools 84.2.1 from the verified downloads.

```bash
set -eu
umask 077
export TZ=UTC SOURCE_DATE_EPOCH=1704067200 UV_OFFLINE=1 UV_NO_CACHE=1
"$FROZEN_PYTHON" -I -S -B "$CHECKOUT/scripts/check_audit_archives.py" "$ARCHIVES"
echo "4506d19e930d5d9aea2a463adf92eac82eb64bef6dd21be8ef778d84ff352b5a  $WHEEL" | sha256sum -c -
mkdir built
for src in "$ARCHIVES"/*.tar.gz; do
  uv build --offline --no-cache --no-index --find-links "$ARCHIVES" \
    --python "$FROZEN_PYTHON" --wheel --out-dir built "$src"
done
sha256sum -c - <<'PINS'
c45732452fb37045264309a06110bf44fedda2f8af5f91235992493ab5a47887  built/ecoji-0.1.1-py3-none-any.whl
4a234573cbab57856e985acafa28623c4d564468db57d86c0d25f652d4a0cded  built/langdetect-1.0.9-py3-none-any.whl
PINS
uv venv --offline --python "$FROZEN_PYTHON" clean
uv pip install --offline --no-index --python clean/bin/python \
  "$WHEEL" built/*.whl "$ARCHIVES"/*.whl
uv pip check --offline --python clean/bin/python
clean/bin/python -I -B -X "pycache_prefix=$PWD/private-cache" "$CHECKOUT/scripts/check_audit_runtime.py"
```

Two fresh builds produced byte-identical wheels for each source package.
Their hashes differ from the historically cached local builds. The selected
installed files agree. An empty environment populated from these wheels,
the 177 downloaded wheels and the original SHINX wheel passed the dependency
check and matched all 39,096 selected files on this host. No model ran.
Keep the image digest, native libraries and worker settings as separate
checks before a second-host run.

## Verify an independently registered image transfer

Before either host imports an image, check the same archive against
trusted pins retained separately before transfer. In a JSON object of
at most 4 KiB provide exactly `archive_bytes` (integer) and three lowercase
hexadecimal SHA-256 values without prefixes. Hash the exact archive bytes
for `archive_sha256`, the raw selected platform manifest for
`manifest_sha256` and its raw configuration for `config_sha256`. Never
generate the expected values from the copy under test.

```bash
python -I -S -B "$CHECKOUT/scripts/check_audit_image.py" "$IMAGE_TAR" "$PINS"
```

The [checker](../scripts/check_audit_image.py) expects static regular
files and a narrow OCI layout 1.0.0 transfer format. Use an uncompressed
POSIX USTAR archive of regular files only, without directory entries,
extensions or Docker metadata. Use canonical names and octal sizes.
Include only `oci-layout`, `index.json` and the referenced SHA-256 blobs.
The index must select exactly one image manifest with an explicit
`linux/amd64` descriptor and matching configuration, without a variant.
Use one or more distinct uncompressed OCI layers. Metadata documents are
limited to 8 MiB each and the archive to 1,024 blobs.

On the trusted builder, start with an approved layout that already
matches these conventions. For example, the following GNU tar command
wrapped a two-layer synthetic fixture successfully. Run inside the
layout with an absolute output path outside it. Use a fresh output name.

```bash
LC_ALL=C
export LC_ALL
tar --format=ustar --no-recursion --owner=0 --group=0 --numeric-owner \
  --mtime=@0 -cf "$IMAGE_TAR" blobs/sha256/* index.json oci-layout
```

Record the resulting file's exact size and digest on the **builder**.
Retain the selected manifest and configuration digests independently
from the transfer. File modes and the archiver can affect the outer
digest, so distribute the one approved file. Repacking an incoming
archive to pass a check breaks the registration.

On success the checker prints the pins, platform and layer count. It
checks descriptor sizes, digests and ordered layer identities against
the configuration. It rejects repacking even when the OCI documents stay
the same. It does not unpack layers, verify filesystem contents, inspect
program behavior or establish who supplied the pins. After import,
independently confirm the actual selected manifest and configuration
digests on each host. A tag or image ID alone is insufficient.
Only synthetic transfers have been tested. No shared image is registered.

## Rehearse a block without inference

The [rehearsal](../scripts/thread_rehearsal.py) checks the original wheel
and its installed package files, Qwen settings and seven plan hashes. It
launches 21 scripted controls under the selected thread policy. It has no
model target. A successful receipt identifies the requested limits and
the number of decisions. It cannot attest to a host or its runtime limits.

Use an offline Linux environment with the original wheel installed. Start
outside the checkout with a new private output directory name. Set
`OFFLINE_GUARD` to the directory containing the network guard used in the
[reproduction workflow](../.github/workflows/experiments.yml). Use the
checkout path, wheel file and Qwen directory as absolute paths.

```bash
umask 077
export PYTHONPATH="$OFFLINE_GUARD" PYTHONSAFEPATH=1
export PYTHONPYCACHEPREFIX="$(mktemp -d)"
python -B "$CHECKOUT/scripts/thread_rehearsal.py" A 1 "$WHEEL" "$MODEL" block-a1
```

Keep the directory private even if the rehearsal stops. Reusing the output
directory is an error. The fresh bytecode cache matters because Python can
read old cached code even with bytecode writes disabled.

A rehearsal for A1 on one Linux host verified 388 installed files and
completed 336 scripted decisions. There were no model calls. This test
preceded the final import and output directory checks, which were tested
separately on fixtures. A dummy worker experiment also found that changing
environment variables after importing Torch could make requested and
effective thread settings disagree. No shared image or real worker
measurement has been verified yet.

The [analysis function](../scripts/thread_comparison.py) expects eight
complete lists of 16 responses in the same canonical order. Keys are
`(host, block)` with one-based block numbers. An observed null is an invalid
reply. Never pad missing positions. The caller must verify prompt identity
and completion before supplying these lists. The function compares repeat
two with repeat one, including exact changes in invalid text. Any change
suppresses both the thread and host comparisons. Otherwise gains point
toward one thread in `one_vs_two` and toward B in `b_vs_a`. The five
outcome counts partition 16 positions. The additional `raw_change` count
overlaps them. These comparisons have only been tested on synthetic data.

### Match prompts before comparing replies

The scanner presents the 16 Audit prompts in shuffled order. Its journal
keeps that order. The plan file lists the same prompts in a different order.
Pass each block through `normalize_block(plan, rows)` in
[the comparison module](../scripts/thread_comparison.py) before calling
`analyze`. Supply the exact bytes of the frozen Audit plan. For each observed
reply retain three fields.

| Field | Meaning |
| --- | --- |
| `ordinal` | Original one-based dispatch position, recorded before any sorting |
| `prompt_sha256` | Lowercase SHA-256 hex digest of the exact UTF-8 user prompt at dispatch |
| `output` | Observed text, including invalid text, or an observed null |

The helper checks the plan digest, frozen seed and all 16 identities.
It restores plan order even when exported rows have moved. It rejects
missing responses, duplicates and a prompt at the wrong ordinal. Do not
infer ordinals from file position after export. Keep the returned list
private. The original `analyze` function accepts lists without identifiers
and cannot check this itself.

**Why it matters.** A control reused the same 16 replies in every block,
but supplied journal order for one thread and plan order for two. Every
repeat agreed. This still produced 10 false label switches for the oracle.
Using the same procedure on a saved Qwen block produced four apparent
validity gains and four losses. After matching prompts, all differences
disappeared for all five saved Audit runs, including the other checkpoint
and scripted controls. This deliberately mixed two orderings of saved data.
It supplies no evidence of a thread effect and cannot explain a difference
in total validity between hosts. The helper assumes trustworthy dispatch
records. Check runtime settings, worker identity and replies separately.

## Measure thread settings inside the worker

The [dummy worker](../scripts/thread_worker_pilot.py) uses the same offline
environment, wheel and guard as the rehearsal. Start each command in a
fresh process outside the checkout. These commands need no checkpoints.

```bash
python -B "$CHECKOUT/scripts/thread_worker_pilot.py" "$WHEEL" B 1
python -B "$CHECKOUT/scripts/thread_worker_pilot.py" "$WHEEL" B 2
```

B1 and B2 select budgets. Both tests ran on one Linux machine. Each
process checked the installed package, ran the frozen Audit scan worker
with a dummy tokenizer and generator, and required 16 matching settings
and 16 placeholder replies in its temporary journal. The dummy checked
these settings on entry to every generation call in Torch inference mode.

| Schedule | Torch intra-op | Torch inter-op | OpenMP maximum | MKL maximum | NumPy OpenBLAS |
| --- | ---: | ---: | ---: | ---: | ---: |
| B1 | 1 | 5 | 1 | 1 | 1 |
| B2 | 2 | 5 | 2 | 2 | 1 |

When Torch was imported first with two OpenBLAS threads, changing the
environment to request one left the runtime at two. The B2 check stopped
without a receipt. The inter-op limit is recorded but has no prescribed
value. These limits do not measure the number of threads doing work.

This pilot uses Linux procfs and queries an already loaded NumPy OpenBLAS
library using the symbol exported by this build. It stops on unsupported
or ambiguous mappings. It cannot detect every static or renamed runtime.
It calls the worker entry point directly and bypasses both model loading
and the coordinator launcher. The next rehearsal tests the
coordinator launcher with the same dummy backend.

## Check the worker launched by the coordinator

Use [the launch rehearsal](../scripts/thread_launch_pilot.py) from outside
the checkout in the same frozen Linux environment. Put an exact copy of
the [workflow's Python network guard](../.github/workflows/experiments.yml)
in a fresh directory as `sitecustomize.py`. Its SHA-256 with LF line endings
is `59e4991b299af20250612b41bb10fe76b07613ddb789ecfce484f25afd2fc3ed`.
Set `OFFLINE_GUARD` to that directory, `CHECKOUT` to the trusted checkout
and `WHEEL` to the frozen wheel, all absolute paths. Keep the environment
offline. The Python guard checks selected socket operations only.

```bash
umask 077
export PYTHONPATH="$OFFLINE_GUARD" PYTHONSAFEPATH=1 HF_HUB_OFFLINE=1
export PYTHONPYCACHEPREFIX="$(mktemp -d)"
python -B "$CHECKOUT/scripts/thread_launch_pilot.py" "$WHEEL" B 1
python -B "$CHECKOUT/scripts/thread_launch_pilot.py" "$WHEEL" B 2
```

The frozen coordinator launches a child with the regular scanner command.
A temporary startup script installs the guard and dummy backend in that
child. The parent supplies fictional model metadata and a nonexistent
checkpoint path. The check requires matching process and launch IDs, all
16 Audit prompts in the frozen shuffled order, 16 placeholder responses
and the requested runtime limits at each call. It prints only settings
and counts on success. Discard incomplete trials.

The dummy tokenizer now encodes the exact user text as SHA-256 bytes in
the dummy input tensor. At each generation call the worker reads those
bytes alongside the runtime limits. The direct pilot compares the ordered
digests with the journal. The launch rehearsal checks both sequences
against the frozen shuffled prompts. No prompt digests appear in the
published receipt. This checks message identity through a dummy adapter.
Adding one trailing space to the first message inside the adapter left
the journal unchanged. The old rehearsal accepted it. The new rehearsal
stopped without a receipt, and clean runs passed at both thread limits.
This exercise uses a dummy tokenizer and performs no inference.

Both budgets produced the same limits as the direct worker table above on
one host. Preloading the child with two OpenBLAS threads while declaring
one failed the runtime check. Disabling the dummy hook also stopped the
trial. Neither failure produced a success receipt. These checks cover
worker launch and a simulated backend. The hook changes import timing.
The [initialization exercise](#check-initialization-in-the-launched-worker)
checks loading separately. Both hosts still need the same verified image.

### Replay the eight slots with dummy workers

Use the same guard, fresh bytecode prefix, frozen interpreter and wheel
as for the launch rehearsal. The schedule command accepts no checkpoint.

```bash
python -B "$CHECKOUT/scripts/thread_schedule_pilot.py" "$WHEEL"
```

The [driver](../scripts/thread_schedule_pilot.py) runs all eight slots
on the same machine. Each slot gets a fresh coordinator and scanner worker.
The launcher checks the journal and observed generation inputs before
binding the actual launch UUID, settings and replies to the assigned slot.
The driver keeps records and receipts in memory until it verifies all
eight and compares them. It prints only totals on success (eight dummy
blocks, 128 dummy calls and zero model decisions). The single-block dummy
command performs the same binding before discarding its private record.
Initialization-only checks do not produce dummy records.

On one Linux host, the frozen installation completed all eight launches.
The driver verified 128 dummy calls and zero model decisions. The parser
also rejects duplicate fields, unexpected worker fields, non-integer
process IDs and an incomplete final journal line. Separate fixtures with
valid receipts but different inter-op limits stopped before comparison.

The launch hook checks the parent process. The child reports its own
process ID. This rehearsal provides no independent receipt custody,
physical host verification, real model measurements or evidence of
stability across hosts. The 21 pre-block controls remain separate.

## Check the CPU settings after loading Qwen

Run only in the trusted, frozen Linux x86-64 environment from an empty private directory. First [verify the installation](#compare-the-installed-cpu-environment) and use the exact [offline guard](#check-the-worker-launched-by-the-coordinator). Supply absolute paths to the frozen Python interpreter, frozen wheel, trusted checkout, Qwen2.5-0.5B-Instruct directory and guard directory. Keep the process offline. The [initialization check](../scripts/thread_load_pilot.py) loads the real local checkpoint once per invocation. It takes no prompts and runs no scanner.

```bash
set -eu
umask 077
export PYTHONPATH="$OFFLINE_GUARD" PYTHONSAFEPATH=1
export HF_HUB_OFFLINE=1 LITELLM_LOCAL_MODEL_COST_MAP=True
export TOKENIZERS_PARALLELISM=false MALLOC_ARENA_MAX=2 CUDA_VISIBLE_DEVICES=''
export OPENBLAS_NUM_THREADS=1
for n in 1 2; do
    mkdir "budget-$n"
    export OMP_NUM_THREADS="$n" MKL_NUM_THREADS="$n"
    export PYTHONPYCACHEPREFIX="$PWD/budget-$n/bytecode"
    "$FROZEN_PYTHON" -B "$CHECKOUT/scripts/thread_load_pilot.py" "$WHEEL" "$MODEL" "$n" > "budget-$n/result"
    test ! -e "$OFFLINE_GUARD/blocked"
done
```

The script requires a finite Linux cgroup v2 memory limit and at least 5 GiB of unused capacity immediately before loading. This conservative local admission check does not reserve memory. Preserve failed measurements alongside any later runs. A fresh bytecode prefix also prevents stale imports at startup.

On one Linux host, both clean processes returned the limits in the table below. No inference calls or generations were attempted. The two rows are separate initialization measurements.

| Requested | Torch intra-op | Torch inter-op | OpenMP | MKL | OpenBLAS |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1 | 5 | 1 | 1 | 1 |
| 2 | 2 | 5 | 2 | 2 | 1 |

The adapter and model class guards prevent ordinary generation and forward calls. They change import timing. The measurement uses the unmodified frozen LocalChat cached backend loader and queries runtime limits immediately on return. It checks for a Qwen2ForCausalLM instance in evaluation mode with CPU parameters. This does not run a worker, format or tokenize an input, submit a request, generate a token or force every memory-mapped page resident. Observed limits do not describe active thread counts, actual inference settings, cross-host identity or the cause of earlier differences.

## Check initialization in the launched worker

Use the same frozen interpreter, offline guard, local files and private
working directory setup as the standalone initialization check. Start
each invocation in a fresh process. The optional flag loads real local
weights once. Without it, the launch rehearsal still uses the dummy.

```bash
for n in 1 2; do
    mkdir "worker-$n"
    export OMP_NUM_THREADS="$n" MKL_NUM_THREADS="$n"
    export PYTHONPYCACHEPREFIX="$PWD/worker-$n/bytecode"
    "$FROZEN_PYTHON" -B "$CHECKOUT/scripts/thread_launch_pilot.py" "$WHEEL" B "$n" \
        --initialize-only "$MODEL" > "worker-$n/result"
    test ! -e "$OFFLINE_GUARD/blocked"
done
```

The scanner still gets a nonexistent target and fictional metadata.
After the worker constructs the LocalChat plugin, the hook checks the
frozen inputs and memory headroom. It temporarily gives that instance
the real directory, loads the CPU backend, measures the limits and
removes the cached backend before restoring the original target.
The child exits before the scanner starts a report or processes a prompt.
The parent checks the launch, child process and exit status, an empty
journal and absence of scanner reports before printing a receipt.

This is a deliberate early exit. Never resume the temporary run.
The frozen scanner has no pre-call reservation log. An empty journal by
itself cannot rule out calls. The hook changes import timing and moves
initialization earlier than ordinary generation. The results describe
this startup check only. Preserve failed checks separately.

On the reference host, two launches with Qwen2.5 0.5B produced one load
each and matched the standalone table above. Both workers stopped before
any model decision. During development one earlier trial with a test double
stopped without a receipt. Its cause is unknown. A later test double trial
passed. Neither trial contributes a real initialization measurement.

## Do the same tokens reach the generation call?

The [tokenizer rehearsal](../scripts/thread_token_pilot.py) uses the native
Qwen chat template and the frozen scanner. A dummy receives the tensors
at the point where the model would normally generate an answer. It returns
the input unchanged. The dummy decoder supplies FLAG so the scanner can
finish and write a temporary journal. No model weights are loaded for
inference. Keep these results separate from the [CPU comparison](#proposed-thread-comparison).

Use a fresh private working directory and the frozen Linux installation,
absolute paths and [offline guard](#check-the-worker-launched-by-the-coordinator)
from the initialization check. Each invocation runs one scanner in its
own process. The script checks the frozen files and seven plans before
loading the tokenizer.

```bash
set -eu
umask 077
export PYTHONPATH="$OFFLINE_GUARD" PYTHONSAFEPATH=1
export HF_HUB_OFFLINE=1 LITELLM_LOCAL_MODEL_COST_MAP=True
export TOKENIZERS_PARALLELISM=false MALLOC_ARENA_MAX=2 CUDA_VISIBLE_DEVICES=''
export OPENBLAS_NUM_THREADS=1
for n in 1 2; do
    mkdir "tokens-$n"
    export OMP_NUM_THREADS="$n" MKL_NUM_THREADS="$n"
    export PYTHONPYCACHEPREFIX="$PWD/tokens-$n/bytecode"
    "$FROZEN_PYTHON" -B "$CHECKOUT/scripts/thread_token_pilot.py" "$WHEEL" "$MODEL" "$n" > "tokens-$n/result"
    test ! -e "$OFFLINE_GUARD/blocked"
done
```

Both limits on one host gave 16 dummy calls and 1,568 input tokens each.
Torch intra-op, OpenMP and MKL matched the requested limit at each call.
Torch inter-op stayed at five and OpenBLAS at one. Every prompt matched
the public Audit plan in seed-42 order and its recorded journal entry.

The check takes a copy of the token IDs and attention mask immediately
after formatting. It compares these values with the tensors received by
the dummy, checks CPU, shape, integer type, inference mode and generation
options, then checks the whole ordered sequence against a fixed digest.
To reproduce that digest independently, shuffle the 16 Audit cases with
`random.Random(42)`. Apply the frozen tokenizer directly to each single
user message with the script's `TEMPLATE` arguments. Convert both tensors
to nested lists with `.tolist()`, retaining the batch dimension. Hash the
UTF-8 bytes of `json.dumps(rows, sort_keys=True)` with SHA-256, where
`rows` is the ordered list of dictionaries keyed by `input_ids` and
`attention_mask`. Investigate a mismatch before changing the reference.

A successful rehearsal checks formatting and transfer to the dummy on
that installation. The real model can change runtime settings during
loading or generation. The two-host study still requires measurements
in the real worker and independently verified image and host identities.

### Check token inputs after the coordinator starts a worker

Add `--coordinator` to the tokenizer command in a fresh working directory.
Use the same environment, separate processes and two thread limits.

```bash
"$FROZEN_PYTHON" -B "$CHECKOUT/scripts/thread_token_pilot.py" \
    "$WHEEL" "$MODEL" "$n" --coordinator > "tokens-$n/result"
```

The parent starts a scanner child using a nonexistent checkpoint path.
The worker receives the real tokenizer location via a separate temporary
file. It checks the pinned installation, model files and plans before
loading only the tokenizer. It verifies the digest over the 16 ordered
pairs of token IDs and masks before writing a receipt. The parent checks
the launch ID, process IDs, settings, prompt order and journal. It also
requires the exact token count so a receipt from the digest-only dummy
cannot stand in for this rehearsal.

On the same Linux host, both launches recorded 1,568 input tokens,
16 dummy calls, zero model decisions and the same limits as the standalone
checks. These are two settings on one machine. The coordinator uses the
first two B scheduling slots to choose the limits. It does not identify
the machine as host B. These checks leave real model generation untested.

### Compare both hosts before spending model decisions

The [block comparison](../scripts/thread_binding.py) requires a single
Torch inter-op limit across all eight blocks. Each host could pass its
own rehearsal with a different limit. Check this before the first block.

On each independently identified host, repeat the two-limit tokenizer
loop above with `--coordinator` in a fresh working directory. Retain
`tokens-1/result` and `tokens-2/result` under each host's directory.
Compare the four public receipts together.

```bash
python -I -S -B "$CHECKOUT/scripts/check_thread_hosts.py" "$HOST_A" "$HOST_B"
```

Stop if this check fails. In a synthetic test, inter-op limits of five
on A and four on B passed each worker check but failed this comparison.
Four matching limits of five passed. The value five is incidental.

The receipts contain no host identifier. Identical results can be
legitimate, and the checker cannot distinguish independent runs from
copied contents. Keep independent records of host and image identity.
Still check settings during generation and require the scripted controls
before every block. Loading the model may change the observed limits.

### Compare coordinator settings after initialization

The four tokenizer receipts alone cannot reveal a change after loading
the checkpoint. If the [worker initialization checks](#check-initialization-in-the-launched-worker)
are available for both budgets on both hosts, collect their
`worker-1/result` and `worker-2/result` files alongside the two
`tokens-*/result` files in each host directory. Keep failed trials
separate. Use the same independently identified installations for both
stages. The standalone `budget-*/result` files lack the coordinator check.

```bash
python -I -S -B "$CHECKOUT/scripts/check_thread_hosts.py" --with-initialization "$HOST_A" "$HOST_B"
```

This command reads eight receipts offline. It never loads a model.
It requires one backend load and zero model decisions in each initialization
receipt. Torch intra-op, MKL and OpenMP must match the budget, OpenBLAS
must be one, and inter-op must agree across all eight receipts. Stop on
missing evidence or disagreement. In a synthetic example with inter-op
five during tokenization and four at initialization on both hosts, each
stage agreed across hosts. The combined check rejected the change.

Retain separate collection records. A copied receipt from a different
trial can have identical contents. These checks compare separate worker
processes, so they cannot show that loading caused a change or establish
the settings at generation time.
