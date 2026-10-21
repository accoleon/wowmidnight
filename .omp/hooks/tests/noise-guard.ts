import { existsSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";

import hook from "../pre/noise-guard.ts";

/**
 * Selftest for the pre-tool-call noise-guard hook - the same shape as the other shared gates' tests
 * (`tools/stack/tests/selftest.sh` for `readiness.sh`).
 *
 * Run from the repository root, because the path rules resolve tokens against the working directory:
 *
 *     bun run .omp/hooks/tests/noise-guard.ts
 *
 * The recorded `cd`-scoped allow cases name real trees (`trinitycore/…`, `third-party-cores/…`). An
 * isolate worktree (`.claude/worktrees/<name>`) does not carry them, so a case whose `cd` target is
 * absent here is reported `skip` rather than failing: the rule's statSync cannot resolve it either.
 * The suite still runs every case in the main checkout.
 *
 * The hook is driven directly (its factory is called with a stub that captures the `tool_call`
 * handler), so no session and no model is involved and every case costs milliseconds. Why it exists:
 * the recursive-grep rule has now been wrong in both directions - it refused an allowlisted path
 * (fixed 2026-10-01) and then refused a grep scoped under a `cd` (fixed the same day, **7** of the 229
 * recorded scope-blocks). Each wrong refusal costs a retry with the same command from the agent.
 */

type Handler = (event: {
  toolName: string;
  input: Record<string, unknown>;
}) => Promise<{ block?: boolean; reason?: string; additionalContext?: string } | undefined>;

/**
 * This checkout's root, from the module's own path - not the canonical literal below. The recorded
 * command shapes name `/home/accoleon/wowmidnight` (the main checkout); the noise rules resolve
 * relative scopes against `process.cwd()`, so a worktree run has to test its OWN root or a
 * `cd <root> && grep .` walk is judged "scoped" and the selftest fails outside the main checkout.
 */
const REPO = new URL("../../../", import.meta.url).pathname.replace(/\/+$/, "");
process.chdir(REPO);
const at = (cmd: string): string => cmd.replaceAll("/home/accoleon/wowmidnight", REPO);

/** The `cd <dir> &&` target of a recorded shape, expanded enough to check it exists here. */
function cdTarget(cmd: string): string | undefined {
  const m = /(?:^|[;&|]\s*)cd\s+([^\s&;|]+)\s*&&/.exec(cmd);
  if (m === null) return undefined;
  const raw = m[1].replace(/^['"]|['"]$/g, "");
  if (raw === "~") return homedir();
  if (raw.startsWith("~/")) return join(homedir(), raw.slice(2));
  return raw.replace(/^\$\{?HOME\}?/, homedir());
}

const registered: Handler[] = [];
(hook as unknown as (pi: unknown) => void)({
  on: (event: string, h: Handler) => {
    if (event === "tool_call") registered.push(h);
  },
  logger: { info: () => {}, warn: () => {} },
});

const handler = registered[0];
if (handler === undefined) {
  console.error("noise-guard registered no tool_call handler");
  process.exit(1);
}

/** A recursive grep whose path argument resolves under the `cd` target (recorded shapes). */
const SCOPED: string[] = ([
  'cd /home/accoleon/wowmidnight/trinitycore/src/server && grep -rn "SameParty\\|MyParty\\|\\.Me = " game/LFG/ game/Server/Packets/LFGPackets.cpp | head -40',
  'cd /home/accoleon/wowmidnight/trinitycore/src/server && grep -rn "void Player::Kill\\|EnvironmentalDamage" game/Entities/ --include=*.cpp | head -20',
  'cd /home/accoleon/wowmidnight/trinitycore/src/server && grep -rn "HandleBotOutgoingPacket" game/ --include=*.cpp | head -50',
  'cd /home/accoleon/wowmidnight/trinitycore/src/server/scripts && grep -rn "SetBossNumber" EasternKingdoms/Gnomeregan/ | head -5',
  'cd /home/accoleon/wowmidnight/third-party-cores/Voidspark && grep -rln "lfg_dungeon_template" sql/ | head',
  'cd /home/accoleon/wowmidnight/tools/client-testing/addons/WowTestHarness && grep -rn "queue" Modules/ | head -20',
  // the `.` half: a `cd` into a bounded tree, then a search rooted there
  'cd /home/accoleon/wowmidnight/tools/client-testing/addons/WowTestHarness && grep -rn "WTH.RegisterCommand" . | head -40',
  'cd /home/accoleon/wowmidnight/.omp/skills && grep -rn "QueueWithoutPlayer" . | cut -c1-200 | head -30',
  'cd /home/accoleon/wowmidnight/third-party-cores/stefalwow && grep -rn "1246832" --include=*.cpp --include=*.h . | head -40',
  'cd /home/accoleon/wowmidnight/dev-tools/quest-ledger && grep -rn "26674" . | head',
  'grep -rn "bots" docs/',
  'grep -rn "bots" trinitycore/src/server/game/Bots',
  "docker logs --tail 50 wowmidnight-worldserver",
  // rtk rewrites (2026-10-03): rtk's bash rewrite is undone before matching, so a rewritten command is
  // judged as its native form - a scoped grep stays allowed, a root walk is still refused (below).
  'rtk grep -rn "bots" docs/',
  // scope resolution (2026-10-03): `$HOME`/`~` in the `cd` used to be refused wrongly
  // (`cd "$HOME" && grep -rln rtk .omp/agent …` was the recorded false block); the path tokens after
  // it are relative to the expanded directory.
  'cd "$HOME" && grep -rln "rtk" .omp/agent | head',
] as string[]).map(at);

/** The commands the rule exists for: the repo root (or the whole FS) is the walk. */
const REFUSED: string[] = ([
  'cd /home/accoleon/wowmidnight && grep -rn "bots" . 2>/dev/null | head',
  'cd /home/accoleon/wowmidnight && grep -rl "LFGDungeonReadyPopup" --include=*.lua . | head -20',
  // `cd` to the working directory itself is not a scope change
  'cd . && grep -rn "bots" .',
  'cd /home/accoleon/wowmidnight/ && grep -rn "bots" .',
  'grep -rn "bots" .',
  "tail -f logs/worldserver/Server.log",
  "docker logs wowmidnight-worldserver",
  "find / -name wow.exe",
  "cat logs/worldserver/DBErrors.log",
  // rtk-rewritten forms (2026-10-03): the reader-verb rule (DBErrors) is the one a rewrite used to
  // defeat (`cat f` -> `rtk read f` dropped the `cat` the rule keyed on). It no longer can.
  'rtk grep -rn "bots" .',
  "rtk docker logs wowmidnight-worldserver",
  "rtk find / -name wow.exe",
  "rtk read logs/worldserver/DBErrors.log",
  "rtk read logs/worldserver/DBErrors.log --head-lines 3",
  // An absolute token is still refused on purpose: `/home/accoleon` resolves to a directory and would
  // be counted, but its walk includes the 126 GB runtime trees - the `$HOME`/`~` expansion handles the
  // recorded false block without opening that.
  'grep -rn "bots" /home/accoleon/wowmidnight/docs',
] as string[]).map(at);

/** The read rule: a whole-file read of a >100 KB record is refused, a ranged one is not. */
const READ_CASES: [string, boolean][] = [
  ["local_sql_fixes/world/2026_10_04_12_world_city_of_threads_trash_loot.sql", true],
  ["local_sql_fixes/world/2026_10_04_12_world_city_of_threads_trash_loot.sql:120-140", false],
  ["AGENTS.md", false],
  ["skill://wow-packaging", false],
];

/**
 * The read WARN (added 2026-10-03): a whole-file read of a known-big working document is guided
 * (`additionalContext`, no `block`), never refused - a ranged read of it is silent, and a document
 * over the 100 KB block threshold still blocks (so it is not also warned about). The third column
 * is the suggestion the warn must carry.
 */
const READ_WARN: [string, boolean, string?][] = [
  ["docs/dev-stacks.md", true, ":N-M"],
  ["docs/traps.md", true, ":N-M"],
  ["docs/build-tooling.md", true, ":N-M"],
  ["docs/operations.md", true, ":N-M"],
  ["docs/traps.md:400-440", false],
  ["local_sql_fixes/world/2026_10_04_12_world_city_of_threads_trash_loot.sql", false], // >100 KB: blocks, so not a warn
  ["AGENTS.md", false],
  ["skill://wow-packaging", false],
];

let failures = 0;

for (const [cmd, want] of [
  ...SCOPED.map((c) => [c, false] as [string, boolean]),
  ...REFUSED.map((c) => [c, true] as [string, boolean]),
]) {
  if (!want) {
    const dir = cdTarget(cmd);
    if (dir !== undefined && !existsSync(dir)) {
      console.log(`skip bash allow (cd target absent here) :: ${cmd.slice(0, 84)}`);
      continue;
    }
  }
  const r = await handler({ toolName: "bash", input: { command: cmd } });
  const blocked = r?.block === true;
  if (blocked !== want) failures++;
  console.log(`${blocked === want ? "ok  " : "FAIL"} bash ${blocked ? "block" : "allow"} (want ${want ? "block" : "allow"}) :: ${cmd.slice(0, 84)}`);
}

for (const [path, want] of READ_CASES) {
  const r = await handler({ toolName: "read", input: { path } });
  const blocked = r?.block === true;
  if (blocked !== want) failures++;
  console.log(`${blocked === want ? "ok  " : "FAIL"} read ${blocked ? "block" : "allow"} (want ${want ? "block" : "allow"}) :: ${path}`);
}

for (const [path, want, hint] of READ_WARN) {
  const r = await handler({ toolName: "read", input: { path } });
  const warned = r?.block !== true && typeof r?.additionalContext === "string";
  const hintOk = hint === undefined || (r?.additionalContext ?? "").includes(hint);
  const ok = warned === want && hintOk;
  if (!ok) failures++;
  console.log(`${ok ? "ok  " : "FAIL"} read ${warned ? "warn" : "no-warn"} (want ${want ? "warn" : "no-warn"}) :: ${path}`);
}

console.log(failures === 0 ? "noise-guard selftest: ALL OK" : `noise-guard selftest: ${failures} FAILURES`);
process.exit(failures === 0 ? 0 : 1);
