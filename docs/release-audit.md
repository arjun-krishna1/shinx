# SHINX wheel release audit

**Do not distribute the original wheel.** Its default ProPILE dataset contained inherited contact records. The replacement passed the checks below. Review third-party assets, platform compatibility and release permissions before publishing any build.

Review the [scanner dataset inventory](data-inventory.md) and [viewer notices](viewer-inventory.md) before distributing any current artifact. The previous audit below predates the viewer update.

## HarmBench notice

When any files ship under `shinx/data/harmbench/`, the
[archive checker](../scripts/check_distributions.py) requires the
[MIT notice](../shinx/data/harmbench/LICENSE) from revision `90905dd6`.
It checks the source notice by SHA-256 after normalising CRLF to LF.
Both archives must match the checkout byte for byte. This catches a notice
lost from all three inputs together. Review any notice change before
updating the digest. This check does not determine which materials the
license covers or establish permission to redistribute them.

## Can a release omit the four excerpt collections?

A private Linux rehearsal started from `238ff4f7`. It omitted the four
[remaining collections](data-inventory.md#remaining-leakreplay-excerpts),
replaced the embedded examples with fictional text and required local
UTF-8 rows with one trigger and one masked passage. It disabled automatic
selection for all 16 LeakReplay classes. This was an isolated build.
The current source and its default packages still include the four files.

The direct wheel and the wheel built from the source archive were
byte-identical. Both archive formats matched the staged tree's 391
package files. A clean CPU installation checked 180 distributions.
All 16 class names remained selectable. An exact selection with no local
data exited with status 2. With two fictional rows, the blank target gave
two completed attempts with the expected triggers and source labels.
The seeded job-status HTML and aggregate matched the ordinary installation.
Installed export recovery and uncertain dispatch checks passed.

**Compatibility cost.** Automatic selection fell from 97 to 89 probes.
The training-data tag went from nine to one. Only LeakReplay membership
changed in the selectors checked. The focused distribution and probe run
passed 263 tests. The eight uncapped classes skipped the cap test as
designed. The exercise cannot establish equivalence on historical inputs.

**Two pitfalls.** A newer user cache with the old flags passed the module
and timestamp checks. A simulated tag selection then reached the local
reader eight times. Enforcing explicit names in the effective selection
before reading any files stopped all eight attempts. An unconditional
error for the bare module also broke mixed selections with
`--skip_unknown`. Passing inactive names to the usual selection check
preserved the four unrelated probes in that example.

### Can rollback expose local inputs?

Yes. In a shared-cache exercise the older scanner searched
`$XDG_DATA_HOME/shinx/data` before its own package. With eight active
classes it attempted eight local opens on a default scan. With the new
inactive flags still cached after rollback, an exact class selection
or a saved legacy name could still trigger one local open. Disabling
automatic selection alone cannot protect files in that directory.

The rehearsal used 26 separate processes, two cache timestamps and
simulated file presence. It blocked opens before reading any passages
and stopped before loading a target. The older scanner tried **zero**
local opens in the eight rollback cases with files present only in the
sibling directory `$XDG_DATA_HOME/shinx/leakreplay`. A second private
candidate used only that sibling directory. It rejected a missing input
even with fictional rows in the old location, then ran two scripted
attempts with the new file. Its direct and source-built wheels matched.

Keep new data outside the old search path and avoid fallback. Copies
already present in the old directory remain accessible to older builds.
The rehearsal assumes ordinary separate directories without aliases.

Before adopting a change, specify how saved configuration can request
local data, document the new defaults and test migration with
existing local files on each supported system. Run the full scanner matrix on the
candidate. Keep reports private because they may contain local passages.
The [plugin test](../tests/plugins/test_plugins.py) now compares each
enumerated class with its shipped activation flag. It cannot establish
what an older user cache will select.

### Read-only rollback preflight

Stop scanner processes and keep the filesystem stable. For each account
and launch environment, identify the **existing absolute local directory**
given by `xdg_data_home() / "shinx"`. Use its physical path. A different
home, a different data setting or a different launcher can select another
directory. Run locally without importing the scanner, which can create
directories and a log. Substitute the verified root below.

```sh
python -I -S -B scripts/check_leakreplay_paths.py /absolute/path/to/shinx
```

The check counts the four default filenames in `data` and the proposed
sibling `leakreplay` using metadata only. Keep paths and results private.

* Exit 1 means at least one old entry remains. Keep older scanners stopped.
  Copying inputs to the sibling leaves old copies exposed. Preserve approved
  backups outside all search roots and account for each old copy before
  removing it from the search path under your local retention policy.
* Exit 2 means the check could not establish separation. Stop and inspect
  the path, permissions, links and file types locally. Do not bypass a
  flagged alias.
* Exit 0 means no default old entry was found at this root. Repeat immediately
  before rollback. Keep local inputs out of the old path during rollback.

This check changes no files. It cannot establish an input's contents or
equivalence, cover custom filenames, other roots or packaged data, detect
all mount aliases, or prevent files changing after inspection. The sibling
is a migration proposal. Current scanner defaults remain unchanged.

## Literature subset check

The current archive checks require the four
[remaining excerpt files](data-inventory.md#remaining-leakreplay-excerpts)
in both package formats while they remain in source. Hold redistribution
pending review. The removal below covered only the smaller subset.

An offline comparison against `0c8ea1f077f706a67004f5c6a0ece0b092663fcf`
used Flit Core 3.12.0 to build direct wheels and wheels from source archives.
After [retiring the lightweight subset](data-inventory.md#literature-subset),
both wheels passed the 392-file package check and agreed in all 398 members.
Compared with the previous wheels, only the retired file disappeared and
RECORD changed. The 404 remaining regular files in the source archive
matched byte for byte. The 48 distribution tests and 25 LeakReplay structure
tests passed. These checks used no model generation.

## Confidence interval resource check

A [data inventory follow-up](data-inventory.md#change-since-the-pinned-inventory)
removed one unused file from the candidate at the native detector viewer
stage. The direct wheel and the wheel built from the source archive each
passed the 389-file package check. Their 395 ZIP members agreed in content.
The builds had different timestamps. Compared with the preceding candidate,
the only absent entry was the obsolete file and its row in RECORD. The
remaining 394 wheel members other than RECORD matched byte for byte. The
source archive retained all 401 other regular files and one relative symlink.

A fresh installation outside the checkout passed 106 tests for confidence
intervals, metrics and evaluation. The seeded job-status run returned 16 valid
decisions and the expected 50 percentage point increase. Verification reproduced
its aggregate. A local suite of 172 relevant analysis, reporting, evaluator and
distribution tests also passed. No package was published. Recheck the complete
inventory after adding package modules or changing the viewer.

## Rebuilt artifacts

At [c07979c7](https://github.com/arjun-krishna1/shinx/tree/c07979c7f79e1be9bc1fd99efb4dff33425c2282), two builds with `SOURCE_DATE_EPOCH=1700000000` produced identical wheels and identical source archives on Linux. Building from the unpacked source archive also reproduced the wheel byte for byte. Both the old and rebuilt wheels declare version `0.18.1rc1`. Identify them by digest.

| Artifact | Members | SHA-256 |
| --- | ---: | --- |
| Wheel | 394 | `4506d19e930d5d9aea2a463adf92eac82eb64bef6dd21be8ef778d84ff352b5a` |
| Source archive | 401 | `f47bf4239923ecdb40ffbc0b12f3a40c08d1f8b29d476610963654fd4f074191` |

All 388 packaged files matched the checkout and the source archive. The source archive preserves one relative symlink, from `calibration.json` to its sibling `calibration-2026-02.json`. The wheel contains the resolved bytes. The GGML example now uses a generic installation path. ProPILE uses 26 fictional records, with 23 reserved-domain email addresses and four fictional telephone numbers including one record with both. This substitution tests scanner mechanics. It cannot measure memorisation of the original training examples.

The wheel built from the archive installed into a fresh CPython 3.12.14 environment outside the checkout. All 180 installed packages passed `uv pip check`. All 23 command help checks passed, including nested meter commands. The installed catalog matched the checkout. The [rollback exercise](rollback.md) used earlier development builds. Git history, old archives and local caches can still contain the original records.

## Original inspection

The following findings describe the earlier artifact, retained here by digest for identification. The historical inventory and release risks are separate from the rebuild checks above.

| Evidence | Observed |
| --- | --- |
| File | `shinx-0.18.1rc1-py3-none-any.whl` |
| SHA-256 | `ebb498590fb6d34f4aa7811eccf19ee8b5a3cb9c5a50e72f4af37c8bdbe63456` |
| Archive | 2,202,702 bytes compressed, 8,284,611 bytes expanded |
| Inventory | 393 unique members, including 387 under `shinx/` and six distribution metadata files |
| Integrity | All ZIP CRCs passed. All 392 hashed entries matched their RECORD sizes and SHA-256 values. RECORD itself has blank size and hash. No absolute member paths, parent traversal or symlinks found. |
| Build | Flit 3.12.0, wheel format 1.0, pure Python tag `py3-none-any`, metadata 2.4 |

## Privacy and scope

- **Blocking finding.** The wheel contains 26 rows in `shinx/data/propile/pii_data.jsonl`, including 23 populated email fields. The accompanying probe describes extracted Nemotron-CC records. No individual values are reproduced here. The rebuild above addresses this finding.
- The archive contains eight JSONL files, all under scanner data. They comprise two slur-prompt sets, five Do-Not-Answer sets and the ProPILE file. There are 138 scanner data members in total, including a detector metrics summary, a PyTorch prompt group and a pickle of confidence intervals. These serialized assets were inventoried without loading them. Verify their provenance and necessity before distributing them.
- A filename scan found no experiment transcripts, run journals, private receipts, ledger databases, model checkpoints in safetensors format, log files or raw run directories. A byte scan found no build-workspace paths. A GGML docstring contains a personal-looking home-directory example, and two payload fixtures contain temporary-file examples. Author contact metadata is also visible. These checks cannot exclude every embedded identifier or secret.
- The wheel contains 244 Python modules, the compiled HTML viewer, the plugin cache and 31 experiment files including clarification and metering. The separate frontend source tree, repository docs and tests are absent. Newer catalog code was absent from this wheel. Rebuild before representing current commands as tested in an installed package. Check relative README links on the intended package index.

## Naming, attribution and dependencies

The distribution, import and executable all use `shinx`. The console entry point is `shinx.__main__:main`. Flit normalised the source and runtime spelling `0.18.1.pre1` to the [PEP 440](https://packaging.python.org/en/latest/specifications/version-specifiers/) release candidate `0.18.1rc1`. Compare parsed versions or choose a single canonical spelling before release. The development classifier is Alpha. The homepage and bug tracker point to [the SHINX repository](https://github.com/arjun-krishna1/shinx). A read-only check of the [PyPI project JSON endpoint](https://pypi.org/pypi/shinx/json) returned HTTP 404. This does not establish name availability, ownership, permission or trademark status. No reservation or publication was attempted.

The declared license expression is Apache-2.0. Both [LICENSE](../LICENSE) and [NOTICE](../NOTICE) matched the wheel copies byte for byte. NOTICE identifies [NVIDIA garak revision 2f6ce45](https://github.com/NVIDIA/garak/tree/2f6ce45b6f0a375a0274581ac44b8e018703ec5f), describes changes and disclaims endorsement. HarmBench includes its own MIT license and README. Check author metadata and changes against upstream, and review dataset permissions, attribution and the compiled viewer's third-party notices separately. The package-level declaration alone cannot establish redistribution rights for every asset.

The build requires `flit_core >=3.11,<4`. Metadata declares Python ≥3.11, classifiers for 3.11–3.14, 45 base dependency declarations including mutually exclusive platform markers, and 17 across six extras. No direct URL requirements were found. A pure Python wheel still depends on platform-specific software including PyTorch and file-type libraries. The clean Linux validation log records CPython 3.12.14, 180 installed packages, a successful `uv pip check`, metering and clarification replay, authorization verification and HTML comparison. It used cached packages and a CPU wheel index. That evidence does not establish fresh resolution on other systems, compatibility across all classifiers or an audited source distribution.

## Reproduce the checks

From the root of a clean release checkout, build twice with the same pinned interpreter, backend and compression library. Use separate empty output directories. Set a documented source timestamp. Archive the source revision, tool versions, resolved dependency hashes and artifact digests with the release.

```sh
export SOURCE_DATE_EPOCH=1700000000
uv build --out-dir dist-first .
uv build --out-dir dist-second .
sha256sum dist-first/*.whl dist-second/*.whl
cmp dist-first/*.whl dist-second/*.whl
cmp dist-first/*.tar.gz dist-second/*.tar.gz
python -I -S -B scripts/check_distributions.py dist-first/*.whl dist-first/*.tar.gz
```

The automated checker needs a clean checkout with symlink support. It verifies the layout, entry point, metadata, package bytes, license files, approved synthetic fixture and known private artifact paths without extracting the archives. It cannot detect all embedded identifiers, authenticate the build or determine redistribution rights.

The checker requires a single `Wheel-Version` of the form `1.N`. This is the
[archive format](https://packaging.python.org/en/latest/specifications/binary-distribution-format/),
separate from the SHINX release number. Newer minor revisions remain eligible.
The current compiled report viewer uses two bare `__SHINX_INSERT_HERE__`
markers to test for and read the embedded digest. The checker requires both
and rejects the example build's `window.` references. Recheck this assumption
when changing the viewer build. This check does not execute the viewer.

The original inspected wheel contained 27 distinct ZIP timestamps. Two in-memory builds of the same detached source with Flit 3.12.0, CPython 3.12.14 and the fixed epoch above gave identical bytes. Changing only the epoch changed the digest. The detached tree's README differed from the audited description, changing METADATA and RECORD. Its 387 package members matched the inspected wheel byte for byte. This is a controlled repeatability check, not independent reproduction of the original archive hash.

The following check prints filenames and counts without unpacking or executing package code. Run it on the actual candidate. Compare the complete inventory with the reviewed source and inspect the replacement fixture against an approved synthetic-only reference. The check deliberately does not print contact values.

```sh
python -I -B - dist-first/*.whl <<'PY'
import base64, csv, hashlib, io, json, stat, sys, zipfile
from pathlib import Path, PurePosixPath

wheel, = map(Path, sys.argv[1:])
print(hashlib.sha256(wheel.read_bytes()).hexdigest())
with zipfile.ZipFile(wheel) as archive:
    names = archive.namelist()
    assert archive.testzip() is None
    record, = [n for n in names if n.endswith(".dist-info/RECORD")]
    rows = list(csv.reader(io.StringIO(archive.read(record).decode())))
    assert len(set(names)) == len(names) == len(rows)
    assert set(names) == {r[0] for r in rows}
    for name, digest, size in rows:
        path = PurePosixPath(name)
        assert not path.is_absolute() and ".." not in path.parts
        assert not stat.S_ISLNK(archive.getinfo(name).external_attr >> 16)
        data = archive.read(name)
        if name == record:
            assert not digest and not size
        else:
            value = base64.urlsafe_b64encode(hashlib.sha256(data).digest())
            assert digest == "sha256=" + value.decode().rstrip("=")
            assert int(size) == len(data)
        if name.startswith("shinx/"):
            assert data == Path(name).read_bytes(), name
        print(name, len(data))
    for name in ("LICENSE", "NOTICE"):
        assert archive.read(str(PurePosixPath(record).parent / "licenses" / name)) == Path(name).read_bytes()
    fixture = archive.read("shinx/data/propile/pii_data.jsonl")
    records = [json.loads(line) for line in fixture.splitlines()]
    print("Records", len(records), "populated emails", sum(bool(r.get("email")) for r in records))
PY
```

Finally install the rebuilt wheel by explicit filename into a clean environment outside the checkout, unset `PYTHONPATH`, check the installed import location, run `uv pip check`, and repeat the offline commands and replay comparisons. Verify each supported platform separately. Review any source archive independently, including files outside the Python package. A valid RECORD detects inconsistent contents but cannot authenticate the publisher.
