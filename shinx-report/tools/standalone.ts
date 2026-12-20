import { createHash } from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import type { Plugin } from "vite";

// These pinned inputs lack a top-level licence file. Keep the gaps visible.
// A new missing file requires review instead of silently losing attribution.
const unresolved = new Set(["@kui/foundations-react-external@0.504.1"]);

function text(file: string) {
  return fs.readFileSync(file, "utf8").replaceAll("\r\n", "\n").trimEnd();
}

function header(file: string) {
  const match = text(file).match(/^\/\*[^]*?\*\//);
  if (!match?.[0].includes("Copyright")) throw new Error("Missing notice in " + file);
  return match[0];
}

function notices(directories: Set<string>, root: string) {
  const grouped = new Map<string, Set<string>>();
  function add(label: string, body: string) {
    if (!grouped.has(body)) grouped.set(body, new Set());
    grouped.get(body)!.add(label);
  }
  add("SHINX", text(path.join(root, "../NOTICE")));
  add("SHINX", text(path.join(root, "../LICENSE")));
  // Generated helpers such as the modulepreload polyfill have no package
  // module in the final Rollup chunk. Keep the core tool notices too.
  for (const tool of ["vite", "rollup", "esbuild"]) {
    const directory = path.join(root, "node_modules", tool);
    const meta = JSON.parse(text(path.join(directory, "package.json")));
    const license = text(path.join(directory, "LICENSE.md"));
    add(
      tool + "@" + meta.version,
      license.split("# Licenses of bundled dependencies")[0].trimEnd()
    );
  }
  for (const dir of directories) {
    const meta = JSON.parse(text(path.join(dir, "package.json")));
    const label = meta.name + "@" + meta.version;
    const names = fs
      .readdirSync(dir)
      .filter(file => /^(?:licen[cs]e|notice|copyrightnotice)(?:\.(?:txt|md))?$/i.test(file));
    // The maintainer confirmed this text for the published 2.3.8 archive.
    // https://github.com/theKashey/react-remove-scroll-bar/issues/98#issuecomment-7572704424
    if (label === "react-remove-scroll-bar@2.3.8") {
      const file = path.join(root, "licenses/react-remove-scroll-bar-2.3.8-LICENSE.txt");
      const body = fs.readFileSync(file, "utf8").replaceAll("\r\n", "\n");
      if (
        createHash("sha256").update(body).digest("hex") !==
        "a79aae0c0f21990d9d963bb3c5a79cdcea9a46f8523ba55c58d7fe776b6ebc84"
      ) {
        throw new Error("Review changed licence for " + label);
      }
      add(label, body.trimEnd());
    } else if (!names.some(file => /^licen[cs]e/i.test(file))) {
      if (!unresolved.has(label)) throw new Error("Review licence for " + label);
      add(
        label,
        "Package declaration: " +
          (meta.license ?? "unspecified") +
          ". No top-level licence file was supplied. Review remains open."
      );
    }
    for (const file of names) add(label, text(path.join(dir, file)));
    if (meta.name === "echarts") add(label + " / d3", text(path.join(dir, "licenses/LICENSE-d3")));
    if (meta.name === "zrender") add(label, header(path.join(dir, "lib/zrender.js")));
    if (meta.name === "class-variance-authority")
      add(label, header(path.join(dir, "dist/index.js")));
  }
  add("Lucide icons in KUI CSS", header(path.join(root, "node_modules/@kui/react/dist/base.css")));
  const content = [...grouped]
    .map(([body, labels]) => [...labels].sort().join(", ") + "\n\n" + body)
    .sort()
    .join("\n\n----------------------------------------\n\n");
  // Inert text in a template survives export without entering the React root.
  const escaped = content.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
  return '<template id="shinx-notices"><pre>' + escaped + "</pre></template>";
}

/** Keep font requests out of the report and carry notices with every copy. */
export function standalone(root: string): Plugin {
  const directories = new Set<string>();
  const adapter = path.join(root, "src/chartResize.ts");
  let renderedAdapter = false;
  return {
    name: "shinx-standalone",
    apply: "build",
    // Only the pinned wrapper uses the bind/clear contract implemented here.
    resolveId: {
      order: "pre",
      handler(source, importer) {
        if (source !== "size-sensor") return;
        const wrapper = path.join(root, "node_modules/echarts-for-react");
        if (!importer || path.normalize(importer) !== path.join(wrapper, "esm/core.js"))
          throw new Error("Unexpected size-sensor importer");
        const sensor = createRequire(importer).resolve("size-sensor/package.json");
        if (
          JSON.parse(text(path.join(wrapper, "package.json"))).version !== "3.0.6" ||
          JSON.parse(text(sensor)).version !== "1.0.3"
        )
          throw new Error("Review the chart observer for the new dependency versions");
        return adapter;
      },
    },
    buildStart() {
      renderedAdapter = false;
      directories.clear();
      // CSS inputs may have no surviving JavaScript modules.
      for (const name of ["tailwindcss", "@kui/react"]) {
        directories.add(path.join(root, "node_modules", name));
      }
    },
    renderChunk(_code, chunk) {
      for (const [id, info] of Object.entries(chunk.modules)) {
        if (!info.renderedLength) continue;
        if (/[/\\]node_modules[/\\]size-sensor[/\\]/.test(id))
          throw new Error("Unexpected size-sensor code in the standalone viewer");
        if (
          /\/node_modules\/(?:@radix-ui\/react-dialog|react-remove-scroll(?:-bar)?)\//.test(
            id.replaceAll("\\", "/")
          )
        )
          throw new Error("Unexpected dialog or scroll-lock dependency in the standalone viewer");
        if (path.normalize(id) === adapter) renderedAdapter = true;
        if (id.startsWith("\0")) continue;
        // Match the innermost package so multiple versions retain their own notices.
        const dir = id.match(/^(.+\/node_modules\/(?:@[^/]+\/)?[^/]+)\//)?.[1];
        if (dir) directories.add(path.normalize(dir));
      }
    },
    generateBundle: {
      order: "post",
      handler(_options, bundle) {
        if (!renderedAdapter) throw new Error("Missing chart observer in the viewer");
        const html = bundle["index.html"];
        if (
          html?.type !== "asset" ||
          typeof html.source !== "string" ||
          !html.source.includes("</body>")
        ) {
          throw new Error("Expected the single-file viewer");
        }
        // Restrict edits to compiled CSS. Leave scripts and example data intact.
        const markup = html.source.replace(/<style\b[^>]*>[^]*?<\/style>/gi, style => {
          const local = style.replace(/@font-face\s*\{[^{}]*\}/gi, face =>
            face.includes("https://brand-assets.cne.ngc.nvidia.com/assets/fonts/jetbrains-mono/")
              ? ""
              : face
          );
          if (/url\(\s*["']?(?:https?:)?\/\//i.test(local)) {
            throw new Error("External stylesheet asset in standalone report");
          }
          return local;
        });
        const suffix = markup.lastIndexOf("</body>");
        html.source =
          markup.slice(0, suffix) + notices(directories, root) + "\n  " + markup.slice(suffix);
      },
    },
  };
}
