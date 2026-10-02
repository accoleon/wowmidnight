import { spawnSync } from "node:child_process";
import { appendFileSync, copyFileSync, mkdirSync, mkdtempSync, readFileSync, renameSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import hook from "../pre/roadmap-drift.ts";

/**
 * Selftest for the roadmap-drift pre-commit hook - the same shape as `.omp/hooks/tests/noise-guard.ts`
 * (stub `pi`, captured handler, no session, no model).
 *
 * Run from the repository root:
 *
 *     bun run .omp/hooks/tests/roadmap-drift.ts
 *
 * The fixture is a disposable root with a real master, the real `tools/roadmap/roadmap` and a real git
 * index, because every rule this hook has is about what git staged: the path filter, the
 * staged==working-copy rule and the fail-open arms are all observable only through `git diff`.
 */

type Handler = (event: {
  toolName: string;
  input: Record<string, unknown>;
}) => Promise<{ block?: boolean; reason?: string } | undefined>;

const registered: Handler[] = [];
(hook as unknown as (pi: unknown) => void)({
  on: (event: string, h: Handler) => {
    if (event === "tool_call") registered.push(h);
  },
  logger: { info: () => {}, warn: () => {} },
});

const handler = registered[0];
if (handler === undefined) {
  console.error("roadmap-drift registered no tool_call handler");
  process.exit(1);
}

const REPO = process.cwd();
const FIX = mkdtempSync(join(tmpdir(), "roadmap-drift."));
let pass = 0;
let fail = 0;
const ok = (what: string) => {
  pass += 1;
  console.log(`PASS  ${what}`);
};
const bad = (what: string, detail: string) => {
  fail += 1;
  console.log(`FAIL  ${what}${detail ? ` (${detail})` : ""}`);
};

const git = (args: string[]) => spawnSync("git", args, { cwd: FIX, encoding: "utf8" });
const roadmap = (args: string[]) => spawnSync("python3", ["tools/roadmap/roadmap", ...args], { cwd: FIX, encoding: "utf8" });
const doc = (name: string) => readFileSync(join(FIX, name), "utf8");

// ---- the fixture: a master, the real CLI, sentinel skeletons, a real index ----------------------
mkdirSync(join(FIX, "tools/roadmap"), { recursive: true });
mkdirSync(join(FIX, "roadmap"), { recursive: true });
copyFileSync(join(REPO, "tools/roadmap/roadmap"), join(FIX, "tools/roadmap/roadmap"));
const record = (key: string, lifecycle: string) =>
  JSON.stringify({
    key,
    num: Number(key),
    id: key,
    qualifier: "",
    lifecycle,
    verified: "n/a",
    note: "",
    rank: 10,
    what: lifecycle === "open" ? "the one thing left" : "",
    delivered: lifecycle === "delivered" ? "it shipped" : "",
    artifact: lifecycle === "delivered" ? "patch 0001" : "—",
    pointer: "—",
    date: lifecycle === "delivered" ? "2026-10-02" : null,
  });
writeFileSync(join(FIX, "roadmap/items.jsonl"), `${record("7", "open")}\n${record("8", "delivered")}\n`);
const sentinels = (names: string[]) =>
  [
    "# index",
    "",
    ...names.flatMap((n) => [
      `## ${n}`,
      "",
      `<!-- BEGIN roadmap:${n} (generated from roadmap/items.jsonl; edit the master, not this block) -->`,
      `<!-- END roadmap:${n} -->`,
      "",
    ]),
  ].join("\n");
writeFileSync(join(FIX, "ROADMAP.md"), sentinels(["open", "deferred"]));
writeFileSync(join(FIX, "ROADMAP-done.md"), sentinels(["done"]));
const rendered = roadmap(["render"]);
if (rendered.status !== 0) {
  console.error(`fixture render failed: ${rendered.stdout}${rendered.stderr}`);
  process.exit(1);
}
git(["init", "-q", "."]);
git(["config", "user.email", "t@t"]);
git(["config", "user.name", "t"]);
git(["add", "-A"]);
git(["commit", "-qm", "fixture"]);
// the fixture builds its own index; the hook must read THIS tree, not the repository it lives in
process.chdir(FIX);

const commit = (command = "git commit -m x") => handler({ toolName: "bash", input: { command } });

// ---- 1. it only speaks about roadmap commits ----------------------------------------------------
if ((await commit("git log --oneline -1")) === undefined) ok("a non-commit git command is allowed");
else bad("a non-commit git command is allowed", "blocked");
if ((await handler({ toolName: "edit", input: { path: "ROADMAP.md" } })) === undefined)
  ok("an edit tool call is not a commit and is allowed");
else bad("an edit tool call is allowed", "blocked");
if ((await commit()) === undefined) ok("a commit with nothing staged is allowed");
else bad("a commit with nothing staged is allowed", "blocked");

// a roadmap file staged and in sync
appendFileSync(join(FIX, "ROADMAP.md"), "\nprose outside the sentinels\n");
git(["add", "ROADMAP.md"]);
if ((await commit()) === undefined) ok("a staged roadmap file in sync with the master is allowed");
else bad("a staged roadmap file in sync is allowed", "blocked");
git(["commit", "-qm", "prose"]);

// ---- 2. the drift it exists for: a hand-edited generated region ---------------------------------
writeFileSync(
  join(FIX, "ROADMAP.md"),
  doc("ROADMAP.md").replace(
    "<!-- END roadmap:open -->",
    "| 999 | open | hand-written inside the generated block | — | — |\n<!-- END roadmap:open -->",
  ),
);
git(["add", "ROADMAP.md"]);
const blocked = await commit();
if (blocked?.block === true && /roadmap drift/.test(blocked.reason ?? "")) ok("a hand-edited generated region is refused");
else bad("a hand-edited generated region is refused", JSON.stringify(blocked));

// ---- 3. precision: a partly staged file is not refused for what it will not commit --------------
roadmap(["render"]);
git(["add", "ROADMAP.md"]);
appendFileSync(join(FIX, "ROADMAP.md"), "\nworking-copy-only drift\n");
const partial = await commit();
if (partial === undefined) ok("a working copy edited after staging is not refused (the commit's content is clean)");
else bad("a partly staged file is allowed", JSON.stringify(partial));
git(["checkout", "--", "ROADMAP.md"]);

// ---- 4. fail open ------------------------------------------------------------------------------
renameSync(join(FIX, "tools/roadmap/roadmap"), join(FIX, "tools/roadmap/roadmap.hidden"));
if ((await commit()) === undefined) ok("a missing tool fails open");
else bad("a missing tool fails open", "blocked");
renameSync(join(FIX, "tools/roadmap/roadmap.hidden"), join(FIX, "tools/roadmap/roadmap"));
renameSync(join(FIX, "roadmap/items.jsonl"), join(FIX, "roadmap/items.hidden"));
if ((await commit()) === undefined) ok("a missing master fails open");
else bad("a missing master fails open", "blocked");
renameSync(join(FIX, "roadmap/items.hidden"), join(FIX, "roadmap/items.jsonl"));

console.log(`\n=== ${pass} passed, ${fail} failed (fixture ${FIX}) ===`);
process.exit(fail === 0 ? 0 : 1);
