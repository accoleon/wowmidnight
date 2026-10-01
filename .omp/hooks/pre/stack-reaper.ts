import { execFile } from "node:child_process";
import { existsSync } from "node:fs";
import { join } from "node:path";
import type { HookAPI } from "@oh-my-pi/pi-coding-agent/extensibility/hooks";

/**
 * stack-reaper - reap slice stacks nobody owns, at session start.
 *
 * Why this exists as a mechanism instead of a rule: `AGENTS.md` tells every session to sweep the
 * leftovers with `./stack.sh rm --stale <hours>`, and the record says that is not happening - 32% of
 * the slices created 2026-09-29..10-01 were never reaped, and each leftover holds a reflinked
 * datadir, three containers and (before 2026-10-01) a builder that shrank every other build's `-j`.
 * The rule was in the contract and still lost; the sweep belongs where it cannot be forgotten.
 *
 * The threshold is deliberately *far* outside any live slice's lifetime: a `wow_slice` agent is hard
 * capped at 50 minutes (`task.maxRuntimeMs`), so a stack older than 2 h is by definition not a run in
 * flight. `stack.sh rm --stale` adds the second guard on top - a stack with bots online is reported
 * and kept, never destroyed - so the two together cannot kill work in progress.
 *
 * It fails open and quiet: it speaks only when it actually reaped something, because a reaper that
 * blocks a session start, or that reports every time it does nothing, is worse than the leftovers.
 */

/** Far beyond the 50-minute slice cap; see the header. */
const STALE_HOURS = "2";
/** A reap is a worktree, a 5.5 GiB datadir and three containers (~4.4 s each); bounded, not tight. */
const TIMEOUT_MS = 180_000;

/** Run the sweep; resolve its report only when it actually reaped something. */
function sweep(cwd: string): Promise<string | undefined> {
  const { promise, resolve } = Promise.withResolvers<string | undefined>();
  execFile(
    "bash",
    ["-lc", `./stack.sh rm --stale ${STALE_HOURS}`],
    { cwd, timeout: TIMEOUT_MS, maxBuffer: 1 << 20 },
    (err, stdout, stderr) => {
      const out = `${stdout}${stderr}`.trim();
      if (err !== null || out.length === 0) return resolve(undefined);
      const reaped = /reaped\s+(\d+)/.exec(out);
      resolve(reaped !== null && reaped[1] !== "0" ? out : undefined);
    },
  );
  return promise;
}

export default function hook(pi: HookAPI): void {
  pi.on("session_start", async () => {
    try {
      const cwd = process.cwd();
      // The hook is project-scoped, but it is loaded by path resolution: stay inert anywhere that is
      // not this repository.
      if (!existsSync(join(cwd, "stack.sh"))) return;
      const report = await sweep(cwd);
      if (report === undefined) return;
      pi.logger?.info?.(`stack-reaper: ${report.replace(/\n+/g, " | ")}`);
      // Idle delivery appends without starting a turn; `display` renders it straight away.
      pi.sendMessage({ customType: "stack-reaper", content: report, display: true });
    } catch {
      // Fail open: a sweep that cannot run must never keep a session from starting.
    }
  });
}
