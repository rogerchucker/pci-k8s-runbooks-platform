// Static site generator for the PCI-DSS Kubernetes runbooks.
// Reads runbooks/*.md (with frontmatter), renders to a self-contained static
// site under dist/. No runtime dependencies beyond `marked` at build time.
import { readFileSync, readdirSync, writeFileSync, mkdirSync, rmSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { marked } from "marked";

const __dir = dirname(fileURLToPath(import.meta.url));
const ROOT = join(__dir, "..");
const SRC = join(ROOT, "runbooks");
const OUT = join(ROOT, "dist");

// --- tiny frontmatter parser (handles strings, numbers, and ["a","b"] arrays)
function parseFrontmatter(raw) {
  const m = raw.match(/^---\n([\s\S]*?)\n---\n?([\s\S]*)$/);
  if (!m) return { meta: {}, body: raw };
  const meta = {};
  for (const line of m[1].split("\n")) {
    const mm = line.match(/^(\w+):\s*(.*)$/);
    if (!mm) continue;
    let [, k, v] = mm;
    v = v.trim();
    if (v.startsWith("[")) {
      meta[k] = v.replace(/^\[|\]$/g, "").split(",")
        .map((s) => s.trim().replace(/^["']|["']$/g, "")).filter(Boolean);
    } else if (/^\d+$/.test(v)) {
      meta[k] = Number(v);
    } else {
      meta[k] = v.replace(/^["']|["']$/g, "");
    }
  }
  return { meta, body: m[2] };
}

// Rewrite intra-runbook links: (slug) -> (slug.html)
const SLUGS = new Set();
function collect() {
  const files = readdirSync(SRC).filter((f) => f.endsWith(".md")).sort();
  const docs = files.map((f) => {
    const { meta, body } = parseFrontmatter(readFileSync(join(SRC, f), "utf8"));
    return { file: f, meta, body };
  });
  docs.forEach((d) => SLUGS.add(d.meta.slug));
  return docs.sort((a, b) => (a.meta.order ?? 99) - (b.meta.order ?? 99));
}

// Rewrite markdown links of the form ](slug) to ](slug.html) for known slugs,
// done as a preprocess step so we don't fight marked's renderer internals.
function rewriteLinks(body) {
  return body.replace(/\]\(([a-z0-9-]+)\)/g, (m, slug) =>
    SLUGS.has(slug) ? `](${slug}.html)` : m);
}

function esc(s) {
  return String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
}

function sidebar(docs, active) {
  const groups = {};
  for (const d of docs) (groups[d.meta.category || "Other"] ??= []).push(d);
  let html = "";
  for (const [cat, items] of Object.entries(groups)) {
    html += `<div class="nav-group"><div class="nav-cat">${esc(cat)}</div>`;
    for (const d of items) {
      const cls = d.meta.slug === active ? ' class="active"' : "";
      const num = d.meta.order > 0 ? `<span class="num">${d.meta.order}</span>` : "";
      html += `<a${cls} href="${d.meta.slug}.html">${num}${esc(d.meta.title)}</a>`;
    }
    html += `</div>`;
  }
  return html;
}

function page({ title, content, docs, active, prev, next }) {
  const pills = (m) => (m.pci || []).map((p) => `<span class="pci">PCI ${esc(p)}</span>`).join("");
  const cur = docs.find((d) => d.meta.slug === active);
  const navfoot = `<div class="pager">${
    prev ? `<a class="prev" href="${prev.meta.slug}.html"><span>← Previous</span><b>${esc(prev.meta.title)}</b></a>` : "<span></span>"
  }${
    next ? `<a class="next" href="${next.meta.slug}.html"><span>Next →</span><b>${esc(next.meta.title)}</b></a>` : "<span></span>"
  }</div>`;
  return `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<title>${esc(title)} · PCI-K8s Runbooks</title>
<link rel="stylesheet" href="assets/style.css">
</head>
<body>
<button id="menu" aria-label="Menu">☰</button>
<aside class="sidebar">
  <div class="brand"><a href="overview.html"><span class="logo">⬡</span><div><b>PCI-K8s Runbooks</b><small>Operating Kubernetes for a PCI-DSS e-commerce platform</small></div></a></div>
  <div class="search"><input id="q" type="search" placeholder="Search runbooks…" autocomplete="off"><div id="results"></div></div>
  <nav>${sidebar(docs, active)}</nav>
  <div class="sidefoot">PCI DSS v4.0 · ${docs.length - 1} runbooks</div>
</aside>
<main>
  <article class="doc">
    ${cur ? `<div class="pills">${pills(cur.meta)}</div>` : ""}
    ${content}
    ${navfoot}
  </article>
  <footer>Generated from version-controlled markdown · This site is itself deployed using the hardening practices it documents (non-root, read-only FS, NetworkPolicy, resource limits).</footer>
</main>
<script src="assets/search-index.js"></script>
<script src="assets/app.js"></script>
</body>
</html>`;
}

function build() {
  rmSync(OUT, { recursive: true, force: true });
  mkdirSync(join(OUT, "assets"), { recursive: true });
  const docs = collect();

  const index = [];
  docs.forEach((d, i) => {
    const content = marked.parse(rewriteLinks(d.body));
    const prev = docs[i - 1];
    const next = docs[i + 1];
    const html = page({ title: d.meta.title, content, docs, active: d.meta.slug, prev, next });
    writeFileSync(join(OUT, `${d.meta.slug}.html`), html);
    // search index: strip tags, collapse whitespace
    const text = d.body.replace(/```[\s\S]*?```/g, " ").replace(/[#>*`|_\-]/g, " ")
      .replace(/\s+/g, " ").trim().slice(0, 4000);
    index.push({
      slug: d.meta.slug, title: d.meta.title, category: d.meta.category || "",
      summary: d.meta.summary || "", pci: d.meta.pci || [], text,
    });
  });

  // index.html -> overview
  writeFileSync(join(OUT, "index.html"),
    `<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="0; url=overview.html"><link rel="canonical" href="overview.html">`);

  writeFileSync(join(OUT, "assets", "search-index.js"),
    `window.RUNBOOKS=${JSON.stringify(index)};`);
  writeFileSync(join(OUT, "assets", "style.css"), readFileSync(join(__dir, "style.css")));
  writeFileSync(join(OUT, "assets", "app.js"), readFileSync(join(__dir, "app.js")));
  writeFileSync(join(OUT, "healthz"), "ok\n");

  console.log(`Built ${docs.length} pages -> ${OUT}`);
}

build();
