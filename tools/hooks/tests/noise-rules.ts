import { existsSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";

import { bashRefusal } from "../noise-rules.ts";

/**
 * Selftest for the Bash half of `noise-rules.ts` (`bashRefusal`), driven directly - no hook, no session.
 *
 *     bun run tools/hooks/tests/noise-rules.ts
 *
 * The path rules resolve tokens against the working directory, so the suite runs from this checkout's
 * root. A scoped case whose `cd` target is absent here (an isolate worktree lacks `trinitycore/`,
 * `third-party-cores/`) is reported `skip`: the rule's statSync cannot resolve it either.
 * `$HOME`/`~` in a `cd` is expanded.
 */

const REPO = new URL("../../../", import.meta.url).pathname.replace(/\/+$/, "");
process.chdir(REPO);
const at = (cmd: string): string => cmd.replaceAll("/home/accoleon/wowmidnight", REPO);

/** The `cd <dir> &&` target of a case, expanded enough to check it exists here. */
function cdTarget(cmd: string): string | undefined {
  const m = /(?:^|[;&|]\s*)cd\s+([^\s&;|]+)\s*&&/.exec(cmd);
  if (m === null) return undefined;
  const raw = m[1].replace(/^['"]|['"]$/g, "");
  if (raw === "~") return homedir();
  if (raw.startsWith("~/")) return join(homedir(), raw.slice(2));
  return raw.replace(/^\$\{?HOME\}?/, homedir());
}

/** Scoped searches and bounded reads: allowed. */
const SCOPED: string[] = ([
  'cd /home/accoleon/wowmidnight/trinitycore/src/server && grep -rn "SameParty\\|MyParty\\|\\.Me = " game/LFG/ game/Server/Packets/LFGPackets.cpp | head -40',
  'cd /home/accoleon/wowmidnight/trinitycore/src/server && grep -rn "void Player::Kill\\|EnvironmentalDamage" game/Entities/ --include=*.cpp | head -20',
  'cd /home/accoleon/wowmidnight/trinitycore/src/server && grep -rn "HandleBotOutgoingPacket" game/ --include=*.cpp | head -50',
  'cd /home/accoleon/wowmidnight/trinitycore/src/server/scripts && grep -rn "SetBossNumber" EasternKingdoms/Gnomeregan/ | head -5',
  'cd /home/accoleon/wowmidnight/third-party-cores/Voidspark && grep -rln "lfg_dungeon_template" sql/ | head',
  'cd /home/accoleon/wowmidnight/tools/client-testing/addons/WowTestHarness && grep -rn "queue" Modules/ | head -20',
  'cd /home/accoleon/wowmidnight/tools/client-testing/addons/WowTestHarness && grep -rn "WTH.RegisterCommand" . | head -40',
  'cd /home/accoleon/wowmidnight/.claude/skills && grep -rn "QueueWithoutPlayer" . | cut -c1-200 | head -30',
  'cd /home/accoleon/wowmidnight/third-party-cores/stefalwow && grep -rn "1246832" --include=*.cpp --include=*.h . | head -40',
  'cd /home/accoleon/wowmidnight/dev-tools/quest-ledger && grep -rn "26674" . | head',
  'grep -rn "bots" docs/',
  'grep -rn "bots" trinitycore/src/server/game/Bots',
  "docker logs --tail 50 wowmidnight-worldserver",
  'cd "$HOME" && grep -rln "bots" .claude-personal/projects | head',
] as string[]).map(at);

/** Root walks, streams and raw reads of the big logs: refused. */
const REFUSED: string[] = ([
  'cd /home/accoleon/wowmidnight && grep -rn "bots" . 2>/dev/null | head',
  'cd /home/accoleon/wowmidnight && grep -rl "LFGDungeonReadyPopup" --include=*.lua . | head -20',
  'cd . && grep -rn "bots" .',
  'cd /home/accoleon/wowmidnight/ && grep -rn "bots" .',
  'grep -rn "bots" .',
  "tail -f logs/worldserver/Server.log",
  "docker logs wowmidnight-worldserver",
  "find / -name wow.exe",
  "cat logs/worldserver/DBErrors.log",
  'grep -rn "bots" /home/accoleon/wowmidnight/docs',
] as string[]).map(at);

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
  const blocked = bashRefusal(cmd) !== undefined;
  if (blocked !== want) failures++;
  console.log(`${blocked === want ? "ok  " : "FAIL"} bash ${blocked ? "block" : "allow"} (want ${want ? "block" : "allow"}) :: ${cmd.slice(0, 84)}`);
}

console.log(failures === 0 ? "noise-rules selftest: ALL OK" : `noise-rules selftest: ${failures} FAILURES`);
process.exit(failures === 0 ? 0 : 1);
