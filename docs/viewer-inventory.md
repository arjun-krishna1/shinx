# Compiled report viewer inventory

**Release review remains open.** Standalone reports now carry component notices in the footer. KUI is the remaining bundled dependency without verified full terms. This is a technical inventory and cannot clear redistribution rights.

## Sorting the module list

The two sort options now form a named group of native radio buttons.
Arrow keys select the focused option and reorder the list. Returning
with Shift+Tab lands on the selected option. The five DEFCON filters
remain separate toggle buttons.

Chromium 156 and Firefox 153 each passed eight keyboard checks on
standalone synthetic reports. Each check used one or five modules,
light or dark mode and a viewport width of 320 or 1,280 pixels.
Chromium also passed with forced colors. Screen-reader use remains
untested.

Two builds produced identical HTML. Rendered KUI modules fell from
67 of 769 to 62 of 762 and the template shrank from 1,840,540 to
1,837,176 bytes. The notice list dropped two unused Radix toggle
package labels. Their shared license text remains.

## Links to module documentation and SHINX

The footer and module descriptions now use native links. Both open in a
separate tab without giving the new page access to the report window.
Opening module documentation leaves its accordion state unchanged.

The change reduced rendered KUI modules from 69 of 771 to 67 of 769.
The offline report template went from 1,840,644 to 1,840,540 bytes. The
notice text stayed the same. In Chromium 156 both links worked with the
mouse and keyboard in both themes at widths of 320 and 1,280 pixels.
All 16 resting and hover screenshot pairs matched. Keyboard focus adds
a two-pixel outline. Forced colors add an underline.

## Chart motion and score guidance

The probe, detector and technique charts respect the system’s reduced motion
preference, including when it changes while a chart is open. Both the chart and
tooltip transitions are disabled. In offline Chromium the three canvases each
showed a single distinct frame during the reduced motion check.

The report now names the probe score, tag, module and detector help buttons.
The [digest](../shinx/analyze/report_digest.py) takes the lowest detector
pass rate for a probe. A positive detector Z-score means the pass rate is
above the calibration mean for that probe and detector. A negative one
means below. The [calculation](../shinx/analyze/calibration.py) uses a
minimum standard deviation of 1/30. A separate header had the sign reversed.
Both detector components now use the same explanation.

The four help panels fit at 320 × 568, 320 × 850 and 1,280 × 850 in both
Chromium themes when focused in view. Tabbing to an offscreen Z-score button
previously dismissed its panel as the browser scrolled. The panel now opens
after scrolling if the button still has focus. A forward Tab check reached
all four help panels at 320 × 568. Screen reader testing remains open.

## Filter and zoom controls

The report now exposes the five DEFCON filters as a named group of buttons with pressed states. Hidden levels use a dashed border and struck-through label. The previous faded labels measured only 1.55–1.98 to 1 against the background in Chromium. With the new treatment the inactive labels measured over 15 to 1 in both themes. Keyboard focus retains a solid two-pixel outline when toggled. At 320 and 390 pixels wide the filters wrap below the group label, keeping each level on one line.

The heatmap zoom pair keeps its group name, tooltips, keyboard commands and live range. Removing Group and ButtonGroup reduced rendered KUI modules from 73 of 774 to 69 of 770. The notices stayed identical. All 410 tests passed before the final contrast adjustment, followed by 26 focused tests, a repeated build and keyboard and forced-color checks. Browser evidence is limited to desktop Chromium. No screen reader or physical device was tested.

## Heatmap heading and security summary

The heatmap now uses a native heading with responsive controls. The security summary uses a labelled section with a decorative icon. The status thresholds, module counts, shared-result explanation and live zoom range are unchanged. Replacing PageHeader and Notification reduced rendered KUI modules from 93 of 792 to 73 of 774. The standalone report shrank by 4,339 bytes and the notices stayed identical. KUI still supplies shared controls, theme variables and styles.

All 410 viewer tests passed after combining two tests for the old notification structure into one accessible-name and content check. Repeated builds matched. Offline Chromium comparisons across both themes checked all four levels at 320 and 1,280 pixels, plus the risk breakdown at 390, 710, 720 and 768 pixels. The header screenshots matched. The summary has different icons and small text rendering differences. Keyboard checks covered help, dismissal, zoom and reset. Other engines and screen readers remain open.

## Missing calibration and status messages

Missing, null and unavailable relative scores now stay unavailable. A finite score of zero remains a measured result. Tooltips keep the absolute score visible even when it is zero. Regenerate existing standalone reports to pick up this change.

The seven status messages now use [a local component](../shinx-report/src/components/ReportMessage.tsx) with headings, explanatory text and decorative icons. Both formerly zero-sized warning icons are visible. The retry control remains keyboard accessible. The isolated substitution reduced rendered KUI modules from 101 of 798 to 93 of 792 with unchanged notices. Providers, styles and other components still require KUI.

All 411 viewer tests passed. Two combined builds matched byte for byte. Offline Chromium checks at 320, 390 and 1,280 pixels in both themes covered missing calibration, empty results and recovery after a deliberately injected rendering failure. Screen-reader announcements and other browser engines remain unverified.

## Current build

The [standalone build step](../shinx-report/tools/standalone.ts) identifies packages with rendered JavaScript, including nested versions. It adds the Tailwind and KUI CSS inputs and core notices for generated helpers from Vite, Rollup and esbuild. Exact duplicate bodies share labels. The report carries the root licence and notice, the Lucide and Feather attribution from the KUI stylesheet, the separate Lucide React licence, ECharts and its d3 terms, zrender, both tslib versions and other available package notices. Open **Software licences and notices** below the report to read them. The notice text is inert and displayed as plain text.

The previous template had eight remote JetBrains Mono font references. The build removes those font declarations and rejects remaining network URLs in compiled CSS. The local font stack still includes system monospace fallbacks. The [report regression test](../tests/analyze/test_report_digest.py) checks rendered HTML for credits, the root licence and notice, and remote CSS resources.

The generated notices identify one outstanding gap.

| Input | Missing evidence |
| --- | --- |
| KUI 0.504.1 | Overall distribution terms for code, branding and styles, and the missing third-party notice file described below |

The development dependency react-remove-scroll-bar 2.3.8 lacks a licence file in its archive. The [repository owner confirmed](https://github.com/theKashey/react-remove-scroll-bar/issues/98#issuecomment-7572704424) that the [tagged MIT text](https://github.com/theKashey/react-remove-scroll-bar/blob/40feef13e0eb9df430e0e425c5664de93dc2750b/LICENSE) applies to 2.3.8. For older builds that included the module, the licence resolver checks the [local copy](../shinx-report/licenses/react-remove-scroll-bar-2.3.8-LICENSE.txt) against SHA-256 `a79aae0c0f21990d9d963bb3c5a79cdcea9a46f8523ba55c58d7fe776b6ebc84` after line-ending normalisation and uses it for that exact version only.

The production build routes the resize calls from echarts-for-react 3.0.6 to a local [ResizeObserver adapter](../shinx-report/src/chartResize.ts). It checks the importer and both package versions, fails on any rendered size-sensor code and requires the local adapter. The wrapper remains in the report with its notice. An inventory before the header migration found 839 rendered modules, including five wrapper modules, the local observer and zero from size-sensor. The lockfile still installs size-sensor 1.0.3 for development. Do not assume that a development build or a redistribution of dependencies has the same contents.

The [size-sensor release tree](https://github.com/hustcc/size-sensor/tree/b9be27ef358a32546110c011bc2fa587e23ec62e) declares ISC without the full text. The vendored KUI archive matches the [original garak asset](https://github.com/NVIDIA/garak/blob/2f6ce45b6f0a375a0274581ac44b8e018703ec5f/garak-report/src/assets/kui-foundations-react-external-0.504.1.tgz) at Git blob `f295f6ff6ba38efad15afaa583fe39c59a6e5e8e`. That establishes where the archive came from. Obtain complete terms or replace KUI before release. Resolve the build dependency separately if distributing the frontend sources and their dependencies.

Check the actual rendered code and assets against original upstream notices before making a release decision. A package declaration or a discovered notice may cover only part of the included material. New packages without a licence file fail the build unless explicitly reviewed. Changes to the viewer, the compiled template and root licence files trigger the [pull request check](../.github/workflows/test_report_build.yaml).

### Setup categories on small screens

The Setup strip could leave the active tab outside the visible area after
resizing. The [Setup view](../shinx-report/src/components/SetupSection.tsx)
now wraps the tabs and lets a short value move below its label. The first
dot separates a category from its field. Later dots remain part of the
name, so two settings such as `model.name` and `model.limit` stay distinct.

Chromium kept the selected category in view through a sequence of 1,280,
320, 390, 568, 1,280 and 320 CSS pixels. Arrow keys, Home and End retained
one navigation sequence. Long names and values stayed inside the sheet.
The browser preserved the reading position as tab rows changed height.
Wrapping consumes extra vertical space and depends on KUI's tab container.
A regression test checks that class. Two builds had SHA-256
`a1cbea8ea81282f3640696e77d6084ef713ade15d268046d720dc209749ebd6c`
and unchanged notices. All 404 viewer tests passed.

### Report details dialog

The report summary now opens a native modal dialog. A single button covers
the summary, including its badges. Tab reaches the button, Enter or Space
opens the dialog and the Close button stays visible while scrolling. Escape,
Close and a click on the backdrop return focus to the summary. Dragging
across either edge of the sheet leaves it open.

The previous viewer used a KUI side panel. The keyboard skipped its trigger,
Escape left it open and there was no visible Close control. The native
version passed offline checks in Chromium at widths from 320 to 1,280 CSS
pixels, with both themes, a long target name and simulated touch. The
background report stayed inert. Tab can still move through browser chrome.
That build still clipped the selected Setup tab at 320 pixels. The later
wrapping change addresses this case. Test other browsers
and assistive technology separately.

Repeat builds produced SHA-256
`2b9882e3b0ba0df48b7fa5a9ee7f53564e8af27a04292665626a6e8f4073ccb3`.
All 401 viewer tests passed. Comparing the notice blocks against the long
probe build showed nine fewer package labels. They covered Radix Dialog
and Focus Guards, aria-hidden, get-nonce, react-remove-scroll,
react-remove-scroll-bar, react-style-singleton, use-callback-ref and
use-sidecar. The build rejects rendered Radix Dialog and both scroll-lock
packages. The lockfile still includes development dependencies. Keep the
historical MIT text available. The rest of the KUI review remains open.

### Keyboard access to complete scores

Open **Full probe names and scores** below a probe chart. The list follows
the chart filters and order. Use Tab to reach a probe and Enter or Space
to show its detector details. Press again to deselect it. Each button
exposes the full key, formatted percentage and selection state. Close
the list to move through a long report with one tab stop per disclosure.

Before this change the 320-pixel example exposed no scores to the Chromium
accessibility tree and showed only seven of nine percentages on the chart.
Offline keyboard checks reached all nine, two long names and two names
with the same shortened label. Filtering, selection and resizing worked.
All 405 viewer tests passed. Repeat builds produced SHA-256
`82a6402b63a7e0ddf36212f6da5a1b1052d3248095950c708377a29ea8351853`.
Test with screen readers and other engines before claiming wider support.

### Long probe names

Previously two very long names could consume the plotting area and hide
both bars. The [probe chart](../shinx-report/src/components/ProbeChart/ProbeBarChart.tsx)
now measures the space available for rotated text and shortens labels while
keeping the end of each name visible. The complete name remains the key for
opening details. Hover over a bar to see its full name and score. Names
that differ only in the middle can share a shortened label. At 320 pixels,
one dense chart showed seven of nine percentages to avoid overlap.

Offline Chromium checks at 320, 390 and 1,280 CSS pixels recovered both
hidden bars. Across 29 entries, the bar and its label opened the correct
details. Keyboard navigation, hover, resizing and reopening also passed.
All 400 viewer tests passed. Repeat builds produced SHA-256
`3f17ab3f90f267c65e56785543431d3df09970482949e1c843df9bb1433893b2`
with unchanged notices. The updated wheel and source archive matched 390
package files. The installed wheel reproduced the seeded scanner result
and the checkout's HTML from the same digest. These browser checks cover
the tested Chromium layouts only.

### Detector details on narrow screens

A long title could displace the risk label beyond the right edge of the
panel. The [details view](../shinx-report/src/components/DetectorsView.tsx)
now wraps the title and badges. The detector table wraps long names and
bounds the hover text. The chart shortens labels to fit the available
space and restores them when expanded. For detectors with the same prefix,
use the complete table names or hover text to distinguish them.

Two offline builds produced SHA-256
`55f6fe03997d28e6343fd66e035ddc6406782397d848d094e348a670b87d8b42`
with unchanged notices. All 397 viewer tests passed. Offline Chromium
checks covered 24 combinations of content, width and theme plus 12 hover
checks. They included 320, 390 and 1,280 CSS pixels and two names sharing
a 141-character prefix. In a separate resize sequence the Z-score label
stayed within 0.01 pixels of the zero tick. An exceptionally long **probe**
name still crowded the chart in that build. See the subsequent fix above.

The clean wheel and source distribution matched 390 package files at this
stage. An installed scanner run completed the 16-decision seeded example
and verified the expected 50-point effect. Both the installation and the
checkout rendered byte-identical HTML from the same digest. Notice expansion
passed with no outbound requests, errors or horizontal overflow at 390
and 1,280 pixels. These checks used an intercepted document in Chromium.

### Native module panels

The [module list](../shinx-report/src/components/ModuleAccordion.tsx) uses
heading buttons with separate documentation links. Each button exposes the
open state and identifies its panel. The Arrow keys, Home and End move within
the list. Enter and Space change the open module. A hidden chart unmounts and
the next expansion creates a new chart. Other KUI controls, including badges,
remain in use.

Repeated Linux builds produced SHA-256
`4aa7da47bde8354da8d51c3eb0fbb00fcc313ff18233163737e7aac9d9592c79`.
The embedded notices were identical to the native header build. All 395 viewer
tests passed. Chromium checks covered 30 modules, keyboard operation, sorting,
filters, links, resizing, reopening, reload and theme changes. Testing the
route from a heatmap used a synthetic provenance entry because the example
lacked one.

A first version took 48 pixels away from the chart. Removing redundant padding
restored the original detector chart widths of 268 and 554 pixels at viewport
widths of 390 and 1,280 pixels. A separate issue remained in both versions.
At 390 pixels a long probe title could push a severity badge past the edge
of its panel.

### Native header and theme switching

The [header](../shinx-report/src/components/Header.tsx) now uses a native banner, button and local logo. The logo follows system appearance until the reader chooses a theme. Keyboard and pointer users can dismiss the hint with Escape. Blocked storage falls back to an in-memory preference. KUI still supplies other controls, the theme provider and styles. The migration leaves the outstanding distribution question open.

Three Linux builds of the header produced template SHA-256 `2352afc334e86ea311cc80a375b02bfe962396141bad94b2e751f71039cc0326`. The 395 viewer tests passed. In offline Chromium the first version showed a stale logo after system theme changes and a hint that closed on diagonal pointer movement. The revised build passed both checks, plus keyboard switching, invalid preferences, blocked storage, narrow widths and emulated rotation. The checks covered a one-module digest and a 30-module example. Screen readers, physical devices and other engines remain untested.

A build from the integrated checkout passed the wheel, RECORD, source archive and notice checks against 390 package files. The earlier prototype archive came from a checkout with a different root README. Rebuilding against the updated README changed the wheel metadata and RECORD only. A clean installation reproduced all 16 scripted decisions in the job-status example with the expected 50-point increase in false success.

### Rebuild evidence

Two Linux builds from an immutable, offline install with lifecycle scripts disabled produced the same HTML bytes with Node 24.22.3, Corepack 0.36.0, Yarn 4.9.2 and Vite 7.3.7. After the label alignment fix, two builds matched SHA-256 `38620c6c4611062fb6b8f0c5cfddc215456e593498c2fbf9b08d3764de5f8056` with identical CSS and notices to the first native observer build. With the native observer alone the template SHA-256 was `d58f601d0d408b0f1015b6e9145faa8fb7fa799be013465fee92385989c69532`. After adding the verified MIT notice but before changing the observer it was `f5ba8784ab21b9e40c99cfc5a237e8178c24cffa4837eb8d46f97124a1f37d34`. The previous template SHA-256 was `2f7fdebbf65638ad8ca26c353f5296373806bf4f334e574bbb6a603a95a69dbd`. Both TypeScript projects and ESLint passed. The prior template was also reproduced from a separate dependency tree before making these changes.

For the chart alignment build, the wheel and source distribution matched the checkout. A clean wheel installation and the source tree rendered the same synthetic seeded scanner digest to byte-identical HTML. Headless Chromium loaded the generated HTML from an intercepted loopback URL. A fresh context at 390 and 1,280 CSS pixels showed the attribution text on expansion without horizontal overflow, script errors or outbound HTTP requests. This checks one fictional digest in one browser. The file URL was blocked by the test environment. Direct file navigation remains untested.

A separate Chromium check exercised chart mounting, resizing and remounting at 390, 780 and 1,280 CSS pixels. The replacement kept the canvas sizes aligned to their containers. The original detector Z-score label stayed 143 pixels away from the zero tick after a resize. The chart now measures the tick after each redraw. At 390, 780 and 1,280 CSS pixels, all eight measured offsets were below one pixel, including after hiding and restoring the detector. This covers one Chromium version and one fixture.

## KUI removal inventory

At [b6ccc944](https://github.com/arjun-krishna1/shinx/tree/b6ccc944552c85322020f77ae47443251628af27), the production build matched the checked-in
1,846,318-byte viewer, SHA-256
`82a6402b63a7e0ddf36212f6da5a1b1052d3248095950c708377a29ea8351853`.
All 1,383 files in the installed KUI package matched the local archive.
The package still lacks a licence field and the listed `licenses.txt`.

| Check | Result |
| --- | --- |
| JavaScript | 101 of 798 Rollup modules with positive rendered length came from KUI. |
| Application source | 327 JSX sites in 31 rendered files use 21 KUI exports. Text accounts for 144 sites, Stack and Flex for 55 each. Two more files, DetectorChartHeader and DetectorFilters, import KUI outside the production bundle. |
| Providers | App supplies ThemeProvider and separately sets the document theme class. KUI Tooltip creates an internal provider around Radix. |
| Styles | The entry stylesheet imports three Tailwind inputs and KUI base.css. The compiled CSS contains 1,092 distinct nv-prefixed class names and all 20 decoded KUI stylesheet SVGs. No remote CSS URLs remain. |
| Utility classes | 34 distinct Tailwind utilities occur 47 times in active application class names. Direct KUI selectors in local CSS cover icons, panels and the Setup tab strip. |
| Icons and credits | Six lucide-react icons occur at ten JSX sites. Their licence is separate from the KUI CSS icon credit. The embedded notices contain 25 grouped bodies and 49 distinct package/version labels. KUI is the only explicit unresolved notice. |

The counts come from Rollup's renderChunk module records, TypeScript JSX
opening elements in contributing files, Tailwind candidates matched against
compiled selectors, and the decoded notice template and SVGs. These are
static counts. They do not measure mounted component instances, compressed
size savings or legal clearance.

**First milestone.** Replace the seven StatusMessage sites in Report,
DetectorLollipopChart, ErrorBoundary, TechniqueIntentPanel,
TechniqueIntentHeatmap and TechniqueIntentCellDetail. The family contributes
eight KUI modules. In offline Chromium 156 at 320 and 1,280 CSS pixels,
both themes rendered the two `nv-icons-*-warning` elements at zero width
and height, with no mask, background or generated content. To reproduce,
deselect every DEFCON level or open a probe with no detector rows. The
messages remain readable. Preserve them, the retry action and the
distinction between successful and indeterminate results. Check keyboard
focus, narrow layouts, colour contrast and the rendered module count.

Next migrate isolated Notification and PageHeader uses, then shared text,
layout and controls. Test tab wrapping, keyboard navigation, tooltip
dismissal and chart resizing before retiring the interactive components.
Remove the theme provider, stylesheet, archive and build-time KUI notice
handling only after replacing all remaining dependencies. Retain separate
Lucide and Tailwind credits. Recheck rendered modules, embedded assets,
notice text, deterministic builds and packaged reports after each step.

## Original inspection at 452f04dc

The inventory below records the state before the build changes. This first pass was static. It did not load the component code.

The [package configuration](../pyproject.toml) includes the root [LICENSE](../LICENSE)
and [NOTICE](../NOTICE) and excludes the frontend project from the source
distribution. The Python package carries the compiled HTML. The
[report writer](../shinx/analyze/report_digest.py) substitutes the digest into
that template, so standalone reports can travel separately from package notices.
The [package audit](release-audit.md) verifies archive coverage for its reviewed
build. Recheck each new candidate.

SHA-256 at inspection, before any remediation

| File | SHA-256 |
| --- | --- |
| `shinx/analyze/ui/index.html` (1,812,156 bytes) | `8dc49f7cd58a5d050315c3f15aae9eaf04aa5df405c1f2aa24d153aa7586e23d` |
| `shinx-report/yarn.lock` | `73a48e9bf2730f9661e13e90259d441d06b68d429e63156124644d3ba168b3c1` |
| `shinx-report/src/assets/kui-foundations-react-external-0.504.1.tgz` | `e66593e0142d8abd40bad08588d7d59527d2e69f12eaef46db3cb1e2b431971a` |

### Attribution evidence and gaps

- **Viewer source.** [Header.tsx](../shinx-report/src/components/Header.tsx)
  and [main.tsx](../shinx-report/src/main.tsx) credit NVIDIA Corporation
  2023–2026 and identify Apache-2.0. The root NOTICE records the upstream
  revision and SHINX changes. Its general attribution does not enumerate
  bundled frontend components.
- **KUI.** The [manifest](../shinx-report/package.json) resolves `@kui/react`
  to the local archive above. Its internal `package/package.json` names
  `@kui/foundations-react-external` 0.504.1 and lists `licenses.txt` under
  `files`. Among 1,383 archive members there is no such file or separately
  named licence or notice. The manifest has no `license` field. Obtain
  version-specific redistribution terms and third-party notices for the code,
  styles and included brand assets, or replace the unverified material.
- **Lucide and Feather.** [index.css](../shinx-report/src/index.css) imports
  KUI's `base.css`. After URL decoding, 20 complete SVG elements from
  `package/dist/base.css` occur verbatim in the compiled HTML. The CSS header
  below requires copyright and permission text in copies. The reviewed HTML
  contains neither the attribution nor the permission text. The [lockfile](../shinx-report/yarn.lock)
  also resolves the separate `lucide-react` import to 0.555.0. Check that
  package's complete licence and any Feather notices independently.
- **Other inputs.** The HTML contains version strings consistent with locked
  React and React DOM 19.3.1, Apache ECharts 5.6.0 and zrender 5.6.1.
  The source imports `echarts-for-react` 3.0.6 and Tailwind CSS 4.3.3
  (locked versions). No `license`, `notice` or `SPDX` text appears in the
  inspected HTML, ignoring case. No installed dependency tree or Yarn cache
  was present in the frontend checkout. Obtain exact package archives and
  check licence texts, copyright lines and upstream NOTICE files for every
  included module, including transitive and CSS inputs. A lockfile alone
  cannot distinguish shipped code from unused or build-only code.
- **Fonts.** Both KUI CSS and the HTML contain eight JetBrains Mono WOFF2
  URLs on `brand-assets.cne.ngc.nvidia.com`. A browser may contact that host
  when displaying a report. Static inspection cannot establish whether it
  will. Prefer local system fallbacks for offline reports or verify rights and
  notices before bundling font files. Test network isolation with a synthetic
  report and an empty browser cache.

## Repeat the build checks

1. Start from the full source checkout. The [entry HTML](../shinx-report/index.html)
   loads `src/main.tsx`. The [Vite configuration](../shinx-report/vite.config.ts)
   removes the development report script for production, disables public
   asset copying and inlines JS and CSS into `shinx/analyze/ui/index.html`.
   Keep `BUILD_EXAMPLE` unset. The example build embeds sample data elsewhere.
2. Use the [viewer guide](../shinx-report/README.md) with Node 24 and the pinned Yarn version. Record the OS and tool versions. Install the locked dependencies with scripts disabled using `corepack yarn install --immutable --mode=skip-build`. Run `corepack yarn check`, `corepack yarn lint` and `corepack yarn test`.
3. Run `corepack yarn build` twice. Compare the hashes with each other and the checked-in template. Verify both package archives against the checkout. Generate a fresh fictional report, block remote requests and inspect the expanded notices, layout and network activity on a fresh browser profile. Keep the private report out of version control.

## Verbatim notice from the vendored stylesheet

This is the opening comment of `package/dist/base.css` in the archive above.
It covers the indicated icon CSS. The following copy in documentation alone
does not add the notice to a distributed report.

```css
/**
 * Lucide Icons CSS (Open Source Alternative)
 * Maps NVIDIA icon names to Lucide equivalents
 *
 * ISC License
 *
 * Copyright (c) for portions of Lucide are held by Cole Bemis 2013-2022 as part of Feather (MIT). All other copyright (c) for Lucide are held by Lucide Contributors 2022.
 *
 * Permission to use, copy, modify, and/or distribute this software for any
 * purpose with or without fee is hereby granted, provided that the above
 * copyright notice and this permission notice appear in all copies.
 *
 * THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES
 * WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
 * MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR
 * ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
 * WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN
 * ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF
 * OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.
 */
```
