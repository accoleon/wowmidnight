/**
 * code-comment-markers.ts - the framework's C++ comments carry no history markers (item, run, patch or
 * slice number, date, evidence count; framework/lib/code-comment-markers.mjs).
 *
 *     bun run tools/tests/code-comment-markers.ts              fixtures, then the trinitycore clone
 *     bun run tools/tests/code-comment-markers.ts --fixtures   fixtures only (hermetic, the fast tier)
 *
 * The clone scan reads the comment lines `refs/heads/bots` adds over `origin/master` in `src` and `tests`
 * (C++ files) and fails on any marker. Exit 1 on a fixture or clone failure.
 */
import { spawnSync } from "node:child_process";
import { mkdtempSync, mkdirSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { codeCommentMarkers } from "../hooks/guidance-rules.ts";
import { addedCommentHits } from "../../framework/lib/code-comment-markers.mjs";
import { annotateTreeAdds, integrationGuards } from "../../framework/lib/guards.mjs";

let fail = 0;
const ok = (good: boolean, msg: string) => {
  if (!good) fail = 1;
  console.log(`${good ? "ok   " : "FAIL "} ${msg}`);
};

const BAD_CPP = [
  "// fixed for item 1143",
  "// run 3 party 0B stood still",
  "// the item-227 gather hold",
  "// the run-4/5 fallback was removed in run 7",
  "int x; // item #1143 regression",
  "/* patch 0078 adds the column */",
  " * measured on run 12",
  "// slice 571 wrote it",
  "// see #1234",
  "// repro i1034 only",
  "// measured 2026-10-13",
  "/* Runs 20 of 20 passed */",
];
const GOOD_CPP = [
  "// Arcane Missiles (5143) procs",
  "// Rank 2 of Frostbolt",
  '    Log("item 1143");',
  'LoadFile("i1034.txt");',
  'auto s = "run 12"; // the label',
  "std::string path = \"2026-10-13\";",
  "// a reason the code cannot show: the client caches 4096 entries",
  "int n = 1'000'000; // digit separators are not quotes",
  " */",
  "// Kurzen Cage##4154",
  "// item 58117 has one loot row",
];
for (const l of BAD_CPP) ok(codeCommentMarkers(l, "cpp").length > 0, `selftest: cpp marker found in ${JSON.stringify(l)}`);
for (const l of GOOD_CPP) ok(codeCommentMarkers(l, "cpp").length === 0, `selftest: cpp clean ${JSON.stringify(l)}`);
ok(codeCommentMarkers("/* a\n * item 1143\n */\nint item1143;", "cpp").join() === "item 1143", "selftest: a block comment body is read across lines");
ok(codeCommentMarkers("-- run 12 data\nSELECT '-- item 12';\nINSERT INTO t VALUES ('i1034'); -- 2026-10-13", "sql").join() === "run 12,2026-10-13", "selftest: sql -- comments only");
ok(codeCommentMarkers("INSERT INTO t VALUES ('a\\'s b', '-- item 471');", "sql").length === 0, "selftest: sql backslash-escaped quote keeps the string open");
ok(codeCommentMarkers("INSERT INTO t VALUES ('a\\'s b', 'x'); -- item 471", "sql").join() === "item 471", "selftest: sql comment after a backslash-escaped string is found");

{
  const moved = "diff --git a/a.cpp b/a.cpp\n--- a/a.cpp\n+++ b/a.cpp\n@@ -3 +2,0 @@\n-    return 1; // as of patch 12.0.1\n@@ -9,0 +8,2 @@\n+    return 1; // as of patch 12.0.1\n+    return 2; // item 1143\n";
  const got = addedCommentHits(moved, () => "cpp").map((h) => h.marker).join();
  ok(got === "item 1143", `selftest: a line the diff moves is not an added marker, a new one is (${got})`);
}

// The diff reader and the integration blocker, against a throwaway repository.
const scratch = mkdtempSync(join(tmpdir(), "code-comment-markers-"));
try {
  const git = (...a: string[]) => spawnSync("git", ["-C", scratch, "-c", "user.name=t", "-c", "user.email=t@t", ...a], { encoding: "utf8" });
  git("init", "-q", "-b", "bots");
  mkdirSync(join(scratch, "src"), { recursive: true });
  mkdirSync(join(scratch, "sql/updates/world/master"), { recursive: true });
  writeFileSync(join(scratch, "src/a.cpp"), "// applied item 571 history stays\nint a;\n");
  writeFileSync(join(scratch, "sql/updates/world/master/old.sql"), "-- run 12 history stays\nSELECT 1;\n");
  git("add", "-A");
  git("commit", "-q", "-m", "base");
  git("checkout", "-q", "-b", "slice/x");
  writeFileSync(join(scratch, "src/a.cpp"), "// applied item 571 history stays\nint a;\n/* the cache holds\n * item 1143 rows\n */\n// Arcane Missiles (5143) procs\nLog(\"item 1143\");\n");
  writeFileSync(join(scratch, "sql/updates/world/master/new.sql"), "-- 2026-10-13 fix\nSELECT 1;\n");
  writeFileSync(join(scratch, "notes.txt"), "// item 1143 outside any checked path\n");
  git("add", "-A");
  git("commit", "-q", "-m", "work");
  git("checkout", "-q", "bots");
  const runner = {
    cfg: { branch: "bots", tree: scratch },
    gitc: (args: string[]) => {
      const r = git(...args);
      return { code: r.status ?? 1, out: r.stdout ?? "" };
    },
  };
  const targets = annotateTreeAdds(runner, [{ name: "slice/x" }]) as { name: string; commentMarkers: { file: string; line: number; marker: string }[] }[];
  const got = targets[0].commentMarkers.map((h) => `${h.file}:${h.line}:${h.marker}`).sort().join(" ");
  ok(got === "sql/updates/world/master/new.sql:1:2026-10-13 src/a.cpp:4:item 1143", `selftest: the guard sees only ADDED marked comment lines (${got})`);
  const d = { framework: { applies: true }, strays: [], tree: { dirty: [] }, slices: [] };
  const g = integrationGuards(d, [{ ...targets[0], state: "ready" }]);
  ok(g.blockers.some((b: string) => /src\/a\.cpp:4 "item 1143"/.test(b)), "selftest: integrationGuards refuses an added marker, naming file:line");
  const clean = integrationGuards(d, [{ name: "slice/y", state: "ready", commentMarkers: [] }]);
  ok(!clean.blockers.some((b: string) => /history marker/.test(b)), "selftest: a branch with no added marker is not refused");
} finally {
  rmSync(scratch, { recursive: true, force: true });
}

if (!process.argv.includes("--fixtures")) {
  const clone = join(import.meta.dir, "../../trinitycore");
  const run = (...a: string[]) => spawnSync("git", ["-C", clone, ...a], { encoding: "utf8", maxBuffer: 1 << 28 });
  const base = run("merge-base", "origin/master", "bots");
  if (base.status !== 0) ok(false, `clone: no merge-base of origin/master and bots (${(base.stderr ?? "").trim()})`);
  else {
    const diff = run("diff", "-U0", "--no-color", "--no-ext-diff", base.stdout.trim(), "bots", "--", "src", "tests");
    if (diff.status !== 0) ok(false, `clone: git diff failed (${(diff.stderr ?? "").trim()})`);
    else {
      const hits = addedCommentHits(diff.stdout, (p) => (/\.(?:cpp|h|hpp|inl)$/.test(p) ? "cpp" : undefined));
      for (const h of hits) console.log(`FAIL  ${h.file}:${h.line}: "${h.marker}"  ${h.text.slice(0, 100)}`);
      ok(hits.length === 0, `trinitycore bots: ${hits.length} comment line(s) with a history marker in the framework's added C++ (a comment states the mechanism or a reason, never item/run/patch/slice numbers or dates)`);
    }
  }
}
process.exit(fail);
