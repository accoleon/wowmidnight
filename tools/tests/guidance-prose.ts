/**
 * guidance-prose.ts - the linted guidance files carry no history markers (tools/hooks/guidance-rules.ts).
 *
 *     bun run tools/tests/guidance-prose.ts
 *
 * A fixture self-test first, so the scanner cannot rot into always-passing; then every tracked file
 * LINTED_PATH matches. Exit 1 on any marker.
 */
import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { GUIDANCE_PATH, LINTED_PATH, addedMarkers, markers } from "../hooks/guidance-rules.ts";

let fail = 0;
const ok = (good: boolean, msg: string) => {
  if (!good) fail = 1;
  console.log(`${good ? "ok   " : "FAIL "} ${msg}`);
};

const BAD = [
  'Bots are never patched (user 2026-10-19, item 571: "there are no broken bots").',
  "Patch 0078 adds the column.",
  "Item 687 runs 2-7 were 218 minutes of waiting.",
  "the queue (#720) lands it",
  "measured 2026-10-13",
  "slice 571 wrote it",
  "see item-571",
  "patch 2026 landed",
  "| 571 | the row |",
  "see docs/history/foo.md",
  "the decision-digest format (user preference)",
  "The user wanted the table gone.",
  "Absent flag keeps NULL as before.",
  "**Status:** data path implemented",
  "## 4. Compiled data (done)",
  "Clear (planned; the verb is not implemented yet)",
  "The untried route is the client's own file.",
  "## Traps this encodes (each cost a run)",
];
const GOOD = [
  "A misbehaving bot is a framework defect: read its lines and name the roadmap item that owns it.",
  "`roadmap show N` prints one item; `delegate --item N` names the run's item.",
  "Apply `2026_09_25_02_auth.sql` with the auto-updater.",
  "Colour `&#123;` stays literal.",
  "`date +%F` prints `2026-10-19`; `run 1` in code stays.",
  "| id | name |",
  'When the user says "act on N", run the verb.',
  "The bundle is no longer a linear replay once rebased.",
  "Run `as before` in code stays.",
];
for (const t of BAD) ok(markers(t).length > 0, `selftest: flags ${JSON.stringify(t.slice(0, 40))}`);
for (const t of GOOD) ok(markers(t).length === 0, `selftest: passes ${JSON.stringify(t.slice(0, 40))}`);
ok(addedMarkers("see item 571", "see item 571 now").length === 0, "selftest: an edit keeping a marker adds none");
ok(addedMarkers("see item 571", "see item 571 and item 600").join() === "item 600", "selftest: an added marker is named");

// Which paths are guidance: an evidence set is exempt at the repo root and inside a slice's release tree.
const GUIDANCE = ["AGENTS.md", ".claude/skills/wow-roadmap/SKILL.md", "tools/traps/registry.jsonl", "stacks/active/s1/tree/README.md", "stacks/active/s1/docs/evidence/x/a.md"];
const NOT_GUIDANCE = [
  "docs/evidence/x/RAW-WINDOWS.md",
  "stacks/active/s1/tree/docs/evidence/x/RAW-WINDOWS.md",
  "stacks/active/i907-a/tree/docs/evidence/set/sub/notes.md",
  "trinitycore/README.md",
  "tools/roadmap/roadmap",
];
for (const p of GUIDANCE) ok(GUIDANCE_PATH.test(p), `selftest: guidance path ${p}`);
for (const p of NOT_GUIDANCE) ok(!GUIDANCE_PATH.test(p), `selftest: exempt path ${p}`);

const files = spawnSync("git", ["ls-files"], { encoding: "utf8" }).stdout.split("\n").filter((f) => f && LINTED_PATH.test(f));
const stringsOf = (v: unknown): string[] =>
  typeof v === "string" ? [v] : Array.isArray(v) ? v.flatMap(stringsOf) : v && typeof v === "object" ? Object.values(v).flatMap(stringsOf) : [];
let hits = 0;
for (const f of files) {
  const text = readFileSync(f, "utf8");
  // A jsonl registry is scanned by string field (one record per line), so keys and punctuation never match.
  const lines = f.endsWith(".jsonl") ? text.split("\n").map((l) => (l.trim() ? stringsOf(JSON.parse(l)).join("\n") : "")) : text.split("\n");
  lines.forEach((line, i) => {
    const found = markers(line);
    if (found.length) {
      hits++;
      console.log(`FAIL  ${f}:${i + 1}: ${found.join(", ")}`);
    }
  });
}
ok(files.length > 0 && hits === 0, `${files.length} guidance files: no dates, item/slice/patch/run numbers or user quotes`);
process.exit(fail);
