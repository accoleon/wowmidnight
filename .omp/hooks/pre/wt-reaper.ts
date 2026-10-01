import { existsSync, readdirSync, statSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import { spawn } from "node:child_process";
import type { HookAPI } from "@oh-my-pi/pi-coding-agent/extensibility/hooks";

/**
 * wt-reaper - reap the isolate mirrors `isolated: true` leaves behind, at session start.
 *
 * Why this exists as a mechanism instead of a rule: the harness creates one mirror per isolated
 * spawn at `~/.omp/wt/<id>/m` and **never removes it**. Measured 2026-10-01 (ROADMAP item 318, after
 * item 318 made `isolated: true` work again in this checkout): two spawns left two mirrors, 20 GB
 * *apparent* each (`btrfs filesystem du -s`: 38.17 GiB total, **0.00 B exclusive** - the mirror is
 * reflinked, so the disk cost is metadata; `du`, backups and any walk of `~/.omp` still pay for it,
 * 18 GB of it being `third-party-cores/`). Nothing reaped them: they are not registered
 * `git worktree`s, so `git worktree prune` never sees them.
 *
 * The threshold is deliberately far outside any spawn's lifetime: the mirror is needed while the
 * subagent runs (`task.maxRuntimeMs` caps a `wow_slice` at 50 min) and this repo's config is
 * `apply: false`, so the patch is already written to the session directory by then. A session that
 * wants `apply: true` must apply within the window - that is the tradeoff of a sweeper at all.
 *
 * Two guards keep it from touching anyone else's work, because the directory is *global* while this
 * hook is project-scoped by location:
 *  - it only runs where `stack.sh` exists (this repository);
 *  - it only deletes a mirror that contains `m/stack.sh`, i.e. a mirror **of this repository** - a
 *    concurrent spawn in another project keeps its own.
 *
 * It fails open and quiet, and never blocks the session: the removal is a detached `rm -rf` (a
 * mirror is ~10^5-10^6 files - awaiting that would stall a session start), so it reports only that
 * it started one.
 */

/** Far beyond the 50-minute spawn cap; see the header. */
const STALE_MS = 2 * 60 * 60 * 1000;

/** Stale mirrors of *this* repository. */
function staleMirrors(): string[] {
  const root = join(homedir(), ".omp", "wt");
  if (!existsSync(root)) return [];
  const cutoff = Date.now() - STALE_MS;
  const stale: string[] = [];
  for (const name of readdirSync(root)) {
    const dir = join(root, name);
    try {
      const stat = statSync(dir);
      if (!stat.isDirectory() || stat.mtimeMs >= cutoff) continue;
      // Ownership test: a mirror of this repo carries its checkout at `m/`, beside the worktree git
      // metadata the harness keeps next to it. Another project's mirror must survive untouched.
      if (!existsSync(join(dir, "m", "stack.sh"))) continue;
      stale.push(dir);
    } catch {
      // A mirror that vanished mid-scan (another session's reaper, a manual `rm`) is not an error.
    }
  }
  return stale;
}

export default function hook(pi: HookAPI): void {
  pi.on("session_start", () => {
    try {
      if (!existsSync(join(process.cwd(), "stack.sh"))) return; // stay inert outside this repo
      const stale = staleMirrors();
      if (stale.length === 0) return;
      const child = spawn("rm", ["-rf", ...stale], { detached: true, stdio: "ignore" });
      child.unref();
      const report = `wt-reaper: removing ${stale.length} stale isolate mirror(s) from ~/.omp/wt in the background (${stale.map((p) => p.split("/").at(-1)).join(", ")})`;
      pi.logger?.info?.(report);
      pi.sendMessage({ customType: "wt-reaper", content: report, display: true });
    } catch {
      // Fail open: a sweep that cannot run must never keep a session from starting.
    }
  });
}
