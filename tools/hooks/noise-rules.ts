import { readFileSync, statSync } from "node:fs";
import { homedir } from "node:os";
import { join, resolve } from "node:path";

/**
 * noise-rules - the ONE implementation of the noise-guard rules, shared by every harness adapter:
 * `.omp/hooks/pre/noise-guard.ts` (oh-my-pi) and `tools/hooks/claude-pretooluse.ts` (Claude Code).
 * Pure functions over a command string or a path; the adapters own only the event shapes.
 * The rules' rationale and measurements are the header of `.omp/hooks/pre/noise-guard.ts`.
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

/**
 * Big-source-read helpers. Slice runs grew their context 17k -> 80-174k by
 * reading 100+ line spans (`sed -n 2820,2920p SpellAuraEffects.cpp`, `cat spell_advanced_flying.cpp`)
 * through Bash. A read whose output is piped (head/grep/wc/...), redirected to a file, or sits in a
 * heredoc is bounded or not a read, so it is exempt.
 */
const SOURCE_EXT = /\.(?:cpp|cc|h|hpp|py|ts|sql|lua|dsl)$/;
const MAX_SPAN = 60;

function readIsBounded(c: string): boolean {
  return /[|>]|<</.test(c);
}

/** Total lines the command's `sed -n A,Bp` / `A,+Np` ranges print (0 when it is no such sed). */
function sedSpan(c: string): number {
  if (!/\bsed\s+(?:-\S+\s+)*-[a-zA-Z]*n/.test(c) || readIsBounded(c)) return 0;
  let total = 0;
  for (const m of c.matchAll(/(\d+),(\+)?(\d+)p/g)) {
    const a = Number(m[1]);
    const b = Number(m[3]);
    total += m[2] ? b + 1 : b - a + 1;
  }
  return total;
}

/** True when a bare `cat FILE` names a source file (known extension) of more than MAX_SPAN lines. */
function catsBigSource(c: string, cwd: string): boolean {
  if (readIsBounded(c)) return false;
  let dir = cwd;
  for (const seg of c.split(/&&|;/)) {
    const t = seg.trim();
    const cd = /^cd\s+(\S+)$/.exec(t);
    if (cd !== null) {
      dir = resolve(dir, expandHome(cd[1].replace(/^['"]|['"]$/g, "")));
      continue;
    }
    const m = /^cat\s+(?:-\S+\s+)*(\S+)$/.exec(t);
    if (m === null) continue;
    const f = m[1].replace(/^['"]|['"]$/g, "");
    if (/[$`*?{]/.test(f) || !SOURCE_EXT.test(f)) continue; // unexpandable: cannot measure, allow
    try {
      const path = resolve(dir, expandHome(f));
      if (!statSync(path).isFile()) continue;
      if (readFileSync(path, "utf8").split("\n").length > MAX_SPAN) return true;
    } catch {
      // cannot stat: allow
    }
  }
  return false;
}

/**
 * Each rule carries its own `cheaper` route: the Claude Code adapter shows only that one,
 * not the whole `CHEAPER` paragraph, so a refusal costs one sentence of context.
 */
/** The command with each quoted span replaced by a placeholder (an unterminated quote masks nothing). */
function maskQuoted(c: string): string {
  return c.replace(/'[^']*'|"(?:[^"\\]|\\.)*"/g, "__Q__");
}

/** A command word: at the start, or after `;`, `&&`, `||`, `|`, `(`, a newline, `then` or `do` (past `sudo`). */
const CMD_POS = "(?:^|[;&|(\\n]|\\b(?:then|do)\\s)\\s*(?:sudo\\s+)?";

export const RULES: { test: (cmd: string, cwd?: string) => boolean; why: string; cheaper: string }[] = [
  {
    test: (c) => sedSpan(c) > MAX_SPAN,
    // see the big-source-read helpers above.
    why: "a source span over 60 lines re-enters every later turn's context",
    cheaper: "Read with offset/limit (<=60 lines), or `rg -n <symbol> <file>` first to find the lines",
  },
  {
    test: (c, cwd = process.cwd()) => catsBigSource(c, cwd),
    // whole-file `cat` of a source file over 60 lines.
    why: "a whole source file over 60 lines re-enters every later turn's context",
    cheaper: "Read with offset/limit (<=60 lines), or `rg -n <symbol> <file>` first to find the lines",
  },
  {
    test: (c) =>
      /\b(?:grep|egrep|fgrep)\s+(?:-[a-zA-Z]*[rR][a-zA-Z]*\b)/.test(c) &&
      !/(?:^|\s)(?:client|data|logs|stacks|trinitycore|local_sql_fixes|tools|docs|dev-tools|src)\b/.test(c) &&
      !hasExplicitPathArg(c),
    // Re-measured 2026-10-11 (item 447): since item 318 the runtime trees are symlinks `grep -r` does
    // not follow, so the walk is trinitycore/ (with its .git) and stacks/ - 14.8 s, not 126 GB.
    why: "recursive grep from the repo root takes ~15 s (it walks trinitycore/ with its .git, and stacks/)",
    cheaper: "`rg <pat> <dir>` (milliseconds), or name a directory: `grep -rn <pat> trinitycore/src/server/game/Bots`, `docs/`, `.omp/skills`",
  },
  {
    test: (c) => /\b(?:rg|ag)\s+(?:--hidden\s+)?(?:\.\s*)?$/.test(c) || /\brg\s+[^|]*\s\.\s*$/.test(c),
    // rg from the root is fast (8 ms, 2026-10-11) but honours the root .gitignore, which drops
    // trinitycore/ - a C++ search from there silently finds nothing, so the refusal stays.
    why: "rg over the repo root skips trinitycore/ (gitignored), so a source search from there silently finds nothing",
    cheaper: "name the directories (`rg <pat> trinitycore/src/server/game/Bots`, `rg <pat> tools docs`)",
  },
  {
    // Command position only, quoted spans masked: a streaming verb inside a quoted argument of another
    // command (an `--evidence "..."` sentence) is prose, not a stream.
    test: (c) => {
      const t = maskQuoted(c);
      return (
        new RegExp(`${CMD_POS}tail\\s+-[a-zA-Z]*f`).test(t) ||
        new RegExp(`${CMD_POS}docker\\s+logs\\s+-f`).test(t) ||
        (new RegExp(`${CMD_POS}docker\\s+logs\\b`).test(t) && !/--since|--tail|--until/.test(c))
      );
    },
    why: "streaming/unbounded server logs",
    cheaper: "`tools/observe/observe <live|slice> logs --grep RE [--match count]`, or `--since`/`--tail N`",
  },
  {
    test: (c) =>
      /\b(?:cat|less|more|head|tail|bat|strings|xxd|od|rtk\s+read)\b[^|]*DBErrors\.log/.test(c) &&
      // ... unless the command redirects or writes a heredoc: appending a doc block that merely
      // quotes the filename is not a read of the firehose.
      !/(?:>>?|<<)/.test(c),
    why: "DBErrors.log* is megabytes of repeating world-data validation noise",
    cheaper: "`tools/observe/observe <live|slice> logs --grep RE --match count`, or `grep -c`",
  },
  {
    test: (c) => /\bfind\s+\/(?:\s|$)/.test(c),
    why: "find over /",
    cheaper: "find under a named directory",
  },
];


/** The first rule the (rtk-unwrapped) command trips, or undefined. */
export function bashRule(cmd: string, cwd: string = process.cwd()): (typeof RULES)[number] | undefined {
  if (!cmd) return undefined;
  const effective = denoise(cmd);
  return RULES.find((rule) => rule.test(effective, cwd));
}

/** The `why` of the first rule the (rtk-unwrapped) command trips, or undefined. */
export function bashRefusal(cmd: string): string | undefined {
  return bashRule(cmd)?.why;
}

/** The cheaper-route sentence every refusal ends with (harness-neutral CLIs only). */
export const CHEAPER =
  "Cheaper: `grep -rn <pat> <dir>` with an explicit directory (e.g. trinitycore/src/server/game/Bots, " +
  "docs/, .omp/skills), `grep -c` for a count, `tools/observe/observe <live|slice> logs --grep RE " +
  "[--match count]` for a whole-file log scan, `./stack.sh logs <slice>` / `--since <epoch>` / " +
  "`--tail N` for container logs, and a file for anything bulky. Ask the user if you really need the raw stream.";

/**
 * The `read` counterpart of the rules above. The reader's own cap (3000 lines / 50 KB per call) bounds
 * any single call, but a whole-file read of a big file still spends thousands of tokens: over this size,
 * read with a range (`:120-140`, `:raw:120-140`, `:-60`) or grep it.
 */
export const BIG_FILE_BYTES = 100 * 1024;

/**
 * Images are exempt (added 2026-10-11, item 233): the reader renders them visually, not as text, so the
 * byte size is not a token cost - and a 1.2 MB client screenshot refused here left a slice blind to the
 * game's own state.
 */
const IMAGE_EXT = /\.(png|jpe?g|gif|webp|bmp)$/i;

/** The file's size when it is a local non-image file over BIG_FILE_BYTES, else undefined. */
export function oversizeBytes(path: string): number | undefined {
  if (IMAGE_EXT.test(path)) return undefined;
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
 * documents: a change may legitimately need one in full, so a block
 * would refuse honest work - but the four 13-53 KB `docs/*.md` guides are usually wanted one section
 * at a time. The warn is one line of `additionalContext` on the `read` tool call (the HookAPI's
 * non-blocking guidance channel); it never sets `block`.
 */
const BIG_DOC_HINTS: { match: RegExp; hint: string }[] = [
  {
    match: /(?:^|\/)docs\/(?:dev-stacks|traps|build-tooling|operations)\.md$/,
    hint: "read the section (`:N-M`)",
  },
];

/** The cheaper entry point for a whole-file read of a known-big working document, or undefined. */
export function bigDocHint(path: string): string | undefined {
  for (const { match, hint } of BIG_DOC_HINTS) if (match.test(path)) return hint;
  return undefined;
}

