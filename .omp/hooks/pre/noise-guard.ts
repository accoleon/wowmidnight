import { statSync } from "node:fs";
import { homedir } from "node:os";
import { join, resolve } from "node:path";
import type { HookAPI } from "@oh-my-pi/pi-coding-agent/extensibility/hooks";

/**
 * noise-guard - block the handful of commands that burn a context window on this project, and say
 * what to run instead. Read-only posture: it only refuses; it never rewrites a command.
 *
 * Two families: the bash rules below (five of them) and the `read` rules that follow them: one
 * refuses a whole-file read of a >100 KB record (`docs/history/`'s archives) without a range, and
 * one warns (never blocks) on a whole-file read of a known-big working document that has a cheaper
 * entry point - `ROADMAP.md`/`ROADMAP-done.md` and `docs/{dev-stacks,traps,build-tooling,
 * operations}.md` - see `BIG_DOC_HINTS`.
 *
 * Selftest: `.omp/hooks/tests/noise-guard.ts` - `bun run .omp/hooks/tests/noise-guard.ts` from the
 * repository root. It drives this hook directly (stub `pi`, captured handler, no session, no model)
 * over the recorded command shapes, which is how the 2026-10-01 path-scoping fix was verified.
 *
 * Why these five (all measured on this repo):
 *   * `grep -r`/`rg` from the repo root walks `client/` (126 GB), `data/` (30 GB) and `logs/`
 *     (rotated DBErrors) - gitignore does not protect a `-r`; the Server.log alone is ~160 `Bot.*`
 *     lines/min. Until 2026-10-01 `stacks/` was a fourth: 232 archived slice log dirs, 17 GB, mostly
 *     capped `DBErrors.log` rotations. Those were deleted and no new one is created (see *Slice
 *     layout* in `AGENTS.md`), so `stacks/` is now a few templates - the rule below still names it
 *     because excluding it costs nothing.
 *   * `tail -f`/`docker logs` with no window on the worldserver streams that same firehose into the
 *     session; `--since`/`--tail` (or `./stack.sh logs`) is what the repo's own guidance uses.
 *   * `cat`ting `DBErrors.log*` dumps megabytes of repeating world-data validation lines.
 */

/**
 * True when a recursive grep names a path argument that exists relative to the working directory
 * (`grep -rn pat configs/`), i.e. the walk is bounded by that path rather than by the repo root.
 *
 * Two rounds of false refusals shaped this. Until 2026-10-01 rule 1 tested only a directory
 * *allowlist*, so `grep -rn pat configs/` (or `framework/`, `sql/`, `.omp/`) was refused wrongly - hit
 * three times in the audit session, each time costing a retry with the same command. And a path token
 * was resolved against the harness cwd (the repo root) only, so the ordinary *scoped* form
 * `cd trinitycore/src/server && grep -rn pat game/Entities/ --include=*.cpp` was refused although the
 * named path exists. **15 of the 229** recorded scope-blocks of 2026-09-29..10-01 are the two halves
 * of that: 7 named a path under the `cd` target, and 8 were `cd <dir> && grep -rn pat .` over a
 * bounded tree (an addon directory, `dev-tools/quest-ledger`, `.omp/skills`).
 *
 * A token must contain `/`, must not be absolute and must not be a flag to count; the `statSync` is
 * what separates a real path from a pattern that happens to contain a slash. A token that does not
 * resolve (a glob, a bad path) leaves the rule as it was: blocked.
 */
function hasExplicitPathArg(cmd: string): boolean {
  const dirs = scopedDirs(cmd);
  for (const raw of cmd.split(/\s+/)) {
    const token = raw.replace(/^['"]|['"]$/g, "");
    // `.` is the scope itself. It is the protected repo root (the walk this rule exists to stop) when
    // the command did not `cd` anywhere, and a bounded tree when it did - `scopedDirs` reports a `cd`
    // to the root as *not* a scope change, so `cd /repo && grep -rn pat .` stays refused.
    if (token === "." || token === "./") {
      if (dirs.length > 1) return true;
      continue;
    }
    // Absolute tokens stay refused on purpose (reconsidered 2026-10-03): counting them let
    // `grep -rn pat /home/accoleon` pass, a walk of the repo's *parent* that includes the 126 GB
    // runtime trees. The recorded `cd "$HOME"` false block is fixed by the `$HOME`/`~` expansion in
    // `scopedDirs`, whose following path tokens are relative to the expanded directory.
    if (!token.includes("/") || token.startsWith("/") || token.startsWith("-")) continue;
    for (const dir of dirs) {
      try {
        statSync(dir === process.cwd() ? token : `${dir}/${token}`);
        return true;
      } catch {
        // not a path in this scope - keep looking
      }
    }
  }
  return false;
}

/**
 * The directories a command's path args are relative to: the harness cwd, plus the target of a `cd`
 * that precedes the grep.
 *
 * Added 2026-10-01; the measurement is in `hasExplicitPathArg`'s doc. Only a `cd` *before* the search
 * counts (a `cd` after it cannot scope it), and a `cd` to the working directory itself is not a scope
 * change - that is what keeps the repo-root `.` walk refused.
 */
function scopedDirs(cmd: string): string[] {
  const dirs = [process.cwd()];
  const searchAt = cmd.search(/\b(?:grep|egrep|fgrep|rg|ag)\b/);
  const re = /(?:^|[;&|]\s*)cd\s+([^\s&;|]+)\s*&&/g;
  let m: RegExpExecArray | null;
  let last: string | undefined;
  while ((m = re.exec(cmd)) !== null) {
    if (searchAt !== -1 && m.index > searchAt) break;
    last = m[1].replace(/^['"]|['"]$/g, "");
  }
  if (last !== undefined && last.length > 0) {
    const target = resolve(process.cwd(), expandHome(last));
    if (target !== process.cwd()) dirs.push(target);
  }
  return dirs;
}

/**
 * `~`/`$HOME`/`${HOME}` expanded the way a shell would, for the `cd` target the scope rule resolves.
 * Added 2026-10-03: the recorded false block was `cd "$HOME" && grep -rln rtk .omp/agent …`, refused
 * because the literal `$HOME` did not resolve and the paths after it could not either.
 */
function expandHome(p: string): string {
  if (p === "~") return homedir();
  if (p.startsWith("~/")) return join(homedir(), p.slice(2));
  return p.replace(/^\$\{?HOME\}?/, homedir());
}

/**
 * The *effective* command, with the user-global rtk extension's rewrite undone (added 2026-10-03).
 *
 * `~/.omp/agent/extensions/rtk.ts` ("rust token killer") is a `tool_call` handler that mutates a
 * `bash` command to an `rtk <sub>` form before this hook sees it - measured: `cat DBErrors.log`
 * arrives as `rtk read DBErrors.log` and `head -3 f` as `rtk read f --head-lines 3`. A rule keyed on
 * the reader verb (`cat|head|tail|…`) then stops matching, so the verdict depended on whether rtk was
 * installed - the same command was refused without rtk and allowed with it. Matching rules against
 * the denoised native command removes that dependence; rtk's own filtering is unaffected.
 *
 * Only a leading `rtk <sub>` is unwrapped, and only for subs whose name is the native command (rtk
 * declines to rewrite compound commands itself, and those arrive here unchanged).
 */
function denoise(cmd: string): string {
  const m = /^rtk\s+([a-z-]+)\s*([\s\S]*)$/.exec(cmd.trim());
  if (m === null) return cmd;
  const sub = m[1];
  const rest = m[2];
  if (sub === "read") {
    const ranged = /^(.*?)\s*--(head|tail)-lines\s+(\d+)\s*$/.exec(rest);
    if (ranged !== null) return `${ranged[2]} -n ${ranged[3]} ${ranged[1]}`;
    return `cat ${rest.replace(/\s+--(?:head|tail)-lines\s+\d+/g, "").trim()}`;
  }
  // The wrappers whose sub name is the native command: `rtk grep -rn pat .` is `grep -rn pat .`, with
  // rtk only filtering the output. A sub with no such native command (`rtk log`, `rtk json`) is left
  // alone - unwrapping it would invent a command the rules could misread.
  if (
    /^(?:grep|egrep|fgrep|rg|ag|find|ls|tree|git|docker|wc|diff|cat|head|tail|less|more|bat|sed|awk|strings|od|xxd)$/.test(
      sub,
    )
  ) {
    return `${sub} ${rest}`.trim();
  }
  return cmd;
}

const RULES: { test: (cmd: string) => boolean; why: string }[] = [
  {
    test: (c) =>
      /\b(?:grep|egrep|fgrep)\s+(?:-[a-zA-Z]*[rR][a-zA-Z]*\b)/.test(c) &&
      !/(?:^|\s)(?:client|data|logs|stacks|trinitycore|local_sql_fixes|tools|docs|dev-tools|src)\b/.test(c) &&
      !hasExplicitPathArg(c),
    why: "recursive grep from the repo root walks client/ (126 GB), data/ (30 GB) and logs/",
  },
  {
    test: (c) => /\b(?:rg|ag)\s+(?:--hidden\s+)?(?:\.\s*)?$/.test(c) || /\brg\s+[^|]*\s\.\s*$/.test(c),
    why: "a recursive ripgrep over the repo root walks the game client and the extracted maps",
  },
  {
    test: (c) =>
      /\btail\s+-[a-zA-Z]*f/.test(c) ||
      /\bdocker\s+logs\s+-f/.test(c) ||
      (/\bdocker\s+logs\b/.test(c) && !/--since|--tail|--until/.test(c)),
    why: "streaming/unbounded server logs",
  },
  {
    test: (c) =>
      /\b(?:cat|less|more|head|tail|bat|strings|xxd|od|rtk\s+read)\b[^|]*DBErrors\.log/.test(c) &&
      // ... unless the command redirects or writes a heredoc: appending a doc block that merely
      // quotes the filename is not a read of the firehose.
      !/(?:>>?|<<)/.test(c),
    why: "DBErrors.log* is megabytes of repeating world-data validation noise",
  },
  {
    test: (c) => /\bfind\s+\/(?:\s|$)/.test(c),
    why: "find over /",
  },
];

/**
 * The `read` counterpart of the rules above (added 2026-10-01; until then this hook was bash-only and
 * a whole-file read of an archive was one careless call away).
 *
 * `docs/history/` is the durable record and it is a *record*: 2.1 MB over 18 files, the four big ones
 * 106 KB to 628 KB (`framework-log.md` 628 KB, `roadmap-narrative.md` 508 KB,
 * `roadmap-done-narrative.md` 336 KB, `roadmap-verbatim-2026-09-30.md` 212 KB). The reader's own cap
 * (3000 lines / 50 KB per call) bounds any single call, but a whole-file read still spends thousands
 * of tokens on pure history - and nothing in the repo points *at* a line to want, while every `Ln`
 * pointer in ROADMAP.md names the line that answers a question. So: over this size, read with a range
 * (`:120-140`, `:raw:120-140`, `:-60`) or grep it. The per-file index is `docs/history/README.md`.
 */
const BIG_FILE_BYTES = 100 * 1024;
// A reader range selector at the end of the path: `:50`, `:50-200`, `:-60`, `:5-16,960-973`, `:raw`,
// `:conflicts`, and any of those with a trailing `:raw`.
const HAS_RANGE = /:(?:-?\d+(?:-\d*)?(?:,\d+(?:-\d*)?)*|raw|img|conflicts)(?::raw)?$/;
// A URL-ish source (local://, skill://, artifact://, agent://, http(s)://) is not a file size this
// hook can see - the tools behind those caps have their own limits.
const NOT_A_FILE = /^[a-z][a-z0-9+.-]*:\/\//i;

function tooBigToReadWhole(path: string): number | undefined {
  if (!path || NOT_A_FILE.test(path) || HAS_RANGE.test(path)) return undefined;
  let size: number;
  try {
    size = statSync(path).size;
  } catch {
    return undefined; // not a local file: a glob, a directory listing, a missing path
  }
  return size > BIG_FILE_BYTES ? size : undefined;
}

/**
 * Whole-file reads the guard *warns* about instead of refusing (added 2026-10-03). These are working
 * documents, not the `docs/history/` record: a change may legitimately need one in full, so a block
 * would refuse honest work - but `ROADMAP.md` (35 KB) / `ROADMAP-done.md` (80 KB) have a 3.7 KB
 * `roadmap list --brief`, and the four 13-53 KB `docs/*.md` guides are usually wanted one section at
 * a time. The warn is one line of `additionalContext` on the `read` tool call (the HookAPI's
 * non-blocking guidance channel); it never sets `block`.
 */
const BIG_DOC_HINTS: { match: RegExp; hint: string }[] = [
  {
    match: /(?:^|\/)ROADMAP(?:-done)?\.md$/,
    hint: "`python3 tools/roadmap/roadmap list --brief` (3.7 KB) or `show <#>` for one item",
  },
  {
    match: /(?:^|\/)docs\/(?:dev-stacks|traps|build-tooling|operations)\.md$/,
    hint: "read the section (`:N-M`)",
  },
];

/** The cheaper entry point for a whole-file read of a known-big working document, or undefined. */
function bigDocHint(path: string): string | undefined {
  for (const { match, hint } of BIG_DOC_HINTS) if (match.test(path)) return hint;
  return undefined;
}

export default function hook(pi: HookAPI): void {
  pi.on("tool_call", async (event) => {
    if (event.toolName === "read") {
      const path = String(event.input.path ?? "");
      const size = tooBigToReadWhole(path);
      if (size !== undefined) {
        return {
          block: true,
          reason:
            `noise-guard: ${Math.round(size / 1024)} KB. A whole-file read of a record this size spends ` +
            `thousands of tokens on history. Read a range (\`path:120-140\`, \`path:raw:120-140\`, ` +
            `\`path:-60\`), grep for the fact you want, or start at \`docs/history/README.md\` - it ` +
            `lists every file here with what it is. The Ln pointers in ROADMAP.md/ROADMAP-done.md name ` +
            `the line to read.`,
        };
      }
      // Not a record too big to read whole, but a whole-file read of a known-big *working* document
      // still has a cheaper entry point: warn (no `block`) with the one line that names it.
      const hint =
        path !== "" && !NOT_A_FILE.test(path) && !HAS_RANGE.test(path) ? bigDocHint(path) : undefined;
      if (hint !== undefined) {
        return {
          additionalContext:
            `noise-guard: a whole-file read of ${path} spends tokens on a document with a cheaper ` +
            `entry point. Cheaper: ${hint}.`,
        };
      }
      return;
    }
    if (event.toolName !== "bash") return;
    const cmd = String(event.input.command ?? "");
    if (!cmd) return;
    // Match the effective (rtk-unwrapped) command, so a rewrite cannot route around a rule.
    const effective = denoise(cmd);
    for (const rule of RULES) {
      if (!rule.test(effective)) continue;
      return {
        block: true,
        reason:
          `noise-guard: ${rule.why}. Cheaper: \`grep -rn <pat> <dir>\` with an explicit directory ` +
          `(e.g. trinitycore/src/server/game/Bots, docs/, .omp/skills), \`grep -c\` for a count, ` +
          `\`./stack.sh logs <slice>\` / \`--since <epoch>\` / \`--tail N\` for logs, the \`wow_stack\` tool ` +
          `for a slice (bounded \`logs\`/\`console\`) and \`wow_client\` for the game client, and ` +
          `\`artifact://\`/a file for anything bulky. ` +
          `Ask the user if you really need the raw stream.`,
      };
    }
  });
}
