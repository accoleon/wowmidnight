import { spawn } from "node:child_process";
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
 * and kept, never destroyed, and a held stack (roadmap item 430) is skipped too, because the
 * orchestrator owns that reap - so the two together cannot kill work in progress.
 *
 * It fails open and quiet: it speaks only when the sweep actually reaped something or left a held
 * stack awaiting review, because a reaper that blocks a session start, or that reports every time it
 * does nothing, is worse than the leftovers.
 * The sweep is therefore detached (a `session_start` handler that awaited it could stall a session
 * for the full `TIMEOUT_MS`): the start returns at once and the report is delivered, from the
 * background, only if and when the sweep actually reaped something.
 */

/** Far beyond the 50-minute slice cap; see the header. */
const STALE_HOURS = "2";
/** A reap is a worktree, a 5.5 GiB datadir and three containers (~4.4 s each); bounded, not tight. */
const TIMEOUT_MS = 180_000;

/**
 * Fire the sweep detached and return immediately. `stack.sh rm --stale` removes a worktree, a 5.5 GiB
 * reflinked datadir and three containers per stack, so it can run for minutes; the child is unref'd,
 * its output is collected in the background and the report is sent only when the sweep reaped
 * something. The kill timer is the only bound on a sweep that hangs (`-lc` + detached keeps it alive
 * past this session if it must).
 */
function sweepDetached(cwd: string, pi: HookAPI): void {
  const child = spawn("bash", ["-lc", `./stack.sh rm --stale ${STALE_HOURS}`], {
    cwd,
    detached: true,
    stdio: ["ignore", "pipe", "pipe"],
  });
  const chunks: string[] = [];
  child.stdout?.on("data", (chunk: unknown) => chunks.push(String(chunk)));
  child.stderr?.on("data", (chunk: unknown) => chunks.push(String(chunk)));
  const timer = setTimeout(() => {
    try {
      child.kill("SIGKILL");
    } catch {
      // The sweep already exited; nothing left to bound.
    }
  }, TIMEOUT_MS);
  timer.unref?.();
  const report = () => {
    clearTimeout(timer);
    try {
      const out = chunks.join("").trim();
      if (out.length === 0) return;
      const reaped = /reaped\s+(\d+)/.exec(out);
      const held = /held\s+(\d+)/.exec(out);
      const reapedCount = reaped === null ? 0 : Number(reaped[1]);
      const heldCount = held === null ? 0 : Number(held[1]);
      // A held stack was skipped and awaits review (roadmap item 430): surface it too.
      if (reapedCount === 0 && heldCount === 0) return;
      pi.logger?.info?.(`stack-reaper: ${out.replace(/\n+/g, " | ")}`);
      // Idle delivery appends without starting a turn; `display` renders it straight away.
      pi.sendMessage({ customType: "stack-reaper", content: out, display: true });
    } catch {
      // Fail open: a report that cannot be delivered must never surface as an error.
    }
  };
  child.on("close", report);
  child.on("error", () => clearTimeout(timer));
  child.unref();
}

export default function hook(pi: HookAPI): void {
  // Deliberately synchronous: the sweep is detached, so a session start never waits on it.
  pi.on("session_start", () => {
    try {
      const cwd = process.cwd();
      // The hook is project-scoped, but it is loaded by path resolution: stay inert anywhere that is
      // not this repository.
      if (!existsSync(join(cwd, "stack.sh"))) return;
      sweepDetached(cwd, pi);
    } catch {
      // Fail open: a sweep that cannot run must never keep a session from starting.
    }
  });
}
