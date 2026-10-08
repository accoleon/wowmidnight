import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { join } from "node:path";
import type { HookAPI } from "@oh-my-pi/pi-coding-agent/extensibility/hooks";

/**
 * slice-hygiene - tell a session what the last one left behind, at session start.
 *
 * Why this exists as a mechanism instead of a rule: `framework/work.sh hygiene` prints the branch-set
 * line and `tools/status/status.sh` carries it as a probe, but a session that never runs either still
 * leaves the work silently - measured 2026-10-08, when **88** `slice/*` branches had accumulated (8
 * ready, 31 stale, and 6 of the stale ones holding commits whose only copy they were) and no output any
 * session was likely to read said so. The residue is legible exactly at the START of the next session,
 * which is where this fires.
 *
 * It speaks ONLY when a branch needs a human:
 *
 *   * `attention:` - a ready branch nobody replayed, or a stale branch carrying commits that landed
 *     nowhere else (the branch is then the only copy, and `prune` will not touch it), or
 *   * any stale branch at all - `integrate` refuses a stale base, and the remedy splits by class: one
 *     whose own commits landed nowhere else is the only copy (`prune` keeps it), one whose work is all
 *     in `bots` is a ref leftover `prune` clears.
 *
 * A `hold/*` branch and an integrated leftover are deliberately silent: both are documented end states,
 * and a hook that reports every session is one nobody reads.
 *
 * It fails open and quiet. The scan is detached - a `git cherry` over every branch costs ~25 s when a
 * branch cut before a rebase of `bots` is present (351 commits including the `sql/old` deletion) and a
 * `session_start` handler that awaited it would stall the session for exactly that long. It never blocks,
 * never errors out loud, and the scan it runs is read-only.
 */

/** `work.sh hygiene` is the whole scan (~25 s worst case); bounded so a wedged git cannot leak a child. */
const TIMEOUT_MS = 120_000;
const CMD = "./framework/work.sh hygiene";

/**
 * The scan's own two signals, from the text `work.sh hygiene` prints - nothing else is a reason to speak.
 * `null` means "nothing to say", which is the answer for a clean set, a held-only set, and any output the
 * scan did not actually produce (a failed spawn, a moved format - fail quiet, never guess).
 */
export function hygieneSignal(text: string): string | null {
  const slices = /^slices\s*:\s*\d+\s*\((\d+) ready, (\d+) stale, /.exec(text);
  if (!slices) return null;
  const ready = Number(slices[1]);
  const stale = Number(slices[2]);
  if (ready === 0 && stale === 0) return null;
  // A stale branch with nothing un-landed is a ref leftover `prune` CLEARS (its verdict is
  // `missing.length ? keep : prune`, and `missing` filters `git cherry`'s `+` subjects - for a stale
  // branch those are its own commits only, since the lineage rows are `-`). The only-copy class is the
  // one `prune` refuses and the one the report's `attention:` line names, so the two need different
  // remedies - "prune keeps them" was true of one and false of the other.
  const onlyCopy = Number(/;\s*(\d+) stale branch\(es\) hold un-landed commits/.exec(text)?.[1] ?? 0);
  const lines: string[] = [];
  const attention = /^attention: .*$/m.exec(text)?.[0];
  if (attention) lines.push(attention);
  const prunable = stale - onlyCopy;
  if (prunable > 0)
    lines.push(
      `${prunable} stale branch(es) carry nothing un-landed - \`prune\` clears those (nothing is lost; they are ref leftovers, not a deadlock)`,
    );
  return lines.length ? lines.join("\n") : null;
}

/** Run the scan detached and deliver the report only if it has something to say; see the header. */
function scanDetached(cwd: string, pi: HookAPI): void {
  const child = spawn("bash", ["-lc", CMD], {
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
      // The scan already exited; nothing left to bound.
    }
  }, TIMEOUT_MS);
  timer.unref?.();
  const report = () => {
    clearTimeout(timer);
    try {
      const out = chunks.join("");
      const signal = hygieneSignal(out);
      if (signal === null) return;
      const headline = /^slices\s*:.*$/m.exec(out)?.[0] ?? "";
      pi.logger?.info?.(`slice-hygiene: ${signal.replace(/\n+/g, " | ")}`);
      // Idle delivery appends without starting a turn; `display` renders it straight away.
      pi.sendMessage({
        customType: "slice-hygiene",
        content: `${headline}\n${signal}\n\n\`framework/work.sh hygiene\` is the whole line and \`tools/status/status.sh\` runs it as a probe.`,
        display: true,
      });
    } catch {
      // Fail open: a report that cannot be delivered must never surface as an error.
    }
  };
  child.on("close", report);
  child.on("error", () => clearTimeout(timer));
  child.unref();
}

export default function hook(pi: HookAPI): void {
  // Deliberately synchronous: the scan is detached, so a session start never waits on it.
  pi.on("session_start", () => {
    try {
      const cwd = process.cwd();
      // The hook is project-scoped, but it is loaded by path resolution: stay inert anywhere that is not
      // this repository.
      if (!existsSync(join(cwd, "stack.sh"))) return;
      scanDetached(cwd, pi);
    } catch {
      // Fail open: a scan that cannot run must never keep a session from starting.
    }
  });
}
