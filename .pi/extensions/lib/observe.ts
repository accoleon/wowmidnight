/**
 * observe.ts - the ONE implementation of "look at a running stack": the pty console idiom, the
 * whole-file log scan, and the two output cleanups every caller needs.
 *
 * Ported verbatim from `.omp/tools/lib/observe.ts` (item 376): the module imports nothing, so the pi
 * `wow_stack`/`wow_live` tools share one implementation instead of a second copy. `exec` is a
 * parameter, so the selftest exercises it under plain `bun` with no pi runtime.
 *
 * `wow_stack` (a slice) and `wow_live` (the live stack) are different surfaces over the same questions
 * - what did the server just say, what does the DB say, is it up yet - and each of these three was
 * first written inline in `wow_stack.ts` and would otherwise be copied into the second tool:
 *
 *   * **the console.** The worldserver console is the container's stdin, so the repo's idiom is one
 *     line piped into a pty running `docker attach`. `attach` never returns on EOF, so the naive shape
 *     (`printf … | timeout <wait> script -qec …`) pays its whole hold whether the command answered in
 *     0.2 s or not - 662 recorded calls at a 10.0 s median (audit 2026-10-01). The watchdog below
 *     watches the pty's output and stops once it has gone quiet. It kills the `script` process, NOT the
 *     attach: `docker attach` proxies signals to the container, so SIGKILL (which cannot be proxied) is
 *     used, and even that only ever reaches `script`, whose death closes the pty exactly as `timeout`
 *     did. The frame stripping is here too, because the framing is the same wherever the console is
 *     driven - the console echoes the piped line back, reprints its bare `TC> ` prompt after the answer,
 *     and glues that prompt to the first output line (measured 2026-10-01, five fresh-process runs).
 *   * **the log scan.** A slice's `Server.log` is debug-level and reaches millions of lines, so a
 *     bounded `tail` is not "the tail of the log" but the tail of an arbitrary window; a *filtered*
 *     read is therefore a real `grep -a` over the whole file, and `match` chooses which end of the
 *     matches to keep (`count` = one count per top-level alternative, in one call).
 *   * **the cleanups.** ANSI/CR stripping on everything, and the `mysql` password warning - written to
 *     stderr on every invocation, which callers merge, so it decorated **818 of the 851** recorded
 *     `op=db` results (68 chars in every DB answer, measured 2026-10-01 over the transcripts).
 *
 * `exec` is a parameter rather than a captured `pi` so this module can be exercised directly with
 * `bun` against a real container or log file - the tool files stay thin adapters (the `lib/framework/*`
 * idiom).
 */

export type ExecResult = { code?: number; stdout?: string; stderr?: string; killed?: boolean };
export type ExecApi = (
  file: string,
  argv: string[],
  options?: { cwd?: string; signal?: AbortSignal },
) => Promise<ExecResult>;

/** Single-quote a string for a POSIX shell. */
export function shq(s: string): string {
  return `'${s.replace(/'/g, `'\\''`)}'`;
}

/** Strip ANSI escapes (the worldserver console is a full-screen tty) and CRs. */
export function clean(s: string): string {
  // eslint-disable-next-line no-control-regex
  return s.replace(/\x1b\[[0-9;?]*[a-zA-Z]/g, "").replace(/\r/g, "");
}

/**
 * Drop the `mysql` password warning. It goes to stderr on every invocation and callers merge stderr
 * into the output, so it decorated **818 of the 851** recorded `op=db` results - 68 chars of noise in
 * every DB answer (measured 2026-10-01 over the session transcripts).
 */
export function stripMysqlNoise(s: string): string {
  return s
    .split("\n")
    .filter((l) => !/^mysql: \[Warning\] Using a password on the command line/.test(l.trim()))
    .join("\n")
    .trim();
}

/** Split a regex on its top-level alternatives (`a|b|c`, not `(a|b)|c`), for per-pattern counts. */
export function topLevelAlternatives(pattern: string, cap = 10): string[] {
  const parts: string[] = [];
  let depth = 0;
  let escaped = false;
  let start = 0;
  for (let i = 0; i < pattern.length; i++) {
    const ch = pattern[i];
    if (escaped) {
      escaped = false;
      continue;
    }
    if (ch === "\\") {
      escaped = true;
      continue;
    }
    if (ch === "(") depth++;
    else if (ch === ")") depth--;
    else if (ch === "|" && depth === 0) {
      parts.push(pattern.slice(start, i));
      start = i + 1;
    }
  }
  parts.push(pattern.slice(start));
  const nonEmpty = parts.filter((p) => p.length > 0);
  return nonEmpty.length > 1 && nonEmpty.length <= cap ? nonEmpty : [];
}

/** Run one console command through the pty watchdog; returns the answer with the console frame stripped. */
export async function consoleCommand(o: {
  exec: ExecApi;
  cwd: string;
  signal?: AbortSignal;
  container: string;
  command: string;
  secs: number;
}): Promise<{ code: number; output: string }> {
  const script =
    `OUT=$(mktemp); ` +
    `printf '%s\\n' ${shq(o.command)} | timeout -s KILL ${o.secs} script -qec ` +
    `${shq(`docker attach ${o.container}`)} /dev/null > "$OUT" 2>&1 & ` +
    `pid=$!; prev=-1; idle=0; ` +
    `while kill -0 "$pid" 2>/dev/null; do ` +
    `sleep 0.3; cur=$(stat -c%s "$OUT" 2>/dev/null || echo 0); ` +
    `if [ "$cur" -gt 0 ]; then ` +
    `if [ "$cur" = "$prev" ]; then idle=$((idle+1)); else idle=0; fi; ` +
    `if [ "$idle" -ge 4 ]; then kill -KILL "$pid" 2>/dev/null || true; break; fi; ` +
    `fi; prev="$cur"; done; ` +
    `wait "$pid" 2>/dev/null || true; cat "$OUT"; rm -f "$OUT"`;

  const r = await o.exec("bash", ["-c", script], { cwd: o.cwd, signal: o.signal });
  const outLines = clean(`${r.stdout ?? ""}${r.stderr ?? ""}`)
    .split("\n")
    .filter((l) => l.trim() !== "")
    .filter((l) => !/Session terminated, killing shell|\.\.\.killed\./.test(l));
  // Drop the echoed command (with or without the prompt prefix - printf and script each echo it),
  // the trailing bare prompts, and the prompt glued to the first output line.
  while (outLines.length && outLines[0].replace(/^\s*TC>\s*/, "").trim() === o.command.trim()) outLines.shift();
  while (outLines.length && /^\s*TC>\s*$/.test(outLines[outLines.length - 1])) outLines.pop();
  if (outLines.length) outLines[0] = outLines[0].replace(/^\s*TC>\s?/, "");
  return { code: r.code ?? 0, output: outLines.join("\n") };
}

/** Scan a whole host-side log file with one `grep -aE`, keeping `match` end of the matches. */
export async function grepLog(o: {
  exec: ExecApi;
  cwd: string;
  signal?: AbortSignal;
  file: string;
  pattern: string;
  lines: number;
  match: "tail" | "head" | "count";
}): Promise<{ code: number; output: string }> {
  if (o.match === "count") {
    const alts = topLevelAlternatives(o.pattern);
    const patterns = alts.length ? alts : [o.pattern];
    const script =
      `f=${shq(o.file)}; ` +
      patterns.map((p) => `printf '%s\\t%s\\n' "$(grep -acE -e ${shq(p)} "$f" || true)" ${shq(p)}`).join("; ");
    const r = await o.exec("bash", ["-c", script], { cwd: o.cwd, signal: o.signal });
    return { code: r.code ?? 0, output: clean(`${r.stdout ?? ""}${r.stderr ?? ""}`).trim() };
  }
  const keep = o.match === "head" ? `head -n ${o.lines}` : `tail -n ${o.lines}`;
  const r = await o.exec("bash", ["-c", `grep -aE -e ${shq(o.pattern)} ${shq(o.file)} | ${keep}`], {
    cwd: o.cwd,
    signal: o.signal,
  });
  return { code: r.code ?? 0, output: clean(`${r.stdout ?? ""}${r.stderr ?? ""}`).trim() };
}
