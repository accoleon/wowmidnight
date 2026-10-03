#!/usr/bin/env bun
//
// registry.mjs — validate tools/traps/registry.jsonl and render docs/traps-index.md.
//
// `docs/traps.md` is the narrative (verbatim history, edited only with a counted edit note); this is
// its machine-readable companion: one record per trap, naming the guard that enforces it and the test
// that proves the guard. Query it with the read surface, `tools/traps/traps` (`list`/`search`/`show`/
// `vocab`) or the `wow_traps` device - `show <id>` returns one record plus its narrative section, so
// the 58 KB narrative is never read whole. The rules that make it worth having:
//
//   * `enforced` needs a guard *and* a test, and the test must be listed in the always-run
//     SH_ALL/BUN_ALL arrays of tools/tests/run-all.sh — so a guard cannot be quietly deleted, and an
//     enforced claim cannot point at a test nobody runs (a path left in a comment or only in the
//     `--fast` tier is not proof);
//   * `guard`     needs a guard (a code path that removes the hazard) but no test yet;
//   * `advisory`  needs a `why` (no in-repo signal to guard);
//   * `obsolete`  needs a `note` (kept for the record).
//
// Every record's `anchor` must be a `## ` heading in docs/traps.md, so a record cannot drift to a
// section that no longer exists — and every `## ` section must be claimed by a record, so a new
// section cannot be silently omitted from the index. `--write` regenerates the index; without it the
// index is checked for drift (what run-all runs).
//
// Usage: bun tools/traps/tests/registry.mjs [--write]

import { existsSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const ROOT = fileURLToPath(new URL("../../../", import.meta.url));
const REGISTRY = `${ROOT}tools/traps/registry.jsonl`;
const TRAPS = `${ROOT}docs/traps.md`;
const RUN_ALL = `${ROOT}tools/tests/run-all.sh`;
const INDEX = `${ROOT}docs/traps-index.md`;

const STATUSES = new Set(["enforced", "guard", "advisory", "obsolete"]);

const errors = [];
const bad = (msg) => errors.push(msg);

const records = readFileSync(REGISTRY, "utf8")
  .split("\n")
  .filter((l) => l.trim() !== "")
  .map((l, i) => {
    try {
      return JSON.parse(l);
    } catch (e) {
      bad(`registry.jsonl:${i + 1}: not JSON (${e.message})`);
      return null;
    }
  })
  .filter(Boolean);

const trapsText = readFileSync(TRAPS, "utf8");
const anchors = new Set(
  [...trapsText.matchAll(/^## (.+)$/gm)].map((m) => m[1].trim()),
);
const runAllText = readFileSync(RUN_ALL, "utf8");

// The always-run arrays are the authority for "this test is part of the guard suite". A path that
// survives only in a comment, or only in the `--fast` tier, is not proof: the full run could drop the
// suite and an `enforced` claim would still look satisfied.
const suiteEntries = (name) => {
  const block = runAllText.match(new RegExp(`^${name}=\\(\\n([\\s\\S]*?)^\\)$`, "m"));
  return block ? block[1].split("\n").map((l) => l.replace(/#.*$/, "").trim()).filter(Boolean) : [];
};
const listedTests = new Set([...suiteEntries("SH_ALL"), ...suiteEntries("BUN_ALL")]);

// Reverse anchor direction: only registry -> docs was checked, so a section added to docs/traps.md
// with no record stayed invisible in the index (that is how `Bot sessions and packet noise` was
// missing). `Contents` is the table of contents, not a trap section.
const claimedAnchors = new Set(records.map((r) => r.anchor));
for (const anchor of anchors) {
  if (anchor !== "Contents" && !claimedAnchors.has(anchor)) {
    bad(`docs/traps.md section '${anchor}' has no registry record`);
  }
}

const seen = new Set();
for (const r of records) {
  const id = r.id ?? "<no id>";
  if (!r.id) bad("a record has no id");
  if (seen.has(r.id)) bad(`${id}: duplicate id`);
  seen.add(r.id);
  if (!STATUSES.has(r.status)) bad(`${id}: unknown status '${r.status}'`);
  if (!r.anchor) bad(`${id}: no anchor`);
  else if (!anchors.has(r.anchor)) bad(`${id}: anchor not a ## heading in docs/traps.md: '${r.anchor}'`);

  const checkGuard = (spec) => {
    const i = spec.lastIndexOf(":");
    const path = i === -1 ? spec : spec.slice(0, i);
    const symbol = i === -1 ? null : spec.slice(i + 1);
    if (!existsSync(`${ROOT}${path}`)) {
      bad(`${id}: guard file missing: ${path}`);
      return;
    }
    if (symbol && !readFileSync(`${ROOT}${path}`, "utf8").includes(symbol)) {
      bad(`${id}: guard symbol '${symbol}' not found in ${path}`);
    }
  };

  if (r.status === "enforced" || r.status === "guard") {
    if (!r.guard) bad(`${id}: status '${r.status}' needs a guard`);
    else checkGuard(r.guard);
  }
  if (r.status === "enforced") {
    if (!r.test) {
      bad(`${id}: status 'enforced' needs a test`);
    } else {
      if (!existsSync(`${ROOT}${r.test}`)) bad(`${id}: test file missing: ${r.test}`);
      else if (!statSync(`${ROOT}${r.test}`).isFile()) bad(`${id}: test is not a file: ${r.test}`);
      if (!listedTests.has(r.test)) {
        bad(`${id}: test not in the always-run arrays (SH_ALL/BUN_ALL) of tools/tests/run-all.sh: ${r.test}`);
      }
    }
  }
  if (r.status === "advisory" && !r.why) bad(`${id}: status 'advisory' needs a why`);
  if (r.status === "obsolete" && !r.note) bad(`${id}: status 'obsolete' needs a note`);
}

const rank = { enforced: 0, guard: 1, advisory: 2, obsolete: 3 };
const rows = [...records]
  .sort((a, b) => (rank[a.status] - rank[b.status]) || a.anchor.localeCompare(b.anchor) || a.id.localeCompare(b.id))
  .map((r) => `| \`${r.id}\` | ${r.anchor} | ${r.status} | ${r.guard ? `\`${r.guard}\`` : "—"} | ${r.test ? `\`${r.test}\`` : "—"} |`)
  .join("\n");

const counts = records.reduce((a, r) => ((a[r.status] = (a[r.status] ?? 0) + 1), a), {});
const index = `# Traps index

Generated from \`tools/traps/registry.jsonl\` by \`tools/traps/tests/registry.mjs --write\` — do not edit.
The narrative for each trap is in [\`traps.md\`](traps.md); this is which guard enforces it and which
test proves the guard (\`enforced\`), which has a guard but no test yet (\`guard\`), which has no in-repo
signal to guard and stays prose (\`advisory\`), and which is kept only for the record (\`obsolete\`).

Query it with \`tools/traps/traps list|search|show <id>|vocab\` (or the \`wow_traps\` device);
\`show\` slices one record's narrative section out of \`traps.md\`, so the narrative is read on demand.

${records.length} records: ${Object.entries(counts).map(([k, v]) => `${v} ${k}`).join(", ")}.

| trap | section | enforcement | guard | test |
|---|---|---|---|---|
${rows}
`;

if (process.argv.includes("--write")) {
  writeFileSync(INDEX, index);
  console.log(`registry: wrote docs/traps-index.md (${records.length} records)`);
} else if (!existsSync(INDEX) || readFileSync(INDEX, "utf8") !== index) {
  bad("docs/traps-index.md is out of date — run: bun tools/traps/tests/registry.mjs --write");
}

if (errors.length > 0) {
  for (const e of errors) console.error(`FAIL  ${e}`);
  console.error(`\nregistry: ${errors.length} problem(s) across ${records.length} records`);
  process.exit(1);
}
console.log(`registry: ${records.length} records OK (${Object.entries(counts).map(([k, v]) => `${v} ${k}`).join(", ")})`);
