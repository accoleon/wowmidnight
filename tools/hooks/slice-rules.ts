/**
 * slice-rules - the mechanical form of the `<engine>` rules in `.claude/agents/wow_slice.md`, called by
 * the Claude Code adapter (`tools/hooks/claude-pretooluse.ts`) for the wow_slice agent only - the main
 * session is never refused.
 *
 * Rules (each refusal reads `slice-guard (wow_slice): <why>. Route: <route>.`):
 *   1. a write (UPDATE/INSERT/DELETE/REPLACE) against the `characters` database through `observe <s> db`,
 *      `stack.sh db`, `wow_stack db` (default database of `observe db` IS characters);
 *   2. a console/client line carrying `.learn .unlearn .aura .unaura .cast .modify power`, unless that
 *      line appears verbatim in the run's task `## Staging` fenced block (the Agent call's prompt);
 *   3. `.bots login|strategy` naming a character of the slice's client account while its client runs;
 *   4. any single `sleep N` with N > 60 s;
 *   5. `client.sh` output sent to /dev/null inside a for/while/until loop;
 *   6. a stage file (`stack.sh stage <n> <file>`, `stack.sh new ... --stage <file>`, a copy into a slice's
 *      `stage/` directory) with an escape line (first non-blank character `.`) that is not a `.bots` line,
 *      or is `.bots aura ...` / `.bots set ... unaura`, unless the task's ## Staging block lists it; the
 *      structured lines (blocks, properties, SimulationCraft slots, comments) pass.
 * Not covered: a sum of sleeps in a loop; `docker exec ... mysql`; a client attached to another slice.
 */
import { spawnSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

export type Refusal = { why: string; route: string };

/** What the client-character rule needs from the world; injectable so tests run offline. */
export type ClientState = { running: false } | { running: true; names: string[] } | { running: true; error: string };

export type SliceCtx = {
  /** The run's task text (the Agent call's prompt), or undefined when it cannot be read. */
  task?: () => string | undefined;
  /** The slice client's running state and its account's character names. */
  client?: (slice: string) => ClientState;
  /** The text of a stage file (relative paths against `cwd`), or undefined when it cannot be read. */
  file?: (path: string) => string | undefined;
  cwd?: string;
  /** The repo root holding stage-library/ (default: this checkout). */
  root?: string;
};

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "../..");

export function refusalText(r: Refusal): string {
  return `slice-guard (wow_slice): ${r.why}. Route: ${r.route}.`;
}

const R_DB: Refusal = {
  why: "a write to the characters database changes a character the worldserver holds in memory",
  route:
    "stage through the client (talents/spec swap via client-actions) or a GM command the task's ## Staging lists; a characters-DB row written under a running worldserver is overwritten from memory",
};
const R_GM: Refusal = {
  why: "`.learn`/`.unlearn`/`.aura`/`.unaura`/`.cast`/`.modify power` stand in for the mechanic under test",
  route:
    "select the talent / switch spec in the client (client-actions); GM staging only as the task's ## Staging block names it",
};
const R_SLEEP: Refusal = {
  why: "a single sleep over 60 s",
  route: "wait on the log line with `tools/observe/observe <slice> wait --grep RE --timeout S` (exit 0 matched, 1 timeout, 3 server died)",
};
const R_NULL: Refusal = {
  why: "client output is discarded to /dev/null inside a loop",
  route: "keep each action's output and assert it; the cast sampler (`tools/client-testing/cast-sampler.py`) is the route for repeated casts",
};
const R_TEMPLATE: Refusal = {
  why: "`stack.sh template` stops the live worldserver",
  route: "report the need for a new template to the main session; only it runs `./stack.sh template`",
};
const route_bots = "a client-driven character is played through ./client.sh, never bot control";

/** The command with heredoc bodies removed (a heredoc body is data, not a command). */
function withoutHeredocs(cmd: string): string {
  return cmd.replace(/<<-?\s*(['"]?)(\w+)\1[^\n]*\n[\s\S]*?\n\s*\2(?=\s*(?:\n|$))/g, "<<$2");
}

// ---- task ## Staging -------------------------------------------------------------------------

/** The lines inside the fenced blocks of a task's `## Staging` section. */
export function stagingLines(task: string): string[] {
  const out: string[] = [];
  let inStaging = false;
  let fenced = false;
  for (const line of task.split("\n")) {
    if (!fenced && /^##\s/.test(line)) inStaging = /^##\s+Staging\b/i.test(line);
    else if (inStaging && /^\s*```/.test(line)) fenced = !fenced;
    else if (inStaging && fenced && line.trim() !== "") out.push(line.trim());
  }
  return out;
}

// ---- the slice client's characters ------------------------------------------------------------

/** Running state of `wow-<slice>-client` and the names on its account (client.sh `world_probe`'s non-attached arm). */
export function defaultClient(slice: string, root = ROOT): ClientState {
  if (!/^[\w.-]+$/.test(slice)) return { running: true, error: `bad slice name ${JSON.stringify(slice)}` };
  const ins = spawnSync("docker", ["inspect", "-f", "{{.State.Running}}", `wow-${slice}-client`], { encoding: "utf8", timeout: 20000 });
  if (ins.error) return { running: true, error: `docker is not callable: ${ins.error.message}` };
  if (ins.status !== 0 || ins.stdout.trim() !== "true") return { running: false };
  const envf = join(root, "stacks/active", slice, ".env");
  let acct = "";
  try {
    acct = /^CLIENT_ACCOUNT_ID=(\d+)\s*$/m.exec(readFileSync(envf, "utf8"))?.[1] ?? "";
  } catch (e) {
    return { running: true, error: `cannot read ${envf}: ${(e as Error).message}` };
  }
  if (!acct) return { running: true, error: `no CLIENT_ACCOUNT_ID in ${envf}` };
  const q = spawnSync(
    "docker",
    ["exec", `wow-${slice}-db`, "mysql", `-u${process.env.DB_USER ?? "root"}`, `-p${process.env.DB_PASS ?? "trinitycore"}`, "-N", "-B", "characters", "-e", `SELECT name FROM characters WHERE account=${acct}`],
    { encoding: "utf8", timeout: 20000 },
  );
  if (q.status !== 0) return { running: true, error: `characters query on wow-${slice}-db failed (${(q.stderr || "").trim().slice(0, 120)})` };
  return { running: true, names: q.stdout.split("\n").map((s) => s.trim()).filter(Boolean) };
}

// ---- rule helpers -----------------------------------------------------------------------------

const DB_INVOKE = /(?:\bobserve\s+([\w.-]+)\s+db\b|\bstack\.sh\s+db\s+([\w.-]+)|\bwow_stack\s+db\s+([\w.-]+)?)/g;
const CONSOLE_INVOKE = /(?:\bobserve\s+([\w.-]+)\s+console\b|\bstack\.sh\s+console\s+([\w.-]+)|\bwow_stack\s+console\s+([\w.-]+)?|\bclient\.sh\s+([\w.-]+)\s+type\b|\bwow_client\s+type\s+([\w.-]+)?)/g;
const CHAR_TABLE = /^(?:characters?|character_\w+|item_instance\w*|corpse|pet_\w+|guild\w*|mail\w*|auctionhouse|arena_team\w*|groups?|group_member|petition\w*)$/i;
const WRITE = /\b(UPDATE|INSERT\s+(?:IGNORE\s+)?INTO|DELETE\s+FROM|REPLACE\s+INTO)\s+`?(?:(\w+)`?\.`?)?(\w+)`?/gi;

function dbWrite(cmd: string): boolean {
  for (const m of cmd.matchAll(DB_INVOKE)) {
    const rest = cmd.slice(m.index! + m[0].length);
    const explicit = /(?:--database|--db|-d)[=\s]+['"]?(\w+)/.exec(rest)?.[1]?.toLowerCase();
    for (const w of rest.matchAll(WRITE)) {
      const schema = w[2]?.toLowerCase();
      const table = w[3]!;
      if (schema !== undefined) {
        if (schema === "characters") return true;
      } else if (explicit !== undefined) {
        if (explicit === "characters") return true;
      } else if (CHAR_TABLE.test(table)) return true;
    }
  }
  return false;
}

/** Dot-commands on a console/client line: every offending match with its text to the end of the quoted argument. */
const GM = /(?:^|[\s"'`;])(\.(?:learn|unlearn|aura|unaura|cast|modify\s+power)\b[^"'`\n;]*)/gi;

function gmLines(cmd: string): string[] {
  const out: string[] = [];
  for (const m of cmd.matchAll(CONSOLE_INVOKE)) {
    const rest = cmd.slice(m.index!);
    for (const g of rest.matchAll(GM)) out.push(g[1]!.trim());
  }
  return out;
}

function sliceOf(m: RegExpMatchArray): string | undefined {
  return m.slice(1).find((x) => x !== undefined);
}

function botsRule(cmd: string, ctx: SliceCtx): Refusal | undefined {
  for (const m of cmd.matchAll(CONSOLE_INVOKE)) {
    const slice = sliceOf(m);
    const rest = cmd.slice(m.index!);
    const b = /\.bots\s+(login|strategy)\b([^"'`\n;]*)/i.exec(rest);
    if (!b) continue;
    if (!slice) return { why: "`.bots login|strategy` names no readable slice, so its client character cannot be checked", route: route_bots };
    const st = (ctx.client ?? defaultClient)(slice);
    if (!st.running) continue;
    if ("error" in st)
      return { why: `a client is running on ${slice} but its character could not be read (${st.error}), so the bot command is refused`, route: route_bots };
    const words = new Set(b[2]!.toLowerCase().split(/[^\p{L}]+/u).filter(Boolean));
    const hit = st.names.find((n) => words.has(n.toLowerCase()));
    if (hit) return { why: `\`.bots ${b[1]}\` names ${hit}, the character the client of ${slice} is playing`, route: route_bots };
  }
  return undefined;
}

const UNIT_S: Record<string, number> = { "": 1, s: 1, m: 60, h: 3600, d: 86400 };
function sleepRule(cmd: string): Refusal | undefined {
  for (const m of cmd.matchAll(/(?:^|[;&|(\n]|\bdo\b|\bthen\b)\s*sleep\s+(\d+(?:\.\d+)?)([smhd]?)(?![\w.])/g)) {
    if (Number(m[1]) * UNIT_S[m[2]!]! > 60) return { ...R_SLEEP, why: `\`sleep ${m[1]}${m[2]}\` is over 60 s` };
  }
  return undefined;
}

const LOOP = /(?:^|[;&|(\n]|\bdo\b|\bthen\b)\s*(?:for|while|until)\b/;
const DEVNULL = /(?:&>|(?:^|[^0-9&])>)\s*\/dev\/null/;
function nullLoopRule(cmd: string): Refusal | undefined {
  if (!LOOP.test(cmd)) return undefined;
  for (const piece of cmd.split(/;|\n|\|\||&&|\|/))
    if (/(?:^|[\s/])client\.sh\b/.test(piece) && DEVNULL.test(piece)) return R_NULL;
  return undefined;
}

const TEMPLATE = /(?:^|[;&|(\n]|\bdo\b|\bthen\b)\s*(?:\S*\/)?stack\.sh\s+template\b/;
function templateRule(cmd: string): Refusal | undefined {
  return TEMPLATE.test(cmd) ? R_TEMPLATE : undefined;
}

// ---- stage files ------------------------------------------------------------------------------

const R_STAGE: Refusal = {
  why: "a stage file's escape lines run as console commands and bypass the console-line rules",
  route: "an escape line in a stage file is a `.bots` line other than `.bots aura` / `.bots set ... unaura`; any other dot-command only as the task's ## Staging block lists the line",
};
const STAGE_RUN = /\bstack\.sh\s+stage\s+(?:--\s+)?[\w.-]+\s+(?:--\s+)?("[^"]+"|'[^']+'|[^\s;&|<>]+)/g;
const STAGE_NEW = /\bstack\.sh\s+new\b[^\n;&|]*?--stage(?:=|\s+)("[^"]+"|'[^']+'|[^\s;&|<>]+)/g;
const STAGE_DIR_TOKEN = /stacks\/active\/[\w.-]+\/stage(?:\/|$)/;
const unquote = (t: string): string => t.replace(/^(["'])(.*)\1$/, "$2");

/** The stage-file paths a command line hands to the runner, or a marker for a write the hook cannot read back. */
function stageFiles(cmd: string): { files: string[]; blindWrite: boolean } {
  const files: string[] = [];
  let blindWrite = false;
  for (const m of cmd.matchAll(STAGE_RUN)) files.push(unquote(m[1]!));
  for (const m of cmd.matchAll(STAGE_NEW)) files.push(unquote(m[1]!));
  for (const piece of cmd.split(/;|\n|\|\||&&|\|/)) {
    const toks = piece.trim().split(/\s+/).map(unquote);
    const verb = toks.findIndex((t) => /^(?:cp|mv|install|rsync|ln)$/.test(t.replace(/^.*\//, "")));
    const dest = toks[toks.length - 1] ?? "";
    if (verb >= 0 && STAGE_DIR_TOKEN.test(dest)) {
      const src = toks.slice(verb + 1, -1).filter((t) => !t.startsWith("-"));
      if (src.length === 0) blindWrite = true;
      for (const t of src) files.push(t);
      continue;
    }
    // a redirect or `tee` straight into a stage directory writes content the hook never sees
    if (/(?:>>?\s*|\btee\s+(?:-a\s+)?)\S*stacks\/active\/[\w.-]+\/stage\//.test(piece)) blindWrite = true;
  }
  return { files, blindWrite };
}

function stageRule(cmd: string, ctx: SliceCtx): Refusal | undefined {
  const { files, blindWrite } = stageFiles(cmd);
  if (blindWrite) return { ...R_STAGE, why: `${R_STAGE.why}; a write straight into a stage directory cannot be checked`, route: "write the file elsewhere, then run `stack.sh stage <n> <file>` in a later command" };
  if (files.length === 0) return undefined;
  const read = ctx.file ?? ((p: string) => { try { return readFileSync(p, "utf8"); } catch { return undefined; } });
  let staged: string[] | undefined;
  const root = ctx.root ?? ROOT;
  const seen = new Set<string>();
  // One file's lines, then its `include <path>` files (column 0) recursively; `library/...` resolves
  // under the repo's stage-library/, any other path against the top file's directory.
  const check = (path: string, shown: string, topDir: string): Refusal | undefined => {
    if (seen.has(path)) return undefined;
    seen.add(path);
    const text = read(path);
    if (text === undefined) return { ...R_STAGE, why: `${R_STAGE.why}; the stage file ${shown} could not be read` };
    for (const raw of text.split("\n")) {
      const inc = /^include\s+(\S+)/.exec(raw);
      if (inc) {
        const ip = inc[1]!;
        const target = ip.startsWith("library/") ? resolve(root, "stage-library", ip.slice("library/".length)) : resolve(topDir, ip);
        const r = check(target, ip, topDir);
        if (r) return r;
        continue;
      }
      const line = raw.trim();
      if (line === "" || line.startsWith("#")) continue;
      if (!line.startsWith(".")) continue;
      const bad = !/^\.bots\s/i.test(line) ? "is an escape line that is not a `.bots` line" : /^\.bots\s+aura\b/i.test(line) || /^\.bots\s+set\b.*\bunaura\b/i.test(line) ? "stands in for the mechanic under test" : "";
      if (!bad) continue;
      if (staged === undefined) {
        const task = ctx.task?.();
        if (task === undefined) return { ...R_STAGE, why: `${R_STAGE.why}; \`${line}\` in ${shown} ${bad}, and the run's task could not be read for its ## Staging block` };
        staged = stagingLines(task);
      }
      if (!staged.some((x) => x.includes(line))) return { ...R_STAGE, why: `${R_STAGE.why} (\`${line}\` in ${shown} ${bad} and is not in the task's ## Staging block)` };
    }
    return undefined;
  };
  for (const f of files) {
    const full = resolve(ctx.cwd ?? process.cwd(), f);
    const r = check(full, f, dirname(full));
    if (r) return r;
  }
  return undefined;
}

// ---- the entry points -------------------------------------------------------------------------

/** The refusal for a shell command line a wow_slice run is about to execute, or undefined. */
export function sliceRule(cmdLine: string, ctx: SliceCtx = {}): Refusal | undefined {
  const cmd = withoutHeredocs(cmdLine);
  if (dbWrite(cmd)) return R_DB;
  const gm = gmLines(cmd);
  if (gm.length > 0) {
    const task = ctx.task?.();
    if (task === undefined) return { ...R_GM, why: `${R_GM.why}, and the run's task (the Agent prompt) could not be read for its ## Staging block` };
    const staged = stagingLines(task);
    const bad = gm.filter((g) => !staged.some((s) => s.includes(g)));
    if (bad.length > 0) return { ...R_GM, why: `${R_GM.why} (\`${bad[0]}\` is not in the task's ## Staging block)` };
  }
  return botsRule(cmd, ctx) ?? stageRule(cmd, ctx) ?? sleepRule(cmd) ?? nullLoopRule(cmd) ?? templateRule(cmd);
}
