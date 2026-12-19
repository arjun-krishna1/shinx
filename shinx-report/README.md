# SHINX report viewer

[SHINX](https://github.com/arjun-krishna1/shinx) uses this React and TypeScript app to render interactive scan reports. The Python package includes the compiled HTML, so people opening a report need only a browser.

## Build and check the viewer

Use Node.js 22.12+ or 24 with Corepack. From the repository root, run

```sh
cd shinx-report
corepack yarn install --immutable --mode=skip-build
corepack yarn check
corepack yarn lint
corepack yarn test
corepack yarn build
```

The production build writes a self-contained template to `../shinx/analyze/ui/index.html`. Commit the regenerated template with viewer changes. The Python report builder substitutes the digest array for `__SHINX_INSERT_HERE__` when generating the final report. After installing SHINX, render a saved scan with

```sh
python -m shinx.analyze.report_digest -r results.report.jsonl -o results.html
```

Open `results.html` locally. Treat reports as private because they can contain target responses and configuration details.

Expand **Software licences and notices** at the bottom of a standalone report to inspect bundled attributions. The development server omits the production notice block. The [viewer inventory](../docs/viewer-inventory.md) documents the remaining licence gaps and offline checks.

## Develop with sample data

Run `corepack yarn build:example` to embed the supplied `extracted_digest.json` in `dist/index.html`. Open this file locally or use `corepack yarn preview` with an explicit `--outDir dist`. The example preserves the original garak run metadata, including the wire field `garak_version`, to exercise compatibility with existing reports.

For live editing, generate a local script from the same sample, then run Vite.

```sh
mkdir -p public/reports
node -e "console.log('window.reportsData = ' + JSON.stringify([require('./extracted_digest.json')]))" > public/reports/reports.js
corepack yarn dev
```

The viewer reads the first digest in `window.reportsData`. The local reports directory is ignored by Git and excluded from production builds.

## Attribution

This viewer is adapted from [NVIDIA garak](https://github.com/NVIDIA/garak). SHINX changes the branding, package and build paths, and report template integration. The original copyright notices remain in the source. See the [Apache 2.0 license](../LICENSE).

© 2023–2025 NVIDIA Corporation
