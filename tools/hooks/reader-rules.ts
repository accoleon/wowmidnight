/**
 * reader-rules - `tools/mplus-compare` is the one comparison of our Mythic+ runs with logged ones. A new script
 * outside `tools/` and `dev-tools/` (of the repo root or one of its worktrees) is refused when it loads
 * mplus-compare as a module, or reads both a bot event archive and the Warcraft Logs cache or API.
 *
 * A new script is a Write of a file that does not exist, or a Bash heredoc or redirect into one. Running the
 * CLI, reading one side, Markdown and data files, edits of an existing file and inline `python3 -` all pass.
 * Pure functions but for the "does the file exist" test; called by `claude-pretooluse.ts` for every session.
 */
import { existsSync } from "node:fs";
import { homedir } from "node:os";
import { isAbsolute, resolve } from "node:path";

export type Why = "loads mplus-compare" | "reads both a bot event archive and the Warcraft Logs cache";

const SCRIPT_EXT = /\.(?:py|sh|bash|ts|js|mjs|cjs)$/;
const MARKUP_EXT = /\.(?:md|txt|json|jsonl|csv|tsv|ya?ml|toml|html?|log|sql)$/i;

/** `mplus-compare` as a piece of a path or a quoted module name, not a word of a sentence. */
const MENTION = /(?<=[\/'"=])mplus[-_]compare(?=[\s'"\/:);,\]}]|$)/m;
/** A run of the CLI: the script's path followed by a subcommand or an option. */
const CLI_RUN =
  /mplus-compare["']?[\s,)\]]+["']?(?:(?:abilities|accept|align|all|anchors|audit|buffs|census|cooldowns|follow|gather|healer|healing|idle|kicks|leaves|mana|presses|survival|tank-gather|tank-position|targets|timeline|uptime)\b|-{1,2}[a-z])/g;
/** A statement that loads code: a loader, the import path, or a JavaScript import. */
const LOADS =
  /SourceFileLoader|spec_from_file_location|spec_from_loader|load_source|run_path|\bimport_module\b|\bsys\.path\b|\bPYTHONPATH\b|\bload_tool\s*\(|(?<![.\w])load\w*\s*\(|\bexec\s*\(|\brequire\s*\(|\bimport\s*\(|\bfrom\s+["']|^\s*import\s+["']/;

/** The archive by name, its own tables in a query, and mplus-compare's reader of it. */
const BOT_EVENTS =
  /bots-events|\.sqlite\.zst|\bevent_row\b|\bmember_aura\b|\b(?:FROM|JOIN)\s+(?:\w+\.)?(?:damage_done|damage_taken|damage_white|heal_done|heal_projection|member_sample|keystone_run|keystone_member)\b|["']damage_done["']|\.Ours\(/i;
const WARCRAFT_LOGS =
  /cache["'\s\/,+)]+warcraftlogs\b|warcraftlogs\.com\/(?:api|oauth)|\bwcllib\b|\blib\/wcl\b|\bWclCache\b|\bGuardedWcl\b|^\s*(?:from\s+wcl\s+import\b|import\s+(?:[\w.]+\s*,\s*)*wcl\b)|;\s*import\s+(?:[\w.]+\s*,\s*)*wcl\b/m;

function withoutComments(text: string): string {
  return text.replace(/^[ \t]*(?:#(?!!)|\/\/).*$/gm, "").replace(/[ \t]#[ \t].*$/gm, "");
}

/** Lines and `;` parts, a part with an open bracket joined to what follows it. */
function statements(text: string): string[] {
  const out: string[] = [];
  let held = "";
  let depth = 0;
  let lines = 0;
  for (const part of text.split(/[\n;]/)) {
    held += (held ? " " : "") + part;
    for (const c of part) depth += c === "(" || c === "[" || c === "{" ? 1 : c === ")" || c === "]" || c === "}" ? -1 : 0;
    if (depth > 0 && ++lines < 8) continue;
    out.push(held);
    held = "";
    depth = 0;
    lines = 0;
  }
  if (held) out.push(held);
  return out;
}

/** Whether a statement that loads code names mplus-compare, directly or through a name assigned from it. */
export function loadsMplusCompare(script: string): boolean {
  const text = withoutComments(script);
  if (!/mplus[-_]compare/.test(text)) return false;
  // A loader function of the script's own makes its calls loading statements too.
  const own = [...text.matchAll(/\bdef\s+(\w+)\s*\([^\n]*(?:\n[ \t][^\n]*){0,6}?(?:SourceFileLoader|spec_from_|run_path)/g)].map((m) => m[1]!);
  const calls = own.length ? new RegExp(`(?<![.\\w])(?:${own.join("|")})\\s*\\(`) : undefined;
  const names = new Set<string>();
  // A name stands for the path where it is used as a value, not called or read through.
  const named = (s: string): boolean =>
    MENTION.test(s) || (names.size > 0 && (s.match(/(?<![\w.])[A-Za-z_]\w*(?![\w.(])/g)?.some((w) => names.has(w)) ?? false));
  for (const raw of statements(text)) {
    const s = raw.replace(CLI_RUN, "CLI");
    const assign = /^\s*(?:export\s+|const\s+|let\s+)?([A-Za-z_]\w*)\s*=(?!=)(.*)$/s.exec(s) ?? /^\s*for\s+([A-Za-z_]\w*)\s+in\b(.*)$/s.exec(s);
    if ((LOADS.test(s) || calls?.test(s)) && named(s)) return true;
    if (assign && !/\bsubprocess\b/.test(s) && named(assign[2]!)) names.add(assign[1]!);
  }
  return false;
}

export function readsBothSides(script: string): boolean {
  const text = withoutComments(script);
  return BOT_EVENTS.test(text) && WARCRAFT_LOGS.test(text);
}

export function readerWhy(content: string): Why | undefined {
  if (loadsMplusCompare(content)) return "loads mplus-compare";
  if (readsBothSides(content)) return "reads both a bot event archive and the Warcraft Logs cache";
  return undefined;
}

/** Whether `path` (absolute, or with a shell variable left in it) lies in `tools/` or `dev-tools/` of the repo or a worktree. */
export function inTools(path: string, root: string): boolean {
  if (path.includes("$")) return /(?:^|\/)(?:dev-)?tools\//.test(path);
  const main = root.replace(/\/\.(?:claude|omp)\/worktrees\/[^/]+\/?$/, "");
  if (!path.startsWith(`${main}/`)) return false;
  return /^(?:\.(?:claude|omp)\/worktrees\/[^/]+\/)?(?:dev-)?tools\//.test(path.slice(main.length + 1));
}

function isScript(path: string, content: string): boolean {
  if (SCRIPT_EXT.test(path)) return true;
  return content.startsWith("#!") && !MARKUP_EXT.test(path);
}

export function readerRefusalText(path: string, why: Why): string {
  return (
    `reader-guard: ${path} is a new script outside tools/ that ${why}. Compare with ` +
    "`tools/mplus-compare/mplus-compare align --on <creature entry> …`, `timeline` or `abilities` (`--help` lists the rest). " +
    "A missing term is added to tools/mplus-compare by a `wow_tooling` run, or named in this run's report."
  );
}

/** The refusal of a Write that creates such a script. */
export function readerWriteRefusal(path: string, content: string, root: string, cwd: string): string | undefined {
  const abs = resolve(cwd, path);
  if (!isScript(abs, content) || inTools(abs, root) || existsSync(abs)) return undefined;
  const why = readerWhy(content);
  return why ? readerRefusalText(abs, why) : undefined;
}

type Heredoc = { line: number; body: string };

/** The command's lines without heredoc bodies, and each body with the index of the line that opens it. */
function splitHeredocs(cmd: string): { skeleton: string[]; docs: Heredoc[] } {
  const lines = cmd.split("\n");
  const skeleton: string[] = [];
  const docs: Heredoc[] = [];
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i]!;
    const at = skeleton.push(line) - 1;
    for (const m of line.matchAll(/(?<!<)<<(?!<)-?\s*(['"]?)([A-Za-z_]\w*)\1/g)) {
      let j = i + 1;
      while (j < lines.length && lines[j]!.trim() !== m[2]) j++;
      docs.push({ line: at, body: lines.slice(i + 1, j).join("\n") });
      i = j;
    }
  }
  return { skeleton, docs };
}

/** `text` with every quoted character replaced by `_`, the same length. */
function maskQuotes(text: string): string {
  return text.replace(/\\[\s\S]|'[^']*'|"(?:[^"\\]|\\[\s\S])*"/g, (q) => "_".repeat(q.length));
}

function expand(word: string, vars: Map<string, string>): string {
  const bare = word.replace(/["']/g, "").replace(/^~(?=\/|$)/, homedir());
  return bare.replace(/\$(?:\{(\w+)\}|(\w+))/g, (m, a: string | undefined, b: string | undefined) => vars.get((a ?? b)!) ?? process.env[(a ?? b)!] ?? m);
}

const WORD = `(?:"[^"]*"|'[^']*'|[^\\s;&|<>()"'])+`;
const REDIRECT = /(?<![<>=-])(?:\d|&)?>{1,2}\|?[ \t]*(?![&(>])/g;
const TEE = /(?:^|[|;&(])\s*(?:sudo\s+)?tee\b(?:[ \t]+-\S+)*[ \t]+/g;

/** The files a simple command writes: redirect targets and `tee` operands (found outside quotes, read from the text). */
function targets(segment: string, masked: string): string[] {
  const out: string[] = [];
  const word = new RegExp(WORD, "y");
  const read = (at: number): number => {
    word.lastIndex = at;
    const m = word.exec(segment);
    if (!m) return 0;
    out.push(m[0]);
    return word.lastIndex;
  };
  for (const m of masked.matchAll(REDIRECT)) read(m.index + m[0].length);
  for (const m of masked.matchAll(TEE)) {
    let at = read(m.index + m[0].length);
    while (at) {
      const gap = /^[ \t]+(?=[^\s;&|<>()])/.exec(segment.slice(at));
      at = gap ? read(at + gap[0].length) : 0;
    }
  }
  return out;
}

/** The refusal of a Bash command that writes such a script by heredoc or redirect. */
export function readerBashRefusal(cmd: string, root: string, cwd: string): string | undefined {
  if (!/>|\btee\b/.test(cmd)) return undefined;
  const { skeleton, docs } = splitHeredocs(cmd);
  const text = skeleton.join("\n");
  const masked = maskQuotes(text);
  const vars = new Map<string, string>([["HOME", homedir()], ["PWD", cwd]]);
  let dir = cwd;
  let start = 0;
  let next = 0; // the next heredoc, in the order their openers appear
  for (const sep of [...masked.matchAll(/\n|;|&&|\|\|/g), undefined]) {
    const end = sep ? sep.index : text.length;
    const segment = text.slice(start, end);
    const mask = masked.slice(start, end);
    start = sep ? end + sep[0].length : end;

    const openers = [...segment.matchAll(/(?<!<)<<(?!<)-?\s*['"]?[A-Za-z_]/g)].length;
    const own = docs.slice(next, next + openers).map((d) => d.body);
    next += openers;

    const assign = new RegExp(`^\\s*(?:export\\s+)?([A-Za-z_]\\w*)=(${WORD})?\\s*$`).exec(segment);
    if (assign) vars.set(assign[1]!, expand(assign[2] ?? "", vars));
    const cd = new RegExp(`^\\s*\\(?\\s*(?:cd|pushd)\\s+(${WORD})`).exec(segment);
    if (cd) {
      const to = expand(cd[1]!, vars);
      dir = to.includes("$") ? to : resolve(dir, to);
    }

    // A shell reading a heredoc runs it: the body is a command of its own.
    if (own.length && /(?:^|[\s|(])(?:bash|sh|zsh)(?:\s+-\w+)*\s*(?:<<|$)/.test(mask)) {
      for (const body of own) {
        const r = readerBashRefusal(body, root, dir);
        if (r) return r;
      }
    }

    const writesDoc = /(?:^|[|({&])\s*(?:sudo\s+)?(?:cat|tee)\b/.test(mask);
    for (const word of targets(segment, mask)) {
      const bare = expand(word, vars);
      const path = isAbsolute(bare) || bare.startsWith("$") ? bare : `${dir.replace(/\/$/, "")}/${bare}`;
      const content = own.length && writesDoc ? own.join("\n") : segment;
      if (!isScript(path, content)) continue;
      const abs = path.includes("$") ? path : resolve(path);
      if (inTools(abs, root) || existsSync(abs)) continue;
      const why = readerWhy(content);
      if (why) return readerRefusalText(abs, why);
    }
  }
  return undefined;
}
