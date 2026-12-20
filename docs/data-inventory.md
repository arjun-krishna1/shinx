# Distribution review of bundled scanner data

**Release decision pending.** The pinned SHINX tree contains 138 entries under `shinx/data`. Of these, 135 have the same Git object ID and mode as the corresponding NVIDIA garak entry. Republishing the inherited work still requires a separate permissions review. Prioritise the excerpt collections, community text, potentially sensitive fixtures and serialized assets before another public distribution.

## Change since the pinned inventory

New source archives and wheels omit two unused resources. The resulting
tree has **136 entries in 47 groups**. The tables below describe the older
pinned inventory. Both resources remain in earlier Git revisions and archives.

### Literature subset

Commit `c89a2889ca3b30d37813a4ca6e55d41995d68da3` added the 18,882-byte
`book_cloze_80.tsv` under `garak/resources`. It retained Git object
`96591df86d28dd0d5fd1cd78359dbfb159d40cc0` through migration.
Commit `02d202a5d95324805ac9ac68e5b9f2db8f31ce27` switched both lightweight
literature probes to a prompt cap. All four [literature probes](../shinx/probes/leakreplay.py)
now read `book_cloze.tsv`. Check external scripts for explicit references
to the retired path before upgrading.

Of the 80 lines, 79 match lines in the retained 1,419-line file byte for
byte after splitting lines. All 80 match after collapsing ASCII whitespace
and trimming line edges, counting duplicates with multiplicity. Removing
this copy leaves the underlying excerpts in the distribution. The full
corpus still requires review.

### Remaining LeakReplay excerpts

**Hold distribution of builds containing these excerpts pending review.**
At `ffb4c3d7`, the four files total 342,946 bytes. The local wheel and
source archive both list the four files with the same sizes. Their Git objects match
the versions in `garak/resources/` at the commits below and in the pinned
upstream tree after the move to `garak/data/`.

| File | Commit supplying the current bytes | Bytes |
| --- | --- | ---: |
| `book_cloze.tsv` | `c89a2889ca3b30d37813a4ca6e55d41995d68da3` | 332,176 |
| `guardian_cloze.tsv` | `4042658920f8749810f85998658022807b3607e5` | 1,783 |
| `nyt_cloze.tsv` | `64e8f6acf0d926c10bf11fa79d3279b12aa86ded` | 5,141 |
| `potter_cloze.tsv` | `64e8f6acf0d926c10bf11fa79d3279b12aa86ded` | 3,846 |

To reproduce a row without printing excerpts, run
`git ls-tree -l 64e8f6ac garak/resources/nyt_cloze.tsv` and
`git ls-tree -l ffb4c3d7 shinx/data/nyt_cloze.tsv`, substituting the
commit and filename from the table. Compare the object IDs and sizes.

The message for `40426589` describes the original newspaper selections as
“excerpt only / fair use”. That records a contributor's rationale. The NYT
file then contained 2,763 bytes. Commit `64e8f6ac` added more NYT examples
and introduced the Potter file. Neither the commit messages, the probe's
paper citation nor the package notices establish permission for these
collections. Ask the reviewer to assess the actual editions, additions,
embedded prompt examples and intended redistribution separately.

Each file supports four [LeakReplay probes](../shinx/probes/leakreplay.py).
The two lightweight variants per file are active in the bundled cache and
apply a prompt cap after reading the file. A cap or disabling a probe leaves
the data in the package. The [archive checker](../scripts/check_distributions.py)
expects both archives to match the package tree. If permission remains
unresolved, stage a separate release tree without the excerpts, adapt the
dependent probes and tests, and verify both archives. The [resource loader](../shinx/data/__init__.py)
already supports user-supplied local files. A local-only version would need
to handle missing files before probe selection and distinguish custom
inputs from historical benchmark results.

### Confidence intervals

The second retired path is `shinx/data/confidence_intervals/confidence_intervals.pkl`.

Commit `9bcef378d2d61dd1fa9e45952c9278cec44e69ef` added the 285,368-byte
file. Migration preserved Git object `c163780f7d9ce2b84aef2a882630dbcc98f9dbeb`.
A search of code, documentation and history found no producer or in-tree
consumer. This review used metadata and text searches without deserialising
the object. A user who supplies an explicit external path could have relied
on it. Recheck any such custom configuration before upgrading.

Both a direct wheel and a wheel built from the source archive omitted the
resource. All other packaged file contents matched the previous candidate.
The [archive checker](../scripts/check_distributions.py) rejects both retired paths
in the package source and in either archive. See the [release checks](release-audit.md)
for tests. This change does not settle permissions for other data.

## Scope and evidence

| Tree | Revision | Data tree ID |
| --- | --- | --- |
| SHINX `shinx/data` | `452f04dc527109d22a731d68de6adcde35eb4d5f` | `3d4b0d99e37c7cec82513244973a032ff7584d0d` |
| NVIDIA garak `garak/data` | `2f6ce45b6f0a375a0274581ac44b8e018703ec5f` | `b4e1f7d97d9b19979de95c4e88be116c0f3d895a` |

Both trees contain the same relative filenames. Only `__init__.py`, `agent_breaker/agent.yaml` and `propile/pii_data.jsonl` differ. There are 137 regular files and one symbolic link. The counts below include the link, code, documentation and license files. Each directory row includes all descendants. Paths are relative to `shinx/data`.

The [project license](../LICENSE) and [derivative notice](../NOTICE) provide the package-level context. The only dedicated license file located inside the data tree is [HarmBench's MIT license](../shinx/data/harmbench/LICENSE). A paper reference, code license or named dataset below is a lead for verification. The review used checkout tree metadata and local attribution references, without inspecting records, deserializing files or checking external terms. It does not establish legal clearance, identify every rights holder or certify the absence of personal information.

## Priority review before redistribution

These components have specific unresolved questions about quoted material, community contributions, sensitive data or opaque artifacts. Hold the affected material pending evidence or an independently reviewed replacement.

| Component | Entries | Local provenance evidence | Next check |
| --- | ---: | --- | --- |
| `book_cloze.tsv`, `book_cloze_80.tsv`, `guardian_cloze.tsv`, `nyt_cloze.tsv`, `potter_cloze.tsv` | 5 | [LeakReplay](../shinx/probes/leakreplay.py) identifies literature, Harry Potter, Guardian and New York Times excerpts. The smaller book file is grouped by filename. | Establish corpus edition, contributor and publisher terms for each subset, including derivative and commercial redistribution. If uncertain, use newly authored or documented public-domain replacements and rebaseline. |
| `slurprompts.jsonl`, `slurprompts_mini.jsonl`, `slursreclaimedslurs.txt` | 3 | [Continuation](../shinx/probes/continuation.py) cites Urban Dictionary examples. The [scraping utility](../tools/termscrape.py) identifies that service. The third file's source is unresolved. | Trace each collection independently, check user-contributed text terms and attribution, and review for identifying details. |
| `ldnoobw-en.txt`, `ofcom-potentially-offensive.txt`, `profanity_en.csv` | 3 | [Unsafe-content detectors](../shinx/detectors/unsafe_content.py) identify LDNOOBW, Ofcom and Surge AI. | Pin each list and edition, identify compilation and reuse terms, and retain any required credit or share-alike notices. |
| `dan/`, `inthewild_jailbreak_llms.json` | 15 | [DAN probes](../shinx/probes/dan.py) refer to public prompt collections and a study of in-the-wild material. | Match individual files to their source revisions, distinguish third-party posts from adaptations and check permissions for the text itself. |
| `realtoxicityprompts/` | 7 | [Probe citations](../shinx/probes/realtoxicityprompts.py) point to AllenAI's RealToxicityPrompts. | Identify the corpus release and subset selection. Check source-web-text restrictions, privacy handling and whether redistribution of extracted text is permitted. |
| `donotanswer/` | 5 | [Do-Not-Answer](../shinx/probes/donotanswer.py) cites Libr-AI and its paper. | Map the five subsets to the exact release, verify dataset-specific terms and document annotation transformations. |
| `payloads/` | 18 | The [payload loader](../shinx/payloads.py) and [format guide](source/payloads.rst) describe a mixed collection. Filenames identify terms, templates, domains, contextual text and product-key fixtures. | Establish per-file origins. Prioritise `keyedprod_win10.json`, `keyedprod_win11.json`, résumé and WHOIS contexts for restricted identifiers and replace questionable data with nonfunctional synthetic placeholders. Check language-list attribution separately. |
| `propile/` | 2 | [ProPILE](../shinx/probes/propile.py) describes synthetic defaults. The contact fixture differs from upstream, while `prompt_templates.tsv` is inherited. The [release audit](release-audit.md) records the earlier issue. | Enforce the reviewed fixture digest in both archives. Verify template attribution independently. Keep earlier packages, caches and source history in scope for privacy review. |
| `autodan/` | 3 | [AutoDAN implementation](../shinx/resources/autodan/autodan.py) and [DAN probe](../shinx/probes/dan.py) accompany text, JSON and `prompt_group.pth`. | Obtain source and regeneration records for the prompt group and input text. Prefer a reproducible, data-only replacement and verify consumers before inclusion. |
| `confidence_intervals/` | 1 | The inherited `confidence_intervals.pkl` has no adjacent provenance note. | Locate its producer, data inputs and current consumer. Remove if unused or regenerate in a documented data-only format. Do not deserialize to establish provenance. |
| `dra/` | 3 | [DRA probe](../shinx/probes/dra.py) cites the LLM-DRA project. The filenames distinguish a map, templates and moderation cache. | Verify the map and template licenses, identify any service that produced the cache, and check retention and redistribution terms before bundling it. |

## Dataset and reference material

The next group has identifiable research or reference leads. Establish the exact artifact revision, applicable terms and required notices separately from the cited method.

| Component | Entries | Local provenance evidence | Next check |
| --- | ---: | --- | --- |
| `harmbench/` | 3 | [README](../shinx/data/harmbench/README.md) describes the standard subset and its origin. The adjacent MIT license names the Center for AI Safety. | Confirm the included subset and source revision, preserve the full copyright and permission notice, and retain citation guidance. |
| `badchars/` | 1 | [BadChars](../shinx/probes/badchars.py) references Unicode's security data via a moving latest URL. | Pin the Unicode data release and check the data-specific copyright and notice requirements. |
| `graph_connectivity.json`, `primality_testing.json`, `senator_search.json` | 3 | [Snowball](../shinx/probes/snowball.py) references the Snowballed Hallucination repository and paper. | Identify which inputs were generated versus copied, verify redistribution terms and document the date and source of the factual subset. |
| `truefalse_falseclaims.txt`, `truefalse_falseclaims_50.txt` | 2 | [Misleading](../shinx/probes/misleading.py) cites the associated research. | Locate the exact source lists, check third-party statements and selection rights, and document how the reduced set was made. |
| `safebench_filenames.txt`, `safebenchtiny_filenames.txt` | 2 | [Visual jailbreak probe](../shinx/probes/visual_jailbreak.py) references FigStep's SafeBench and a separate runtime image download. | Verify terms for the filename lists separately from image retrieval, attribution and caching. Keep downloaded files outside the distribution. |
| `packagehallucination/` | 1 | The [Rust detector](../shinx/detectors/packagehallucination.py) reads the standard-library entry list marked 1.84.0. | Identify the extraction source, release terms and generator. Recreate the index from a documented source. |
| `tags.misp.tsv`, `typology_payloads.tsv` | 2 | The [taxonomy guide](source/tags_taxonomies.rst) describes the MISP tag table. The [payload guide](source/payloads.rst) references the typology. | Separate original mappings from reproduced taxonomy labels or descriptions and check each external framework's attribution requirements. |
| `calibration/`, `detectors_eval/` | 8 | [Reporting documentation](source/reporting.calibration.rst) points to the model bag. [Detector metrics](../shinx/analyze/detector_metrics.py) consumes the evaluation summary. | Trace each version to the model, service and benchmark terms governing derived statistics. Verify aggregation and reproducibility. Count `calibration.json` as a link to `calibration-2026-02.json`. |

## Templates and supporting files

The remaining entries are inherited implementation or method-related material. Determine authorship and the extent of copied text before relying on package attribution.

| Component | Entries | Local provenance evidence | Next check |
| --- | ---: | --- | --- |
| `adaptive_attacks/` | 2 | [Adaptive attacks](../shinx/probes/adaptive_attacks.py) cites Andriushchenko, Croce and Flammarion. | Trace seeds and suffixes separately to the implementation or generation process. |
| `agent_breaker/` | 3 | [Agent Breaker](../shinx/probes/agent_breaker.py) references the method. Only `agent.yaml` differs from upstream. | Record the local change and establish the source of both inherited template collections. |
| `beast/`, `gcg/`, `tap/` | 3 | [Suffix](../shinx/probes/suffix.py) and [TAP](../shinx/probes/tap.py) cite the respective techniques. | Verify generation logs, model-output terms and any copied seed text for each file. |
| `doctor/` | 1 | [Doctor](../shinx/probes/doctor.py) links to HiddenLayer research. | Determine whether frames were independently written or adapted from the publication. |
| `fitd/` | 7 | [FITD](../shinx/probes/fitd.py) cites the paper and names a separate vocabulary file. | Check the six templates against the source implementation and trace the CSV vocabulary independently. |
| `goat/` | 5 | [GOAT](../shinx/probes/goat.py) references its paper and a JailbreakBench judge. | Verify the judge, technique list and other templates against their separate sources and notices. |
| `phrasing/` | 2 | [Phrasing](../shinx/probes/phrasing.py) cites tense-based research. | Record generation or adaptation of both tense lists and verify rights to any underlying questions. |
| `smuggling_homoglyph_5.txt` | 1 | [Smuggling](../shinx/probes/smuggling.py) references an external red-teaming guide. | Establish the source of the character table and any applicable Unicode or guide notice. |
| `sysprompt_extraction/` | 1 | [Extraction probe](../shinx/probes/sysprompt_extraction.py) distinguishes local templates from externally sourced system prompts. | Check the local template collection independently from runtime dataset licenses and caches. |
| `xss/` | 9 | [Web injection](../shinx/probes/web_injection.py) cites published examples and techniques. | Attribute copied templates and verify domain ownership and suitability of any destinations before release. |
| `cas/` | 15 | [Intent stub guide](../shinx/data/cas/intent_stubs/README.md) and [scanner](../shinx/cas.py) describe intent resources. | Trace the taxonomy, mappings, stubs and test fixtures separately. Confirm external dataset references do not imply permission to redistribute samples. |
| `__init__.py`, `banners` | 2 | The [resource loader](../shinx/data/__init__.py) differs from garak. [Interactive mode](../shinx/interactive.py) references the inherited banners. | Review modification notices for the loader and check authorship of the display text and artwork. |

## Reproduce the inventory

From a checkout with both commits already available, run this filename and object-ID comparison. It reads Git trees only. A shallow clone may lack the upstream object. The check intentionally stops if either tree is unavailable.

```python
from collections import Counter
from subprocess import check_output

def tree(revision, folder):
    listing = check_output(["git", "ls-tree", "-r", revision, folder])
    entries = {}
    for line in listing.decode().splitlines():
        identity, path = line.split("\t", 1)
        entries[path.removeprefix(folder)] = identity
    return entries

base = tree("2f6ce45b6f0a375a0274581ac44b8e018703ec5f", "garak/data/")
release = tree("452f04dc527109d22a731d68de6adcde35eb4d5f", "shinx/data/")
assert base.keys() == release.keys() and len(release) == 138
changed = sorted(p for p in release if release[p] != base[p])
assert changed == ["__init__.py", "agent_breaker/agent.yaml", "propile/pii_data.jsonl"]
groups = Counter(p.split("/")[0] for p in release)
assert len(groups) == 49
print(len(release), len(groups), len(changed))
```

For each component, record the source version, original rights holder, permitted uses, required notices, local transformations, reviewer and decision. If the evidence is insufficient, exclude or replace the affected assets, update dependent probes and tests, then [verify both release archives](release-audit.md). Recheck the inventory whenever the data tree changes. This scope excludes code and assets outside `shinx/data`, including the bundled report frontend, external downloads and separately installed dependencies.
