/**
 * observe-db-nudge - the soft nudge from single `observe <slice> db` calls to one `observe <slice> check
 * <file>` batch, for a wow_slice run. The PreToolUse adapter (`claude-pretooluse.ts`) counts the db calls a
 * run makes; past NUDGE_AFTER it returns a warning as additional context, never a refusal.
 *
 * The count is kept per run in `$RUNTIME_ROOT/hooks/observe-db/<run key>.count`: the run key is the hook
 * input's `agent_id`, or the session id plus agent type when the input carries none. Counter files older
 * than PRUNE_MS are removed on the next write.
 */
import { mkdirSync, readFileSync, readdirSync, statSync, unlinkSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";

export const NUDGE_AFTER = 8;    // the first nudge is on db call NUDGE_AFTER + 1
export const NUDGE_EVERY = 5;    // then on every NUDGE_EVERY-th call after it
const PRUNE_MS = 3 * 24 * 3600 * 1000;

// `observe <target> db` in command position (start, after `;`/`&`/`|`/`(`/`$(`/a newline/`then`/`do`),
// past a path prefix. Run on executableText(): quoted SQL is masked, so a query naming `observe` never counts.
const DB_CALL_RE = /(?:^|[\n;&|(]|\$\(|\bthen\b|\bdo\b)\s*(?:\S*\/)?observe\s+(?!-)\S+\s+db(?=[\s;&|)]|$)/g;

/** How many `observe <target> db` calls the (executable text of the) command makes. */
export function dbCallsIn(exe: string): number {
  return [...exe.matchAll(DB_CALL_RE)].length;
}

/** The nudge text for the run's db-call total, or undefined while the run is under the threshold / between nudges. */
export function nudgeText(total: number, added: number): string | undefined {
  // a command that adds several calls nudges when any of them lands on a nudge count
  for (let n = total - added + 1; n <= total; n++) {
    if (n > NUDGE_AFTER && (n - NUDGE_AFTER - 1) % NUDGE_EVERY === 0)
      return (
        `observe-nudge: this run has made ${total} single \`observe <slice> db\` calls. ` +
        "Put the remaining assertions in one check file and run it in one call: " +
        "`observe <slice> check <file>` (`db [<database>] \"<sql>\" <op> <value>` and " +
        "`log [<logname>] \"<regex>\" <op> <n>` lines; `observe <slice> check --help`), kept at " +
        "stacks/active/<slice>/tree/docs/evidence/<set>/<name>.check and rerun as acceptance. " +
        "This is a warning, not a refusal."
      );
  }
  return undefined;
}

export type DbCounter = (key: string, added: number) => number;

function runtimeRoot(root: string): string {
  const rt = process.env.RUNTIME_ROOT;
  return rt && rt.length ? rt : join(dirname(root), "wowmidnight-runtime");
}

/** The run's counter key: `agent_id`, else session id + agent type (concurrent runs in one session then share it). */
export function runKey(agentId: string | undefined, session: string | undefined, agent: string): string {
  const raw = agentId && agentId.length ? agentId : `${session ?? "nosession"}-${agent}`;
  return raw.replace(/[^A-Za-z0-9._-]/g, "_");
}

/** The file-backed counter: adds `added` to the run's count and returns the new total. */
export function fileCounter(root: string): DbCounter {
  return (key, added) => {
    const dir = join(runtimeRoot(root), "hooks", "observe-db");
    mkdirSync(dir, { recursive: true });
    const file = join(dir, `${key}.count`);
    let n = 0;
    try {
      n = Number(readFileSync(file, "utf8").trim()) || 0;
    } catch {
      // first db call of the run
    }
    n += added;
    writeFileSync(file, `${n}\n`);
    const now = Date.now();
    for (const f of readdirSync(dir)) {
      const p = join(dir, f);
      try {
        if (now - statSync(p).mtimeMs > PRUNE_MS) unlinkSync(p);
      } catch {
        // raced with another prune
      }
    }
    return n;
  };
}
