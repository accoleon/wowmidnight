import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { join } from "node:path";
import type { HookAPI } from "@oh-my-pi/pi-coding-agent/extensibility/hooks";

/**
 * roadmap-drift - refuse to commit a roadmap whose generated regions do not match the master.
 *
 * `ROADMAP.md` / `ROADMAP-done.md` are *generated* from `roadmap/items.jsonl` by
 * `tools/roadmap/roadmap` (see `docs/roadmap-format.md`); `roadmap check` is the one verdict on whether
 * they agree. The failure this hook exists for is the quiet one: the markdown was hand-edited inside a
 * sentinel block, or the master was edited and never re-rendered, and the committed index then disagrees
 * with the record the same commit claims to update. Nothing downstream notices - the next reader just
 * gets a different answer to "what is open" than the master holds.
 *
 * It is a `tool_call` gate, not a git hook: the repository has no `core.hooksPath`, and the harness's
 * pre-execution event is where every commit in this repo actually originates. Three deliberate choices,
 * each of which keeps it from refusing honest work:
 *
 *   * **roadmap paths only.** It runs only when the *staged* set contains `ROADMAP.md`,
 *     `ROADMAP-done.md` or a `roadmap/` file - the check is a whole-repo read, and a commit that cannot
 *     touch the index must never wait for it.
 *   * **staged == working copy.** `check` reads the working tree, so the hook only speaks when the
 *     working copy of each staged roadmap path is what is about to be committed (`git diff --name-only`
 *     for that path is empty). A partially staged file is left alone rather than refused for something
 *     the commit will not contain.
 *   * **fail open.** Exit 1 (findings) blocks. Anything else - a missing tool or master, an unparseable
 *     run - is logged and allowed: this gate protects a document, and a broken helper must not be able
 *     to hold the repository's commits hostage. (Promotion is the opposite posture on purpose: there the
 *     check's absence is itself a blocker - `framework/lib/guards.mjs`.)
 *
 * Selftest: `.omp/hooks/tests/roadmap-drift.ts` - `bun run .omp/hooks/tests/roadmap-drift.ts` from the
 * repository root. It builds a disposable root with a real master and drives this factory directly
 * (stub `pi`, captured handler, no session, no model).
 */

/** The paths whose commit makes the master/region agreement worth checking. */
const ROADMAP_PATHS = /^(ROADMAP\.md|ROADMAP-done\.md|roadmap\/)/;
/** A real `git commit` invocation - not `git log`, not a string that merely mentions one. */
const GIT_COMMIT = /(?:^|[;&|]\s*|\bsudo\s+|\benv\s+(?:\S+=\S+\s+)*)git\s+(?:-C\s+\S+\s+|-c\s+\S+\s+)*commit\b/;
/** `check` is a whole-tree read; 15 s is ~40x the measured cost (0.4 s on the 273-record master). */
const TIMEOUT_MS = 15_000;

type Verdict = { block?: boolean; reason?: string } | undefined;

/** The staged paths that are roadmap files, or `null` when git itself could not answer. */
function stagedRoadmapPaths(cwd: string): string[] | null {
  const r = spawnSync("git", ["diff", "--cached", "--name-only", "--diff-filter=ACMR"], {
    cwd,
    encoding: "utf8",
    timeout: TIMEOUT_MS,
  });
  if (r.status !== 0) return null;
  return (r.stdout ?? "").split("\n").filter((p) => p !== "" && ROADMAP_PATHS.test(p));
}

/** The staged roadmap paths whose working copy is exactly what is staged. */
function fullyStagedOnly(cwd: string, paths: string[]): string[] {
  const r = spawnSync("git", ["diff", "--name-only", "--", ...paths], {
    cwd,
    encoding: "utf8",
    timeout: TIMEOUT_MS,
  });
  if (r.status !== 0) return [];
  const partial = (r.stdout ?? "").split("\n").filter(Boolean);
  return paths.filter((p) => !partial.includes(p));
}

/** `roadmap check`'s verdict: the tool's stdout when it found drift, otherwise undefined. */
function drift(cwd: string, logger?: { warn?: (m: string) => void }): string | undefined {
  const tool = join(cwd, "tools", "roadmap", "roadmap");
  const master = join(cwd, "roadmap", "items.jsonl");
  if (!existsSync(tool) || !existsSync(master)) return undefined;
  const r = spawnSync("python3", [tool, "check"], { cwd, encoding: "utf8", timeout: TIMEOUT_MS });
  if (r.status === 0) return undefined;
  const out = `${r.stdout ?? ""}${r.stderr ?? ""}`.trim();
  if (r.status === 1) return out || "the generated regions do not match the master";
  logger?.warn?.(`roadmap-drift: check exited ${r.status ?? "?"}, not blocking: ${out.split("\n")[0]}`);
  return undefined;
}

export default function hook(pi: HookAPI): void {
  pi.on("tool_call", async (event): Promise<Verdict> => {
    try {
      if (event.toolName !== "bash") return undefined;
      if (!GIT_COMMIT.test(String(event.input?.command ?? ""))) return undefined;
      const cwd = process.cwd();
      const staged = stagedRoadmapPaths(cwd);
      if (staged === null || staged.length === 0) return undefined;
      const complete = fullyStagedOnly(cwd, staged);
      if (complete.length === 0) return undefined;
      const findings = drift(cwd, pi.logger);
      if (findings === undefined) return undefined;
      return {
        block: true,
        reason:
          "roadmap drift: the generated regions in the staged roadmap file(s) do not match the master " +
          "`roadmap/items.jsonl` (edit the master, then `tools/roadmap/roadmap render`, then re-stage).\n" +
          findings,
      };
    } catch (err) {
      // Fail open: a document gate that cannot read the repository must never block a commit.
      pi.logger?.warn?.(`roadmap-drift: ${err instanceof Error ? err.message : String(err)}`);
      return undefined;
    }
  });
}
