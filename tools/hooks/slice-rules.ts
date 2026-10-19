/**
 * slice-rules - the mechanical form of the `<engine>` rules in the wow_slice agent files
 * (`.omp/agents/shared/wow_slice-engine.md`, item 698). ONE implementation, shared the way
 * `noise-rules.ts` is: the Claude Code adapter (`tools/hooks/claude-pretooluse.ts`), the omp pre-hook
 * (`.omp/hooks/pre/slice-guard.ts`) and the pi extension (`.pi/extensions/slice_guard.ts`) all call it,
 * and only for the wow_slice agent - the main session is never refused.
 *
 * Rules (each refusal reads `slice-guard (wow_slice): <why>. Route: <route>.`):
 *   1. a write (UPDATE/INSERT/DELETE/REPLACE) against the `characters` database through `observe <s> db`,
 *      `stack.sh db`, `wow_stack db` (default database of `observe db` IS characters);
 *   2. a console/client line carrying `.learn .unlearn .aura .unaura .cast .modify power`, unless that
 *      line appears verbatim in the run's brief `## Staging` fenced block (brief of env WOW_ITEM);
 *   3. `.bots login|strategy` naming a character of the slice's client account while its client runs;
 *   4. any single `sleep N` with N > 60 s;
 *   5. `client.sh` output sent to /dev/null inside a for/while/until loop.
 * Not covered: a sum of sleeps in a loop; `docker exec ... mysql`; a client attached to another slice.
 *
 * `proseFileRule` / `proseWriteRule` (item 732) apply to every writer, the main session too: a run
 * reports through its roadmap hand-back rev, never a NOTES.md or a markdown file in an evidence set.
 */
import { spawnSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

export type Refusal = { why: string; route: string };

/** What the client-character rule needs from the world; injectable so tests run offline. */
export type ClientState = { running: false } | { running: true; names: string[] } | { running: true; error: string };

export type SliceCtx = {
  /** The roadmap item the run belongs to (env WOW_ITEM). */
  item?: string;
  /** The brief text of an item, or undefined when there is none. */
  brief?: (item: string) => string | undefined;
  /** The slice client's running state and its account's character names. */
  client?: (slice: string) => ClientState;
};

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "../..");

export function refusalText(r: Refusal): string {
  return `slice-guard (wow_slice): ${r.why}. Route: ${r.route}.`;
}

const R_DB: Refusal = {
  why: "a write to the characters database changes a character the worldserver holds in memory",
  route:
    "stage through the client (talents/spec swap via client-actions) or a GM command the brief's ## Staging lists; a characters-DB row written under a running worldserver is overwritten from memory",
};
const R_GM: Refusal = {
  why: "`.learn`/`.unlearn`/`.aura`/`.unaura`/`.cast`/`.modify power` stand in for the mechanic under test",
  route:
    "select the talent / switch spec in the client (client-actions); GM staging only as the brief's ## Staging block names it",
};
const R_SLEEP: Refusal = {
  why: "a single sleep over 60 s",
  route: "poll a predicate with `observe <slice> ready`/`--wait-for`, or a Monitor-style until loop ≤ 60 s per sleep",
};
const R_NULL: Refusal = {
  why: "client output is discarded to /dev/null inside a loop",
  route: "keep each action's output and assert it; the cast sampler (item 702) is the route for repeated casts",
};
const route_bots = "a client-driven character is played through ./client.sh, never bot control";

/** The command with heredoc bodies removed (a heredoc body is data, not a command). */
function withoutHeredocs(cmd: string): string {
  return cmd.replace(/<<-?\s*(['"]?)(\w+)\1[^\n]*\n[\s\S]*?\n\s*\2(?=\s*(?:\n|$))/g, "<<$2");
}

// ---- brief ## Staging ------------------------------------------------------------------------

/** The lines inside the fenced blocks of a brief's `## Staging` section. */
export function stagingLines(brief: string): string[] {
  const out: string[] = [];
  let inStaging = false;
  let fenced = false;
  for (const line of brief.split("\n")) {
    if (!fenced && /^##\s/.test(line)) inStaging = /^##\s+Staging\b/i.test(line);
    else if (inStaging && /^\s*```/.test(line)) fenced = !fenced;
    else if (inStaging && fenced && line.trim() !== "") out.push(line.trim());
  }
  return out;
}

function defaultBrief(item: string): string | undefined {
  if (!/^\d+$/.test(item)) return undefined;
  const r = spawnSync(join(ROOT, "tools/roadmap/roadmap"), ["brief", "show", item], { encoding: "utf8", timeout: 20000 });
  return r.status === 0 && r.stdout ? r.stdout : undefined;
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

// ---- the entry points -------------------------------------------------------------------------

const R_PROSE: Refusal = {
  why: "a NOTES.md or a markdown file under docs/evidence/ is prose kept outside the roadmap (item 732)",
  route:
    "write findings, file:line and evidence paths into the run's hand-back rev (`tools/roadmap/roadmap brief set N --source handback`) or the item record (`roadmap record N --append-evidence`); evidence sets hold raw outputs only",
};

/**
 * The refusal for writing `path` (Write/Edit), or undefined. Allowed under docs/evidence/: README.md and
 * RAW-WINDOWS.md (the archived-window manifest the landing guards and the slice contract require).
 */
export function proseFileRule(path: string): Refusal | undefined {
  const p = path.replace(/\\/g, "/");
  if (/(?:^|\/)NOTES\.md$/i.test(p)) return R_PROSE;
  if (/(?:^|\/)docs\/evidence\/.+\.md$/i.test(p) && !/(?:^|\/)(?:docs\/evidence\/README|RAW-WINDOWS)\.md$/i.test(p)) return R_PROSE;
  return undefined;
}

/** The same rule over a shell line: a redirect (`>`, `>>`) or `tee` into such a path. */
export function proseWriteRule(cmdLine: string): Refusal | undefined {
  const cmd = withoutHeredocs(cmdLine);
  for (const m of cmd.matchAll(/(?:>>?|\btee(?:\s+-a)?)\s*['"]?([^\s'";&|<>]+\.md)\b/gi)) {
    const f = m[1]!;
    // an absolute path counts only inside the checkout or a slice tree; /tmp and the scratchpad are not the codebase
    if (f.startsWith("/") && !f.startsWith(ROOT + "/") && !f.includes("/stacks/active/")) continue;
    if (proseFileRule(f)) return R_PROSE;
  }
  return undefined;
}

/** The refusal for a shell command line a wow_slice run is about to execute, or undefined. */
export function sliceRule(cmdLine: string, ctx: SliceCtx = {}): Refusal | undefined {
  const cmd = withoutHeredocs(cmdLine);
  if (dbWrite(cmd)) return R_DB;
  const gm = gmLines(cmd);
  if (gm.length > 0) {
    const item = ctx.item ?? process.env.WOW_ITEM;
    const brief = item ? (ctx.brief ?? defaultBrief)(item) : undefined;
    if (!item) return { ...R_GM, why: `${R_GM.why}, and this run names no brief (env WOW_ITEM unset) to list it under ## Staging` };
    if (brief === undefined) return { ...R_GM, why: `${R_GM.why}, and the brief of item ${item} could not be read` };
    const staged = stagingLines(brief);
    const bad = gm.filter((g) => !staged.some((s) => s.includes(g)));
    if (bad.length > 0) return { ...R_GM, why: `${R_GM.why} (\`${bad[0]}\` is not in the brief's ## Staging block)` };
  }
  return botsRule(cmd, ctx) ?? sleepRule(cmd) ?? nullLoopRule(cmd) ?? proseWriteRule(cmdLine);
}

const shq = (s: string): string => (/^[\w@%+=:,./-]+$/.test(s) ? s : `'${s.replace(/'/g, `'\\''`)}'`);

/**
 * The refusal for a pi `wow_stack` / `wow_client` tool call: the same rules over the equivalent command
 * line. `wow_stack` takes `args` (stack.sh's argv); `wow_client` takes `slice`, `op` and `args`
 * (`.pi/extensions/wow_client.ts` runs `./client.sh <slice> <op> <args...>`).
 */
export function sliceToolRule(tool: string, params: Record<string, unknown>, ctx: SliceCtx = {}): Refusal | undefined {
  const args = Array.isArray(params.args) ? params.args.map(String) : [];
  if (tool === "wow_stack") return sliceRule(`./stack.sh ${args.map(shq).join(" ")}`, ctx);
  if (tool === "wow_client") return sliceRule(`./client.sh ${[String(params.slice ?? ""), String(params.op ?? ""), ...args].map(shq).join(" ")}`, ctx);
  return undefined;
}
